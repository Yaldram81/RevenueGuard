"""Phase 11 tests: backup/restore, restart persistence, DB-offline 503, metrics, and secret scan."""
from __future__ import annotations

from pathlib import Path
import shutil
from fastapi.testclient import TestClient

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings
from scripts.backup_restore import backup_sqlite, restore_sqlite
from scripts.secret_scan import scan_repo

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def _make_app(db_path: Path):
    return create_app(
        Settings(
            output_dir=ROOT / "outputs",
            db_path=db_path,
            db_provider="sqlite",
            session_ttl_seconds=3600,
            cookie_secure=False,
            cors_origins=("http://127.0.0.1:3000",),
            login_max_attempts=5,
            login_window_seconds=300,
            max_body_bytes=1_048_576,
        )
    )


def test_backup_restore_and_restart_state_persistence(tmp_path):
    rt_db = tmp_path / "runtime" / "assurance.sqlite"
    rt_db.parent.mkdir()
    shutil.copy2(GOLDEN_DB, rt_db)

    # Instance 1: create Admin + Manager, mutate a case
    app1 = _make_app(rt_db)
    c1 = TestClient(app1)
    c1.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    a_csrf = c1.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"}).json()["csrf_token"]
    c1.post("/api/v3/admin/users", json={"username": "mgr1", "password": "ManagerPassword123!", "role": "Manager"}, headers={"X-CSRF-Token": a_csrf})

    m1 = TestClient(app1)
    m_csrf = m1.post("/api/v3/auth/login", json={"username": "mgr1", "password": "ManagerPassword123!"}).json()["csrf_token"]
    upd = m1.patch(
        "/api/v3/cases/RA01-24",
        json={"status": "Investigating", "assignee": "mgr1", "note": "Persisted across restart", "version": 0},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert upd.status_code == 200

    # Backup + Restore to a fresh path (simulating disaster recovery & restart)
    bak = tmp_path / "backups" / "assurance.bak.sqlite"
    b_meta = backup_sqlite(rt_db, bak)
    assert b_meta["integrity"] == "ok"

    restored_db = tmp_path / "restored" / "assurance.sqlite"
    r_meta = restore_sqlite(bak, restored_db)
    assert r_meta["integrity"] == "ok"

    # Instance 2 on restored DB preserves case state & audit history
    app2 = _make_app(restored_db)
    m2 = TestClient(app2)
    assert m2.post("/api/v3/auth/login", json={"username": "mgr1", "password": "ManagerPassword123!"}).status_code == 200
    det = m2.get("/api/v3/cases/RA01-24").json()
    assert det["case"]["status"] == "Investigating"
    assert det["case"]["version"] == 1

    # Metrics endpoint returns structured HTTP latency & concurrency note
    met = m2.get("/api/v3/metrics").json()
    assert met["http"]["total_requests"] >= 2
    assert "SQLite" in met["concurrency_note"]


def test_db_offline_returns_503_and_secret_scan_clean(tmp_path):
    missing_db = tmp_path / "nonexistent.sqlite"
    app = _make_app(missing_db)
    c = TestClient(app)
    r = c.get("/api/v3/ready")
    assert r.status_code == 503
    assert "error" in r.json()

    assert scan_repo(ROOT) == []
