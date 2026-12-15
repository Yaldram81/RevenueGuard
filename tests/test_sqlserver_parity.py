"""Unit, parity-engine, rollback, security, and SQL reconciliation edge-case tests for Phase 01."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import sqlite3
import sys
import types
import pytest

from revenueguard.database import SCHEMA, connect
from sqlserver import migrate
from sqlserver.parity import (
    MigrationChecksumError,
    NonEmptyDatabaseError,
    ParityVerificationError,
    UnsafeTargetDatabaseError,
    run_parity_suite,
    sanitize_connection_string,
    validate_tls_policy,
)

ROOT = Path(__file__).resolve().parents[1]


class _FakeCursor:
    """In-memory fake pyodbc cursor for unit testing migration guards and parity errors."""

    def __init__(self, db_name: str = "RevenueGuard_Dev", user_tables: list[str] | None = None):
        self.db_name = db_name
        self.user_tables = list(user_tables or [])
        self.fast_executemany = False
        self.executed: list[str] = []
        self._result: list[tuple] = []

    def execute(self, sql: str, params=()):
        self.executed.append(sql)
        s = sql.strip()
        if s == "SELECT DB_NAME()":
            self._result = [(self.db_name,)]
        elif "FROM sys.tables WHERE is_ms_shipped = 0" in s:
            self._result = [(t,) for t in self.user_tables]
        elif "FROM sys.tables WHERE name = 'schema_migrations'" in s:
            self._result = [(1,)] if "schema_migrations" in self.user_tables else []
        elif "FROM dbo.schema_migrations" in s:
            self._result = []
        else:
            self._result = []
        return self

    def executemany(self, sql: str, seq):
        self.executed.append(f"MANY:{sql}({len(seq)})")

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return list(self._result)


class _FakeConn:
    def __init__(self, cursor: _FakeCursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def _make_sqlite_fixture(path: Path) -> sqlite3.Connection:
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.executescript((ROOT / "sql" / "controls.sql").read_text(encoding="utf-8"))
    conn.executescript((ROOT / "sql" / "controls_v3.sql").read_text(encoding="utf-8"))
    return conn


def test_secret_sanitization_and_tls_policy():
    cs = "Driver={ODBC Driver 18 for SQL Server};Server=db.example.com;Database=rg;UID=app;Pwd=SuperSecret123!;Encrypt=yes;"
    redacted = sanitize_connection_string(cs)
    assert "SuperSecret123!" not in redacted
    assert "Pwd=***" in redacted

    with pytest.raises(UnsafeTargetDatabaseError):
        validate_tls_policy("Server=prod-sql.internal;Database=rg;Encrypt=no;")
    with pytest.raises(UnsafeTargetDatabaseError):
        validate_tls_policy("Server=prod-sql.internal;Database=rg;Encrypt=yes;TrustServerCertificate=yes;")

    local_tls = validate_tls_policy(
        "Server=localhost;Database=RevenueGuard_Dev;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
    )
    assert local_tls["local_server"] is True
    assert local_tls["local_cert_exception"] is True


def test_rejects_system_and_nonempty_databases():
    for sys_db in ("master", "model", "msdb", "tempdb"):
        with pytest.raises(UnsafeTargetDatabaseError):
            migrate.check_target_database(_FakeCursor(db_name=sys_db))

    with pytest.raises(NonEmptyDatabaseError):
        migrate.check_target_database(_FakeCursor(db_name="AppDB", user_tables=["some_existing_table"]))

    # Unmanaged non-empty database still rejected even with allow_rerun=True
    with pytest.raises(NonEmptyDatabaseError):
        migrate.check_target_database(
            _FakeCursor(db_name="AppDB", user_tables=["some_existing_table"]), allow_rerun=True
        )

    # Managed RevenueGuard DB with schema_migrations allowed when allow_rerun=True
    db_name, tables = migrate.check_target_database(
        _FakeCursor(db_name="RevenueGuard_Dev", user_tables=["schema_migrations", "events"]),
        allow_rerun=True,
    )
    assert db_name == "RevenueGuard_Dev"
    assert "schema_migrations" in tables


def test_versioned_migration_idempotence_and_checksum_guard(tmp_path):
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    m1 = mig_dir / "001_init.sql"
    m1.write_text("-- First migration\nCREATE TABLE dbo.x(id int);\nGO\n", encoding="utf-8")

    class _RegCursor(_FakeCursor):
        def __init__(self):
            super().__init__(db_name="rg", user_tables=[])
            self.applied: dict[str, str] = {}

        def execute(self, sql: str, params=()):
            s = sql.strip()
            if "FROM sys.tables WHERE name = 'schema_migrations'" in s:
                self._result = [(1,)] if self.applied else []
                return self
            if "SELECT migration_id, checksum FROM dbo.schema_migrations" in s:
                self._result = list(self.applied.items())
                return self
            if s.startswith("INSERT INTO dbo.schema_migrations"):
                self.applied[params[0]] = params[2]
                self._result = []
                return self
            return super().execute(sql, params)

    cur = _RegCursor()
    first = migrate.apply_migrations(cur, mig_dir)
    assert first[0]["status"] == "applied"

    second = migrate.apply_migrations(cur, mig_dir)
    assert second[0]["status"] == "already_applied"

    # Mutate file after application -> checksum mismatch error
    m1.write_text("-- Altered migration\nCREATE TABLE dbo.x(id bigint);\nGO\n", encoding="utf-8")
    with pytest.raises(MigrationChecksumError):
        migrate.apply_migrations(cur, mig_dir)


def test_typed_conversion_and_rollback_on_parity_failure(tmp_path, monkeypatch):
    # Verify typed date/datetime/int conversion
    rows = [("T1", "Voice", "2026-09-01", "250", "400")]
    converted = migrate.convert_rows(
        "tariffs", ["tariff_id", "product", "effective_date", "unit_price_paisa", "commission_bps"], rows
    )
    assert isinstance(converted[0][2], date)
    assert isinstance(converted[0][3], int)
    dt_rows = [("2026-12-15 00:00:00",)]
    assert isinstance(migrate.convert_rows("config", ["cutoff"], dt_rows)[0][0], datetime)

    # Verify rollback on parity mismatch (even if pyodbc fails mid-flight)
    src = tmp_path / "src.sqlite"
    with _make_sqlite_fixture(src) as c:
        c.execute("INSERT INTO config VALUES ('2026-12-15 00:00:00')")
        c.execute("CREATE TABLE reconciliation_snapshot AS SELECT * FROM reconciled")
        c.execute("CREATE TABLE exceptions_snapshot AS SELECT * FROM control_exceptions")

    cur = _FakeCursor(db_name="RevenueGuard_Dev", user_tables=[])
    fake_conn = _FakeConn(cur)
    fake_pyodbc = types.SimpleNamespace(connect=lambda cs, autocommit=False: fake_conn)
    monkeypatch.setitem(sys.modules, "pyodbc", fake_pyodbc)
    monkeypatch.setattr(migrate, "apply_migrations", lambda cursor: [])
    monkeypatch.setattr(migrate, "apply_reference_and_reporting", lambda cursor: None)
    monkeypatch.setattr(migrate, "load_source_tables", lambda s, c, batch_size=5000: {"events": 0})
    monkeypatch.setattr(
        migrate,
        "run_parity_suite",
        lambda s, c, metadata=None: (_ for _ in ()).throw(ParityVerificationError("mismatch")),
    )

    with pytest.raises(ParityVerificationError):
        migrate.main(
            source=src,
            connection_string="Server=localhost;Database=RevenueGuard_Dev;Trusted_Connection=yes;",
        )
    assert fake_conn.rolled_back is True
    assert fake_conn.committed is False
    assert fake_conn.closed is True


def test_parity_suite_rowwise_diff_both_directions(tmp_path):
    """Test row-level parity suite against an independent SQLite mirror acting as target."""
    src_path = tmp_path / "src.sqlite"
    tgt_path = tmp_path / "tgt.sqlite"
    for p in (src_path, tgt_path):
        with _make_sqlite_fixture(p) as c:
            c.execute("INSERT INTO config VALUES ('2026-12-15 00:00:00')")
            c.execute("INSERT INTO tariffs VALUES ('V-1','Voice','2026-09-01',250,400)")
            c.execute("INSERT INTO customers VALUES (1,'Lahore','2026-01-01')")
            c.execute("INSERT INTO partners VALUES (10,'Lahore')")
            c.execute("INSERT INTO events VALUES (1,'2026-10-01 12:00:00',1,'Voice','Retail','Lahore',10,10,0,0)")
            c.execute("INSERT INTO invoices VALUES (1,1,'2026-10-01','2026-10-08',2000)")
            c.execute("INSERT INTO payments VALUES (1,1,'2026-10-02',2000)")
            c.execute("INSERT INTO commissions VALUES (1,1,10,'2026-10-01',100)")
            c.execute("INSERT INTO settlements VALUES (1,1,10,'2026-10-04',2500,2500)")
            c.execute("CREATE TABLE reconciliation_snapshot AS SELECT * FROM reconciled")
            c.execute("CREATE TABLE exceptions_snapshot AS SELECT * FROM control_exceptions")

    class _SqliteTargetAdapter:
        def __init__(self, conn: sqlite3.Connection):
            self.conn = conn
            self._rows: list[tuple] = []

        def execute(self, sql: str, params=()):
            q = (
                sql.replace("dbo.reconciliation_snapshot_reference", "reconciliation_snapshot")
                .replace("dbo.control_exceptions_reference", "exceptions_snapshot")
                .replace("dbo.", "")
                .replace("COUNT_BIG(", "COUNT(")
                .replace("AS bigint)", "AS INTEGER)")
            )
            self._rows = [tuple(r) for r in self.conn.execute(q, params).fetchall()]
            return self

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return list(self._rows)

    with sqlite3.connect(src_path) as sc, sqlite3.connect(tgt_path) as tc:
        report = run_parity_suite(sc, _SqliteTargetAdapter(tc))
        assert report["status"] == "PASS"
        assert report["exceptions"]["missing_in_sqlserver_count"] == 0
        assert report["exceptions"]["extra_in_sqlserver_count"] == 0

        # Mutate 1 paisa in target exception -> raises ParityVerificationError
        tc.execute("UPDATE exceptions_snapshot SET exposure_paisa = exposure_paisa + 1 WHERE event_id = 1")
        with pytest.raises(ParityVerificationError):
            run_parity_suite(sc, _SqliteTargetAdapter(tc))


def test_reconciliation_v3_edge_cases(tmp_path):
    """Verify no fan-out, cutoff exclusion, tariff boundary, missing tariff, overdue, rounding, duplicates."""
    db_path = tmp_path / "edge.sqlite"
    with _make_sqlite_fixture(db_path) as c:
        c.execute("INSERT INTO config VALUES ('2026-12-15 00:00:00')")
        c.execute("INSERT INTO tariffs VALUES ('Voice-1','Voice','2026-09-01',250,400)")
        c.execute("INSERT INTO tariffs VALUES ('Voice-2','Voice','2026-10-20',265,400)")
        c.execute("INSERT INTO tariffs VALUES ('Odd-1','Odd','2026-09-01',125,300)")
        c.execute("INSERT INTO customers VALUES (1,'Karachi','2026-01-01')")
        c.execute("INSERT INTO partners VALUES (1,'Karachi')")

        # Event 1: Tariff boundary BEFORE effective date (2026-10-19 23:59:59 -> Voice-1, expected 2500),
        # plus multiple invoices/payments/commissions (no join fan-out!), duplicate invoice RA04 + duplicate comm RA07
        c.execute("INSERT INTO events VALUES (1,'2026-10-19 23:59:59',1,'Voice','Retail','Karachi',1,10,0,0)")
        c.execute("INSERT INTO invoices VALUES (1,1,'2026-10-19','2026-10-26',2500)")
        c.execute("INSERT INTO invoices VALUES (2,1,'2026-10-19','2026-10-26',2500)")
        c.execute("INSERT INTO payments VALUES (1,1,'2026-10-20',1000)")
        c.execute("INSERT INTO payments VALUES (2,1,'2026-10-21',1500)")
        c.execute("INSERT INTO commissions VALUES (1,1,1,'2026-10-19',100)")
        c.execute("INSERT INTO commissions VALUES (2,1,1,'2026-10-19',100)")

        # Event 2: Exact tariff effective boundary (2026-10-20 00:00:00 -> Voice-2, expected 2650),
        # due_date == cutoff date (2026-12-15 -> NOT overdue), post-cutoff payment (2026-12-15 -> excluded)
        c.execute("INSERT INTO events VALUES (2,'2026-10-20 00:00:00',1,'Voice','App','Karachi',1,10,0,0)")
        c.execute("INSERT INTO invoices VALUES (3,2,'2026-12-08','2026-12-15',2650)")
        c.execute("INSERT INTO payments VALUES (3,3,'2026-12-15',2650)")

        # Event 3: Rounding check (Odd-1: 1*125*300 = 37500 -> +5000//10000 = 4 paisa commission) & overdue due_date 2026-12-14
        c.execute("INSERT INTO events VALUES (3,'2026-12-07 10:00:00',1,'Odd','Retail','Karachi',1,1,0,0)")
        c.execute("INSERT INTO invoices VALUES (4,3,'2026-12-07','2026-12-14',125)")
        c.execute("INSERT INTO commissions VALUES (3,3,1,'2026-12-07',4)")

        # Event 4: Missing tariff (Data has no tariff row; v2 drops it, v3 preserves and emits RA00)
        c.execute("INSERT INTO events VALUES (4,'2026-12-10 10:00:00',1,'Data','App','Karachi',1,5,0,0)")

        # Event 5: Future / post-cutoff event (>= 2026-12-15 00:00:00 -> excluded in v3)
        c.execute("INSERT INTO events VALUES (5,'2026-12-15 00:00:00',1,'Voice','App','Karachi',1,1,0,0)")

        v2_rows = c.execute("SELECT event_id FROM reconciled ORDER BY event_id").fetchall()
        assert [r[0] for r in v2_rows] == [1, 2, 3, 5]  # Event 4 silently dropped in v2

        v3 = {
            r["event_id"]: dict(r)
            for r in c.execute("SELECT * FROM reconciled_v3 ORDER BY event_id").fetchall()
        }
        assert sorted(v3) == [1, 2, 3, 4]  # Event 4 kept; Event 5 post-cutoff excluded

        # Event 1: no fan-out, Voice-1 rate, 2 invoices summed, 2 payments summed, 2 commissions summed
        assert v3[1]["tariff_id"] == "Voice-1"
        assert v3[1]["expected_paisa"] == 2500
        assert v3[1]["billed_paisa"] == 5000
        assert v3[1]["primary_billed_paisa"] == 2500
        assert v3[1]["paid_paisa"] == 2500
        assert v3[1]["commission_paid_paisa"] == 200

        # Event 2: Voice-2 on exact boundary, post-cutoff payment excluded, due_date == cutoff not overdue
        assert v3[2]["tariff_id"] == "Voice-2"
        assert v3[2]["expected_paisa"] == 2650
        assert v3[2]["paid_paisa"] == 0
        assert v3[2]["payment_overdue"] == 0

        # Event 3: half-up commission rounding (4 paisa) + overdue 1 day before cutoff
        assert v3[3]["expected_commission_paisa"] == 4
        assert v3[3]["payment_overdue"] == 1

        # Event 4: missing tariff explicitly flagged
        assert v3[4]["missing_tariff"] == 1
        assert v3[4]["expected_paisa"] is None

        ex_v3 = {
            (r["event_id"], r["control_id"]): r["exposure_paisa"]
            for r in c.execute("SELECT event_id, control_id, exposure_paisa FROM control_exceptions_v3").fetchall()
        }
        assert ex_v3[(1, "RA04")] == 2500
        assert ex_v3[(1, "RA07")] == 100
        assert ex_v3[(3, "RA05")] == 125
        assert ex_v3[(4, "RA00")] == 0
        assert (2, "RA05") not in ex_v3
        assert (3, "RA06") not in ex_v3


def test_tsql_migrations_contain_required_constructs():
    """Verify T-SQL files define singleton config, OUTER APPLY v3 missing-tariff handling, and covering indexes."""
    m1 = (ROOT / "sqlserver" / "migrations" / "001_initial_schema.sql").read_text(encoding="utf-8")
    m2 = (ROOT / "sqlserver" / "migrations" / "002_v3_views_and_reporting.sql").read_text(encoding="utf-8")
    m3 = (ROOT / "sqlserver" / "migrations" / "003_reporting_indexes.sql").read_text(encoding="utf-8")
    rep = (ROOT / "sqlserver" / "reporting.sql").read_text(encoding="utf-8")

    assert "CK_dbo_config_singleton CHECK (config_id = 1)" in m1
    assert "dbo.schema_migrations" in m1
    assert "OUTER APPLY" in m2 and "missing_tariff" in m2 and "'RA00'" in m2
    assert "ix_tariffs_product_eff" in m3 and "ix_events_ts_region_cov" in m3
    assert "dbo.usp_AssuranceExposure" in rep and "dbo.usp_ControlDetail" in rep
