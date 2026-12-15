# RevenueGuard AI — Enterprise Reporting & Refresh Runbook

> **Exclusions:** SSRS, SSIS, and Oracle were **not executed** in this environment (no licensed SSRS/SSIS/Oracle server provisioned). All scheduled reporting packs are delivered via reproducible Python/SQLite/T-SQL procedures and portable CSV/XLSX/Power BI assets.

## 1. Scheduled Local Report Pack Generation (Idempotent)
```powershell
python -m revenueguard.reporting --db outputs/assurance.sqlite --out reports_out --cadence daily
python -m revenueguard.reporting --db outputs/assurance.sqlite --out reports_out --cadence weekly --region Islamabad
```
- Outputs per run (`<cadence>_<run_key>/`):
  - `control_exposure_summary.csv` (aggregate per control/family)
  - `exception_export.csv` (row-level drill-through, CSV formula-injection neutralized)
  - `case_aging_sla.csv` (case backlog by category/status/severity)
  - `RevenueGuard_Report_Pack.xlsx` (formula-driven Excel pack)
  - `report_manifest.json` (parameters, cutoff, SHA-256 hashes, aggregate-vs-detail cross-check)
- Structured run history is appended to `reports_out/report_run_log.jsonl`. Re-running the same `(cadence, cutoff, filters)` returns `already_generated` with zero duplicate writes unless `--force` is passed.

## 2. Windows Task Scheduler Example
- Action: `powershell.exe -NoProfile -Command "cd <REPO_ROOT>; python -m revenueguard.reporting --db outputs/assurance.sqlite --out reports_out --cadence daily"`
- Keep paths relative or parameterized via environment variables (`RG_OUTPUT`); never commit absolute paths or credentials.

## 3. SQL Server & Power BI Refresh Portability
- T-SQL procedures in `sqlserver/reporting.sql`: `dbo.usp_AssuranceExposure`, `dbo.usp_ControlDetail`, and `dbo.usp_AssuranceExposureFiltered` (`@StartDate`, `@EndDate`, `@Region`, `@Product`, `@Channel`, `@ControlId`).
- Power BI CSV fallback (`bi/queries/*.pq`) uses a `DataFolder` parameter; SQL Server path (`bi/queries_sqlserver/*.pq`) uses `SqlServerHost` and `SqlServerDatabase` parameters.
- All outputs are MIT/open-format CSV/XLSX/JSON with no proprietary connector licensing required for local demo use.
