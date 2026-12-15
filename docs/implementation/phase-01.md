# Phase 01 | Live SQL Server and Reconciliation Parity

- **Status:** **PASS (Verified Live on Microsoft SQL Server 2025 RTM `17.0.1000.7` X64 via ODBC Driver 18)**
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. Hardened `sqlserver/schema.sql` and versioned migrations in `sqlserver/migrations/` (`001_initial_schema.sql`, `002_v3_views_and_reporting.sql`, `003_reporting_indexes.sql`) with singleton `dbo.config` (`config_id = 1`), `dbo.schema_migrations` checksum tracking, `BIGINT` integer paisa, and covering indexes.
2. Preserved exact v2 reference views (`dbo.reconciliation_snapshot_reference`, `dbo.control_exceptions_reference`) while adding versioned v3 views (`dbo.reconciliation_v3`, `dbo.control_exceptions_v3`, SQLite mirror `sql/controls_v3.sql`) with `OUTER APPLY` missing-tariff detection (`RA00`) and `< cutoff` filtering.
3. Replaced runtime `assert` parity checks with explicit exceptions (`UnsafeTargetDatabaseError`, `NonEmptyDatabaseError`, `MigrationChecksumError`, `ParityVerificationError`), typed `datetime`/`date`/`int` batch loading, transactional rollback, TLS policy validation, and secret-redacted logging.
4. Added bidirectional row-level parity verification (`sqlserver/parity.py`), parameterized T-SQL reporting procedures (`dbo.usp_AssuranceExposure`, `dbo.usp_ControlDetail`, `dbo.usp_AssuranceExposureFiltered`), XML query-plan capture, and disposable database integration tests (`tests/test_sqlserver_integration.py`).

## Live SQL Server Verification Evidence
- **Engine:** `Microsoft SQL Server 2025 (RTM) - 17.0.1000.7 (X64)` on `localhost`, `ODBC Driver 18 for SQL Server (64-bit)`, Windows Integrated Authentication (`Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;` — local-dev-only certificate exception).
- **Live migration & row-level parity (`python -m sqlserver.migrate --source outputs/assurance.sqlite --parity-out docs/evidence/sqlserver_parity.json --plans-out docs/evidence/sqlserver_query_plans.json`):**
  - Exit `0` — **PASS** ([sqlserver_parity.json](file:///F:/RevenueGuard_v3/docs/evidence/sqlserver_parity.json))
  - Loaded: `config` (`1`), `tariffs` (`8`), `customers` (`14,285`), `partners` (`150`), `events` (`100,000`), `invoices` (`99,815`), `payments` (`94,887`), `commissions` (`32,258`), `settlements` (`30,928`).
  - Bidirectional row-level parity: **`100,000` reconciliation rows** (`0` missing, `0` extra, `0` field mismatches) and **`8,304` exception tuples** (`0` missing, `0` extra) across all 8 controls (`RA01`–`RA08`), `3,798,080,640` expected paisa, `46,681,583` revenue leakage paisa.
  - Reporting stored procedures & captured XML query plans ([sqlserver_query_plans.json](file:///F:/RevenueGuard_v3/docs/evidence/sqlserver_query_plans.json)):
    - `dbo.usp_AssuranceExposure` (full): `8` rows, `1704.26 ms`, `669,020` bytes XML plan
    - `dbo.usp_AssuranceExposure` (`Islamabad`): `8` rows, `562.56 ms`, `494,844` bytes XML plan
    - `dbo.usp_ControlDetail` (`RA01`, Top 25): `25` rows, `465.58 ms`, `266,414` bytes XML plan
- **Disposable live database integration test (`python -m pytest tests/test_sqlserver_integration.py -v`):**
  - Exit `0` — **1 passed in 43.80s** ([phase01_sqlserver_live_test.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase01_sqlserver_live_test.txt)): proved `master` rejection, full 100k golden parity, non-empty reload rejection, `--migrate-only` idempotent re-run, and clean disposable DB drop.
- **Unit & `-O` tests (`tests/test_sqlserver_parity.py`):** **7 passed** (both standard and `python -O`).

## Phase 01 Gate Checklist
- [x] Real SQL Server execution on `100,000` rows & all 8 original controls matching row-for-row (`0` diffs)
- [x] Golden KPIs match (`3,798,080,640` expected paisa, `46,681,583` leakage paisa)
- [x] System (`master`) and non-empty database rejected; rollback proven
- [x] `docs/evidence/sqlserver_parity.json`, query plans, and secret-free logs delivered
