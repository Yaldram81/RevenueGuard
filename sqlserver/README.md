# SQL Server Migration & Parity Kit

> **Execution status:** Hardened migration, parity verification, and disposable integration suite implemented. Live SQL Server execution awaits local SQL Server Developer/Express + ODBC Driver 18 + `pyodbc`.

## 1. Prerequisites (Windows)
1. **SQL Server 2022 Developer or Express** (local instance, e.g., `localhost` or `localhost\SQLEXPRESS`).
2. **Microsoft ODBC Driver 18 for SQL Server** (`Get-OdbcDriver -Name "*ODBC Driver 18*"` in PowerShell).
3. **Python driver:** `python -m pip install pyodbc`

## 2. Provisioning & Least-Privilege Access
1. Run [provisioning.sql](file:///F:/RevenueGuard_v3/sqlserver/provisioning.sql) as an administrator to create an empty dedicated database `RevenueGuard_Dev` and least-privilege user `rg_reader` (no `sysadmin` or `db_owner` for runtime reporting).
2. Set environment variables (never commit credentials):
   ```powershell
   $env:RG_SQLSERVER_CONNECTION = "Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=RevenueGuard_Dev;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
   ```
   - **TLS policy:** `TrustServerCertificate=yes` is permitted **only** for local dev (`localhost` / `127.0.0.1` / `.` / `(local)`). Non-local connections must verify server certificates (`Encrypt=yes` without `TrustServerCertificate=yes`).

## 3. Running Migration & Parity Verification
```powershell
python -m sqlserver.migrate `
  --source outputs/assurance.sqlite `
  --parity-out docs/evidence/sqlserver_parity.json `
  --plans-out docs/evidence/sqlserver_query_plans.json
```
What `sqlserver/migrate.py` enforces:
- Rejects system databases (`master`, `model`, `msdb`, `tempdb`, `distribution`) with `UnsafeTargetDatabaseError`.
- Rejects unmanaged non-empty databases with `NonEmptyDatabaseError`.
- Applies versioned migrations in `sqlserver/migrations/` (`001_initial_schema.sql`, `002_v3_views_and_reporting.sql`, `003_reporting_indexes.sql`) tracked in `dbo.schema_migrations` with SHA-256 checksum verification (`--migrate-only` supports safe re-runs).
- Performs typed batch loading (`datetime`, `date`, `int` -> `BIGINT`/`datetime2(0)`/`date`).
- Runs row-level bidirectional parity (`sqlserver/parity.py`) across all 9 source tables, 100,000 `reconciliation_snapshot` rows, and all 8,304 `(event_id, control_id, family, exposure_paisa)` exception tuples.
- Benchmarks `dbo.usp_AssuranceExposure` and `dbo.usp_ControlDetail` and captures XML query plans.
- Automatically executes `ROLLBACK` if any step or parity assertion fails (using explicit exceptions, never `assert`).

## 4. Disposable Integration Tests & Rollback
```powershell
$env:RG_SQLSERVER_ADMIN_CONNECTION = "Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=master;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
python -m pytest -m sqlserver -v
```
To drop and recreate a local dev database cleanly during manual testing:
```sql
USE master;
ALTER DATABASE [RevenueGuard_Dev] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
DROP DATABASE [RevenueGuard_Dev];
```
