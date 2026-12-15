"""Database provider abstraction and parameterized repositories for auth, cases, and proposals."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Protocol
import uuid

from enterprise.gate import checks as gate_checks, initialize as gate_init
from enterprise.report import brief as build_brief
from revenueguard.api.governance import ensure_governance_schema
from revenueguard.api.rbac import VALID_ROLES
from revenueguard.api.security import (
    Principal,
    generate_session_tokens,
    hash_password,
    hash_session_token,
    verify_password,
)
from revenueguard.controls import CATALOG_MAP
from revenueguard.database import connect
from sqlserver.migrate import split_batches
from sqlserver.parity import validate_tls_policy

ALLOWED_TRANSITIONS = {
    "Open": {"Investigating", "False positive"},
    "Investigating": {"Open", "Resolved", "False positive"},
    "Resolved": {"Investigating"},
    "False positive": {"Investigating"},
}

AUTH_MIGRATION_SQL = """
CREATE TABLE IF NOT EXISTS auth_users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('Viewer', 'Analyst', 'Manager', 'Admin')),
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    session_id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL REFERENCES auth_users(user_id),
    csrf_token TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id TEXT,
    action TEXT NOT NULL,
    target_id TEXT,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS auth_audit_no_update
BEFORE UPDATE ON auth_audit_log
BEGIN SELECT RAISE(ABORT, 'Auth audit history is append-only'); END;

CREATE TRIGGER IF NOT EXISTS auth_audit_no_delete
BEFORE DELETE ON auth_audit_log
BEGIN SELECT RAISE(ABORT, 'Auth audit history is append-only'); END;
"""


class DatabaseProvider(Protocol):
    def get_snapshot_cutoff(self) -> str: ...
    def check_ready(self) -> dict[str, Any]: ...


def _normalize_sql_value(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, date):
        return val.isoformat()
    return val


def _row_to_dict(cursor: Any, row: Any) -> dict[str, Any]:
    cols = [col[0] for col in cursor.description]
    return {col: _normalize_sql_value(val) for col, val in zip(cols, row)}


class SQLServerProvider:
    """Full parameterized SQL Server enterprise provider (auth, RBAC, cases, proposals, audit, overview)."""

    def __init__(self, connection_string: str) -> None:
        if not connection_string or not connection_string.strip():
            raise RuntimeError("RG_SQLSERVER_CONNECTION is required for sqlserver provider.")
        validate_tls_policy(connection_string)
        self.connection_string = connection_string
        self._migrated = False
        self._migration_file = Path(__file__).resolve().parents[2] / "sqlserver" / "migrations" / "004_v3_app_governance.sql"

    def _connect(self) -> Any:
        import pyodbc

        return pyodbc.connect(self.connection_string, autocommit=False)

    def ensure_v3_migrations(self) -> None:
        if self._migrated:
            return
        sql_text = self._migration_file.read_text(encoding="utf-8")
        conn = self._connect()
        try:
            cur = conn.cursor()
            for batch in split_batches(sql_text):
                cur.execute(batch)
            conn.commit()
            self._migrated = True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def check_ready(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            row = cur.execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()
            cutoff = _normalize_sql_value(row[0]) if row else ""
            return {"ready": bool(row), "provider": "sqlserver", "snapshot_cutoff": str(cutoff)}
        finally:
            conn.close()

    def get_snapshot_cutoff(self) -> str:
        conn = self._connect()
        try:
            row = conn.cursor().execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()
            return str(_normalize_sql_value(row[0])) if row else ""
        finally:
            conn.close()

    # --- Auth & Sessions ---
    def has_any_user(self) -> bool:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cnt = conn.cursor().execute("SELECT COUNT(*) FROM dbo.auth_users").fetchone()[0]
            return int(cnt) > 0
        finally:
            conn.close()

    def create_user(self, username: str, password: str, role: str, actor_user_id: str | None = None) -> dict[str, Any]:
        self.ensure_v3_migrations()
        uname = username.strip()
        if not uname or len(uname) > 64:
            raise ValueError("Username must be 1..64 characters")
        if role not in VALID_ROLES:
            raise ValueError(f"Invalid role '{role}'")
        pw_hash = hash_password(password)
        uid = f"usr-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            existing = cur.execute("SELECT 1 FROM dbo.auth_users WHERE LOWER(username)=LOWER(?)", (uname,)).fetchone()
            if existing:
                raise ValueError(f"Username '{uname}' already exists")
            cur.execute(
                "INSERT INTO dbo.auth_users (user_id, username, role, password_hash, is_active, created_at) "
                "VALUES (?, ?, ?, ?, 1, ?)",
                (uid, uname, role, pw_hash, now),
            )
            cur.execute(
                "INSERT INTO dbo.auth_audit_log (actor_user_id, action, target_id, detail, created_at) "
                "VALUES (?, 'USER_CREATED', ?, ?, ?)",
                (actor_user_id, uid, f"username={uname} role={role}", now),
            )
            conn.commit()
            return {"user_id": uid, "username": uname, "role": role, "is_active": 1, "created_at": now}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def authenticate(self, username: str, password: str, ttl_seconds: int) -> tuple[Principal, str] | None:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw = cur.execute(
                "SELECT user_id, username, role, password_hash, is_active "
                "FROM dbo.auth_users WHERE LOWER(username)=LOWER(?)",
                (username.strip(),),
            ).fetchone()
            if raw is None:
                return None
            row = _row_to_dict(cur, raw)
            if not row["is_active"] or not verify_password(password, row["password_hash"]):
                return None
            raw_tok, csrf_tok = generate_session_tokens()
            sid = f"ses-{uuid.uuid4().hex[:12]}"
            now_dt = datetime.now(timezone.utc)
            now = now_dt.isoformat(timespec="seconds")
            exp = (now_dt + timedelta(seconds=ttl_seconds)).isoformat(timespec="seconds")
            cur.execute(
                "INSERT INTO dbo.auth_sessions (session_id, token_hash, user_id, csrf_token, expires_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (sid, hash_session_token(raw_tok), row["user_id"], csrf_tok, exp, now),
            )
            cur.execute(
                "INSERT INTO dbo.auth_audit_log (actor_user_id, action, target_id, detail, created_at) "
                "VALUES (?, 'LOGIN', ?, ?, ?)",
                (row["user_id"], sid, f"role={row['role']}", now),
            )
            conn.commit()
            return Principal(row["user_id"], row["username"], row["role"], sid, csrf_tok), raw_tok
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_principal_by_token(self, raw_token: str) -> Principal | None:
        if not raw_token:
            return None
        self.ensure_v3_migrations()
        tok_hash = hash_session_token(raw_token)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw = cur.execute(
                """
                SELECT s.session_id, s.csrf_token, s.expires_at, s.revoked_at,
                       u.user_id, u.username, u.role, u.is_active
                FROM dbo.auth_sessions s
                JOIN dbo.auth_users u ON u.user_id = s.user_id
                WHERE s.token_hash = ?
                """,
                (tok_hash,),
            ).fetchone()
            if raw is None:
                return None
            row = _row_to_dict(cur, raw)
            if not row["is_active"] or row["revoked_at"] is not None or row["expires_at"] <= now:
                return None
            return Principal(row["user_id"], row["username"], row["role"], row["session_id"], row["csrf_token"])
        finally:
            conn.close()

    def revoke_session(self, session_id: str, user_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE dbo.auth_sessions SET revoked_at = ? WHERE session_id = ?", (now, session_id))
            cur.execute(
                "INSERT INTO dbo.auth_audit_log (actor_user_id, action, target_id, detail, created_at) "
                "VALUES (?, 'LOGOUT', ?, 'Session revoked', ?)",
                (user_id, session_id, now),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list_users(self) -> list[dict[str, Any]]:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT user_id, username, role, is_active, created_at "
                "FROM dbo.auth_users ORDER BY created_at, username"
            ).fetchall()
            return [_row_to_dict(cur, r) for r in rows]
        finally:
            conn.close()

    # --- Cases ---
    def list_cases(
        self,
        *,
        status: str = "",
        category: str = "",
        region: str = "",
        product: str = "",
        start: str = "",
        end: str = "",
        q: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        self.ensure_v3_migrations()
        where: list[str] = []
        args: list[Any] = []
        for val, col in [(status, "c.status"), (category, "c.category"), (region, "e.region"), (product, "e.product")]:
            if val:
                where.append(f"{col} = ?")
                args.append(val)
        if start:
            where.append("CAST(e.event_ts AS date) >= ?")
            args.append(start)
        if end:
            where.append("CAST(e.event_ts AS date) <= ?")
            args.append(end)
        if q:
            where.append("(c.case_id LIKE ? OR c.title LIKE ? OR c.assignee LIKE ?)")
            args.extend([f"%{q[:80]}%"] * 3)
        clause = " WHERE " + " AND ".join(where) if where else ""
        join = " FROM dbo.cases c JOIN dbo.events e ON e.event_id = c.event_id"
        conn = self._connect()
        try:
            cur = conn.cursor()
            cutoff = str(_normalize_sql_value(cur.execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()[0]))
            total = int(cur.execute(f"SELECT COUNT(*){join}{clause}", args).fetchone()[0])
            rows = cur.execute(
                f"SELECT c.*, e.region, e.product, e.event_ts{join}{clause} "
                "ORDER BY CASE c.status WHEN 'Open' THEN 0 WHEN 'Investigating' THEN 1 ELSE 2 END, "
                "CASE c.severity WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, "
                "COALESCE(c.exposure_paisa, 0) DESC, c.case_id "
                "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                args + [int(offset), int(limit)],
            ).fetchall()
            return {"snapshot_cutoff": cutoff, "total": total, "items": [_row_to_dict(cur, r) for r in rows]}
        finally:
            conn.close()

    def get_case_detail(self, case_id: str) -> dict[str, Any] | None:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw_case = cur.execute("SELECT * FROM dbo.cases WHERE case_id = ?", (case_id,)).fetchone()
            if raw_case is None:
                return None
            case = _row_to_dict(cur, raw_case)
            event = case["event_id"]
            cutoff = str(_normalize_sql_value(cur.execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()[0]))
            ev_raw = cur.execute("SELECT * FROM dbo.reconciliation_v3 WHERE event_id = ?", (event,)).fetchone()
            evidence = _row_to_dict(cur, ev_raw) if ev_raw else {}
            inv_rows = cur.execute("SELECT * FROM dbo.invoices WHERE event_id = ?", (event,)).fetchall()
            invoices = [_row_to_dict(cur, r) for r in inv_rows]
            pay_rows = cur.execute(
                "SELECT p.* FROM dbo.payments p JOIN dbo.invoices i ON p.invoice_id=i.invoice_id WHERE i.event_id = ?",
                (event,),
            ).fetchall()
            payments = [_row_to_dict(cur, r) for r in pay_rows]
            com_rows = cur.execute("SELECT * FROM dbo.commissions WHERE event_id = ?", (event,)).fetchall()
            commissions = [_row_to_dict(cur, r) for r in com_rows]
            set_rows = cur.execute("SELECT * FROM dbo.settlements WHERE event_id = ?", (event,)).fetchall()
            settlements = [_row_to_dict(cur, r) for r in set_rows]
            aud_rows = cur.execute(
                "SELECT * FROM dbo.case_history WHERE case_id = ? ORDER BY history_id DESC", (case_id,)
            ).fetchall()
            audit = [_row_to_dict(cur, r) for r in aud_rows]
            return {
                "snapshot_cutoff": cutoff,
                "case": case,
                "evidence": evidence,
                "fraud": None,
                "ledgers": {
                    "invoices": invoices,
                    "payments": payments,
                    "commissions": commissions,
                    "settlements": settlements,
                },
                "audit": audit,
            }
        finally:
            conn.close()

    def get_case_row(self, case_id: str) -> dict[str, Any] | None:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw = cur.execute("SELECT * FROM dbo.cases WHERE case_id = ?", (case_id,)).fetchone()
            return _row_to_dict(cur, raw) if raw else None
        finally:
            conn.close()

    def update_case(
        self,
        case_id: str,
        *,
        status: str,
        assignee: str,
        note: str,
        version: int,
        principal: Principal,
    ) -> dict[str, Any]:
        self.ensure_v3_migrations()
        if status not in ALLOWED_TRANSITIONS:
            raise ValueError("Invalid status")
        if len(note.strip()) < 5:
            raise ValueError("Investigation note must be at least 5 characters")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw = cur.execute("SELECT * FROM dbo.cases WITH (UPDLOCK, HOLDLOCK) WHERE case_id = ?", (case_id,)).fetchone()
            if raw is None:
                raise LookupError("Case not found")
            row = _row_to_dict(cur, raw)
            if int(row["version"]) != version:
                raise RuntimeError("VERSION_CONFLICT")
            if status != row["status"] and status not in ALLOWED_TRANSITIONS[row["status"]]:
                raise ValueError("Invalid status transition")
            clean_assignee = assignee.strip()
            if status == "Investigating" and not clean_assignee:
                raise ValueError("Assign an owner before investigating")
            cur.execute(
                "UPDATE dbo.cases SET status=?, assignee=?, updated_at=?, version=version+1 WHERE case_id=? AND version=?",
                (status, clean_assignee, now, case_id, version),
            )
            if cur.rowcount != 1:
                raise RuntimeError("VERSION_CONFLICT")
            cur.execute(
                "INSERT INTO dbo.case_history(case_id, old_status, new_status, actor, note, changed_at, old_assignee, new_assignee) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    case_id,
                    row["status"],
                    status,
                    f"{principal.username} ({principal.user_id})",
                    note.strip(),
                    now,
                    row["assignee"],
                    clean_assignee,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_case_detail(case_id) or {}

    def get_case_brief(self, case_id: str) -> str | None:
        d = self.get_case_detail(case_id)
        if d is None:
            return None
        return build_brief(d)

    # --- Posting Proposals (Server Principal Maker/Checker) ---
    def _gate_checks_tsql(self, cur: Any, p: dict[str, Any], ignore_id: str | None = None) -> list[str]:
        raw = cur.execute("SELECT * FROM dbo.reconciliation_v3 WHERE event_id = ?", (p["event_id"],)).fetchone()
        if raw is None:
            raise LookupError("Unknown event")
        r = _row_to_dict(cur, raw)
        errors: list[str] = []
        if p["kind"] == "invoice":
            if int(r["invoice_count"]) > 0:
                errors.append("PG01 existing invoice; duplicate blocked")
            if int(p["amount_paisa"]) != int(r["expected_paisa"] or 0):
                errors.append("PG02 amount differs from effective tariff")
        else:
            if r["channel"] != "Retail":
                errors.append("PG03 non-retail commission ineligible")
            if int(r["commission_count"]) > 0:
                errors.append("PG04 existing commission; duplicate blocked")
            if int(p["amount_paisa"]) != int(r["expected_commission_paisa"] or 0):
                errors.append("PG05 amount differs from approved commission")
        dup = cur.execute(
            "SELECT 1 FROM dbo.posting_proposals WHERE event_id=? AND kind=? AND status='Approved' AND id<>?",
            (p["event_id"], p["kind"], ignore_id or ""),
        ).fetchone()
        if dup:
            errors.append("PG06 approved proposal already exists")
        return errors

    def list_proposals(self) -> list[dict[str, Any]]:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            rows = cur.execute("SELECT TOP (100) * FROM dbo.posting_proposals ORDER BY created_at DESC, id").fetchall()
            return [_row_to_dict(cur, r) for r in rows]
        finally:
            conn.close()

    def submit_proposal(self, event_id: int, kind: str, amount_paisa: int, principal: Principal) -> dict[str, Any]:
        self.ensure_v3_migrations()
        p = {"event_id": event_id, "kind": kind, "amount_paisa": amount_paisa}
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            errors = self._gate_checks_tsql(cur, p)
            status = "Blocked" if errors else "Pending"
            reason = "; ".join(errors) if errors else "Passed preventive checks; awaiting independent review"
            pid = str(uuid.uuid4())
            cur.execute(
                "INSERT INTO dbo.posting_proposals(id, event_id, kind, amount_paisa, maker, maker_user_id, reason, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid, event_id, kind, amount_paisa, principal.username, principal.user_id, reason, status, now),
            )
            cur.execute(
                "INSERT INTO dbo.posting_audit(proposal_id, actor, status, note, at) VALUES (?, ?, ?, ?, ?)",
                (pid, f"{principal.username} ({principal.user_id})", status, reason, now),
            )
            raw = cur.execute("SELECT * FROM dbo.posting_proposals WHERE id = ?", (pid,)).fetchone()
            out = _row_to_dict(cur, raw)
            conn.commit()
            return out
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def decide_proposal(
        self, pid: str, approve: bool, note: str, principal: Principal, request_id: str = "system"
    ) -> dict[str, Any]:
        import pyodbc

        self.ensure_v3_migrations()
        clean_note = note.strip()
        if len(clean_note) < 5:
            raise ValueError("Decision note must be at least 5 characters")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            cur = conn.cursor()
            raw = cur.execute(
                "SELECT * FROM dbo.posting_proposals WITH (UPDLOCK, HOLDLOCK) WHERE id = ?", (pid,)
            ).fetchone()
            if raw is None:
                raise LookupError("Proposal not found")
            row = _row_to_dict(cur, raw)
            if row["status"] != "Pending":
                raise ValueError("Only pending proposals may be decided")
            if (row["maker_user_id"] and row["maker_user_id"] == principal.user_id) or (
                str(row["maker"]).casefold() == principal.username.casefold()
            ):
                raise PermissionError("Maker cannot approve or reject their own proposal")
            errors = self._gate_checks_tsql(cur, row, pid) if approve else []
            status = "Blocked" if errors else ("Approved" if approve else "Rejected")
            full_note = clean_note + ("; " + "; ".join(errors) if errors else "")
            before = {"status": row["status"], "checker": row["checker"], "checker_user_id": row["checker_user_id"]}
            try:
                cur.execute(
                    "UPDATE dbo.posting_proposals SET checker=?, checker_user_id=?, status=?, decided_at=?, decision_note=? WHERE id=?",
                    (principal.username, principal.user_id, status, now, full_note, pid),
                )
                if status == "Approved":
                    cutoff = str(_normalize_sql_value(cur.execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()[0]))
                    corr_id = f"corr-{uuid.uuid4().hex[:12]}"
                    cur.execute(
                        """
                        INSERT INTO dbo.simulated_correction_ledger (
                            correction_id, proposal_id, event_id, kind, amount_paisa,
                            maker_user_id, checker_user_id, snapshot_cutoff, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            corr_id,
                            pid,
                            row["event_id"],
                            row["kind"],
                            row["amount_paisa"],
                            row["maker_user_id"] or row["maker"],
                            principal.user_id,
                            cutoff,
                            now,
                        ),
                    )
            except pyodbc.IntegrityError:
                status = "Blocked"
                full_note = clean_note + "; PG06 concurrent approved proposal conflict"
                cur.execute(
                    "UPDATE dbo.posting_proposals SET checker=?, checker_user_id=?, status=?, decided_at=?, decision_note=? WHERE id=?",
                    (principal.username, principal.user_id, status, now, full_note, pid),
                )
            cur.execute(
                "INSERT INTO dbo.posting_audit(proposal_id, actor, status, note, at) VALUES (?, ?, ?, ?, ?)",
                (pid, f"{principal.username} ({principal.user_id})", status, full_note, now),
            )
            cur.execute(
                """
                INSERT INTO dbo.governance_audit (
                    request_id, entity_type, entity_id, action, actor_user_id, actor_username,
                    before_json, after_json, created_at
                ) VALUES (?, 'proposal', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    pid,
                    f"PROPOSAL_{status.upper()}",
                    principal.user_id,
                    principal.username,
                    json.dumps(before),
                    json.dumps({"status": status, "note": full_note}),
                    now,
                ),
            )
            out = _row_to_dict(cur, cur.execute("SELECT * FROM dbo.posting_proposals WHERE id = ?", (pid,)).fetchone())
            conn.commit()
            return out
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_overview(
        self,
        *,
        start: str = "",
        end: str = "",
        region: str = "",
        product: str = "",
        channel: str = "",
    ) -> dict[str, Any]:
        where = ["1=1"]
        args: list[Any] = []
        if start:
            where.append("CAST(event_ts AS date) >= ?")
            args.append(start)
        if end:
            where.append("CAST(event_ts AS date) <= ?")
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
            ex_where.append("CAST(e.event_ts AS date) >= ?")
            ex_args.append(start)
        if end:
            ex_where.append("CAST(e.event_ts AS date) <= ?")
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

        conn = self._connect()
        try:
            cur = conn.cursor()
            cutoff = str(_normalize_sql_value(cur.execute("SELECT TOP (1) cutoff FROM dbo.config").fetchone()[0]))
            tot_raw = cur.execute(
                f"SELECT COUNT_BIG(*) AS events, COALESCE(SUM(CAST(expected_paisa AS bigint)),0) AS expected_paisa, "
                f"COALESCE(SUM(CAST(primary_billed_paisa AS bigint)),0) AS primary_billed_paisa "
                f"FROM dbo.reconciliation_v3 WHERE {clause}",
                args,
            ).fetchone()
            totals = _row_to_dict(cur, tot_raw)
            fam_rows = cur.execute(
                f"SELECT x.family, COUNT_BIG(*) AS count, COALESCE(SUM(CAST(x.exposure_paisa AS bigint)),0) AS exposure_paisa "
                f"FROM dbo.control_exceptions_v3 x JOIN dbo.events e ON e.event_id = x.event_id "
                f"WHERE {ex_clause} GROUP BY x.family ORDER BY x.family",
                ex_args,
            ).fetchall()
            fams = [_row_to_dict(cur, r) for r in fam_rows]
            ctrl_rows = cur.execute(
                f"SELECT x.control_id, x.family, COUNT_BIG(*) AS count, COALESCE(SUM(CAST(x.exposure_paisa AS bigint)),0) AS exposure_paisa "
                f"FROM dbo.control_exceptions_v3 x JOIN dbo.events e ON e.event_id = x.event_id "
                f"WHERE {ex_clause} GROUP BY x.control_id, x.family ORDER BY x.control_id",
                ex_args,
            ).fetchall()
            ctrls = []
            for r in ctrl_rows:
                d = _row_to_dict(cur, r)
                meta = CATALOG_MAP.get(d["control_id"])
                d["control_name"] = meta.name if meta else d["control_id"]
                ctrls.append(d)
            daily_rows = cur.execute(
                f"SELECT CAST(event_ts AS date) AS date, COUNT_BIG(*) AS events, "
                f"COALESCE(SUM(CAST(expected_paisa AS bigint)),0) AS expected_paisa, "
                f"COALESCE(SUM(CAST(primary_billed_paisa AS bigint)),0) AS primary_billed_paisa "
                f"FROM dbo.reconciliation_v3 WHERE {clause} GROUP BY CAST(event_ts AS date) ORDER BY CAST(event_ts AS date)",
                args,
            ).fetchall()
            daily = [_row_to_dict(cur, r) for r in daily_rows]
            reg_rows = cur.execute(
                f"SELECT e.region, COUNT_BIG(*) AS count, COALESCE(SUM(CAST(x.exposure_paisa AS bigint)),0) AS exposure_paisa "
                f"FROM dbo.control_exceptions_v3 x JOIN dbo.events e ON e.event_id = x.event_id "
                f"WHERE {ex_clause} AND x.family='Revenue leakage' GROUP BY e.region ORDER BY exposure_paisa DESC",
                ex_args,
            ).fetchall()
            regions = [_row_to_dict(cur, r) for r in reg_rows]
        finally:
            conn.close()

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

    def recent_audit(self) -> dict[str, Any]:
        self.ensure_v3_migrations()
        conn = self._connect()
        try:
            cur = conn.cursor()
            gov = [_row_to_dict(cur, r) for r in cur.execute("SELECT TOP (50) * FROM dbo.governance_audit ORDER BY audit_id DESC").fetchall()]
            auth = [_row_to_dict(cur, r) for r in cur.execute("SELECT TOP (50) * FROM dbo.auth_audit_log ORDER BY audit_id DESC").fetchall()]
            return {"governance_audit": gov, "auth_audit": auth}
        finally:
            conn.close()


class SQLiteProvider:
    """Thread-safe parameterized SQLite repository provider."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        return connect(self.db_path)

    def ensure_v3_migrations(self) -> None:
        gate_init(self.db_path)
        with self._connect() as c:
            c.executescript(AUTH_MIGRATION_SQL)
            cols = {r[1] for r in c.execute("PRAGMA table_info(posting_proposals)").fetchall()}
            if "maker_user_id" not in cols:
                c.execute("ALTER TABLE posting_proposals ADD COLUMN maker_user_id TEXT")
            if "checker_user_id" not in cols:
                c.execute("ALTER TABLE posting_proposals ADD COLUMN checker_user_id TEXT")
            ensure_governance_schema(c)

    def check_ready(self) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"ready": False, "reason": "Database file missing"}
        with self._connect() as c:
            ok = c.execute("PRAGMA quick_check").fetchone()[0]
            cutoff = c.execute("SELECT cutoff FROM config").fetchone()[0]
            return {"ready": ok == "ok", "provider": "sqlite", "snapshot_cutoff": cutoff}

    def get_snapshot_cutoff(self) -> str:
        with self._connect() as c:
            return str(c.execute("SELECT cutoff FROM config").fetchone()[0])

    # --- Auth & Sessions ---
    def has_any_user(self) -> bool:
        self.ensure_v3_migrations()
        with self._connect() as c:
            return c.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0] > 0

    def create_user(self, username: str, password: str, role: str, actor_user_id: str | None = None) -> dict[str, Any]:
        self.ensure_v3_migrations()
        uname = username.strip()
        if not uname or len(uname) > 64:
            raise ValueError("Username must be 1..64 characters")
        if role not in VALID_ROLES:
            raise ValueError(f"Invalid role '{role}'")
        pw_hash = hash_password(password)
        uid = f"usr-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            existing = c.execute("SELECT 1 FROM auth_users WHERE LOWER(username)=LOWER(?)", (uname,)).fetchone()
            if existing:
                raise ValueError(f"Username '{uname}' already exists")
            c.execute(
                "INSERT INTO auth_users (user_id, username, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (uid, uname, role, pw_hash, now),
            )
            c.execute(
                "INSERT INTO auth_audit_log (actor_user_id, action, target_id, detail, created_at) VALUES (?, 'USER_CREATED', ?, ?, ?)",
                (actor_user_id, uid, f"username={uname} role={role}", now),
            )
        return {"user_id": uid, "username": uname, "role": role, "is_active": 1, "created_at": now}

    def authenticate(self, username: str, password: str, ttl_seconds: int) -> tuple[Principal, str] | None:
        self.ensure_v3_migrations()
        with self._connect() as c:
            row = c.execute(
                "SELECT user_id, username, role, password_hash, is_active FROM auth_users WHERE LOWER(username)=LOWER(?)",
                (username.strip(),),
            ).fetchone()
            if row is None or not row["is_active"] or not verify_password(password, row["password_hash"]):
                return None
            raw_tok, csrf_tok = generate_session_tokens()
            sid = f"ses-{uuid.uuid4().hex[:12]}"
            now_dt = datetime.now(timezone.utc)
            now = now_dt.isoformat(timespec="seconds")
            exp = (now_dt + timedelta(seconds=ttl_seconds)).isoformat(timespec="seconds")
            c.execute(
                "INSERT INTO auth_sessions (session_id, token_hash, user_id, csrf_token, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, hash_session_token(raw_tok), row["user_id"], csrf_tok, exp, now),
            )
            c.execute(
                "INSERT INTO auth_audit_log (actor_user_id, action, target_id, detail, created_at) VALUES (?, 'LOGIN', ?, ?, ?)",
                (row["user_id"], sid, f"role={row['role']}", now),
            )
        return Principal(row["user_id"], row["username"], row["role"], sid, csrf_tok), raw_tok

    def get_principal_by_token(self, raw_token: str) -> Principal | None:
        if not raw_token:
            return None
        self.ensure_v3_migrations()
        tok_hash = hash_session_token(raw_token)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            row = c.execute(
                """
                SELECT s.session_id, s.csrf_token, s.expires_at, s.revoked_at,
                       u.user_id, u.username, u.role, u.is_active
                FROM auth_sessions s
                JOIN auth_users u ON u.user_id = s.user_id
                WHERE s.token_hash = ?
                """,
                (tok_hash,),
            ).fetchone()
            if row is None or not row["is_active"] or row["revoked_at"] is not None:
                return None
            if row["expires_at"] <= now:
                return None
            return Principal(row["user_id"], row["username"], row["role"], row["session_id"], row["csrf_token"])

    def revoke_session(self, session_id: str, user_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            c.execute("UPDATE auth_sessions SET revoked_at = ? WHERE session_id = ?", (now, session_id))
            c.execute(
                "INSERT INTO auth_audit_log (actor_user_id, action, target_id, detail, created_at) VALUES (?, 'LOGOUT', ?, 'Session revoked', ?)",
                (user_id, session_id, now),
            )

    def list_users(self) -> list[dict[str, Any]]:
        self.ensure_v3_migrations()
        with self._connect() as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT user_id, username, role, is_active, created_at FROM auth_users ORDER BY created_at, username"
                ).fetchall()
            ]

    # --- Cases ---
    def list_cases(
        self,
        *,
        status: str = "",
        category: str = "",
        region: str = "",
        product: str = "",
        start: str = "",
        end: str = "",
        q: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        where: list[str] = []
        args: list[Any] = []
        for val, col in [(status, "c.status"), (category, "c.category"), (region, "e.region"), (product, "e.product")]:
            if val:
                where.append(f"{col} = ?")
                args.append(val)
        if start:
            where.append("date(e.event_ts) >= ?")
            args.append(start)
        if end:
            where.append("date(e.event_ts) <= ?")
            args.append(end)
        if q:
            where.append("(c.case_id LIKE ? OR c.title LIKE ? OR c.assignee LIKE ?)")
            args.extend([f"%{q[:80]}%"] * 3)
        clause = " WHERE " + " AND ".join(where) if where else ""
        join = " FROM cases c JOIN events e ON e.event_id = c.event_id"
        with self._connect() as c:
            cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
            total = int(c.execute(f"SELECT COUNT(*){join}{clause}", args).fetchone()[0])
            rows = c.execute(
                f"SELECT c.*, e.region, e.product, e.event_ts{join}{clause} "
                "ORDER BY CASE c.status WHEN 'Open' THEN 0 WHEN 'Investigating' THEN 1 ELSE 2 END, "
                "CASE c.severity WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, "
                "COALESCE(c.exposure_paisa, 0) DESC, c.case_id LIMIT ? OFFSET ?",
                args + [limit, offset],
            ).fetchall()
        return {"snapshot_cutoff": cutoff, "total": total, "items": [dict(r) for r in rows]}

    def get_case_detail(self, case_id: str) -> dict[str, Any] | None:
        with self._connect() as c:
            case = c.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            if case is None:
                return None
            event = case["event_id"]
            cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
            evidence = c.execute("SELECT * FROM reconciliation_snapshot WHERE event_id = ?", (event,)).fetchone()
            fraud = c.execute("SELECT * FROM fraud_scores WHERE event_id = ?", (event,)).fetchone()
            invoices = c.execute("SELECT * FROM invoices WHERE event_id = ?", (event,)).fetchall()
            payments = c.execute(
                "SELECT p.* FROM payments p JOIN invoices i ON p.invoice_id=i.invoice_id WHERE i.event_id = ?",
                (event,),
            ).fetchall()
            commissions = c.execute("SELECT * FROM commissions WHERE event_id = ?", (event,)).fetchall()
            settlements = c.execute("SELECT * FROM settlements WHERE event_id = ?", (event,)).fetchall()
            audit = c.execute("SELECT * FROM case_history WHERE case_id = ? ORDER BY history_id DESC", (case_id,)).fetchall()
        return {
            "snapshot_cutoff": cutoff,
            "case": dict(case),
            "evidence": dict(evidence) if evidence else {},
            "fraud": dict(fraud) if fraud else None,
            "ledgers": {
                "invoices": [dict(r) for r in invoices],
                "payments": [dict(r) for r in payments],
                "commissions": [dict(r) for r in commissions],
                "settlements": [dict(r) for r in settlements],
            },
            "audit": [dict(r) for r in audit],
        }

    def get_case_row(self, case_id: str) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            return dict(row) if row else None

    def update_case(
        self,
        case_id: str,
        *,
        status: str,
        assignee: str,
        note: str,
        version: int,
        principal: Principal,
    ) -> dict[str, Any]:
        if status not in ALLOWED_TRANSITIONS:
            raise ValueError("Invalid status")
        if len(note.strip()) < 5:
            raise ValueError("Investigation note must be at least 5 characters")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            if row is None:
                raise LookupError("Case not found")
            if row["version"] != version:
                raise RuntimeError("VERSION_CONFLICT")
            if status != row["status"] and status not in ALLOWED_TRANSITIONS[row["status"]]:
                raise ValueError("Invalid status transition")
            clean_assignee = assignee.strip()
            if status == "Investigating" and not clean_assignee:
                raise ValueError("Assign an owner before investigating")
            c.execute(
                "UPDATE cases SET status=?, assignee=?, updated_at=?, version=version+1 WHERE case_id=?",
                (status, clean_assignee, now, case_id),
            )
            c.execute(
                "INSERT INTO case_history(case_id, old_status, new_status, actor, note, changed_at, old_assignee, new_assignee) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (case_id, row["status"], status, f"{principal.username} ({principal.user_id})", note.strip(), now, row["assignee"], clean_assignee),
            )
        return self.get_case_detail(case_id) or {}

    def get_case_brief(self, case_id: str) -> str | None:
        d = self.get_case_detail(case_id)
        if d is None:
            return None
        return build_brief(d)

    # --- Posting Proposals (Server Principal Maker/Checker) ---
    def list_proposals(self) -> list[dict[str, Any]]:
        self.ensure_v3_migrations()
        with self._connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM posting_proposals ORDER BY created_at DESC, id LIMIT 100").fetchall()]

    def submit_proposal(self, event_id: int, kind: str, amount_paisa: int, principal: Principal) -> dict[str, Any]:
        self.ensure_v3_migrations()
        p = {"event_id": event_id, "kind": kind, "amount_paisa": amount_paisa}
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            errors = gate_checks(c, p)
            status = "Blocked" if errors else "Pending"
            reason = "; ".join(errors) if errors else "Passed preventive checks; awaiting independent review"
            pid = str(uuid.uuid4())
            c.execute(
                "INSERT INTO posting_proposals(id, event_id, kind, amount_paisa, maker, maker_user_id, reason, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid, event_id, kind, amount_paisa, principal.username, principal.user_id, reason, status, now),
            )
            c.execute(
                "INSERT INTO posting_audit(proposal_id, actor, status, note, at) VALUES (?, ?, ?, ?, ?)",
                (pid, f"{principal.username} ({principal.user_id})", status, reason, now),
            )
            return dict(c.execute("SELECT * FROM posting_proposals WHERE id = ?", (pid,)).fetchone())

    def decide_proposal(
        self, pid: str, approve: bool, note: str, principal: Principal, request_id: str = "system"
    ) -> dict[str, Any]:
        self.ensure_v3_migrations()
        clean_note = note.strip()
        if len(clean_note) < 5:
            raise ValueError("Decision note must be at least 5 characters")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM posting_proposals WHERE id = ?", (pid,)).fetchone()
            if row is None:
                raise LookupError("Proposal not found")
            if row["status"] != "Pending":
                raise ValueError("Only pending proposals may be decided")
            if (row["maker_user_id"] and row["maker_user_id"] == principal.user_id) or (
                row["maker"].casefold() == principal.username.casefold()
            ):
                raise PermissionError("Maker cannot approve or reject their own proposal")
            errors = gate_checks(c, dict(row), pid) if approve else []
            status = "Blocked" if errors else ("Approved" if approve else "Rejected")
            full_note = clean_note + ("; " + "; ".join(errors) if errors else "")
            before = {"status": row["status"], "checker": row["checker"], "checker_user_id": row["checker_user_id"]}
            try:
                c.execute(
                    "UPDATE posting_proposals SET checker=?, checker_user_id=?, status=?, decided_at=?, decision_note=? WHERE id=?",
                    (principal.username, principal.user_id, status, now, full_note, pid),
                )
                if status == "Approved":
                    cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
                    corr_id = f"corr-{uuid.uuid4().hex[:12]}"
                    c.execute(
                        """
                        INSERT INTO simulated_correction_ledger (
                            correction_id, proposal_id, event_id, kind, amount_paisa,
                            maker_user_id, checker_user_id, snapshot_cutoff, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            corr_id,
                            pid,
                            row["event_id"],
                            row["kind"],
                            row["amount_paisa"],
                            row["maker_user_id"] or row["maker"],
                            principal.user_id,
                            cutoff,
                            now,
                        ),
                    )
            except sqlite3.IntegrityError:
                status = "Blocked"
                full_note = clean_note + "; PG06 concurrent approved proposal conflict"
                c.execute(
                    "UPDATE posting_proposals SET checker=?, checker_user_id=?, status=?, decided_at=?, decision_note=? WHERE id=?",
                    (principal.username, principal.user_id, status, now, full_note, pid),
                )
            c.execute(
                "INSERT INTO posting_audit(proposal_id, actor, status, note, at) VALUES (?, ?, ?, ?, ?)",
                (pid, f"{principal.username} ({principal.user_id})", status, full_note, now),
            )
            c.execute(
                """
                INSERT INTO governance_audit (
                    request_id, entity_type, entity_id, action, actor_user_id, actor_username,
                    before_json, after_json, created_at
                ) VALUES (?, 'proposal', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    pid,
                    f"PROPOSAL_{status.upper()}",
                    principal.user_id,
                    principal.username,
                    json.dumps(before),
                    json.dumps({"status": status, "note": full_note}),
                    now,
                ),
            )
            return dict(c.execute("SELECT * FROM posting_proposals WHERE id = ?", (pid,)).fetchone())

    def get_overview(
        self,
        *,
        start: str = "",
        end: str = "",
        region: str = "",
        product: str = "",
        channel: str = "",
    ) -> dict[str, Any]:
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

        with self._connect() as c:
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

    def recent_audit(self) -> dict[str, Any]:
        self.ensure_v3_migrations()
        with self._connect() as c:
            gov = [dict(r) for r in c.execute("SELECT * FROM governance_audit ORDER BY audit_id DESC LIMIT 50").fetchall()]
            auth = [dict(r) for r in c.execute("SELECT * FROM auth_audit_log ORDER BY audit_id DESC LIMIT 50").fetchall()]
        return {"governance_audit": gov, "auth_audit": auth}
