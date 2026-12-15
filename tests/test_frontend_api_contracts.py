"""Backend API contract tests supporting the Phase 07 Next.js enterprise frontend."""
from __future__ import annotations

from pathlib import Path
import shutil
from fastapi.testclient import TestClient

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def test_overview_fraud_and_audit_api_contracts(tmp_path):
    db = tmp_path / "assurance.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    app = create_app(
        Settings(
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
    )
    client = TestClient(app)
    client.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    assert client.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"}).status_code == 200

    # Unfiltered overview matches exact golden paisa invariants
    ov = client.get("/api/v3/overview").json()
    assert ov["rated_events"] == 100000
    assert ov["expected_paisa"] == 3798080640
    assert ov["exception_count"] == 8304
    assert ov["leakage_paisa"] == 46681583
    assert len(ov["controls"]) == 8
    assert len(ov["daily"]) == 105

    # Filtered overview narrows events & leakage cleanly
    ov_isb = client.get("/api/v3/overview?region=Islamabad").json()
    assert 0 < ov_isb["rated_events"] < 100000
    assert ov_isb["leakage_paisa"] < 46681583

    # Fraud summary stays fixed chronological holdout
    fr = client.get("/api/v3/fraud/summary").json()
    assert fr["split"]["test"] == 27669
    assert fr["fixed_threshold"]["Hybrid"]["alerts"] == 969

    # Audit recent endpoint returns auth login audit
    au = client.get("/api/v3/audit/recent").json()
    assert len(au["auth_audit"]) >= 1
