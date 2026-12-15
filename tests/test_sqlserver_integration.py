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
