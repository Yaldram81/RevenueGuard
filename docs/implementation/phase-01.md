# Phase 01 | Live SQL Server and Reconciliation Parity

- **Status:** **BLOCKED / NOT RUN (live SQL Server)** — code, versioned migrations, row-level parity suite, edge-case tests, and disposable DB integration harness are implemented and unit-tested; live SQL Server execution awaits local installation of SQL Server + ODBC Driver 18 + `pyodbc`.
- **Branch:** `phase-01-sqlserver-parity` (branched from `phase-00-baseline`)
- **Date (UTC):** 2026-12-15

## Scope & Plan
1. Harden `sqlserver/schema.sql` and introduce versioned, checksum-tracked migrations in `sqlserver/migrations/` (`001_initial_schema.sql`, `002_v3_views_and_reporting.sql`, `003_reporting_indexes.sql`).
2. Preserve exact v2 reference views (`dbo.reconciliation_snapshot_reference`, `dbo.control_exceptions_reference`) while adding separate v3 views (`dbo.reconciliation_v3`, `dbo.control_exceptions_v3`, and SQLite mirror `sql/controls_v3.sql`) that avoid silent inner-join drops on missing tariffs (`RA00`) and enforce strict point-in-time cutoff filtering.
3. Replace runtime `assert` parity checks in `sqlserver/migrate.py` with explicit exceptions (`UnsafeTargetDatabaseError`, `NonEmptyDatabaseError`, `MigrationChecksumError`, `ParityVerificationError`), typed `datetime`/`date`/`int` conversion, batched inserts, transactional rollback, TLS verification for non-local hosts, and secret-redacted logging.
4. Implement row-level bidirectional parity verification (`sqlserver/parity.py`) generating `docs/evidence/sqlserver_parity.json` plus parameterized reporting benchmarks & XML query plan capture (`dbo.usp_AssuranceExposure`, `dbo.usp_ControlDetail`).
5. Add unit/edge-case tests (`tests/test_sqlserver_parity.py`) and disposable-database live integration tests (`tests/test_sqlserver_integration.py`).

## Assumptions & Semantic Notes
- `dbo.config` enforces a singleton row (`config_id = 1`) via PK + `CHECK (config_id = 1)` while preserving column name `cutoff` for full compatibility with `sql/sql_server_reference.sql`.
- Local `TrustServerCertificate=yes` is permitted only when `Server` targets localhost/loopback; non-local connections must use verified TLS.
- Golden v2 parity tests (`reconciliation_snapshot_reference` / `control_exceptions_reference`) stay strictly identical to v2 SQLite semantics; missing-tariff (`RA00`) and post-cutoff filtering live in versioned `v3` views.

## Test & Verification Evidence
- `python -m pytest -v` ([phase01_unit_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase01_unit_tests.txt)): Exit `0` — **19 passed, 1 skipped in 8.84s** (12 baseline tests + 7 Phase 01 unit/parity/edge-case tests passed; `tests/test_sqlserver_integration.py` skipped cleanly because `pyodbc` and `RG_SQLSERVER_ADMIN_CONNECTION` are not yet available).
- `python -O -m pytest tests/test_sqlserver_parity.py -q`: Exit `0` — **7 passed in 6.63s** (confirms explicit exceptions replace runtime `assert` statements).
- Live SQL Server integration (`tests/test_sqlserver_integration.py`, `python -m sqlserver.migrate --parity-out docs/evidence/sqlserver_parity.json --plans-out docs/evidence/sqlserver_query_plans.json`): **NOT RUN / BLOCKED** until SQL Server + ODBC Driver 18 + `pyodbc` installation finishes.

## Phase 01 Gate Checklist
- [x] Explicit exceptions instead of `assert`, typed conversions, batch load, rollback, singleton config, versioned migrations, TLS & secret sanitization implemented
- [x] Row-level bidirectional parity diff engine & SQL edge-case tests passing locally
- [ ] Real SQL Server execution on 100,000 rows & all 8 controls matching row-for-row (`docs/evidence/sqlserver_parity.json`) — **BLOCKED (awaiting SQL Server + ODBC Driver 18 + pyodbc)**
- [ ] Query plans & measured reporting times captured from live SQL Server (`docs/evidence/sqlserver_query_plans.json`) — **BLOCKED**
