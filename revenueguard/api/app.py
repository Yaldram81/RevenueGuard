"""Authenticated, RBAC-enforced FastAPI v3 application."""
from __future__ import annotations

import csv
import io
from pathlib import Path
import time
from typing import Any, Literal
import uuid

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from revenueguard.api.copilot import StaleSnapshotError, investigate_case
from revenueguard.api.governance import (
    build_governance_brief,
    get_governance_case,
    get_governance_reporting,
    handle_duplicate_exception_recurrence,
    transition_governance_case,
)
from revenueguard.api.observability import MetricsCollector, emit_structured_log
from revenueguard.api.rbac import PermissionDenied, require_action, require_case_update_access
from revenueguard.api.repositories import SQLServerProvider, SQLiteProvider
from revenueguard.api.security import LoginRateLimiter, Principal, sanitize_csv_cell
from revenueguard.api.settings import Settings
from revenueguard.controls import CONTROL_CATALOG, FAMILY_DEFINITIONS, get_control_analytics
from revenueguard.etl import get_etl_status
from revenueguard.ml_governance import (
    list_registered_models,
    score_event_readonly,
    transition_model_status,
)
from revenueguard.reporting import query_parameterized_exposure

ALLOWED_EXPORTS = {
    "control_exceptions.csv",
    "control_summary.csv",
    "daily_kpis.csv",
    "fraud_metrics.csv",
    "control_verification.csv",
    "summary.json",
    "transaction_cube.csv",
    "exception_cube.csv",
}


class StrictModel(BaseModel):
    """Reject extra/spoofed fields such as actor/maker/checker in request bodies."""

    model_config = ConfigDict(extra="forbid")


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class SetupAdminRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class CreateUserRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["Viewer", "Analyst", "Manager", "Admin"]


class CaseUpdateRequest(StrictModel):
    status: Literal["Open", "Investigating", "Resolved", "False positive"]
    assignee: str = Field(default="", max_length=80)
    note: str = Field(min_length=5, max_length=500)
    version: int = Field(ge=0)


class ProposalCreateRequest(StrictModel):
    event_id: int = Field(gt=0)
    kind: Literal["invoice", "commission"]
    amount_paisa: int = Field(gt=0, le=100_000_000)


class ProposalDecisionRequest(StrictModel):
    approve: bool
    note: str = Field(min_length=5, max_length=500)


class GovernanceTransitionRequest(StrictModel):
    workflow_state: Literal["open", "assigned_investigating", "pending_review", "resolved", "false_positive", "reopened"]
    owner_username: str = Field(default="", max_length=80)
    priority: Literal["Critical", "High", "Medium", "Low"] = "Medium"
    reason_code: str = Field(default="", max_length=40)
    disposition: str = Field(default="OPEN", max_length=40)
    root_cause_hypothesis: str = Field(default="", max_length=500)
    verified_finding: str = Field(default="", max_length=500)
    note: str = Field(min_length=5, max_length=500)
    version: int = Field(ge=0)


class ScorePreviewRequest(StrictModel):
    failed_attempts: int = Field(ge=0, le=100)
    device_changed: Literal[0, 1]
    away_from_home: Literal[0, 1]
    night: Literal[0, 1]


class ModelTransitionRequest(StrictModel):
    status: Literal["approved", "rolled_back"]


class CopilotInvestigateRequest(StrictModel):
    case_id: str = Field(min_length=1, max_length=64)
    expected_snapshot_cutoff: str | None = Field(default=None, max_length=40)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    if cfg.db_provider == "sqlserver":
        import os

        repo: Any = SQLServerProvider(os.environ.get("RG_SQLSERVER_CONNECTION", ""))
    else:
        repo = SQLiteProvider(cfg.db_path)

    limiter = LoginRateLimiter(cfg.login_max_attempts, cfg.login_window_seconds)
    metrics = MetricsCollector()

    app = FastAPI(title="RevenueGuard AI v3", version="3.0.0")
    app.state.settings = cfg
    app.state.repo = repo
    app.state.metrics = metrics

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def request_envelope_and_size_guard(request: Request, call_next):
        req_id = uuid.uuid4().hex[:12]
        request.state.request_id = req_id
        t0 = time.perf_counter()
        content_len = request.headers.get("content-length")
        if content_len and int(content_len) > cfg.max_body_bytes:
            metrics.record(413, (time.perf_counter() - t0) * 1000)
            return JSONResponse(
                status_code=413,
                content={"error": {"code": "PAYLOAD_TOO_LARGE", "message": "Request body too large", "request_id": req_id}},
            )
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        metrics.record(response.status_code, elapsed_ms)
        emit_structured_log(
            request_id=req_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=elapsed_ms,
        )
        response.headers["X-Request-Id"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException):
        req_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail), "request_id": req_id}},
        )

    def current_principal(request: Request) -> Principal:
        token = request.cookies.get("rg_session", "")
        principal = repo.get_principal_by_token(token)
        if principal is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
            csrf_hdr = request.headers.get("x-csrf-token", "")
            if not csrf_hdr or csrf_hdr != principal.csrf_token:
                raise HTTPException(status_code=403, detail="Invalid or missing CSRF token")
        return principal

    # --- Health & Readiness ---
    @app.get("/api/v3/health")
    def health():
        return {"status": "ok", "version": "3.0.0", "synthetic": True}

    @app.get("/api/v3/ready")
    def ready():
        try:
            status = repo.check_ready()
        except Exception:
            raise HTTPException(status_code=503, detail="Database unavailable")
        if not status.get("ready"):
            raise HTTPException(status_code=503, detail=status.get("reason", "Not ready"))
        return status

    @app.get("/api/v3/metrics")
    def api_metrics(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        etl = get_etl_status(cfg.db_path)
        return {
            "provider": cfg.db_provider,
            "concurrency_note": "SQLite local demo mode (single-writer lock); use SQL Server for multi-writer enterprise concurrency.",
            "http": metrics.snapshot(),
            "etl_status": etl.get("status"),
            "etl_watermark": etl.get("watermark"),
        }

    # --- Auth ---
    @app.post("/api/v3/auth/setup")
    def setup_first_admin(body: SetupAdminRequest):
        """One-time bootstrap of initial Admin account when auth_users is empty (no CSRF needed)."""
        if repo.has_any_user():
            raise HTTPException(status_code=403, detail="Initial setup already completed")
        try:
            return repo.create_user(body.username, body.password, "Admin")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post("/api/v3/auth/login")
    def login(body: LoginRequest, request: Request, response: Response):
        client_ip = request.client.host if request.client else "unknown"
        key = f"{client_ip}:{body.username.strip().lower()}"
        if limiter.is_blocked(key):
            raise HTTPException(status_code=429, detail="Too many failed login attempts; retry later")
        auth = repo.authenticate(body.username, body.password, cfg.session_ttl_seconds)
        if auth is None:
            limiter.record_failure(key)
            raise HTTPException(status_code=401, detail="Invalid credentials")
        limiter.reset(key)
        principal, raw_token = auth
        response.set_cookie(
            key="rg_session",
            value=raw_token,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_secure,
            max_age=cfg.session_ttl_seconds,
            path="/",
        )
        return {
            "user_id": principal.user_id,
            "username": principal.username,
            "role": principal.role,
            "csrf_token": principal.csrf_token,
        }

    @app.post("/api/v3/auth/logout")
    def logout(response: Response, principal: Principal = Depends(current_principal)):
        repo.revoke_session(principal.session_id, principal.user_id)
        response.delete_cookie("rg_session", path="/")
        return {"status": "logged_out"}

    @app.get("/api/v3/auth/me")
    def me(principal: Principal = Depends(current_principal)):
        return {
            "user_id": principal.user_id,
            "username": principal.username,
            "role": principal.role,
            "csrf_token": principal.csrf_token,
        }

    # --- Admin ---
    @app.get("/api/v3/admin/users")
    def admin_list_users(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "admin:users")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return {"items": repo.list_users()}

    @app.post("/api/v3/admin/users")
    def admin_create_user(body: CreateUserRequest, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "admin:users")
            return repo.create_user(body.username, body.password, body.role, actor_user_id=principal.user_id)
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    # --- Cases ---
    @app.get("/api/v3/cases")
    def cases(
        status: str = "",
        category: str = "",
        region: str = "",
        product: str = "",
        start: str = "",
        end: str = "",
        q: str = "",
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
        principal: Principal = Depends(current_principal),
    ):
        try:
            require_action(principal, "cases:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return repo.list_cases(
            status=status, category=category, region=region, product=product, start=start, end=end, q=q, limit=limit, offset=offset
        )

    @app.get("/api/v3/cases/{case_id}")
    def case_detail(case_id: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "cases:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        d = repo.get_case_detail(case_id)
        if d is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return d

    @app.patch("/api/v3/cases/{case_id}")
    def case_update(case_id: str, body: CaseUpdateRequest, principal: Principal = Depends(current_principal)):
        row = repo.get_case_row(case_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Case not found")
        try:
            require_case_update_access(principal, row, body.assignee)
            return repo.update_case(
                case_id,
                status=body.status,
                assignee=body.assignee,
                note=body.note,
                version=body.version,
                principal=principal,
            )
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except RuntimeError as exc:
            if str(exc) == "VERSION_CONFLICT":
                raise HTTPException(status_code=409, detail="Case changed; reload and retry")
            raise

    @app.get("/api/v3/cases/{case_id}/brief", response_class=PlainTextResponse)
    def case_brief(case_id: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "cases:brief")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        txt = repo.get_case_brief(case_id)
        if txt is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return txt

    # --- Preventive Posting Gate ---
    @app.get("/api/v3/posting-proposals")
    def proposals(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "proposals:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return repo.list_proposals()

    @app.post("/api/v3/posting-proposals")
    def propose(body: ProposalCreateRequest, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "proposals:create")
            return repo.submit_proposal(body.event_id, body.kind, body.amount_paisa, principal)
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post("/api/v3/posting-proposals/{pid}/decision")
    def decide(pid: str, body: ProposalDecisionRequest, request: Request, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "proposals:decide")
            req_id = getattr(request.state, "request_id", "unknown")
            return repo.decide_proposal(pid, body.approve, body.note, principal, request_id=req_id)
        except (PermissionDenied, PermissionError) as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    # --- Phase 06 Governance Routes ---
    @app.get("/api/v3/governance/cases/{case_id}")
    def gov_case_detail(case_id: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "cases:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        d = get_governance_case(cfg.db_path, case_id)
        if d is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return d

    @app.patch("/api/v3/governance/cases/{case_id}")
    def gov_case_transition(
        case_id: str,
        body: GovernanceTransitionRequest,
        request: Request,
        principal: Principal = Depends(current_principal),
    ):
        row = repo.get_case_row(case_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Case not found")
        try:
            require_case_update_access(principal, row, body.owner_username)
            req_id = getattr(request.state, "request_id", "unknown")
            return transition_governance_case(
                cfg.db_path,
                case_id,
                workflow_state=body.workflow_state,
                owner_username=body.owner_username,
                priority=body.priority,
                reason_code=body.reason_code,
                disposition=body.disposition,
                root_cause_hypothesis=body.root_cause_hypothesis,
                verified_finding=body.verified_finding,
                note=body.note,
                version=body.version,
                principal=principal,
                request_id=req_id,
            )
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except RuntimeError as exc:
            if str(exc) == "VERSION_CONFLICT":
                raise HTTPException(status_code=409, detail="Case changed; reload and retry")
            raise

    @app.get("/api/v3/governance/cases/{case_id}/brief", response_class=PlainTextResponse)
    def gov_case_brief(case_id: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "cases:brief")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        d = get_governance_case(cfg.db_path, case_id)
        if d is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return build_governance_brief(d)

    @app.get("/api/v3/governance/cases/{case_id}/audit-export")
    def gov_case_audit_export(case_id: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "exports:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        d = get_governance_case(cfg.db_path, case_id)
        if d is None:
            raise HTTPException(status_code=404, detail="Case not found")
        return {
            "case_id": case_id,
            "snapshot_cutoff": d["snapshot_cutoff"],
            "control_version": d["governance"]["control_version"],
            "evidence_snapshot": d["governance"]["evidence_snapshot"],
            "simulated_corrections": d["simulated_corrections"],
            "audit": d["audit"],
        }

    @app.post("/api/v3/governance/cases/{case_id}/recurrence")
    def gov_case_recurrence(case_id: str, request: Request, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "cases:assign")
            req_id = getattr(request.state, "request_id", "unknown")
            return handle_duplicate_exception_recurrence(cfg.db_path, case_id, principal, req_id)
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.get("/api/v3/governance/reporting/summary")
    def gov_reporting_summary(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return get_governance_reporting(cfg.db_path)

    # --- Safe CSV / JSON Exports ---
    @app.get("/api/v3/export/{name}")
    def export_safe(name: str, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "exports:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        if name not in ALLOWED_EXPORTS:
            raise HTTPException(status_code=404, detail="Export not available")
        target = (cfg.output_dir / name).resolve()
        if target.parent != cfg.output_dir.resolve() or not target.is_file():
            raise HTTPException(status_code=404, detail="Export not available")
        if name.endswith(".csv"):
            buf = io.StringIO()
            writer = csv.writer(buf)
            with target.open("r", encoding="utf-8", newline="") as fh:
                for row in csv.reader(fh):
                    writer.writerow([sanitize_csv_cell(c) for c in row])
            return Response(
                content=buf.getvalue(),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{name}"'},
            )
        return Response(content=target.read_bytes(), media_type="application/json")

    # --- Controls & ETL (Authenticated) ---
    @app.get("/api/v3/controls/catalog")
    def controls_catalog(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        from dataclasses import asdict

        return {"version": "2.0.0", "family_definitions": FAMILY_DEFINITIONS, "controls": [asdict(c) for c in CONTROL_CATALOG]}

    @app.get("/api/v3/controls/analytics")
    def controls_analytics(
        family: str = "",
        control_id: str = "",
        start: str = "",
        end: str = "",
        region: str = "",
        product: str = "",
        channel: str = "",
        principal: Principal = Depends(current_principal),
    ):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return get_control_analytics(
            cfg.db_path, family=family, control_id=control_id, start=start, end=end, region=region, product=product, channel=channel
        )

    @app.get("/api/v3/etl/runs")
    def etl_runs(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "etl:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return get_etl_status(cfg.db_path)

    @app.get("/api/v3/overview")
    def overview(
        start: str = "",
        end: str = "",
        region: str = "",
        product: str = "",
        channel: str = "",
        principal: Principal = Depends(current_principal),
    ):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        from revenueguard.database import connect

        where = ["1=1"]
        args: list[Any] = []
        if start:
            where.append("date(event_ts) >= ?")
            args.append(start)
        if end:
            where.append("date(event_ts) <= ?")
            args.append(end)
        if region:
            where.append("region = ?")
            args.append(region)
        if product:
            where.append("product = ?")
            args.append(product)
        if channel:
            where.append("channel = ?")
            args.append(channel)
        clause = " AND ".join(where)

        ex_where = ["1=1"]
        ex_args: list[Any] = []
        if start:
            ex_where.append("date(e.event_ts) >= ?")
            ex_args.append(start)
        if end:
            ex_where.append("date(e.event_ts) <= ?")
            ex_args.append(end)
        if region:
            ex_where.append("e.region = ?")
            ex_args.append(region)
        if product:
            ex_where.append("e.product = ?")
            ex_args.append(product)
        if channel:
            ex_where.append("e.channel = ?")
            ex_args.append(channel)
        ex_clause = " AND ".join(ex_where)

        with connect(cfg.db_path) as c:
            cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
            totals = c.execute(
                f"SELECT COUNT(*) AS events, COALESCE(SUM(expected_paisa),0) AS expected_paisa, "
                f"COALESCE(SUM(primary_billed_paisa),0) AS primary_billed_paisa "
                f"FROM reconciliation_snapshot WHERE {clause}",
                args,
            ).fetchone()
            fams = [
                dict(r)
                for r in c.execute(
                    f"SELECT x.family, COUNT(*) AS count, COALESCE(SUM(x.exposure_paisa),0) AS exposure_paisa "
                    f"FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id "
                    f"WHERE {ex_clause} GROUP BY x.family ORDER BY x.family",
                    ex_args,
                ).fetchall()
            ]
            ctrls = [
                dict(r)
                for r in c.execute(
                    f"SELECT x.control_id, x.control_name, x.family, COUNT(*) AS count, COALESCE(SUM(x.exposure_paisa),0) AS exposure_paisa "
                    f"FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id "
                    f"WHERE {ex_clause} GROUP BY x.control_id, x.control_name, x.family ORDER BY x.control_id",
                    ex_args,
                ).fetchall()
            ]
            daily = [
                dict(r)
                for r in c.execute(
                    f"SELECT date(event_ts) AS date, COUNT(*) AS events, COALESCE(SUM(expected_paisa),0) AS expected_paisa, "
                    f"COALESCE(SUM(primary_billed_paisa),0) AS primary_billed_paisa "
                    f"FROM reconciliation_snapshot WHERE {clause} GROUP BY date(event_ts) ORDER BY date(event_ts)",
                    args,
                ).fetchall()
            ]
            regions = [
                dict(r)
                for r in c.execute(
                    f"SELECT e.region, COUNT(*) AS count, COALESCE(SUM(x.exposure_paisa),0) AS exposure_paisa "
                    f"FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id "
                    f"WHERE {ex_clause} AND x.family='Revenue leakage' GROUP BY e.region ORDER BY exposure_paisa DESC",
                    ex_args,
                ).fetchall()
            ]
        exc_count = sum(int(f["count"]) for f in fams)
        leak_paisa = next((int(f["exposure_paisa"]) for f in fams if f["family"] == "Revenue leakage"), 0)
        exp_paisa = int(totals["expected_paisa"])
        return {
            "snapshot_cutoff": cutoff,
            "synthetic": True,
            "currency": "PKR",
            "rated_events": int(totals["events"]),
            "expected_paisa": exp_paisa,
            "primary_billed_paisa": int(totals["primary_billed_paisa"]),
            "exception_count": exc_count,
            "leakage_paisa": leak_paisa,
            "leakage_rate": round(leak_paisa / exp_paisa, 6) if exp_paisa > 0 else 0.0,
            "families": fams,
            "controls": ctrls,
            "daily": daily,
            "leakage_by_region": regions,
        }

    @app.get("/api/v3/fraud/summary")
    def fraud_summary(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        import json

        summary = json.loads((cfg.output_dir / "summary.json").read_text(encoding="utf-8"))
        lab_path = cfg.output_dir / "model_lab" / "evaluation.json"
        lab = json.loads(lab_path.read_text(encoding="utf-8")) if lab_path.exists() else None
        return {
            "note": "Chronological holdout metrics; unaffected by overview filters. Scores are triage signals, not confirmed fraud.",
            "split": summary["metrics"]["split"],
            "fixed_threshold": summary["metrics"]["fixed_threshold"],
            "equal_budget": summary["metrics"]["equal_budget"],
            "model_lab": lab,
        }

    @app.get("/api/v3/audit/recent")
    def audit_recent(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        from revenueguard.database import connect

        repo.ensure_v3_migrations()
        with connect(cfg.db_path) as c:
            gov = [dict(r) for r in c.execute("SELECT * FROM governance_audit ORDER BY audit_id DESC LIMIT 50").fetchall()]
            auth = [dict(r) for r in c.execute("SELECT * FROM auth_audit_log ORDER BY audit_id DESC LIMIT 50").fetchall()]
        return {"governance_audit": gov, "auth_audit": auth}

    # --- Phase 08 ML Registry & Read-Only Scoring ---
    @app.get("/api/v3/ml/registry")
    def ml_registry(principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return {"items": list_registered_models(cfg.db_path)}

    @app.post("/api/v3/ml/score-preview")
    def ml_score_preview(body: ScorePreviewRequest, principal: Principal = Depends(current_principal)):
        try:
            require_action(principal, "controls:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return score_event_readonly(body.model_dump())

    @app.post("/api/v3/ml/registry/{model_version}/transition")
    def ml_transition(
        model_version: str,
        body: ModelTransitionRequest,
        principal: Principal = Depends(current_principal),
    ):
        try:
            require_action(principal, "proposals:decide")
            return transition_model_status(
                cfg.db_path, model_version, body.status, f"{principal.username} ({principal.user_id})"
            )
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    # --- Phase 09 Evidence-Grounded AI Investigation Copilot ---
    @app.post("/api/v3/copilot/investigate")
    def copilot_investigate(
        body: CopilotInvestigateRequest,
        principal: Principal = Depends(current_principal),
    ):
        try:
            return investigate_case(
                cfg.db_path,
                body.case_id,
                principal,
                expected_snapshot_cutoff=body.expected_snapshot_cutoff,
                adapter=getattr(app.state, "copilot_adapter", None),
            )
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except StaleSnapshotError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    # --- Phase 10 Parameterized Reporting Endpoint ---
    @app.get("/api/v3/reports/exposure")
    def reports_exposure(
        start_date: str = "",
        end_date: str = "",
        region: str = "",
        product: str = "",
        channel: str = "",
        control_id: str = "",
        principal: Principal = Depends(current_principal),
    ):
        try:
            require_action(principal, "exports:read")
        except PermissionDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        rep = query_parameterized_exposure(
            cfg.db_path,
            start_date=start_date,
            end_date=end_date,
            region=region,
            product=product,
            channel=channel,
            control_id=control_id,
        )
        return {
            "snapshot_cutoff": rep["snapshot_cutoff"],
            "filters": rep["filters"],
            "reconciled_aggregate_vs_detail": rep["reconciled_aggregate_vs_detail"],
            "controls": rep["controls"],
            "detail_count": len(rep["detail_rows"]),
            "case_aging": rep["case_aging"],
        }

    return app

