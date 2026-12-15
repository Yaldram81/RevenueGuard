"""Database provider abstraction and parameterized repositories for auth, cases, and proposals."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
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
from revenueguard.database import connect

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


class SQLServerProvider:
    """SQL Server enterprise provider (gated on verified Phase 01 + workflow schema migration)."""

    def __init__(self, connection_string: str) -> None:
        if not connection_string:
            raise RuntimeError("RG_SQLSERVER_CONNECTION is required for sqlserver provider.")
        raise NotImplementedError(
            "SQL Server full application mode is disabled until live SQL Server migration "
            "and mutable workflow schema CRUD integration tests pass (Phase 01 blocker)."
        )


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
