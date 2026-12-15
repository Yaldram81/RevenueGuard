"""Phase 06 tests: case transitions, concurrency, self-approval rename guard, correction ledger, briefs."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import sqlite3
from fastapi.testclient import TestClient
import pytest

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings
from revenueguard.database import connect

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


@pytest.fixture
def gov_env(tmp_path):
    db = tmp_path / "assurance.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    settings = Settings(
        output_dir=ROOT / "outputs",
        db_path=db,
        db_provider="sqlite",
        session_ttl_seconds=3600,
        cookie_secure=False,
        cors_origins=("http://127.0.0.1:3000",),
        login_max_attempts=10,
        login_window_seconds=300,
        max_body_bytes=1_048_576,
    )
    app = create_app(settings)
    admin = TestClient(app)
    admin.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    a_csrf = admin.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"}).json()["csrf_token"]
    for u, r in [("analyst1", "Analyst"), ("manager1", "Manager"), ("manager2", "Manager"), ("viewer1", "Viewer")]:
        admin.post(
            "/api/v3/admin/users",
            json={"username": u, "password": f"{u}_Pass123!", "role": r},
            headers={"X-CSRF-Token": a_csrf},
        )
    return app, db


def _client_as(app, username: str) -> tuple[TestClient, str]:
    c = TestClient(app)
    r = c.post("/api/v3/auth/login", json={"username": username, "password": f"{username}_Pass123!"})
    assert r.status_code == 200
    return c, r.json()["csrf_token"]


def test_case_transitions_stale_version_recurrence_and_end_to_end_cases(gov_env):
    app, db = gov_env
    mgr, m_csrf = _client_as(app, "manager1")
    an1, a_csrf = _client_as(app, "analyst1")
    vw, _ = _client_as(app, "viewer1")

    # Case 1 (RA01-24): open -> assigned_investigating -> pending_review -> resolved -> reopened
    # Invalid jump open -> resolved rejected (422)
    bad = mgr.patch(
        "/api/v3/governance/cases/RA01-24",
        json={"workflow_state": "resolved", "owner_username": "analyst1", "verified_finding": "x", "note": "Invalid jump", "version": 0},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert bad.status_code == 422

    # Manager assigns RA01-24 to analyst1
    s1 = mgr.patch(
        "/api/v3/governance/cases/RA01-24",
        json={
            "workflow_state": "assigned_investigating",
            "owner_username": "analyst1",
            "priority": "High",
            "reason_code": "BILLING_DROP",
            "root_cause_hypothesis": "Suspected mediation queue drop",
            "note": "Assigned RA01-24 to analyst1 for billing check",
            "version": 0,
        },
        headers={"X-CSRF-Token": m_csrf},
    )
    assert s1.status_code == 200
    assert s1.json()["governance"]["version"] == 1

    # Stale version 0 -> 409 Conflict
    stale = an1.patch(
        "/api/v3/governance/cases/RA01-24",
        json={"workflow_state": "pending_review", "owner_username": "analyst1", "note": "Stale attempt", "version": 0},
        headers={"X-CSRF-Token": a_csrf},
    )
    assert stale.status_code == 409

    # Analyst moves to pending_review
    s2 = an1.patch(
        "/api/v3/governance/cases/RA01-24",
        json={
            "workflow_state": "pending_review",
            "owner_username": "analyst1",
            "priority": "High",
            "reason_code": "BILLING_DROP",
            "root_cause_hypothesis": "Suspected mediation queue drop",
            "verified_finding": "Confirmed zero invoices for event 24; tariff Bundle-1 = 35,000 paisa",
            "note": "Verified tariff and zero invoices; ready for review",
            "version": 1,
        },
        headers={"X-CSRF-Token": a_csrf},
    )
    assert s2.status_code == 200

    # Resolve requires verified_finding; fails without it (422)
    no_find = mgr.patch(
        "/api/v3/governance/cases/RA01-24",
        json={"workflow_state": "resolved", "owner_username": "analyst1", "verified_finding": "", "note": "Missing finding", "version": 2},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert no_find.status_code == 422

    # Manager resolves Case 1
    s3 = mgr.patch(
        "/api/v3/governance/cases/RA01-24",
        json={
            "workflow_state": "resolved",
            "owner_username": "analyst1",
            "priority": "High",
            "reason_code": "BILLING_DROP",
            "disposition": "CORRECTION_APPROVED",
            "root_cause_hypothesis": "Suspected mediation queue drop",
            "verified_finding": "Confirmed missing invoice for event 24",
            "note": "Approved resolution after evidence check",
            "version": 2,
        },
        headers={"X-CSRF-Token": m_csrf},
    )
    assert s3.status_code == 200
    assert s3.json()["governance"]["workflow_state"] == "resolved"

    # Duplicate exception recurrence reopens Case 1 without overwriting history
    reop = mgr.post("/api/v3/governance/cases/RA01-24/recurrence", headers={"X-CSRF-Token": m_csrf})
    assert reop.status_code == 200
    assert reop.json()["governance"]["workflow_state"] == "reopened"
    assert len(reop.json()["audit"]) == 4

    # Case 2 (pick a second RA02 case): mark false_positive end-to-end
    with connect(db) as c:
        cid2 = c.execute("SELECT case_id FROM cases WHERE control_id = 'RA02' LIMIT 1").fetchone()[0]
    c2 = mgr.patch(
        f"/api/v3/governance/cases/{cid2}",
        json={
            "workflow_state": "false_positive",
            "owner_username": "analyst1",
            "priority": "Low",
            "reason_code": "LEGITIMATE_EXCEPTION",
            "disposition": "NO_ACTION_REQUIRED",
            "verified_finding": "Approved promotional discount",
            "note": "Closed second analyst case as false positive",
            "version": 0,
        },
        headers={"X-CSRF-Token": m_csrf},
    )
    assert c2.status_code == 200

    # Deterministic brief & RBAC-enforced audit export
    brief = vw.get("/api/v3/governance/cases/RA01-24/brief")
    assert brief.status_code == 200
    assert "NOT confirmed financial recovery" in brief.text
    assert "Control Version:" in brief.text

    audit_exp = vw.get("/api/v3/governance/cases/RA01-24/audit-export")
    assert audit_exp.status_code == 200
    assert len(audit_exp.json()["audit"]) == 4


def test_concurrent_approvals_self_approval_after_rename_and_immutability(gov_env):
    app, db = gov_env
    an1, a_csrf = _client_as(app, "analyst1")
    mgr1, m1_csrf = _client_as(app, "manager1")
    mgr2, m2_csrf = _client_as(app, "manager2")

    # Submit two valid pending proposals for event 24 + one proposal to reject
    p1 = an1.post("/api/v3/posting-proposals", json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000}, headers={"X-CSRF-Token": a_csrf}).json()
    p2 = an1.post("/api/v3/posting-proposals", json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000}, headers={"X-CSRF-Token": a_csrf}).json()
    p_rej = an1.post("/api/v3/posting-proposals", json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000}, headers={"X-CSRF-Token": a_csrf}).json()
    assert p1["status"] == p2["status"] == p_rej["status"] == "Pending"

    # Simulated rejected proposal
    rej = mgr1.post(
        f"/api/v3/posting-proposals/{p_rej['id']}/decision",
        json={"approve": False, "note": "Rejected pending partner confirmation"},
        headers={"X-CSRF-Token": m1_csrf},
    )
    assert rej.status_code == 200 and rej.json()["status"] == "Rejected"

    # Concurrent approval race on p1 and p2 -> EXACTLY ONE Approved, one Blocked
    def _approve(client, csrf, pid):
        return client.post(
            f"/api/v3/posting-proposals/{pid}/decision",
            json={"approve": True, "note": "Concurrent checker approval test"},
            headers={"X-CSRF-Token": csrf},
        ).json()["status"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_approve, mgr1, m1_csrf, p1["id"])
        f2 = pool.submit(_approve, mgr2, m2_csrf, p2["id"])
        statuses = sorted([f1.result(), f2.result()])
    assert statuses == ["Approved", "Blocked"]

    # Replay approval on already-decided proposal -> 422
    replay = mgr1.post(
        f"/api/v3/posting-proposals/{p1['id']}/decision",
        json={"approve": True, "note": "Replay attempt"},
        headers={"X-CSRF-Token": m1_csrf},
    )
    assert replay.status_code == 422

    # Self-approval blocked EVEN IF maker changes display name/username!
    with connect(db) as c:
        missing_eid = c.execute(
            "SELECT event_id, expected_paisa FROM reconciliation_snapshot WHERE invoice_count=0 AND billing_mature=1 AND event_id<>24 LIMIT 1"
        ).fetchone()
    p_self = mgr1.post(
        "/api/v3/posting-proposals",
        json={"event_id": missing_eid[0], "kind": "invoice", "amount_paisa": missing_eid[1]},
        headers={"X-CSRF-Token": m1_csrf},
    ).json()
    with connect(db) as c:
        c.execute("UPDATE auth_users SET username = 'manager1_renamed' WHERE username = 'manager1'")
    self_dec = mgr1.post(
        f"/api/v3/posting-proposals/{p_self['id']}/decision",
        json={"approve": True, "note": "Self approve after rename"},
        headers={"X-CSRF-Token": m1_csrf},
    )
    assert self_dec.status_code == 403

    # Source ledger untouched & simulated correction ledger / governance_audit immutable
    with connect(db) as c:
        assert c.execute("SELECT COUNT(*) FROM invoices WHERE event_id = 24").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM simulated_correction_ledger WHERE event_id = 24").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("DELETE FROM simulated_correction_ledger")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE governance_audit SET action = 'TAMPERED'")

    # Preventive vs detective vs corrective summary keeps potential exposure separate from simulated correction
    rep = mgr2.get("/api/v3/governance/reporting/summary")
    assert rep.status_code == 200
    body = rep.json()
    assert body["corrective_simulated"]["approved_corrections_count"] == 1
    assert body["corrective_simulated"]["simulated_approved_paisa"] == 35000
    assert body["preventive_proposals"]["Approved"] == 1
    assert body["preventive_proposals"]["Rejected"] == 1
