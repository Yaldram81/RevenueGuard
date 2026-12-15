"""Tests for Phase 03: point-in-time ETL, replay parity, quarantine, rollback, lock, and API."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sqlite3
from fastapi.testclient import TestClient
import pytest

from revenueguard.database import connect
from revenueguard.etl import (
    BatchConflictError,
    ConcurrentExecutionError,
    ManifestValidationError,
    OutOfOrderBatchError,
    get_etl_status,
    ingest_batch,
    init_etl_db,
    normalize_utc_ts,
    pipeline_lock,
    replay_from_sqlite,
)
from revenueguard.etl_cli import main as etl_cli_main
import serve

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def _seed_ref_tables() -> dict[str, list[dict]]:
    return {
        "tariffs": [
            {
                "tariff_id": "Voice-1",
                "product": "Voice",
                "effective_date": "2026-09-01",
                "unit_price_paisa": 250,
                "commission_bps": 400,
            }
        ],
        "customers": [
            {"customer_id": 1, "home_region": "Lahore", "activation_date": "2026-01-01"}
        ],
        "partners": [{"partner_id": 10, "region": "Lahore"}],
    }


def test_four_batch_golden_replay_rowwise_equivalence(tmp_path):
    """Four original cutoff batches produce exact rowwise match to outputs/assurance.sqlite."""
    target = tmp_path / "etl_replay.sqlite"
    res = replay_from_sqlite(GOLDEN_DB, target)
    assert res["status"] == "PASS"
    assert res["final_rowwise_equivalence"] is True
    assert len(res["batches"]) == 4
    assert res["batches"][-1]["events_total"] == 100000
    assert res["batches"][-1]["exceptions_total"] == 8304
    assert res["batches"][-1]["leakage_paisa"] == 46681583


def test_idempotence_conflict_and_rollback(tmp_path):
    db = tmp_path / "etl.sqlite"
    init_etl_db(db, "2026-09-01 00:00:00")
    batch1 = {
        **_seed_ref_tables(),
        "events": [
            {
                "event_id": 1,
                "event_ts": "2026-09-10 10:00:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 4,
                "failed_attempts": 0,
                "device_changed": 0,
            }
        ],
    }

    r1 = ingest_batch(db, "b-001", "2026-10-01 00:00:00", batch1)
    assert r1["status"] == "applied"
    assert r1["events_total"] == 1

    # Same batch twice -> no changes
    r1_dup = ingest_batch(db, "b-001", "2026-10-01 00:00:00", batch1)
    assert r1_dup["status"] == "already_applied"

    # Different bytes for same batch_id -> rejected
    mutated = {**_seed_ref_tables(), "events": [{**batch1["events"][0], "units": 99}]}
    with pytest.raises(BatchConflictError):
        ingest_batch(db, "b-001", "2026-10-01 00:00:00", mutated)

    # Rollback on partial / manifest failure -> zero partial rows added
    batch2 = {
        "events": [
            {
                "event_id": 2,
                "event_ts": "2026-10-05 12:00:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 2,
                "failed_attempts": 0,
                "device_changed": 0,
            }
        ]
    }
    with pytest.raises(ManifestValidationError):
        ingest_batch(db, "b-002", "2026-11-01 00:00:00", batch2, expected_counts={"events": 999})

    with connect(db) as c:
        assert c.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM etl_batches").fetchone()[0] == 1


def test_quarantine_late_arrivals_utc_and_backfill_policy(tmp_path):
    db = tmp_path / "etl_q.sqlite"
    init_etl_db(db, "2026-09-01 00:00:00")

    # UTC normalization (+05:00 -> UTC)
    assert normalize_utc_ts("2026-09-10T15:00:00+05:00") == "2026-09-10 10:00:00"
    assert normalize_utc_ts("2026-09-10T10:00:00Z") == "2026-09-10 10:00:00"

    b1 = {
        **_seed_ref_tables(),
        "events": [
            # Valid event (PKT +05:00 normalized to UTC)
            {
                "event_id": 1,
                "event_ts": "2026-09-10T15:00:00+05:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 4,
                "failed_attempts": 0,
                "device_changed": 0,
            },
            # Invalid: negative units -> quarantined
            {
                "event_id": 2,
                "event_ts": "2026-09-11 10:00:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": -5,
                "failed_attempts": 0,
                "device_changed": 0,
            },
            # Invalid: orphan customer_id -> quarantined
            {
                "event_id": 3,
                "event_ts": "2026-09-11 10:00:00",
                "customer_id": 9999,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 1,
                "failed_attempts": 0,
                "device_changed": 0,
            },
            # Invalid: missing tariff for Data -> quarantined
            {
                "event_id": 4,
                "event_ts": "2026-09-11 10:00:00",
                "customer_id": 1,
                "product": "Data",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 1,
                "failed_attempts": 0,
                "device_changed": 0,
            },
            # Invalid: post-cutoff timestamp -> quarantined
            {
                "event_id": 5,
                "event_ts": "2026-10-01 00:00:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 1,
                "failed_attempts": 0,
                "device_changed": 0,
            },
        ],
        "invoices": [
            {"invoice_id": 1, "event_id": 1, "invoice_date": "2026-09-10", "due_date": "2026-09-17", "amount_paisa": 1000}
        ],
    }

    r1 = ingest_batch(db, "b-q1", "2026-10-01 00:00:00", b1)
    assert r1["rows_loaded"] == 5  # 3 ref + 1 event + 1 invoice
    assert r1["rows_quarantined"] == 4
    assert r1["exceptions_total"] == 1  # Event 1 invoice overdue (due 2026-09-17 < 2026-10-01)

    # Out-of-order cutoff rejected without allow_backfill
    with pytest.raises(OutOfOrderBatchError):
        ingest_batch(db, "b-ooo", "2026-09-20 00:00:00", {})

    # Late-arriving payment in next batch clears RA05 overdue exception upon snapshot refresh,
    # while conflicting duplicate event_id=1 with different units is quarantined!
    b2 = {
        "events": [
            {
                "event_id": 1,
                "event_ts": "2026-09-10 10:00:00",
                "customer_id": 1,
                "product": "Voice",
                "channel": "App",
                "region": "Lahore",
                "partner_id": 10,
                "units": 99,
                "failed_attempts": 0,
                "device_changed": 0,
            }
        ],
        "payments": [
            {"payment_id": 1, "invoice_id": 1, "payment_date": "2026-09-25", "amount_paisa": 1000}
        ],
    }
    r2 = ingest_batch(db, "b-q2", "2026-11-01 00:00:00", b2)
    assert r2["rows_quarantined"] == 1  # Conflicting event_id=1
    assert r2["exceptions_total"] == 0  # Late payment cleared RA05!

    status = get_etl_status(db)
    reasons = {(x["table_name"], x["reason_code"]): x["count"] for x in status["quarantine_summary"]}
    assert reasons[("events", "NON_POSITIVE_VALUE")] == 1
    assert reasons[("events", "ORPHAN_FOREIGN_KEY")] == 1
    assert reasons[("events", "MISSING_TARIFF")] == 1
    assert reasons[("events", "POST_CUTOFF_RECORD")] == 1
    assert reasons[("events", "CONFLICTING_KEY")] == 1
    assert len(status["alerts"]) == 2


def test_lock_cli_and_etl_api_endpoints(tmp_path, monkeypatch):
    # Single-process lock prevents concurrent execution
    lock_file = tmp_path / "run.lock"
    with pipeline_lock(lock_file):
        with pytest.raises(ConcurrentExecutionError):
            with pipeline_lock(lock_file):
                pass

    # CLI init + ingest-dir + status
    db = tmp_path / "cli_etl.sqlite"
    assert etl_cli_main(["init", "--db", str(db)]) == 0
    bdir = tmp_path / "batch1"
    bdir.mkdir()
    for name, cols, rows in [
        ("tariffs", ["tariff_id", "product", "effective_date", "unit_price_paisa", "commission_bps"], [["Voice-1", "Voice", "2026-09-01", 250, 400]]),
        ("customers", ["customer_id", "home_region", "activation_date"], [[1, "Lahore", "2026-01-01"]]),
        ("partners", ["partner_id", "region"], [[10, "Lahore"]]),
        ("events", ["event_id", "event_ts", "customer_id", "product", "channel", "region", "partner_id", "units", "failed_attempts", "device_changed"], [[1, "2026-09-10 10:00:00", 1, "Voice", "App", "Lahore", 10, 2, 0, 0]]),
    ]:
        with (bdir / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows(rows)
    (bdir / "manifest.json").write_text(json.dumps({"expected_counts": {"events": 1}}), encoding="utf-8")

    assert etl_cli_main(["ingest-dir", "--db", str(db), "--batch-id", "cli-1", "--cutoff", "2026-10-01 00:00:00", "--dir", str(bdir)]) == 0
    assert etl_cli_main(["status", "--db", str(db), "--out", str(tmp_path / "qa.json")]) == 0

    # API health and run history endpoints
    monkeypatch.setattr(serve, "DB", db)
    client = TestClient(serve.app)
    h = client.get("/api/etl/health")
    assert h.status_code == 200
    assert h.json()["initialized"] is True
    assert h.json()["latest_batch"]["batch_id"] == "cli-1"

    runs = client.get("/api/etl/runs")
    assert runs.status_code == 200
    assert len(runs.json()["runs"]) == 1
