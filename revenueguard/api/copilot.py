"""Phase 09: Evidence-grounded AI investigation copilot with deterministic default and strict verification."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from enterprise.report import GUIDANCE
from revenueguard.api.governance import get_governance_case
from revenueguard.api.rbac import require_action
from revenueguard.api.security import Principal
from revenueguard.controls import CATALOG_MAP
from revenueguard.database import connect

COPILOT_AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS copilot_audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    model_version TEXT NOT NULL,
    tool_evidence_ids_json TEXT NOT NULL,
    tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0,
    fallback_used INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    created_at TEXT NOT NULL
);
"""

BANNED_CLAIM_PHRASES = (
    "confirmed fraud",
    "confirmed recovery",
    "money recovered",
    "auto-blocked",
    "automatically blocked",
)


class StaleSnapshotError(RuntimeError):
    """Raised when the requested snapshot cutoff does not match the authoritative database cutoff."""


class CopilotObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=400)
    evidence_id: str = Field(min_length=1, max_length=100)


class CopilotOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    snapshot_cutoff: str
    observations: list[CopilotObservation]
    discrepancy_paisa: int | None
    uncertainty: str
    hypotheses: list[str]
    recommended_checks: list[str]
    missing_evidence: list[str]
    citations: list[str]


class LLMAdapter(Protocol):
    model_version: str

    def generate(self, evidence_bundle: dict[str, Any], timeout_seconds: float = 10.0) -> tuple[dict[str, Any], int]:
        """Return (raw_structured_dict, token_count). Must never mutate state."""
        ...


class DisabledLLMAdapter:
    """Default local opt-out adapter; deterministic evidence engine runs with zero external calls."""

    model_version = "deterministic-local-v3"

    def generate(self, evidence_bundle: dict[str, Any], timeout_seconds: float = 10.0) -> tuple[dict[str, Any], int]:
        raise RuntimeError("LLM provider disabled (local deterministic mode)")


class CopilotToolbox:
    """Read-only typed evidence tools enforcing principal RBAC and snapshot cutoff."""

    def __init__(self, db_path: Path, principal: Principal, expected_cutoff: str | None = None) -> None:
        require_action(principal, "cases:brief")
        self.db_path = Path(db_path)
        self.principal = principal
        with connect(self.db_path) as c:
            self.snapshot_cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
        if expected_cutoff and expected_cutoff != self.snapshot_cutoff:
            raise StaleSnapshotError(
                f"Snapshot cutoff mismatch: requested={expected_cutoff}, authoritative={self.snapshot_cutoff}"
            )

    def get_case(self, case_id: str) -> tuple[str, dict[str, Any]]:
        detail = get_governance_case(self.db_path, case_id)
        if detail is None:
            raise LookupError("Case not found")
        c = detail["case"]
        return f"case:{case_id}", {
            "case_id": c["case_id"],
            "event_id": c["event_id"],
            "control_id": c["control_id"],
            "category": c["category"],
            "title": c["title"],
            "exposure_paisa": c["exposure_paisa"],
            "status": c["status"],
            "workflow_state": detail["governance"]["workflow_state"],
        }

    def get_source_evidence(self, case_id: str) -> tuple[list[str], dict[str, Any]]:
        detail = get_governance_case(self.db_path, case_id)
        if detail is None:
            raise LookupError("Case not found")
        ev = detail["evidence"]
        eid = detail["case"]["event_id"]
        ids = [f"event:{eid}"]
        ledger_refs: dict[str, list[str]] = {}
        for name, rows in detail["ledgers"].items():
            ref_list = []
            for r in rows:
                pk_val = next(iter(r.values()))
                ev_id = f"{name[:-1]}:{pk_val}"
                ids.append(ev_id)
                ref_list.append(ev_id)
            ledger_refs[name] = ref_list
        return ids, {
            "event_id": eid,
            "event_ts": ev.get("event_ts"),
            "product": ev.get("product"),
            "channel": ev.get("channel"),
            "region": ev.get("region"),
            "tariff_id": ev.get("tariff_id"),
            "expected_paisa": ev.get("expected_paisa"),
            "primary_billed_paisa": ev.get("primary_billed_paisa"),
            "paid_paisa": ev.get("paid_paisa"),
            "invoice_count": ev.get("invoice_count"),
            "commission_count": ev.get("commission_count"),
            "ledger_refs": ledger_refs,
        }

    def get_control_definition(self, control_id: str) -> tuple[str, dict[str, Any]]:
        ctrl = CATALOG_MAP.get(control_id)
        if ctrl is None:
            return f"control:{control_id}", {
                "control_id": control_id,
                "name": "Behavioral anomaly review" if control_id == "FR01" else control_id,
                "false_positive_conditions": "Scores are triage signals only; verify source evidence before action.",
            }
        return f"control:{control_id}", {
            "control_id": ctrl.control_id,
            "version": ctrl.version,
            "name": ctrl.name,
            "financial_family": ctrl.financial_family,
            "false_positive_conditions": ctrl.false_positive_conditions,
            "assumptions": ctrl.assumptions,
        }

    def get_reconciliation_totals(self) -> tuple[str, dict[str, Any]]:
        with connect(self.db_path) as c:
            row = c.execute(
                "SELECT COUNT(*), COALESCE(SUM(expected_paisa), 0) FROM reconciliation_snapshot"
            ).fetchone()
            leak = c.execute(
                "SELECT COALESCE(SUM(exposure_paisa), 0) FROM exceptions_snapshot WHERE family='Revenue leakage'"
            ).fetchone()[0]
        return "snapshot:totals", {
            "rated_events": int(row[0]),
            "expected_paisa": int(row[1]),
            "leakage_paisa": int(leak),
        }

    def get_case_history(self, case_id: str) -> tuple[str, dict[str, Any]]:
        with connect(self.db_path) as c:
            rows = c.execute(
                "SELECT old_status, new_status, changed_at FROM case_history WHERE case_id = ? ORDER BY history_id DESC LIMIT 10",
                (case_id,),
            ).fetchall()
        # Omit free-text untrusted notes from LLM instruction context to mitigate prompt injection
        return f"history:{case_id}", {
            "entry_count": len(rows),
            "transitions": [f"{r['old_status'] or 'Created'}->{r['new_status']}@{r['changed_at']}" for r in rows],
        }

    def get_model_card(self) -> tuple[str, dict[str, Any]]:
        return "model:card", {
            "disclaimer": "Synthetic data only. Fraud scores are not probabilities, not confirmed fraud, and never auto-block customers.",
            "operational_model": "Hybrid (70% Isolation Forest + 30% Rules)",
        }


def build_deterministic_output(bundle: dict[str, Any]) -> CopilotOutput:
    """Build deterministic, fully cited, evidence-grounded investigation output."""
    case = bundle["case"]
    src = bundle["source_evidence"]
    ctrl = bundle["control_definition"]
    case_id = case["case_id"]
    eid = src["event_id"]
    cid = case["control_id"]

    observations = [
        CopilotObservation(
            text=f"Case {case_id} ({case['title']}) is in status '{case['status']}' for event {eid} ({src['product']} / {src['channel']} / {src['region']}).",
            evidence_id=f"case:{case_id}",
        ),
        CopilotObservation(
            text=f"Backend reconciliation records expected={src['expected_paisa']} paisa, primary_billed={src['primary_billed_paisa']} paisa, paid={src['paid_paisa']} paisa under tariff {src['tariff_id']}.",
            evidence_id=f"event:{eid}",
        ),
    ]
    citations = [f"case:{case_id}", f"event:{eid}", f"control:{cid}", f"history:{case_id}"]
    if cid == "FR01":
        citations.append("model:card")

    missing = []
    for ledger_name, refs in src["ledger_refs"].items():
        if not refs:
            missing.append(f"No {ledger_name} postings found in snapshot for event {eid}.")
        else:
            citations.extend(refs[:3])

    hypotheses = [
        f"Hypothesis (unverified): {case['title']} may reflect an upstream rating, mediation, or posting gap; analyst verification required."
    ]
    checks = [
        GUIDANCE.get(cid, "Verify source event, tariff effective date, and downstream ledger entries."),
        "Do not treat potential exposure as confirmed financial recovery or fraud without independent corroboration.",
    ]

    return CopilotOutput(
        case_id=case_id,
        snapshot_cutoff=bundle["snapshot_cutoff"],
        observations=observations,
        discrepancy_paisa=case["exposure_paisa"],
        uncertainty=ctrl.get("false_positive_conditions", "Analyst must verify source records independently."),
        hypotheses=hypotheses,
        recommended_checks=checks,
        missing_evidence=missing,
        citations=sorted(set(citations)),
    )


def verify_copilot_output(
    candidate: CopilotOutput, valid_evidence_ids: set[str], expected_discrepancy_paisa: int | None
) -> list[str]:
    """Verify every cited evidence ID exists, numeric discrepancy matches backend, and no banned claims appear."""
    errors: list[str] = []
    if candidate.discrepancy_paisa != expected_discrepancy_paisa:
        errors.append(
            f"Numeric discrepancy mismatch: claimed={candidate.discrepancy_paisa}, authoritative={expected_discrepancy_paisa}"
        )
    all_cited = set(candidate.citations) | {o.evidence_id for o in candidate.observations}
    invalid_ids = sorted(all_cited - valid_evidence_ids)
    if invalid_ids:
        errors.append(f"Unsupported evidence IDs cited: {invalid_ids}")
    if not candidate.observations or not candidate.citations:
        errors.append("Output must contain at least one grounded observation and citation.")

    combined_text = " ".join(
        [o.text for o in candidate.observations] + candidate.hypotheses + candidate.recommended_checks + [candidate.uncertainty]
    ).lower()
    for phrase in BANNED_CLAIM_PHRASES:
        if phrase in combined_text:
            errors.append(f"Prohibited unverified claim detected: '{phrase}'")
    return errors


def investigate_case(
    db_path: Path,
    case_id: str,
    principal: Principal,
    *,
    expected_snapshot_cutoff: str | None = None,
    adapter: LLMAdapter | None = None,
    timeout_seconds: float = 10.0,
) -> dict[str, Any]:
    """Run read-only evidence tools, optionally invoke LLM adapter, verify output, and log audit."""
    t0 = time.perf_counter()
    box = CopilotToolbox(db_path, principal, expected_cutoff=expected_snapshot_cutoff)

    case_eid, case_data = box.get_case(case_id)
    src_eids, src_data = box.get_source_evidence(case_id)
    ctrl_eid, ctrl_data = box.get_control_definition(case_data["control_id"])
    tot_eid, tot_data = box.get_reconciliation_totals()
    hist_eid, hist_data = box.get_case_history(case_id)
    mc_eid, mc_data = box.get_model_card()

    valid_ids = {case_eid, *src_eids, ctrl_eid, tot_eid, hist_eid, mc_eid}
    bundle = {
        "snapshot_cutoff": box.snapshot_cutoff,
        "case": case_data,
        "source_evidence": src_data,
        "control_definition": ctrl_data,
        "reconciliation_totals": tot_data,
        "case_history": hist_data,
        "model_card": mc_data,
        "valid_evidence_ids": sorted(valid_ids),
    }

    provider_mode = os.environ.get("RG_COPILOT_PROVIDER", "disabled").strip().lower()
    use_adapter = adapter is not None or provider_mode not in {"", "disabled", "none"}

    mode = "deterministic"
    model_version = "deterministic-local-v3"
    tokens = 0
    fallback_used = False
    fallback_reason: str | None = None
    output: CopilotOutput

    if not use_adapter:
        output = build_deterministic_output(bundle)
    else:
        active_adapter = adapter or DisabledLLMAdapter()
        model_version = getattr(active_adapter, "model_version", "unknown-llm")
        try:
            raw_out, tokens = active_adapter.generate(bundle, timeout_seconds=timeout_seconds)
            candidate = CopilotOutput.model_validate(raw_out)
            v_errors = verify_copilot_output(candidate, valid_ids, case_data["exposure_paisa"])
            if v_errors:
                raise ValueError("; ".join(v_errors))
            output = candidate
            mode = "llm_verified"
        except Exception as exc:
            output = build_deterministic_output(bundle)
            mode = "deterministic_fallback"
            fallback_used = True
            fallback_reason = str(exc)[:300]

    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(db_path) as c:
        c.executescript(COPILOT_AUDIT_SCHEMA)
        c.execute(
            """
            INSERT INTO copilot_audit_log (
                case_id, actor_user_id, mode, model_version, tool_evidence_ids_json,
                tokens, latency_ms, fallback_used, fallback_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                principal.user_id,
                mode,
                model_version,
                json.dumps(sorted(valid_ids)),
                tokens,
                latency_ms,
                int(fallback_used),
                fallback_reason,
                now,
            ),
        )

    return {
        **output.model_dump(),
        "mode": mode,
        "fallback_reason": fallback_reason,
        "warnings": [
            "Synthetic data only. Copilot is read-only and never performs autonomous ledger writes or approvals.",
            "Potential exposure is not confirmed financial recovery; fraud scores are not proof of guilt.",
        ],
        "audit_meta": {
            "tool_evidence_ids": sorted(valid_ids),
            "model_version": model_version,
            "tokens": tokens,
            "latency_ms": latency_ms,
            "fallback_used": fallback_used,
        },
    }
