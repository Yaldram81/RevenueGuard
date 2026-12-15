"""SQL Server migration, versioned DDL runner, typed batch load, and parity verification."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Callable

from sqlserver.parity import (
    MigrationChecksumError,
    MigrationError,
    NonEmptyDatabaseError,
    ParityVerificationError,
    UnsafeTargetDatabaseError,
    run_parity_suite,
    sanitize_connection_string,
    validate_tls_policy,
)

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = ROOT / "sqlserver" / "migrations"
SYSTEM_DATABASES = {"master", "model", "msdb", "tempdb", "distribution"}
TABLES = [
    "config",
    "tariffs",
    "customers",
    "partners",
    "events",
    "invoices",
    "payments",
    "commissions",
    "settlements",
]


def _dt(v: Any) -> datetime:
    if isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v))


def _d(v: Any) -> date:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    return date.fromisoformat(str(v)[:10])


TABLE_CONVERTERS: dict[str, dict[str, Callable[[Any], Any]]] = {
    "config": {"cutoff": _dt},
    "tariffs": {
        "tariff_id": str,
        "product": str,
        "effective_date": _d,
        "unit_price_paisa": int,
        "commission_bps": int,
    },
    "customers": {"customer_id": int, "home_region": str, "activation_date": _d},
    "partners": {"partner_id": int, "region": str},
    "events": {
        "event_id": int,
        "event_ts": _dt,
        "customer_id": int,
        "product": str,
        "channel": str,
        "region": str,
        "partner_id": int,
        "units": int,
        "failed_attempts": int,
        "device_changed": int,
    },
    "invoices": {
        "invoice_id": int,
        "event_id": int,
        "invoice_date": _d,
        "due_date": _d,
        "amount_paisa": int,
    },
    "payments": {
        "payment_id": int,
        "invoice_id": int,
        "payment_date": _d,
        "amount_paisa": int,
    },
    "commissions": {
        "commission_id": int,
        "event_id": int,
        "partner_id": int,
        "posting_date": _d,
        "amount_paisa": int,
    },
    "settlements": {
        "settlement_id": int,
        "event_id": int,
        "partner_id": int,
        "settlement_date": _d,
        "expected_paisa": int,
        "received_paisa": int,
    },
}


def convert_rows(table: str, cols: list[str], rows: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    """Apply explicit Python type conversions to SQLite source rows before SQL Server insert."""
    conv = TABLE_CONVERTERS[table]
    fns = [conv[c] for c in cols]
    return [tuple(fn(val) for fn, val in zip(fns, row)) for row in rows]


def split_batches(sql_text: str) -> list[str]:
    """Split T-SQL text on standalone GO batch separators."""
    return [b.strip() for b in re.split(r"^\s*GO\s*$", sql_text, flags=re.M | re.I) if b.strip()]


def check_target_database(cursor: Any, allow_rerun: bool = False) -> tuple[str, list[str]]:
    """Reject system databases and non-empty unmanaged databases; return (db_name, user_tables)."""
    db_name = str(cursor.execute("SELECT DB_NAME()").fetchone()[0])
    if db_name.lower() in SYSTEM_DATABASES:
        raise UnsafeTargetDatabaseError(f"System database '{db_name}' is forbidden.")
    existing_tables = [
        str(r[0])
        for r in cursor.execute(
            "SELECT name FROM sys.tables WHERE is_ms_shipped = 0 ORDER BY name"
        ).fetchall()
    ]
    if existing_tables:
        if not allow_rerun or "schema_migrations" not in {t.lower() for t in existing_tables}:
            raise NonEmptyDatabaseError(
                f"Target database '{db_name}' must be empty for initial migration "
                f"(found {len(existing_tables)} user tables)."
            )
    return db_name, existing_tables


def apply_migrations(
    cursor: Any, migrations_dir: Path = MIGRATIONS_DIR
) -> list[dict[str, str]]:
    """Apply versioned SQL migration files idempotently with SHA-256 verification."""
    files = sorted(migrations_dir.glob("*.sql"))
    if not files:
        raise MigrationError(f"No migration files found in {migrations_dir}")

    has_registry = (
        cursor.execute(
            "SELECT 1 FROM sys.tables WHERE name = 'schema_migrations' AND is_ms_shipped = 0"
        ).fetchone()
        is not None
    )
    applied_map: dict[str, str] = {}
    if has_registry:
        applied_map = {
            str(r[0]): str(r[1])
            for r in cursor.execute(
                "SELECT migration_id, checksum FROM dbo.schema_migrations"
            ).fetchall()
        }

    history: list[dict[str, str]] = []
    for path in files:
        mid = path.stem
        text = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if mid in applied_map:
            if applied_map[mid] != checksum:
                raise MigrationChecksumError(
                    f"Checksum mismatch for already-applied migration '{mid}'."
                )
            history.append({"migration_id": mid, "status": "already_applied", "checksum": checksum})
            continue
        for batch in split_batches(text):
            cursor.execute(batch)
        desc = (text.splitlines()[0].lstrip("- ").strip() if text else mid)[:200]
        cursor.execute(
            "INSERT INTO dbo.schema_migrations (migration_id, description, checksum) VALUES (?, ?, ?)",
            (mid, desc, checksum),
        )
        history.append({"migration_id": mid, "status": "applied", "checksum": checksum})
    return history


def apply_reference_and_reporting(cursor: Any) -> None:
    """Apply v2 reference views and parameterized reporting stored procedures."""
    for file in [ROOT / "sql" / "sql_server_reference.sql", ROOT / "sqlserver" / "reporting.sql"]:
        for batch in split_batches(file.read_text(encoding="utf-8")):
            cursor.execute(batch)


def load_source_tables(
    sqlite_conn: sqlite3.Connection, cursor: Any, batch_size: int = 5000
) -> dict[str, int]:
    """Typed batch load from immutable SQLite source tables into SQL Server dbo tables."""
    existing_events = int(cursor.execute("SELECT COUNT_BIG(*) FROM dbo.events").fetchone()[0])
    if existing_events > 0:
        raise NonEmptyDatabaseError(
            "Target dbo.events already contains rows; refusing destructive reload."
        )
    if hasattr(cursor, "fast_executemany"):
        cursor.fast_executemany = True

    counts: dict[str, int] = {}
    for table in TABLES:
        rows_cur = sqlite_conn.execute(f"SELECT * FROM {table}")
        cols = [d[0] for d in rows_cur.description]
        marks = ",".join("?" for _ in cols)
        col_list = ",".join(cols)
        inserted = 0
        while batch := rows_cur.fetchmany(batch_size):
            typed_batch = convert_rows(table, cols, [tuple(r) for r in batch])
            cursor.executemany(
                f"INSERT INTO dbo.{table} ({col_list}) VALUES ({marks})", typed_batch
            )
            inserted += len(typed_batch)
        remote_count = int(cursor.execute(f"SELECT COUNT_BIG(*) FROM dbo.{table}").fetchone()[0])
        if remote_count != inserted:
            raise ParityVerificationError(
                f"Row count mismatch after loading dbo.{table}: loaded={inserted}, remote={remote_count}"
            )
        counts[table] = inserted
    return counts


def benchmark_reporting(cursor: Any) -> list[dict[str, Any]]:
    """Run parameterized reporting procedures and capture timings and XML query plans."""
    runs: list[dict[str, Any]] = []
    calls = [
        (
            "usp_AssuranceExposure_all",
            "EXEC dbo.usp_AssuranceExposure @StartDate=?, @EndDate=?, @Region=?",
            (date(2026, 9, 1), date(2026, 12, 14), None),
        ),
        (
            "usp_AssuranceExposure_region",
            "EXEC dbo.usp_AssuranceExposure @StartDate=?, @EndDate=?, @Region=?",
            (date(2026, 9, 1), date(2026, 12, 14), "Islamabad"),
        ),
        (
            "usp_ControlDetail_RA01",
            "EXEC dbo.usp_ControlDetail @ControlId=?, @StartDate=?, @EndDate=?, @Region=?, @TopN=?",
            ("RA01", date(2026, 9, 1), date(2026, 12, 14), None, 25),
        ),
    ]
    for label, sql_stmt, params in calls:
        plan_xml: str | None = None
        t0 = time.perf_counter()
        cursor.execute(sql_stmt, params)
        rows = cursor.fetchall()
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        try:
            cursor.execute("SET STATISTICS XML ON")
            cursor.execute(sql_stmt, params)
            _ = cursor.fetchall()
            if cursor.nextset():
                plan_row = cursor.fetchone()
                if plan_row:
                    plan_xml = str(plan_row[0])
        except Exception:
            plan_xml = None
        finally:
            try:
                cursor.execute("SET STATISTICS XML OFF")
            except Exception:
                pass
        runs.append(
            {
                "name": label,
                "row_count": len(rows),
                "elapsed_ms": elapsed_ms,
                "sample_rows": [[str(x) for x in r] for r in rows[:8]],
                "query_plan_xml_bytes": len(plan_xml.encode("utf-8")) if plan_xml else 0,
                "query_plan_xml": plan_xml,
            }
        )
    return runs


def main(
    source: str | Path,
    connection_string: str | None = None,
    batch_size: int = 5000,
    migrate_only: bool = False,
    parity_out: str | Path | None = None,
    plans_out: str | Path | None = None,
) -> dict[str, Any]:
    """Execute hardened SQL Server migration, parity checks, and optional reporting benchmarks."""
    import pyodbc

    cs = connection_string if connection_string is not None else os.environ.get("RG_SQLSERVER_CONNECTION", "")
    if not cs:
        raise SystemExit(
            "Set RG_SQLSERVER_CONNECTION to a dedicated SQL Server database connection string (do not commit credentials)."
        )
    tls_info = validate_tls_policy(cs)
    safe_cs = sanitize_connection_string(cs)

    src_path = Path(source).resolve()
    s_conn = sqlite3.connect(f"file:{src_path.as_posix()}?mode=ro", uri=True)
    target = pyodbc.connect(cs, autocommit=False)
    cursor = target.cursor()
    try:
        db_name, _ = check_target_database(cursor, allow_rerun=migrate_only)
        migration_log = apply_migrations(cursor)
        apply_reference_and_reporting(cursor)
        loaded_counts: dict[str, int] = {}
        if not migrate_only:
            loaded_counts = load_source_tables(s_conn, cursor, batch_size=batch_size)
        meta = {
            "executed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "target_database": db_name,
            "connection_sanitized": safe_cs,
            "tls_policy": tls_info,
            "migrate_only": migrate_only,
            "migrations": migration_log,
            "loaded_counts": loaded_counts,
        }
        parity_report = run_parity_suite(s_conn, cursor, metadata=meta)
        plans = benchmark_reporting(cursor)
        target.commit()

        if parity_out:
            p_path = Path(parity_out)
            p_path.parent.mkdir(parents=True, exist_ok=True)
            p_path.write_text(json.dumps(parity_report, indent=2), encoding="utf-8")
        if plans_out:
            pl_path = Path(plans_out)
            pl_path.parent.mkdir(parents=True, exist_ok=True)
            pl_path.write_text(json.dumps({"database": db_name, "runs": plans}, indent=2), encoding="utf-8")

        print(
            json.dumps(
                {
                    "status": parity_report["status"],
                    "database": db_name,
                    "migrations": migration_log,
                    "loaded_counts": loaded_counts,
                    "reconciliation_rows": parity_report["reconciliation"]["actual_rows"],
                    "exceptions": parity_report["exceptions"]["actual_count"],
                    "reporting_runs": [
                        {k: v for k, v in r.items() if k != "query_plan_xml"} for r in plans
                    ],
                },
                indent=2,
            )
        )
        return parity_report
    except BaseException:
        target.rollback()
        raise
    finally:
        target.close()
        s_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(ROOT / "outputs" / "assurance.sqlite"))
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--migrate-only", action="store_true")
    parser.add_argument("--parity-out", default=None)
    parser.add_argument("--plans-out", default=None)
    args = parser.parse_args()
    main(
        source=args.source,
        batch_size=args.batch_size,
        migrate_only=args.migrate_only,
        parity_out=args.parity_out,
        plans_out=args.plans_out,
    )
