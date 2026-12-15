"""Phase 05 tests: auth lifecycle, sessions, CSRF, rate limiting, RBAC, separation of duties, SQLi/CSVi."""
from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3
from fastapi.testclient import TestClient
import pytest

from revenueguard.api.app import create_app
from revenueguard.api.repositories import SQLServerProvider
from revenueguard.api.security import sanitize_csv_cell
from revenueguard.api.settings import Settings
from revenueguard.database import connect

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


@pytest.fixture
def sec_app(tmp_path):
    db = tmp_path / "assurance.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    settings = Settings(
        output_dir=ROOT / "outputs",
        db_path=db,
        db_provider="sqlite",
        session_ttl_seconds=3600,
        cookie_secure=False,
        cors_origins=("http://127.0.0.1:3000",),
        login_max_attempts=5,
        login_window_seconds=300,
        max_body_bytes=1_048_576,
    )
    app = create_app(settings)
    return app, db


def _login(client: TestClient, username: str, password: str) -> str:
    r = client.post("/api/v3/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def test_unauthenticated_401_and_setup_login_logout_expiry(sec_app):
    app, db = sec_app
    client = TestClient(app)

    # All protected endpoints deny by default with 401 (even if spoofed X-RG-Local header is sent)
    for path in [
        "/api/v3/auth/me",
        "/api/v3/cases",
        "/api/v3/cases/RA01-24",
        "/api/v3/cases/RA01-24/brief",
        "/api/v3/posting-proposals",
        "/api/v3/export/summary.json",
        "/api/v3/controls/catalog",
        "/api/v3/etl/runs",
        "/api/v3/admin/users",
    ]:
        resp = client.get(path, headers={"X-RG-Local": "1"})
        assert resp.status_code == 401, f"Expected 401 for {path}, got {resp.status_code}"

    # Initial setup creates Admin once; second setup is rejected (403)
    s1 = client.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    assert s1.status_code == 200
    assert s1.json()["role"] == "Admin"
    s2 = client.post("/api/v3/auth/setup", json={"username": "admin2", "password": "AdminPassword123!"})
    assert s2.status_code == 403

    # Login sets HttpOnly cookie & returns CSRF token
    csrf = _login(client, "admin1", "AdminPassword123!")
    assert client.get("/api/v3/auth/me").status_code == 200

    # Logout without CSRF -> 403; with CSRF -> 200 and revokes session
    assert client.post("/api/v3/auth/logout").status_code == 403
    assert client.post("/api/v3/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/v3/auth/me").status_code == 401

    # Expired session rejected with 401
    csrf2 = _login(client, "admin1", "AdminPassword123!")
    with connect(db) as c:
        c.execute("UPDATE auth_sessions SET expires_at = '2020-01-01T00:00:00+00:00'")
    assert client.get("/api/v3/auth/me").status_code == 401
    assert csrf2


def test_login_rate_limit_and_audit_immutability(sec_app):
    app, db = sec_app
    client = TestClient(app)
    client.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})

    for _ in range(5):
        r = client.post("/api/v3/auth/login", json={"username": "admin1", "password": "WrongPassword!"})
        assert r.status_code == 401
    # 6th attempt rate-limited
    r6 = client.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"})
    assert r6.status_code == 429

    # Auth audit log is append-only
    with connect(db) as c:
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE auth_audit_log SET detail = 'tampered'")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("DELETE FROM auth_audit_log")


def test_rbac_object_level_separation_of_duties_and_spoofing(sec_app):
    app, db = sec_app
    admin_c = TestClient(app)
    admin_c.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    admin_csrf = _login(admin_c, "admin1", "AdminPassword123!")

    for uname, role in [("viewer1", "Viewer"), ("analyst1", "Analyst"), ("analyst2", "Analyst"), ("manager1", "Manager")]:
        res = admin_c.post(
            "/api/v3/admin/users",
            json={"username": uname, "password": f"{uname}_Pass123!", "role": role},
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert res.status_code == 200

    viewer_c = TestClient(app)
    v_csrf = _login(viewer_c, "viewer1", "viewer1_Pass123!")
    analyst1_c = TestClient(app)
    a1_csrf = _login(analyst1_c, "analyst1", "analyst1_Pass123!")
    analyst2_c = TestClient(app)
    a2_csrf = _login(analyst2_c, "analyst2", "analyst2_Pass123!")
    mgr_c = TestClient(app)
    m_csrf = _login(mgr_c, "manager1", "manager1_Pass123!")

    # Viewer: read allowed, mutations denied (403)
    assert viewer_c.get("/api/v3/cases?limit=2").status_code == 200
    assert viewer_c.get("/api/v3/cases/RA01-24/brief").status_code == 200
    assert viewer_c.post(
        "/api/v3/posting-proposals",
        json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000},
        headers={"X-CSRF-Token": v_csrf},
    ).status_code == 403

    # Analyst cannot update unassigned case (403), Manager assigns it to analyst1, then analyst1 can update it,
    # while analyst2 is still denied (403)!
    assert analyst1_c.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Investigating", "assignee": "analyst1", "note": "Claiming case", "version": 0},
        headers={"X-CSRF-Token": a1_csrf},
    ).status_code == 403

    # Spoofed actor field rejected by strict schema (422)
    assert mgr_c.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Investigating", "assignee": "analyst1", "note": "Assigning", "version": 0, "actor": "fake"},
        headers={"X-CSRF-Token": m_csrf},
    ).status_code == 422

    # Manager assigns RA01-24 to analyst1
    assigned = mgr_c.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Investigating", "assignee": "analyst1", "note": "Assigned to analyst1", "version": 0},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert assigned.status_code == 200
    assert "manager1 (" in assigned.json()["audit"][0]["actor"]

    # analyst2 cannot update analyst1's case (403)
    assert analyst2_c.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Resolved", "assignee": "analyst1", "note": "Hijack attempt", "version": 1},
        headers={"X-CSRF-Token": a2_csrf},
    ).status_code == 403

    # analyst1 CAN update their assigned case
    upd = analyst1_c.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Resolved", "assignee": "analyst1", "note": "Verified missing invoice", "version": 1},
        headers={"X-CSRF-Token": a1_csrf},
    )
    assert upd.status_code == 200
    assert upd.json()["case"]["status"] == "Resolved"

    # Proposal maker/checker separation of duties:
    # Spoofed maker rejected (422)
    assert analyst1_c.post(
        "/api/v3/posting-proposals",
        json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000, "maker": "SomeoneElse"},
        headers={"X-CSRF-Token": a1_csrf},
    ).status_code == 422

    prop = analyst1_c.post(
        "/api/v3/posting-proposals",
        json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000},
        headers={"X-CSRF-Token": a1_csrf},
    )
    assert prop.status_code == 200
    pid = prop.json()["id"]
    assert prop.json()["maker"] == "analyst1"

    # Analyst cannot approve proposals (403); Admin cannot approve financial proposals (403)
    assert analyst2_c.post(
        f"/api/v3/posting-proposals/{pid}/decision",
        json={"approve": True, "note": "Unauthorized approval"},
        headers={"X-CSRF-Token": a2_csrf},
    ).status_code == 403
    assert admin_c.post(
        f"/api/v3/posting-proposals/{pid}/decision",
        json={"approve": True, "note": "Admin finance override"},
        headers={"X-CSRF-Token": admin_csrf},
    ).status_code == 403

    # Manager cannot self-approve their own proposal, but CAN approve analyst1's proposal
    mgr_prop = mgr_c.post(
        "/api/v3/posting-proposals",
        json={"event_id": 24, "kind": "invoice", "amount_paisa": 35000},
        headers={"X-CSRF-Token": m_csrf},
    ).json()
    assert mgr_c.post(
        f"/api/v3/posting-proposals/{mgr_prop['id']}/decision",
        json={"approve": True, "note": "Self approve attempt"},
        headers={"X-CSRF-Token": m_csrf},
    ).status_code == 403

    approved = mgr_c.post(
        f"/api/v3/posting-proposals/{pid}/decision",
        json={"approve": True, "note": "Independent manager sign-off"},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "Approved"
    assert approved.json()["checker"] == "manager1"


def test_sql_injection_csv_injection_and_provider_guard(sec_app):
    app, _ = sec_app
    client = TestClient(app)
    client.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    _login(client, "admin1", "AdminPassword123!")

    # SQL injection probes safely parameterized
    r_sqli = client.get("/api/v3/cases?q=' OR 1=1 --&limit=5")
    assert r_sqli.status_code == 200
    assert r_sqli.json()["total"] == 0
    assert client.get("/api/v3/cases/' OR '1'='1").status_code == 404

    # Path traversal on export rejected
    assert client.get("/api/v3/export/..%2Fserve.py").status_code == 404

    # CSV formula injection neutralization
    assert sanitize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-100") == "'-100"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("normal_text") == "normal_text"

    # SQLServerProvider enforces connection string presence and TLS policy
    from sqlserver.parity import UnsafeTargetDatabaseError

    with pytest.raises(RuntimeError):
        SQLServerProvider("")
    with pytest.raises(UnsafeTargetDatabaseError):
        SQLServerProvider("Server=prod-sql.internal;Database=rg;Encrypt=no;")
    provider = SQLServerProvider("Server=localhost;Database=rg;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;")
    assert provider.connection_string.startswith("Server=localhost")
