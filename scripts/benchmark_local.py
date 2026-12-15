"""Measure real local API p50/p95 latencies and SQLite query plans on the 100k golden snapshot."""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings

GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"


def run_benchmark(out_json: Path) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        db = Path(td) / "assurance.sqlite"
        shutil.copy2(GOLDEN_DB, db)
        app = create_app(
            Settings(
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
        )
        c = TestClient(app)
        c.post("/api/v3/auth/setup", json={"username": "bench_admin", "password": "BenchPassword123!"})
        c.post("/api/v3/auth/login", json={"username": "bench_admin", "password": "BenchPassword123!"})

        endpoints = [
            ("/api/v3/health", 25),
            ("/api/v3/overview", 10),
            ("/api/v3/overview?region=Islamabad", 10),
            ("/api/v3/cases?limit=50", 15),
            ("/api/v3/cases/RA01-24", 15),
        ]
        latencies = {}
        for path, n in endpoints:
            samples = []
            for _ in range(n):
                t0 = time.perf_counter()
                r = c.get(path)
                assert r.status_code == 200
                samples.append(round((time.perf_counter() - t0) * 1000, 2))
            samples.sort()
            latencies[path] = {
                "samples": n,
                "p50_ms": samples[int(0.50 * (n - 1))],
                "p95_ms": samples[int(0.95 * (n - 1))],
                "max_ms": samples[-1],
            }

        plans = {}
        conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            for name, q in [
                ("overview_recon", "SELECT COUNT(*), SUM(expected_paisa) FROM reconciliation_snapshot WHERE region='Islamabad'"),
                ("cases_queue", "SELECT c.*, e.region FROM cases c JOIN events e ON e.event_id=c.event_id WHERE c.status='Open' LIMIT 50"),
                ("case_detail_inv", "SELECT * FROM invoices WHERE event_id=24"),
            ]:
                plans[name] = [r[3] for r in conn.execute(f"EXPLAIN QUERY PLAN {q}").fetchall()]
        finally:
            conn.close()

    result = {
        "hardware": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        },
        "dataset": {"events": 100000, "exceptions": 8304, "scale_1m_status": "NOT RUN (local workstation RAM constrained)"},
        "api_latency_ms": latencies,
        "sqlite_query_plans": plans,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    res = run_benchmark(ROOT / "docs" / "evidence" / "phase11_benchmarks.json")
    print(json.dumps(res, indent=2))
