"""Point-in-time ETL platform: staging, schema contracts, quarantine, provenance, and atomic ingestion."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any, Iterator

from revenueguard.database import SCHEMA, connect

ROOT = Path(__file__).resolve().parents[1]

ETL_SCHEMA = """
CREATE TABLE IF NOT EXISTS etl_batches (
    batch_id TEXT PRIMARY KEY,
    cutoff TEXT NOT NULL,
    business_date TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'applied', 'failed', 'rolled_back')),
    reconciliation_status TEXT NOT NULL CHECK (reconciliation_status IN ('pending', 'reconciled', 'failed')),
    rows_staged INTEGER NOT NULL DEFAULT 0,
    rows_loaded INTEGER NOT NULL DEFAULT 0,
    rows_quarantined INTEGER NOT NULL DEFAULT 0,
    rows_duplicate_skipped INTEGER NOT NULL DEFAULT 0,
    events_total INTEGER NOT NULL DEFAULT 0,
    exceptions_total INTEGER NOT NULL DEFAULT 0,
    leakage_paisa INTEGER NOT NULL DEFAULT 0,
    processing_duration_ms REAL NOT NULL DEFAULT 0,
    allow_backfill INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS etl_watermarks (
    pipeline_name TEXT PRIMARY KEY,
    last_batch_id TEXT NOT NULL,
    watermark_cutoff TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_raw_staging (
    staging_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    source_row_num INTEGER NOT NULL,
    source_row_id TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    staged_at TEXT NOT NULL,
    UNIQUE (batch_id, table_name, source_row_num)
);

CREATE TABLE IF NOT EXISTS etl_quarantine (
    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    source_row_id TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    reason_detail TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    quarantined_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_quality_alerts (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'ERROR')),
    code TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_batch_controls (
    batch_id TEXT NOT NULL REFERENCES etl_batches(batch_id),
    control_id TEXT NOT NULL,
    count INTEGER NOT NULL,
    exposure_paisa INTEGER NOT NULL,
    PRIMARY KEY (batch_id, control_id)
);

CREATE TABLE IF NOT EXISTS etl_corrections (
    correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL REFERENCES etl_batches(batch_id),
    target_table TEXT NOT NULL,
    target_pk TEXT NOT NULL,
    correction_kind TEXT NOT NULL,
    delta_paisa INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

TABLE_ORDER = [
    "tariffs",
    "customers",
    "partners",
    "events",
    "invoices",
    "payments",
    "commissions",
    "settlements",
]


class ETLError(RuntimeError):
    """Base exception for ETL contract, conflict, and ordering errors."""


class BatchConflictError(ETLError):
    """Raised when an already-applied batch_id is submitted with different bytes."""


class OutOfOrderBatchError(ETLError):
    """Raised when a batch cutoff is <= watermark without explicit backfill."""


class ManifestValidationError(ETLError):
    """Raised when declared batch manifest counts/hashes do not match staged input."""


class ConcurrentExecutionError(ETLError):
    """Raised when another ETL process holds the pipeline execution lock."""


@dataclass(frozen=True)
class TableContract:
    pk: str
    columns: tuple[str, ...]
    int_cols: tuple[str, ...]
    non_negative_cols: tuple[str, ...] = ()
    positive_cols: tuple[str, ...] = ()
    ts_col: str | None = None
    date_cols: tuple[str, ...] = ()
    fk_checks: tuple[tuple[str, str, str], ...] = ()


CONTRACTS: dict[str, TableContract] = {
    "tariffs": TableContract(
        pk="tariff_id",
        columns=("tariff_id", "product", "effective_date", "unit_price_paisa", "commission_bps"),
        int_cols=("unit_price_paisa", "commission_bps"),
        non_negative_cols=("commission_bps",),
        positive_cols=("unit_price_paisa",),
        date_cols=("effective_date",),
    ),
    "customers": TableContract(
        pk="customer_id",
        columns=("customer_id", "home_region", "activation_date"),
        int_cols=("customer_id",),
        positive_cols=("customer_id",),
        date_cols=("activation_date",),
    ),
    "partners": TableContract(
        pk="partner_id",
        columns=("partner_id", "region"),
        int_cols=("partner_id",),
        positive_cols=("partner_id",),
    ),
    "events": TableContract(
        pk="event_id",
        columns=(
            "event_id",
            "event_ts",
            "customer_id",
            "product",
            "channel",
            "region",
            "partner_id",
            "units",
            "failed_attempts",
            "device_changed",
        ),
        int_cols=("event_id", "customer_id", "partner_id", "units", "failed_attempts", "device_changed"),
        non_negative_cols=("failed_attempts", "device_changed"),
        positive_cols=("event_id", "units"),
        ts_col="event_ts",
        fk_checks=(("customer_id", "customers", "customer_id"), ("partner_id", "partners", "partner_id")),
    ),
    "invoices": TableContract(
        pk="invoice_id",
        columns=("invoice_id", "event_id", "invoice_date", "due_date", "amount_paisa"),
        int_cols=("invoice_id", "event_id", "amount_paisa"),
        non_negative_cols=("amount_paisa",),
        positive_cols=("invoice_id", "event_id"),
        date_cols=("invoice_date", "due_date"),
        fk_checks=(("event_id", "events", "event_id"),),
    ),
    "payments": TableContract(
        pk="payment_id",
        columns=("payment_id", "invoice_id", "payment_date", "amount_paisa"),
        int_cols=("payment_id", "invoice_id", "amount_paisa"),
        non_negative_cols=("amount_paisa",),
        positive_cols=("payment_id", "invoice_id"),
        date_cols=("payment_date",),
        fk_checks=(("invoice_id", "invoices", "invoice_id"),),
    ),
    "commissions": TableContract(
        pk="commission_id",
        columns=("commission_id", "event_id", "partner_id", "posting_date", "amount_paisa"),
        int_cols=("commission_id", "event_id", "partner_id", "amount_paisa"),
        non_negative_cols=("amount_paisa",),
        positive_cols=("commission_id", "event_id", "partner_id"),
        date_cols=("posting_date",),
        fk_checks=(("event_id", "events", "event_id"), ("partner_id", "partners", "partner_id")),
    ),
    "settlements": TableContract(
        pk="settlement_id",
        columns=("settlement_id", "event_id", "partner_id", "settlement_date", "expected_paisa", "received_paisa"),
        int_cols=("settlement_id", "event_id", "partner_id", "expected_paisa", "received_paisa"),
        non_negative_cols=("expected_paisa", "received_paisa"),
        positive_cols=("settlement_id", "event_id", "partner_id"),
        date_cols=("settlement_date",),
        fk_checks=(("event_id", "events", "event_id"), ("partner_id", "partners", "partner_id")),
    ),
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_utc_ts(value: Any) -> str:
    """Normalize timestamp string into canonical UTC 'YYYY-MM-DD HH:MM:SS'."""
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def normalize_business_date(value: Any) -> str:
    """Normalize date/timestamp into canonical 'YYYY-MM-DD'."""
    text = str(value).strip()
    if len(text) == 10:
        datetime.strptime(text, "%Y-%m-%d")
        return text
    return normalize_utc_ts(text)[:10]


def canonical_row_hash(table_name: str, row: dict[str, Any]) -> str:
    payload = json.dumps([table_name, row], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_batch_hash(tables: dict[str, list[dict[str, Any]]]) -> str:
    h = hashlib.sha256()
    for tbl in TABLE_ORDER:
        rows = tables.get(tbl, [])
        h.update(json.dumps([tbl, rows], sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


@contextmanager
def pipeline_lock(lock_path: Path) -> Iterator[None]:
    """Exclusive single-process lockfile preventing concurrent scheduler/CLI execution."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise ConcurrentExecutionError(f"Pipeline lock already held at {lock_path}") from exc
    try:
        os.write(fd, f"{os.getpid()}|{utc_now_iso()}\n".encode("utf-8"))
        os.close(fd)
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def init_etl_db(db_path: Path, initial_cutoff: str = "2026-09-01 00:00:00") -> None:
    """Initialize an empty ETL target database with source, control, and ETL metadata tables."""
    db_path = Path(db_path)
    if db_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing database: {db_path}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with connect(db_path) as c:
        c.executescript(SCHEMA)
        c.execute("INSERT INTO config VALUES (?)", (normalize_utc_ts(initial_cutoff),))
        c.executescript((ROOT / "sql" / "controls.sql").read_text(encoding="utf-8"))
        c.executescript(ETL_SCHEMA)


def ensure_etl_schema(conn: sqlite3.Connection) -> None:
    """Ensure ETL metadata tables exist on an already-initialized SQLite database."""
    conn.executescript(ETL_SCHEMA)


def _validate_and_normalize_row(
    table_name: str,
    raw: dict[str, Any],
    cutoff_ts: str,
    conn: sqlite3.Connection,
) -> tuple[dict[str, Any] | None, tuple[str, str] | None]:
    contract = CONTRACTS[table_name]
    missing = [col for col in contract.columns if col not in raw or raw[col] is None or raw[col] == ""]
    if missing:
        return None, ("MISSING_REQUIRED_FIELD", f"Missing/empty columns: {missing}")

    norm: dict[str, Any] = {}
    try:
        for col in contract.columns:
            val = raw[col]
            if col in contract.int_cols:
                val = int(val)
            elif col == contract.ts_col:
                val = normalize_utc_ts(val)
            elif col in contract.date_cols:
                val = normalize_business_date(val)
            else:
                val = str(val).strip()
            norm[col] = val
    except (ValueError, TypeError) as exc:
        return None, ("TYPE_CONTRACT_VIOLATION", str(exc))

    for col in contract.non_negative_cols:
        if norm[col] < 0:
            return None, ("NEGATIVE_VALUE", f"{col}={norm[col]} < 0")
    for col in contract.positive_cols:
        if norm[col] <= 0:
            return None, ("NON_POSITIVE_VALUE", f"{col}={norm[col]} <= 0")

    if table_name == "tariffs" and not (0 <= norm["commission_bps"] <= 10000):
        return None, ("OUT_OF_RANGE", f"commission_bps={norm['commission_bps']}")
    if table_name == "events" and norm["device_changed"] not in (0, 1):
        return None, ("OUT_OF_RANGE", f"device_changed={norm['device_changed']}")

    # Point-in-time cutoff check
    cutoff_date = cutoff_ts[:10]
    if contract.ts_col and norm[contract.ts_col] >= cutoff_ts:
        return None, ("POST_CUTOFF_RECORD", f"{contract.ts_col}={norm[contract.ts_col]} >= {cutoff_ts}")
    if table_name in {"invoices", "payments", "commissions", "settlements"}:
        date_col = contract.date_cols[0]
        if norm[date_col] >= cutoff_date:
            return None, ("POST_CUTOFF_RECORD", f"{date_col}={norm[date_col]} >= {cutoff_date}")

    # Referential key check against already-committed or earlier-in-batch source rows
    for fk_col, ref_table, ref_col in contract.fk_checks:
        exists = conn.execute(
            f"SELECT 1 FROM {ref_table} WHERE {ref_col} = ?", (norm[fk_col],)
        ).fetchone()
        if exists is None:
            return None, ("ORPHAN_FOREIGN_KEY", f"{fk_col}={norm[fk_col]} not found in {ref_table}")

    # Explicit tariff availability check for events
    if table_name == "events":
        tariff = conn.execute(
            "SELECT 1 FROM tariffs WHERE product = ? AND effective_date <= ? LIMIT 1",
            (norm["product"], norm["event_ts"][:10]),
        ).fetchone()
        if tariff is None:
            return None, (
                "MISSING_TARIFF",
                f"No effective tariff for product={norm['product']} on {norm['event_ts'][:10]}",
            )

    return norm, None


def _recompute_snapshot(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """Recompute full reconciliation_snapshot and exceptions_snapshot as correctness oracle."""
    conn.execute("DROP TABLE IF EXISTS reconciliation_snapshot")
    conn.execute("DROP TABLE IF EXISTS exceptions_snapshot")
    conn.execute("CREATE TABLE reconciliation_snapshot AS SELECT * FROM reconciled")
    conn.execute("CREATE UNIQUE INDEX ix_snapshot_event ON reconciliation_snapshot(event_id)")
    conn.execute("CREATE TABLE exceptions_snapshot AS SELECT * FROM control_exceptions")
    conn.execute("CREATE INDEX ix_exceptions_event ON exceptions_snapshot(event_id)")

    n_events = int(conn.execute("SELECT COUNT(*) FROM reconciliation_snapshot").fetchone()[0])
    n_exc = int(conn.execute("SELECT COUNT(*) FROM exceptions_snapshot").fetchone()[0])
    leak = int(
        conn.execute(
            "SELECT COALESCE(SUM(exposure_paisa), 0) FROM exceptions_snapshot WHERE family = 'Revenue leakage'"
        ).fetchone()[0]
    )
    return n_events, n_exc, leak


def ingest_batch(
    db_path: Path,
    batch_id: str,
    cutoff: str,
    tables: dict[str, list[dict[str, Any]]],
    *,
    allow_backfill: bool = False,
    expected_counts: dict[str, int] | None = None,
    lock_file: Path | None = None,
) -> dict[str, Any]:
    """Atomically stage, validate, quarantine, load, and reconcile an incremental batch."""
    db_path = Path(db_path)
    cutoff_ts = normalize_utc_ts(cutoff)
    business_date = cutoff_ts[:10]
    input_hash = compute_batch_hash(tables)
    lock_target = lock_file or db_path.with_suffix(".etl.lock")

    with pipeline_lock(lock_target):
        t0 = time.perf_counter()
        conn = connect(db_path)
        ensure_etl_schema(conn)
        try:
            conn.execute("BEGIN IMMEDIATE")
            prior = conn.execute(
                "SELECT batch_id, input_sha256, status FROM etl_batches WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
            if prior is not None and prior["status"] == "applied":
                if prior["input_sha256"] != input_hash:
                    raise BatchConflictError(
                        f"Batch '{batch_id}' already applied with different payload hash "
                        f"({prior['input_sha256']} != {input_hash})."
                    )
                conn.rollback()
                return {"status": "already_applied", "batch_id": batch_id, "input_sha256": input_hash}

            wm = conn.execute(
                "SELECT watermark_cutoff FROM etl_watermarks WHERE pipeline_name = 'default'"
            ).fetchone()
            current_wm = wm["watermark_cutoff"] if wm else conn.execute("SELECT cutoff FROM config").fetchone()[0]
            if not allow_backfill and cutoff_ts <= current_wm:
                raise OutOfOrderBatchError(
                    f"Batch cutoff {cutoff_ts} <= current watermark {current_wm} (set allow_backfill=True for backfill)."
                )

            if expected_counts is not None:
                actual_counts = {tbl: len(tables.get(tbl, [])) for tbl in TABLE_ORDER}
                for tbl, exp_n in expected_counts.items():
                    if actual_counts.get(tbl, 0) != exp_n:
                        raise ManifestValidationError(
                            f"Manifest count mismatch for {tbl}: expected {exp_n}, got {actual_counts.get(tbl, 0)}"
                        )

            started_at = utc_now_iso()
            conn.execute(
                """
                INSERT OR REPLACE INTO etl_batches (
                    batch_id, cutoff, business_date, input_sha256, status,
                    reconciliation_status, started_at, allow_backfill
                ) VALUES (?, ?, ?, ?, 'running', 'pending', ?, ?)
                """,
                (batch_id, cutoff_ts, business_date, input_hash, started_at, int(allow_backfill)),
            )

            rows_staged = 0
            rows_loaded = 0
            rows_quarantined = 0
            rows_dup_skipped = 0

            for table_name in TABLE_ORDER:
                raw_rows = tables.get(table_name, [])
                if not raw_rows:
                    continue
                contract = CONTRACTS[table_name]
                for idx, raw in enumerate(raw_rows, 1):
                    src_id = str(raw.get(contract.pk, f"row-{idx}"))
                    r_hash = canonical_row_hash(table_name, raw)
                    raw_txt = json.dumps(raw, sort_keys=True, separators=(",", ":"))
                    conn.execute(
                        """
                        INSERT INTO etl_raw_staging (
                            batch_id, table_name, source_row_num, source_row_id, row_sha256, raw_json, staged_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (batch_id, table_name, idx, src_id, r_hash, raw_txt, started_at),
                    )
                    rows_staged += 1

                    norm, err = _validate_and_normalize_row(table_name, raw, cutoff_ts, conn)
                    if err is not None:
                        code, detail = err
                        conn.execute(
                            """
                            INSERT INTO etl_quarantine (
                                batch_id, table_name, source_row_id, reason_code, reason_detail, raw_json, quarantined_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (batch_id, table_name, src_id, code, detail, raw_txt, started_at),
                        )
                        rows_quarantined += 1
                        continue

                    assert norm is not None
                    existing = conn.execute(
                        f"SELECT {', '.join(contract.columns)} FROM {table_name} WHERE {contract.pk} = ?",
                        (norm[contract.pk],),
                    ).fetchone()
                    if existing is not None:
                        existing_dict = {col: existing[col] for col in contract.columns}
                        if canonical_row_hash(table_name, existing_dict) == canonical_row_hash(table_name, norm):
                            rows_dup_skipped += 1
                            continue
                        conn.execute(
                            """
                            INSERT INTO etl_quarantine (
                                batch_id, table_name, source_row_id, reason_code, reason_detail, raw_json, quarantined_at
                            ) VALUES (?, ?, ?, 'CONFLICTING_KEY', ?, ?, ?)
                            """,
                            (
                                batch_id,
                                table_name,
                                src_id,
                                f"Primary key {contract.pk}={norm[contract.pk]} already exists with different payload",
                                raw_txt,
                                started_at,
                            ),
                        )
                        rows_quarantined += 1
                        continue

                    marks = ",".join("?" for _ in contract.columns)
                    conn.execute(
                        f"INSERT INTO {table_name} ({','.join(contract.columns)}) VALUES ({marks})",
                        tuple(norm[c] for c in contract.columns),
                    )
                    rows_loaded += 1

            # Advance cutoff to max(current, cutoff_ts) so backfills don't regress the snapshot cutoff
            effective_cutoff = max(current_wm, cutoff_ts)
            conn.execute("UPDATE config SET cutoff = ?", (effective_cutoff,))
            n_events, n_exc, leak_paisa = _recompute_snapshot(conn)

            if rows_quarantined > 0:
                conn.execute(
                    """
                    INSERT INTO etl_quality_alerts (batch_id, severity, code, message, created_at)
                    VALUES (?, 'WARNING', 'QUARANTINED_ROWS', ?, ?)
                    """,
                    (batch_id, f"{rows_quarantined} rows quarantined during batch {batch_id}", utc_now_iso()),
                )

            fk_bad = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_bad:
                raise ETLError(f"Foreign key integrity check failed: {fk_bad[:5]}")

            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
            finished_at = utc_now_iso()
            conn.execute(
                """
                UPDATE etl_batches
                SET status = 'applied',
                    reconciliation_status = 'reconciled',
                    rows_staged = ?,
                    rows_loaded = ?,
                    rows_quarantined = ?,
                    rows_duplicate_skipped = ?,
                    events_total = ?,
                    exceptions_total = ?,
                    leakage_paisa = ?,
                    processing_duration_ms = ?,
                    finished_at = ?,
                    error_message = NULL
                WHERE batch_id = ?
                """,
                (
                    rows_staged,
                    rows_loaded,
                    rows_quarantined,
                    rows_dup_skipped,
                    n_events,
                    n_exc,
                    leak_paisa,
                    elapsed_ms,
                    finished_at,
                    batch_id,
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO etl_watermarks (pipeline_name, last_batch_id, watermark_cutoff, updated_at)
                VALUES ('default', ?, ?, ?)
                """,
                (batch_id, effective_cutoff, finished_at),
            )
            conn.execute(
                """
                INSERT INTO etl_batch_controls (batch_id, control_id, count, exposure_paisa)
                SELECT ?, control_id, COUNT(*), SUM(exposure_paisa)
                FROM exceptions_snapshot
                GROUP BY control_id
                """,
                (batch_id,),
            )
            conn.commit()
            return {
                "status": "applied",
                "batch_id": batch_id,
                "cutoff": effective_cutoff,
                "input_sha256": input_hash,
                "rows_staged": rows_staged,
                "rows_loaded": rows_loaded,
                "rows_quarantined": rows_quarantined,
                "rows_duplicate_skipped": rows_dup_skipped,
                "events_total": n_events,
                "exceptions_total": n_exc,
                "leakage_paisa": leak_paisa,
                "processing_duration_ms": elapsed_ms,
            }
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


def replay_from_sqlite(
    source_db: Path,
    target_db: Path,
    cutoffs: list[str] | None = None,
) -> dict[str, Any]:
    """Replay cutoff batches from an immutable SQLite source through the ETL pipeline."""
    cutoffs = cutoffs or ["2026-10-01", "2026-11-01", "2026-12-01", "2026-12-15"]
    init_etl_db(target_db, "2026-09-01 00:00:00")

    date_cols = {
        "events": ("event_ts", True),
        "invoices": ("invoice_date", False),
        "payments": ("payment_date", False),
        "commissions": ("posting_date", False),
        "settlements": ("settlement_date", False),
    }

    with connect(source_db) as s:
        # Load static reference dimensions in first setup or batch 0
        ref_tables = {}
        for ref in ("tariffs", "customers", "partners"):
            ref_tables[ref] = [dict(r) for r in s.execute(f"SELECT * FROM {ref} ORDER BY 1").fetchall()]

        results = []
        prev_cutoff = "2026-09-01 00:00:00"
        for idx, c_date in enumerate(cutoffs):
            end_ts = f"{c_date} 00:00:00"
            batch_tables: dict[str, list[dict[str, Any]]] = dict(ref_tables) if idx == 0 else {}
            for tbl, (col, is_ts) in date_cols.items():
                lo = prev_cutoff if is_ts else prev_cutoff[:10]
                hi = end_ts if is_ts else end_ts[:10]
                rows = s.execute(
                    f"SELECT * FROM {tbl} WHERE {col} >= ? AND {col} < ? ORDER BY 1",
                    (lo, hi),
                ).fetchall()
                batch_tables[tbl] = [dict(r) for r in rows]
            res = ingest_batch(target_db, f"etl-{c_date}", end_ts, batch_tables)
            results.append(res)
            prev_cutoff = end_ts

        # Verify rowwise equivalence against original snapshot
        with connect(target_db) as t:
            t.execute("ATTACH DATABASE ? AS original", (str(Path(source_db).resolve()),))
            for tgt_tbl, orig_tbl in [
                ("reconciliation_snapshot", "reconciliation_snapshot"),
                ("exceptions_snapshot", "exceptions_snapshot"),
            ]:
                d1 = t.execute(f"SELECT COUNT(*) FROM (SELECT * FROM {tgt_tbl} EXCEPT SELECT * FROM original.{orig_tbl})").fetchone()[0]
                d2 = t.execute(f"SELECT COUNT(*) FROM (SELECT * FROM original.{orig_tbl} EXCEPT SELECT * FROM {tgt_tbl})").fetchone()[0]
                if d1 != 0 or d2 != 0:
                    raise ETLError(f"Rowwise parity failed for {tgt_tbl}: d1={d1}, d2={d2}")

    return {"status": "PASS", "batches": results, "final_rowwise_equivalence": True}


def get_etl_status(db_path: Path) -> dict[str, Any]:
    """Return ETL health, watermark, run history, and quarantine summary."""
    db_path = Path(db_path)
    if not db_path.exists():
        return {"status": "missing_db", "initialized": False, "runs": []}
    with connect(db_path) as c:
        has_etl = (
            c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='etl_batches'").fetchone()
            is not None
        )
        if not has_etl:
            return {"status": "v2_snapshot_only", "initialized": False, "runs": []}
        wm = c.execute("SELECT * FROM etl_watermarks WHERE pipeline_name='default'").fetchone()
        runs = [dict(r) for r in c.execute("SELECT * FROM etl_batches ORDER BY started_at DESC, batch_id DESC LIMIT 50").fetchall()]
        quarantine_summary = [
            dict(r)
            for r in c.execute(
                "SELECT table_name, reason_code, COUNT(*) AS count FROM etl_quarantine GROUP BY table_name, reason_code ORDER BY count DESC"
            ).fetchall()
        ]
        alerts = [
            dict(r)
            for r in c.execute("SELECT * FROM etl_quality_alerts ORDER BY alert_id DESC LIMIT 20").fetchall()
        ]
        return {
            "status": "ok",
            "initialized": True,
            "watermark": dict(wm) if wm else None,
            "runs": runs,
            "quarantine_summary": quarantine_summary,
            "alerts": alerts,
        }
