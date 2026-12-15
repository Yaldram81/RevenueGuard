"""Phase 10 tests: parameterized reporting reconciliation, CSVi safety, XLSX QA, idempotence, RBAC."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings
from revenueguard.database import connect
from revenueguard.reporting import generate_report_pack, query_parameterized_exposure

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def test_golden_and_filtered_reporting_reconciliation_and_idempotence(tmp_path):
    # Golden unfiltered reconciliation
    rep = query_parameterized_exposure(GOLDEN_DB)
    assert rep["reconciled_aggregate_vs_detail"] is True
    assert len(rep["detail_rows"]) == 8304
    leak = sum(int(r["exposure_paisa"]) for r in rep["controls"] if r["family"] == "Revenue leakage")
    assert leak == 46681583

    # Filtered reconciliation (region + control_id)
    rep_f = query_parameterized_exposure(GOLDEN_DB, region="Islamabad", control_id="RA01")
    assert rep_f["reconciled_aggregate_vs_detail"] is True
    assert len(rep_f["controls"]) == 1
    assert rep_f["controls"][0]["exception_count"] == len(rep_f["detail_rows"])

    # Scheduled report pack generation + idempotence + run log + XLSX formula check
    out = tmp_path / "reports"
    r1 = generate_report_pack(GOLDEN_DB, out, cadence="daily", region="Islamabad", control_id="RA01")
    assert r1["status"] == "generated"
    r2 = generate_report_pack(GOLDEN_DB, out, cadence="daily", region="Islamabad", control_id="RA01")
    assert r2["status"] == "already_generated"

    log_lines = [json.loads(l) for l in (out / "report_run_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(log_lines) == 2
    assert log_lines[0]["status"] == "generated" and log_lines[1]["status"] == "already_generated"

    pack_dir = Path(r1["pack_dir"])
    wb = load_workbook(pack_dir / "RevenueGuard_Report_Pack.xlsx", data_only=False)
    assert wb["Control_Summary"].cell(2, 6).value == "=E2/100"
    wb.close()


def test_csv_injection_safety_and_reporting_rbac(tmp_path):
    db = tmp_path / "rep.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    # Inject a formula payload into a synthetic copy's region to verify CSV sanitization
    with connect(db) as c:
        c.execute("UPDATE events SET region = '=CMD(\"calc\")' WHERE event_id = 24")

    r = generate_report_pack(db, tmp_path / "out", cadence="daily", control_id="RA01")
    csv_path = Path(r["pack_dir"]) / "exception_export.csv"
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    ev24 = next(x for x in rows if x["event_id"] == "24")
    assert ev24["region"].startswith("'=CMD")

    # RBAC on /api/v3/reports/exposure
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
    assert TestClient(app).get("/api/v3/reports/exposure").status_code == 401
    admin = TestClient(app)
    admin.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    a_csrf = admin.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"}).json()["csrf_token"]
    admin.post("/api/v3/admin/users", json={"username": "viewer1", "password": "ViewerPassword123!", "role": "Viewer"}, headers={"X-CSRF-Token": a_csrf})
    # Admin denied exports:read (403); Viewer allowed (200)
    assert admin.get("/api/v3/reports/exposure").status_code == 403
    vw = TestClient(app)
    vw.post("/api/v3/auth/login", json={"username": "viewer1", "password": "ViewerPassword123!"})
    ok = vw.get("/api/v3/reports/exposure?control_id=RA01")
    assert ok.status_code == 200
    assert ok.json()["detail_count"] == 778
