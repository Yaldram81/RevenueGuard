# Phase 00 | Baseline and Repository Audit

- **Status:** **PASS** (with documented native/optional tool blockers for future phases: SQL Server, ODBC Driver 18, Power BI Desktop, Docker, Playwright)
- **Branch:** `phase-00-baseline` (base tag: `v2.0-baseline` on `main`)
- **Date (UTC):** 2026-12-15

## Scope & Plan
1. Inspect all existing docs, source modules, SQL scripts, BI kit, and tests before editing.
2. Audit the local Windows environment, installed Python/Node/Git runtimes, and native enterprise tooling availability.
3. Verify `release_manifest.json` (97 entries) and `outputs/manifest.json` (13 entries) checksums.
4. Initialize a local Git repository (no remote push), configure `.gitignore` and `.env.example` without secrets, and tag `v2.0-baseline`.
5. Run baseline `pytest`, reproduce the 100,000-event seed-42 pipeline + `build_dashboard.py` + `enterprise.{model_lab,replay,workbook}` in an isolated directory (`tmp_repro_p00`) while preserving `static/dashboard.html` and `outputs/`.
6. Compare row-level SQLite tables, exact integer paisa totals, ML outputs, and workbook caches; produce Phase 00 documentation and evidence artifacts.

## Assumptions
- Active `python` (`3.14.3`) is the existing pre-configured dependency environment on this workstation; no OS-wide packages were installed.
- `outputs/assurance.sqlite` and `outputs/replay/replay.sqlite` remain on disk for v2 tests to pass while ignored by `.gitignore` to keep binary databases out of git history.

## Test & Verification Evidence
| Check | Command | Exit / Result | Evidence Path |
|---|---|---|---|
| Release manifest check | `release_manifest.json` SHA-256 verification | `96/97` exact match (only `.gitignore` intentionally updated) | [baseline.md](file:///F:/RevenueGuard_v3/docs/implementation/baseline.md) |
| Outputs manifest check | `outputs/manifest.json` SHA-256 verification | `13/13` exact match | [golden_fixture.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/golden_fixture.json) |
| Baseline pytest | `python -m pytest -v --durations=0` | Exit `0`, **12 passed in 8.29s** | [pytest_baseline.txt](file:///F:/RevenueGuard_v3/docs/evidence/baseline/pytest_baseline.txt) |
| Pipeline reproduction | `python run_pipeline.py --events 100000 --seed 42 --output tmp_repro_p00` | Exit `0` (11.99s); row-for-row match across all 11 core SQLite tables & `cases` core cols; `100,000` events, `8,304` exceptions (`8,103` distinct events), `3,798,080,640` expected paisa, `46,681,583` leakage paisa | [reproduction_diff.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/reproduction_diff.json) |
| Dashboard builder | `python build_dashboard.py --output tmp_repro_p00` | Exit `0` (1.25s); payload matches; `static/dashboard.html` SHA-256 preserved (`8c991f8b...`) | [reproduction_diff.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/reproduction_diff.json) |
| v2 generators | `enterprise.model_lab.main`, `enterprise.replay.main`, `enterprise.workbook.write` on `tmp_repro_p00` | Exit `0` (25.46s); `replay` exact match; `HistGradientBoostingClassifier` differs slightly on `sklearn 1.9.1` vs `1.8.0`; `openpyxl` output lacks Excel cached values | [reproduction_diff.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/reproduction_diff.json) |
| Analyst SQL queries | 5 queries in `sql/analyst_queries.sql` against RO `outputs/assurance.sqlite` | Exit `0`; returned `56`, `105`, `70`, `3`, `16` rows | [baseline.md](file:///F:/RevenueGuard_v3/docs/implementation/baseline.md) |
| Browser smoke tests | `tests/browser_qa.py`, `tests/browser_enterprise.py` | **NOT RUN** — `playwright` Python module not installed | [environment_audit.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/environment_audit.json) |

## Blockers for Subsequent Phases
- **Phase 01 (SQL Server):** No local SQL Server instance, no `sqlcmd`, no ODBC Driver 18, no `pyodbc`, no Docker.
- **Phase 02 (Power BI):** Power BI Desktop is not installed on Windows.
- **Browser E2E:** `playwright` Python package is not installed in the active environment (Chrome/Edge binaries are present).

## Phase 00 Gate Verification
- [x] Original source snapshot (`outputs/`, `static/dashboard.html`, `bi/`, code) unchanged
- [x] Baseline tests executed (`12 passed in 8.29s`)
- [x] Golden values accounted for (`100,000` events; `8,304` exceptions; `8,103` distinct events; `3,798,080,640` expected paisa; `46,681,583` leakage paisa)
- [x] Blockers, environment mismatches (`sklearn 1.9.1` vs `1.8.0`), and test dependencies documented
