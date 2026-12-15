"""Disposable live SQL Server integration tests (skipped unless SQL Server + pyodbc configured)."""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import uuid
import pytest

from sqlserver import migrate
from sqlserver.parity import NonEmptyDatabaseError, UnsafeTargetDatabaseError, parse_connection_kv

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def _get_live_admin_cs() -> str | None:
    try:
        import pyodbc  # noqa: F401
    except ImportError:
        return None
    return os.environ.get("RG_SQLSERVER_ADMIN_CONNECTION") or None


def _replace_db(cs: str, db_name: str) -> str:
    parts = [p for p in cs.split(";") if p.strip() and not p.strip().lower().startswith(("database=", "initial catalog="))]
    parts.append(f"Database={db_name}")
    return ";".join(parts) + ";"


@pytest.mark.sqlserver
def test_live_sqlserver_disposable_golden_parity(tmp_path):
    admin_cs = _get_live_admin_cs()
    if not admin_cs:
        pytest.skip("pyodbc or RG_SQLSERVER_ADMIN_CONNECTION not configured for disposable SQL Server test")

    import pyodbc

    disposable_db = f"RG_Test_{uuid.uuid4().hex[:12]}"
    admin_conn = pyodbc.connect(admin_cs, autocommit=True)
    try:
        admin_conn.execute(f"CREATE DATABASE [{disposable_db}]")
        target_cs = _replace_db(admin_cs, disposable_db)

        # 1. System DB must be rejected
        master_cs = _replace_db(admin_cs, "master")
        with pytest.raises(UnsafeTargetDatabaseError):
            migrate.main(source=GOLDEN_DB, connection_string=master_cs)

        # 2. Full 100k golden migration + parity + reporting benchmark
        report = migrate.main(
            source=GOLDEN_DB,
            connection_string=target_cs,
            parity_out=tmp_path / "sqlserver_parity.json",
            plans_out=tmp_path / "sqlserver_plans.json",
        )
        assert report["status"] == "PASS"
        assert report["reconciliation"]["actual_rows"] == 100000
        assert report["exceptions"]["actual_count"] == 8304
        assert report["kpis"]["expected_paisa"]["actual"] == 3798080640
        assert report["kpis"]["leakage_paisa"]["actual"] == 46681583

        # 3. Non-empty reload without migrate_only must be rejected
        with pytest.raises(NonEmptyDatabaseError):
            migrate.main(source=GOLDEN_DB, connection_string=target_cs, migrate_only=False)

        # 4. Safe idempotent re-run with migrate_only=True
        rerun = migrate.main(source=GOLDEN_DB, connection_string=target_cs, migrate_only=True)
        assert rerun["status"] == "PASS"
        assert all(m["status"] == "already_applied" for m in rerun["metadata"]["migrations"])
    finally:
        admin_conn.execute(
            f"IF DB_ID('{disposable_db}') IS NOT NULL BEGIN "
            f"ALTER DATABASE [{disposable_db}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
            f"DROP DATABASE [{disposable_db}]; END"
        )
        admin_conn.close()


@pytest.mark.sqlserver
def test_live_sqlserver_v3_app_crud_and_triggers(monkeypatch):
    """End-to-end FastAPI v3 CRUD, RBAC, optimistic locking, maker-checker, and append-only triggers on live SQL Server."""
    admin_cs = _get_live_admin_cs()
    if not admin_cs:
        pytest.skip("pyodbc or RG_SQLSERVER_ADMIN_CONNECTION not configured for disposable SQL Server test")

    import pyodbc
    from fastapi.testclient import TestClient

    from revenueguard.api.app import create_app
    from revenueguard.api.settings import Settings

    disposable_db = f"RG_AppE2E_{uuid.uuid4().hex[:10]}"
    admin_conn = pyodbc.connect(admin_cs, autocommit=True)
    try:
        admin_conn.execute(f"CREATE DATABASE [{disposable_db}]")
        target_cs = _replace_db(admin_cs, disposable_db)

        # Apply migrations 001..004 and seed minimal deterministic events + a case row
        conn = pyodbc.connect(target_cs, autocommit=False)
        cur = conn.cursor()
        migrate.apply_migrations(cur)
        cur.execute("INSERT INTO dbo.config(config_id, cutoff) VALUES (1, '2026-12-15 00:00:00')")
        cur.execute("INSERT INTO dbo.tariffs VALUES ('Voice-1', 'Voice', '2026-09-01', 250, 400)")
        cur.execute("INSERT INTO dbo.customers VALUES (1, 'North', '2026-01-01')")
        cur.execute("INSERT INTO dbo.partners VALUES (10, 'North')")
        # Event 24: mature unbilled Voice event (RA01 exposure = 2500 paisa)
        cur.execute(
            "INSERT INTO dbo.events VALUES (24, '2026-10-01 10:00:00', 1, 'Voice', 'Retail', 'North', 10, 10, 0, 0)"
        )
        cur.execute(
            "INSERT INTO dbo.cases(case_id, event_id, control_id, category, title, exposure_paisa, severity, status, assignee, created_at, updated_at, version) "
            "VALUES ('RA01-24', 24, 'RA01', 'Revenue leakage', 'Unbilled mature event 24', 2500, 'High', 'Open', '', '2026-12-15T00:00:00+00:00', '2026-12-15T00:00:00+00:00', 0)"
        )
        conn.commit()
        conn.close()

        monkeypatch.setenv("RG_SQLSERVER_CONNECTION", target_cs)
        settings = Settings(
            output_dir=ROOT / "outputs",
            db_path=GOLDEN_DB,
            db_provider="sqlserver",
            session_ttl_seconds=3600,
            cookie_secure=False,
            cors_origins=("http://127.0.0.1:3000",),
            login_max_attempts=5,
            login_window_seconds=300,
            max_body_bytes=1_048_576,
        )
        app = create_app(settings)
        client = TestClient(app)

        # 1. Readiness probe reports sqlserver provider
        r_ready = client.get("/api/v3/ready")
        assert r_ready.status_code == 200
        assert r_ready.json()["provider"] == "sqlserver"

        # 2. Bootstrap Admin -> Login -> Provision Analyst & Manager
        r_boot = client.post("/api/v3/auth/setup", json={"username": "admin_ss", "password": "AdminPassword123!"})
        assert r_boot.status_code == 200
        r_login = client.post("/api/v3/auth/login", json={"username": "admin_ss", "password": "AdminPassword123!"})
        assert r_login.status_code == 200
        admin_csrf = r_login.json()["csrf_token"]

        for uname, role in [("analyst_ss", "Analyst"), ("manager_ss", "Manager")]:
            rc = client.post(
                "/api/v3/admin/users",
                json={"username": uname, "password": "UserPassword123!", "role": role},
                headers={"X-CSRF-Token": admin_csrf},
            )
            assert rc.status_code == 200

        # 3. Overview KPIs directly from dbo.reconciliation_v3 & dbo.control_exceptions_v3
        r_ov = client.get("/api/v3/overview")
        assert r_ov.status_code == 200
        ov = r_ov.json()
        assert ov["rated_events"] == 1
        assert ov["expected_paisa"] == 2500
        assert ov["leakage_paisa"] == 2500

        # 4. Separate sessions for Analyst and Manager -> verify object-level RBAC + optimistic lock (409)
        an_client = TestClient(app)
        r_an = an_client.post("/api/v3/auth/login", json={"username": "analyst_ss", "password": "UserPassword123!"})
        assert r_an.status_code == 200
        an_csrf = r_an.json()["csrf_token"]

        mgr_client = TestClient(app)
        r_mgr = mgr_client.post("/api/v3/auth/login", json={"username": "manager_ss", "password": "UserPassword123!"})
        assert r_mgr.status_code == 200
        mgr_csrf = r_mgr.json()["csrf_token"]

        r_cases = an_client.get("/api/v3/cases")
        assert r_cases.status_code == 200
        assert r_cases.json()["total"] == 1

        # Analyst cannot update unassigned case (object-level RBAC)
        assert (
            an_client.patch(
                "/api/v3/cases/RA01-24",
                json={"status": "Investigating", "assignee": "analyst_ss", "note": "Unauthorized self-claim", "version": 0},
                headers={"X-CSRF-Token": an_csrf},
            ).status_code
            == 403
        )

        # Manager assigns case to analyst_ss (version 0 -> 1)
        r_assign = mgr_client.patch(
            "/api/v3/cases/RA01-24",
            json={"status": "Investigating", "assignee": "analyst_ss", "note": "Manager assigning case on SQL Server", "version": 0},
            headers={"X-CSRF-Token": mgr_csrf},
        )
        assert r_assign.status_code == 200
        assert r_assign.json()["case"]["version"] == 1

        # Analyst updates assigned case (version 1 -> 2), stale version 1 -> 409
        r_upd = an_client.patch(
            "/api/v3/cases/RA01-24",
            json={"status": "Resolved", "assignee": "analyst_ss", "note": "Resolved after SQL Server ledger verification", "version": 1},
            headers={"X-CSRF-Token": an_csrf},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["case"]["version"] == 2

        r_stale = an_client.patch(
            "/api/v3/cases/RA01-24",
            json={"status": "Investigating", "assignee": "analyst_ss", "note": "Stale version must fail", "version": 1},
            headers={"X-CSRF-Token": an_csrf},
        )
        assert r_stale.status_code == 409

        # 5. Analyst submits preventive posting proposal -> self-approval denied (403) -> Manager approves -> ledger written
        r_prop = an_client.post(
            "/api/v3/posting-proposals",
            json={"event_id": 24, "kind": "invoice", "amount_paisa": 2500},
            headers={"X-CSRF-Token": an_csrf},
        )
        assert r_prop.status_code == 200
        pid = r_prop.json()["id"]
        assert r_prop.json()["status"] == "Pending"

        r_self = an_client.post(
            f"/api/v3/posting-proposals/{pid}/decision",
            json={"approve": True, "note": "Self-approval must fail"},
            headers={"X-CSRF-Token": an_csrf},
        )
        assert r_self.status_code == 403

        r_ok = mgr_client.post(
            f"/api/v3/posting-proposals/{pid}/decision",
            json={"approve": True, "note": "Independent manager approval verified on SQL Server"},
            headers={"X-CSRF-Token": mgr_csrf},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "Approved"

        # Second proposal for same event/kind blocked by PG06
        r_dup = mgr_client.post(
            "/api/v3/posting-proposals",
            json={"event_id": 24, "kind": "invoice", "amount_paisa": 2500},
            headers={"X-CSRF-Token": mgr_csrf},
        )
        assert r_dup.status_code == 200
        assert r_dup.json()["status"] == "Blocked"
        assert "PG06" in r_dup.json()["reason"]

        # 6. Audit endpoint + SQL Server INSTEAD OF UPDATE/DELETE append-only triggers enforced
        r_aud = mgr_client.get("/api/v3/audit/recent")
        assert r_aud.status_code == 200
        assert len(r_aud.json()["governance_audit"]) >= 1
        assert len(r_aud.json()["auth_audit"]) >= 3

        vconn = pyodbc.connect(target_cs, autocommit=True)
        vcur = vconn.cursor()
        assert vcur.execute("SELECT COUNT(*) FROM dbo.simulated_correction_ledger").fetchone()[0] == 1
        for tbl in ("dbo.auth_audit_log", "dbo.governance_audit", "dbo.simulated_correction_ledger", "dbo.posting_audit"):
            with pytest.raises(pyodbc.Error):
                vcur.execute(f"DELETE FROM {tbl}")
        vconn.close()
    finally:
        admin_conn.execute(
            f"IF DB_ID('{disposable_db}') IS NOT NULL BEGIN "
            f"ALTER DATABASE [{disposable_db}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
            f"DROP DATABASE [{disposable_db}]; END"
        )
        admin_conn.close()
