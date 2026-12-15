"""Tests for Phase 04: versioned control catalog, RA01-RA16 checks, coverage, and analytics."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from fastapi.testclient import TestClient
import pytest

from revenueguard.controls import (
    CATALOG_MAP,
    export_control_catalog,
    get_control_analytics,
    run_control_suite,
    sync_control_registry,
)
from revenueguard.database import SCHEMA, connect
from revenueguard.generate import AS_OF
from revenueguard.generate_v2 import generate_extended_fixture
import serve

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def test_golden_v1_controls_preserve_parity_and_skip_missing_tables(tmp_path):
    db = tmp_path / "assurance.sqlite"
    shutil.copy2(GOLDEN_DB, db)

    res = run_control_suite(db)
    stats = {s["control_id"]: s for s in res["stats"]}

    # v1 controls RA01-RA08 match golden counts & leakage paisa
    assert sum(stats[f"RA{i:02d}"]["flagged_count"] for i in range(1, 9)) == 8304
    assert stats["RA01"]["total_exposure_paisa"] + stats["RA02"]["total_exposure_paisa"] == 46681583
    assert stats["RA01"]["eligible_population"] >= stats["RA01"]["flagged_count"]
    assert 0.0 <= stats["RA01"]["coverage_rate"] <= 1.0

    # Controls requiring partner_contracts / adjustments are explicitly skipped (not reported as 0 exceptions)
    assert stats["RA14"]["run_status"] == "skipped"
    assert stats["RA15"]["run_status"] == "skipped"

    # Re-run increments recurrence_count without duplicating rows
    res2 = run_control_suite(db, include_controls=["RA01"])
    assert res2["stats"][0]["flagged_count"] == 778
    with connect(db) as c:
        max_rec = c.execute("SELECT MAX(recurrence_count) FROM control_run_exceptions WHERE control_id='RA01'").fetchone()[0]
        assert max_rec == 2


def test_extended_v2_simulator_and_ra09_to_ra16_truth(tmp_path):
    tables, truth = generate_extended_fixture(n=1000, seed=101)
    db = tmp_path / "v2_ext.sqlite"
    with connect(db) as c:
        c.executescript(SCHEMA)
        c.execute("INSERT INTO config VALUES (?)", (str(AS_OF),))
        sync_control_registry(c)
        for name, df in tables.items():
            df.to_sql(name, c, if_exists="append", index=False)
        c.executescript((ROOT / "sql" / "controls.sql").read_text(encoding="utf-8"))
        c.executescript("CREATE TABLE reconciliation_snapshot AS SELECT * FROM reconciled; CREATE TABLE exceptions_snapshot AS SELECT * FROM control_exceptions;")

    res = run_control_suite(db)
    with connect(db) as c:
        for cid in [f"RA{i:02d}" for i in range(9, 17)]:
            found = {
                int(r[0])
                for r in c.execute(
                    "SELECT event_id FROM control_run_exceptions WHERE run_id = ? AND control_id = ?",
                    (res["run_id"], cid),
                ).fetchall()
            }
            assert truth[cid] <= found, f"{cid}: expected truth {truth[cid]} not subset of {found}"

        # Clean negative case check: approved small credit on adjustment_id=1 must NOT be flagged by RA15
        approved_eid = int(tables["adjustments"].loc[tables["adjustments"]["adjustment_id"] == 1, "event_id"].iloc[0])
        unapproved_eid = int(tables["adjustments"].loc[tables["adjustments"]["adjustment_id"] == 2, "event_id"].iloc[0])
        ra15_found = {
            int(r[0])
            for r in c.execute(
                "SELECT event_id FROM control_run_exceptions WHERE run_id = ? AND control_id = 'RA15'",
                (res["run_id"],),
            ).fetchall()
        }
        assert ra15_found == {unapproved_eid}
        assert approved_eid not in ra15_found


def test_parameter_validation_and_recovery_ledger_separation(tmp_path):
    db = tmp_path / "val.sqlite"
    shutil.copy2(GOLDEN_DB, db)

    with pytest.raises(ValueError):
        run_control_suite(db, threshold_paisa=-1)
    with pytest.raises(ValueError):
        run_control_suite(db, include_controls=["RA01; DROP TABLE events"])
    with pytest.raises(ValueError):
        run_control_suite(db, as_of_cutoff="not-a-date")

    # Approved correction ledger is separate; detection never marks exposure as recovered
    with connect(db) as c:
        sync_control_registry(c)
        c.execute(
            "INSERT INTO approved_correction_ledger VALUES ('CORR-1', 24, 'RA01', 35000, 'checker_1', '2026-12-15T00:00:00Z')"
        )
        assert c.execute("SELECT exposure_paisa FROM exceptions_snapshot WHERE event_id=24 AND control_id='RA01'").fetchone()[0] == 35000


def test_catalog_export_and_analytics_api(tmp_path, monkeypatch):
    cat_file = export_control_catalog(tmp_path / "catalog.json")
    data = json.loads(cat_file.read_text(encoding="utf-8"))
    assert len(data["controls"]) == 16
    assert "Revenue leakage" in data["family_definitions"]

    db = tmp_path / "api.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    run_control_suite(db, include_controls=["RA01", "RA02"])
    monkeypatch.setattr(serve, "DB", db)

    client = TestClient(serve.app)
    r_cat = client.get("/api/controls/catalog")
    assert r_cat.status_code == 200
    assert len(r_cat.json()["controls"]) == 16

    r_runs = client.get("/api/controls/runs")
    assert r_runs.status_code == 200
    assert r_runs.json()["initialized"] is True

    r_ana = client.get("/api/controls/analytics?family=Revenue%20leakage")
    assert r_ana.status_code == 200
    fams = r_ana.json()["families"]
    assert len(fams) == 1
    assert fams[0]["exposure_paisa"] == 46681583
