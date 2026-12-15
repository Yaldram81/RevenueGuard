"""Phase 06: Case governance state machine, SLA tracking, simulated correction ledger, and deterministic briefs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any
import uuid

from enterprise.report import GUIDANCE
from revenueguard.api.security import Principal
from revenueguard.controls import CATALOG_MAP
from revenueguard.database import connect

GOVERNANCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS case_governance (
    case_id TEXT PRIMARY KEY REFERENCES cases(case_id),
    workflow_state TEXT NOT NULL CHECK (
        workflow_state IN ('open', 'assigned_investigating', 'pending_review', 'resolved', 'false_positive', 'reopened')
    ),
    owner_user_id TEXT,
    owner_username TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL CHECK (priority IN ('Critical', 'High', 'Medium', 'Low')),
    sla_due_at TEXT NOT NULL,
    reason_code TEXT NOT NULL DEFAULT '',
    disposition TEXT NOT NULL DEFAULT 'OPEN',
    root_cause_hypothesis TEXT NOT NULL DEFAULT '',
    verified_finding TEXT NOT NULL DEFAULT '',
    evidence_snapshot_json TEXT NOT NULL,
    control_version TEXT NOT NULL DEFAULT '1.0.0',
    version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS case_links (
    link_id INTEGER PRIMARY KEY AUTOINCREMENT,
    primary_case_id TEXT NOT NULL REFERENCES cases(case_id),
    related_case_id TEXT NOT NULL REFERENCES cases(case_id),
    relation_type TEXT NOT NULL CHECK (relation_type IN ('duplicate_recurrence', 'same_event', 'related_partner')),
    created_at TEXT NOT NULL,
    UNIQUE (primary_case_id, related_case_id, relation_type)
);

CREATE TABLE IF NOT EXISTS governance_audit (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    actor_username TEXT NOT NULL,
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS gov_audit_no_update
BEFORE UPDATE ON governance_audit
BEGIN SELECT RAISE(ABORT, 'Governance audit history is append-only'); END;

CREATE TRIGGER IF NOT EXISTS gov_audit_no_delete
BEFORE DELETE ON governance_audit
BEGIN SELECT RAISE(ABORT, 'Governance audit history is append-only'); END;

CREATE TABLE IF NOT EXISTS simulated_correction_ledger (
    correction_id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL UNIQUE REFERENCES posting_proposals(id),
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    kind TEXT NOT NULL CHECK (kind IN ('invoice', 'commission')),
    amount_paisa INTEGER NOT NULL CHECK (amount_paisa > 0),
    maker_user_id TEXT NOT NULL,
    checker_user_id TEXT NOT NULL,
    snapshot_cutoff TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (event_id, kind)
);

CREATE TRIGGER IF NOT EXISTS corr_ledger_no_update
BEFORE UPDATE ON simulated_correction_ledger
BEGIN SELECT RAISE(ABORT, 'Simulated correction ledger is immutable'); END;

CREATE TRIGGER IF NOT EXISTS corr_ledger_no_delete
BEFORE DELETE ON simulated_correction_ledger
BEGIN SELECT RAISE(ABORT, 'Simulated correction ledger is immutable'); END;

CREATE UNIQUE INDEX IF NOT EXISTS uq_posting_proposals_approved_event_kind
ON posting_proposals(event_id, kind) WHERE status = 'Approved';
"""

GOV_TRANSITIONS: dict[str, set[str]] = {
    "open": {"assigned_investigating", "false_positive"},
    "assigned_investigating": {"pending_review", "false_positive", "open"},
    "pending_review": {"resolved", "false_positive", "assigned_investigating"},
    "resolved": {"reopened"},
    "false_positive": {"reopened"},
    "reopened": {"assigned_investigating"},
}

REASON_CODES = {
    "",
    "BILLING_DROP",
    "TARIFF_MISMATCH",
    "DUPLICATE_RETRY",
    "TIMING_LAG",
    "PARTNER_DISPUTE",
    "FRAUD_ESCALATED",
    "LEGITIMATE_EXCEPTION",
    "PENDING_EVIDENCE",
}

DISPOSITIONS = {
    "OPEN",
    "CORRECTION_APPROVED",
    "CUSTOMER_CREDIT",
    "PARTNER_RECOVERY",
    "NO_ACTION_REQUIRED",
    "ESCALATED_FRAUD",
}

SLA_HOURS = {"Critical": 24, "High": 24, "Medium": 72, "Low": 168}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _compute_sla_due(created_at: str, priority: str) -> str:
    try:
        base = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
    except ValueError:
        base = datetime.now(timezone.utc)
    return (base + timedelta(hours=SLA_HOURS.get(priority, 72))).isoformat(timespec="seconds")


def ensure_governance_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(GOVERNANCE_SCHEMA)


def _sync_case_governance_row(conn: sqlite3.Connection, case_id: str) -> dict[str, Any] | None:
    ensure_governance_schema(conn)
    row = conn.execute("SELECT * FROM case_governance WHERE case_id = ?", (case_id,)).fetchone()
    if row is not None:
        return dict(row)

    base = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if base is None:
        return None
    cutoff = str(conn.execute("SELECT cutoff FROM config").fetchone()[0])
    ev = conn.execute("SELECT * FROM reconciliation_snapshot WHERE event_id = ?", (base["event_id"],)).fetchone()
    ctrl_def = CATALOG_MAP.get(base["control_id"])
    ctrl_ver = ctrl_def.version if ctrl_def else "1.0.0"

    state_map = {
        "Open": "open",
        "Investigating": "assigned_investigating",
        "Resolved": "resolved",
        "False positive": "false_positive",
    }
    wf_state = state_map.get(base["status"], "open")
    priority = base["severity"] if base["severity"] in SLA_HOURS else "Medium"
    sla_due = _compute_sla_due(base["created_at"], priority)
    snap = {
        "as_of_cutoff": cutoff,
        "control_id": base["control_id"],
        "control_version": ctrl_ver,
        "event_id": base["event_id"],
        "expected_paisa": ev["expected_paisa"] if ev else None,
        "primary_billed_paisa": ev["primary_billed_paisa"] if ev else None,
        "paid_paisa": ev["paid_paisa"] if ev else None,
    }
    conn.execute(
        """
        INSERT INTO case_governance (
            case_id, workflow_state, owner_username, priority, sla_due_at,
            evidence_snapshot_json, control_version, version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id,
            wf_state,
            base["assignee"],
            priority,
            sla_due,
            json.dumps(snap, sort_keys=True),
            ctrl_ver,
            base["version"],
            base["created_at"],
            base["updated_at"],
        ),
    )
    # Link sibling cases sharing the same event_id
    siblings = conn.execute(
        "SELECT case_id FROM cases WHERE event_id = ? AND case_id <> ?",
        (base["event_id"], case_id),
    ).fetchall()
    now = _utc_now()
    for sib in siblings:
        conn.execute(
            "INSERT OR IGNORE INTO case_links (primary_case_id, related_case_id, relation_type, created_at) "
            "VALUES (?, ?, 'same_event', ?)",
            (case_id, sib["case_id"], now),
        )
    return dict(conn.execute("SELECT * FROM case_governance WHERE case_id = ?", (case_id,)).fetchone())


def get_governance_case(db_path: Path, case_id: str) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        gov = _sync_case_governance_row(conn, case_id)
        if gov is None:
            return None
        base = dict(conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone())
        eid = base["event_id"]
        cutoff = str(conn.execute("SELECT cutoff FROM config").fetchone()[0])
        ev = dict(conn.execute("SELECT * FROM reconciliation_snapshot WHERE event_id = ?", (eid,)).fetchone() or {})
        related = [
            dict(r)
            for r in conn.execute(
                "SELECT related_case_id, relation_type, created_at FROM case_links WHERE primary_case_id = ?",
                (case_id,),
            ).fetchall()
        ]
        audit = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM governance_audit WHERE entity_type = 'case' AND entity_id = ? ORDER BY audit_id DESC",
                (case_id,),
            ).fetchall()
        ]
        corrections = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM simulated_correction_ledger WHERE event_id = ? ORDER BY created_at DESC",
                (eid,),
            ).fetchall()
        ]
        ledgers = {
            "invoices": [dict(r) for r in conn.execute("SELECT * FROM invoices WHERE event_id = ?", (eid,)).fetchall()],
            "payments": [
                dict(r)
                for r in conn.execute(
                    "SELECT p.* FROM payments p JOIN invoices i ON p.invoice_id = i.invoice_id WHERE i.event_id = ?",
                    (eid,),
                ).fetchall()
            ],
            "commissions": [dict(r) for r in conn.execute("SELECT * FROM commissions WHERE event_id = ?", (eid,)).fetchall()],
            "settlements": [dict(r) for r in conn.execute("SELECT * FROM settlements WHERE event_id = ?", (eid,)).fetchall()],
        }

    now_iso = _utc_now()
    sla_breached = gov["workflow_state"] not in {"resolved", "false_positive"} and gov["sla_due_at"] < now_iso
    gov["sla_breached"] = sla_breached
    gov["evidence_snapshot"] = json.loads(gov["evidence_snapshot_json"])
    return {
        "snapshot_cutoff": cutoff,
        "case": base,
        "governance": gov,
        "evidence": ev,
        "ledgers": ledgers,
        "related_cases": related,
        "simulated_corrections": corrections,
        "audit": audit,
    }


def transition_governance_case(
    db_path: Path,
    case_id: str,
    *,
    workflow_state: str,
    owner_username: str,
    priority: str,
    reason_code: str,
    disposition: str,
    root_cause_hypothesis: str,
    verified_finding: str,
    note: str,
    version: int,
    principal: Principal,
    request_id: str,
) -> dict[str, Any]:
    if workflow_state not in GOV_TRANSITIONS:
        raise ValueError(f"Invalid workflow_state '{workflow_state}'")
    if priority not in SLA_HOURS:
        raise ValueError(f"Invalid priority '{priority}'")
    if reason_code not in REASON_CODES:
        raise ValueError(f"Invalid reason_code '{reason_code}'")
    if disposition not in DISPOSITIONS:
        raise ValueError(f"Invalid disposition '{disposition}'")
    if len(note.strip()) < 5:
        raise ValueError("Investigation note must be at least 5 characters")
    if workflow_state == "resolved" and not verified_finding.strip():
        raise ValueError("A verified_finding is required before resolving a case")

    now = _utc_now()
    with connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        gov = _sync_case_governance_row(conn, case_id)
        if gov is None:
            raise LookupError("Case not found")
        if gov["version"] != version:
            raise RuntimeError("VERSION_CONFLICT")
        cur_state = gov["workflow_state"]
        if workflow_state != cur_state and workflow_state not in GOV_TRANSITIONS[cur_state]:
            raise ValueError(f"Invalid transition: {cur_state} -> {workflow_state}")
        clean_owner = owner_username.strip()
        if workflow_state == "assigned_investigating" and not clean_owner:
            raise ValueError("An owner_username is required for assigned_investigating")

        before = {
            "workflow_state": cur_state,
            "owner_username": gov["owner_username"],
            "priority": gov["priority"],
            "reason_code": gov["reason_code"],
            "disposition": gov["disposition"],
            "version": gov["version"],
        }
        new_sla = _compute_sla_due(gov["created_at"], priority)
        conn.execute(
            """
            UPDATE case_governance
            SET workflow_state = ?, owner_username = ?, priority = ?, sla_due_at = ?,
                reason_code = ?, disposition = ?, root_cause_hypothesis = ?, verified_finding = ?,
                updated_at = ?, version = version + 1
            WHERE case_id = ?
            """,
            (
                workflow_state,
                clean_owner,
                priority,
                new_sla,
                reason_code,
                disposition,
                root_cause_hypothesis.strip(),
                verified_finding.strip(),
                now,
                case_id,
            ),
        )
        # Keep base cases table status aligned for v2 views
        v2_status = {
            "open": "Open",
            "assigned_investigating": "Investigating",
            "pending_review": "Investigating",
            "resolved": "Resolved",
            "false_positive": "False positive",
            "reopened": "Investigating",
        }[workflow_state]
        conn.execute(
            "UPDATE cases SET status = ?, assignee = ?, updated_at = ?, version = version + 1 WHERE case_id = ?",
            (v2_status, clean_owner, now, case_id),
        )
        after = {
            "workflow_state": workflow_state,
            "owner_username": clean_owner,
            "priority": priority,
            "reason_code": reason_code,
            "disposition": disposition,
            "note": note.strip(),
            "version": version + 1,
        }
        conn.execute(
            """
            INSERT INTO governance_audit (
                request_id, entity_type, entity_id, action, actor_user_id, actor_username,
                before_json, after_json, created_at
            ) VALUES (?, 'case', ?, 'TRANSITION', ?, ?, ?, ?, ?)
            """,
            (request_id, case_id, principal.user_id, principal.username, json.dumps(before), json.dumps(after), now),
        )
    return get_governance_case(db_path, case_id) or {}


def handle_duplicate_exception_recurrence(
    db_path: Path, case_id: str, principal: Principal, request_id: str
) -> dict[str, Any]:
    """Reopen a closed case on duplicate exception recurrence without overwriting history."""
    detail = get_governance_case(db_path, case_id)
    if detail is None:
        raise LookupError("Case not found")
    gov = detail["governance"]
    if gov["workflow_state"] in {"resolved", "false_positive"}:
        return transition_governance_case(
            db_path,
            case_id,
            workflow_state="reopened",
            owner_username=gov["owner_username"],
            priority=gov["priority"],
            reason_code=gov["reason_code"] or "DUPLICATE_RETRY",
            disposition="OPEN",
            root_cause_hypothesis=gov["root_cause_hypothesis"],
            verified_finding=gov["verified_finding"],
            note="Reopened automatically due to recurring control exception",
            version=gov["version"],
            principal=principal,
            request_id=request_id,
        )
    return detail


def build_governance_brief(detail: dict[str, Any]) -> str:
    """Deterministic case brief with evidence IDs, as-of, control version, uncertainty, and non-recovery label."""
    c = detail["case"]
    g = detail["governance"]
    e = detail["evidence"]
    ctrl = CATALOG_MAP.get(c["control_id"])
    approved_corr = sum(int(x["amount_paisa"]) for x in detail["simulated_corrections"])

    lines = [
        "# RevenueGuard Governance Investigation Brief",
        f"Case: {c['case_id']} | Event: {c['event_id']} | Workflow State: {g['workflow_state']} | Priority: {g['priority']}",
        f"Snapshot As-Of (exclusive): {detail['snapshot_cutoff']} | Control Version: {g['control_version']} | Category: {c['category']}",
        "Synthetic data only. Automated deterministic extract; potential exposure is NOT confirmed financial recovery.",
        "",
        "## Financial Exposure vs Simulated Approved Correction",
        f"- Potential exposure: PKR {c['exposure_paisa'] / 100:,.2f} ({c['exposure_paisa']} paisa)"
        if c["exposure_paisa"] is not None
        else "- Behavioral triage alert only (no financial loss estimate).",
        f"- Simulated approved correction ledger: PKR {approved_corr / 100:,.2f} ({approved_corr} paisa) [simulated governance record, no live ledger write]",
        "",
        "## Source Evidence & IDs",
        f"- Event: {e.get('event_ts')} | {e.get('product')} | {e.get('channel')} | {e.get('region')} | Tariff: {e.get('tariff_id')}",
        f"- Expected: {e.get('expected_paisa')} paisa | Primary Billed: {e.get('primary_billed_paisa')} paisa | Paid: {e.get('paid_paisa')} paisa",
    ]
    for name, rows in detail["ledgers"].items():
        ids = ", ".join(str(next(iter(r.values()))) for r in rows) if rows else "none"
        lines.append(f"- {name} IDs: {ids}")

    lines += [
        "",
        "## Hypotheses vs Verified Findings",
        f"- Root-cause hypothesis: {g['root_cause_hypothesis'] or 'None recorded'}",
        f"- Verified finding: {g['verified_finding'] or 'Not yet verified'}",
        f"- Reason code: {g['reason_code'] or 'Unassigned'} | Disposition: {g['disposition']}",
        "",
        "## Uncertainty & False-Positive Conditions",
        f"- {ctrl.false_positive_conditions if ctrl else 'Review source evidence independently before action.'}",
        "",
        "## Recommended Investigation Steps",
        f"- {GUIDANCE.get(c['control_id'], 'Inspect source event, tariff, and downstream ledgers.')}",
        f"- Related cases: {', '.join(r['related_case_id'] for r in detail['related_cases']) or 'None'}",
        f"- Governance audit entries: {len(detail['audit'])}",
    ]
    return "\n".join(lines) + "\n"


def get_governance_reporting(db_path: Path) -> dict[str, Any]:
    """Preventive vs detective vs corrective summary and SLA metrics (keeps exposure separate from corrections)."""
    with connect(db_path) as conn:
        ensure_governance_schema(conn)
        cutoff = str(conn.execute("SELECT cutoff FROM config").fetchone()[0])
        detective = [
            dict(r)
            for r in conn.execute(
                "SELECT family, COUNT(*) AS exceptions, SUM(exposure_paisa) AS potential_exposure_paisa "
                "FROM exceptions_snapshot GROUP BY family ORDER BY family"
            ).fetchall()
        ]
        preventive = {
            r["status"]: int(r["cnt"])
            for r in conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM posting_proposals GROUP BY status"
            ).fetchall()
        }
        corrective_row = conn.execute(
            "SELECT COUNT(*) AS count, COALESCE(SUM(amount_paisa), 0) AS simulated_approved_paisa "
            "FROM simulated_correction_ledger"
        ).fetchone()
        now_iso = _utc_now()
        sla_breached = int(
            conn.execute(
                "SELECT COUNT(*) FROM case_governance "
                "WHERE workflow_state NOT IN ('resolved', 'false_positive') AND sla_due_at < ?",
                (now_iso,),
            ).fetchone()[0]
        )
        wf_counts = {
            r["workflow_state"]: int(r["cnt"])
            for r in conn.execute(
                "SELECT workflow_state, COUNT(*) AS cnt FROM case_governance GROUP BY workflow_state"
            ).fetchall()
        }
    return {
        "snapshot_cutoff": cutoff,
        "disclaimer": "Potential exposure is detective only; simulated approved corrections are not real financial recovery.",
        "detective_by_family": detective,
        "preventive_proposals": preventive,
        "corrective_simulated": {
            "approved_corrections_count": int(corrective_row["count"]),
            "simulated_approved_paisa": int(corrective_row["simulated_approved_paisa"]),
        },
        "sla": {"breached_open_cases": sla_breached, "workflow_state_counts": wf_counts},
    }
