# RevenueGuard AI — Phase 00 Baseline & Environment Audit

**Date (UTC):** 2026-12-15  
**Branch:** `phase-00-baseline` (branched from local tag `v2.0-baseline` on `main`)  
**Golden Snapshot:** Seed `42`, Cutoff `2026-12-15 00:00:00` (exclusive), Currency `PKR` (integer `paisa`)

## 1. Environment Audit

| Component | Detected Status / Version | Notes / Impact |
|---|---|---|
| OS | Windows 11 Pro Education (10.0.26300, 64-bit) | Local host |
| Active Python | `3.14.3` (`C:\Python314\python.exe`) | Packages newer than `requirements.txt` pins |
| Other Python runtimes | `3.13.12`, `3.12.10`, `3.11.9` | Installed, no third-party packages installed |
| Core Python packages | `numpy==2.5.3`, `pandas==3.1.0`, `scikit-learn==1.9.1`, `joblib==1.6.0`, `fastapi==0.135.3`, `uvicorn==0.41.0`, `pydantic==2.12.5`, `pytest==9.0.2`, `httpx==0.28.1`, `openpyxl==3.1.5` | `requirements.txt` pins Python 3.13 era (`numpy==2.3.5`, `pandas==2.2.3`, `scikit-learn==1.8.0`, `fastapi==0.128.2`, etc.) |
| Node.js | `v24.13.1` | Available for future Phase 07 (`web/`) |
| Git | `git version 2.53.0.windows.1` | Initialized locally in Phase 00; no remote configured/pushed |
| Docker | Unavailable (`docker not found`) | Phase 11 Compose verification blocked locally unless installed |
| SQL Server / `sqlcmd` | Unavailable (`sqlcmd not found`; only `MySQL80`, `postgresql-x64-18` services) | Phase 01 live SQL Server parity is **BLOCKED** pending instance provisioning |
| ODBC Driver 18 / `pyodbc` | Unavailable (only legacy `SQL Server` 32/64-bit driver; `pyodbc` not installed) | Required for Phase 01 SQL Server connectivity |
| Power BI Desktop | Unavailable (not found in `Program Files` or `AppxPackage`) | Phase 02 native `.pbip`/`.pbix` verification is **BLOCKED** locally |
| Playwright / Browsers | `playwright` package not installed; Chrome and Edge binaries present on disk | `tests/browser_qa.py` and `tests/browser_enterprise.py` NOT RUN |

Full machine-readable audit: [environment_audit.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/environment_audit.json).

## 2. Integrity Verification of Original v2 Snapshot

- Checked all 97 files in [release_manifest.json](file:///F:/RevenueGuard_v3/release_manifest.json) before and after Phase 00 execution: **96/97 match byte-for-byte**; the only intentional diff is [.gitignore](file:///F:/RevenueGuard_v3/.gitignore) (extended to exclude `.env*`, `*.sqlite`, `*.joblib`, `tmp_repro*/`, and JS build caches).
- Checked all 13 artifacts in [outputs/manifest.json](file:///F:/RevenueGuard_v3/outputs/manifest.json): **13/13 match SHA-256** (`0` mismatches).
- Checked [static/dashboard.html](file:///F:/RevenueGuard_v3/static/dashboard.html): SHA-256 `8c991f8b4c1a3bd0f94b90bd2839b09e960c10ec66aba64bf77c726ab5ac925e` preserved identically before and after reproduction.

## 3. Golden Metric Fixture (`outputs/assurance.sqlite` & `outputs/summary.json`)

Derived directly from the verified baseline snapshot in [golden_fixture.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/golden_fixture.json):

| Metric / Invariant | Exact Baseline Value |
|---|---|
| Source events (`events`) | `100,000` |
| SQL control exceptions (`exceptions_snapshot`) | `8,304` across `8,103` distinct events |
| Expected charges | `3,798,080,640` paisa (`PKR 37,980,806.40`) |
| Billed total / Primary billed | `3,783,138,227` / `3,760,402,494` paisa |
| Potential revenue leakage (`RA01 + RA02`) | `46,681,583` paisa (`PKR 466,815.83`, `1.2291%`) |
| Customer overcharge (`RA03 + RA04`) | `32,103,348` paisa (`1,198` flags) |
| Overdue receivables (`RA05`) | `85,858,865` paisa (`3,528` flags) |
| Commission cost (`RA06 + RA07`) | `1,560,993` paisa (`956` flags) |
| Partner settlement shortfall (`RA08`) | `10,582,886` paisa (`700` flags) |
| Hybrid holdout fraud alerts (`FR01`) | `969` (out of `27,669` test events, `495` positives) |
| Total seeded cases (`cases` & `case_history`) | `9,273` (`8,304 + 969`) |

## 4. Test & Reproduction Results

### 4.1 Automated `pytest` Suite
- Command: `python -m pytest -v --durations=0`
- Result: **12 passed in 8.29s** (exit code `0`). Log: [pytest_baseline.txt](file:///F:/RevenueGuard_v3/docs/evidence/baseline/pytest_baseline.txt).

### 4.2 Isolated Reproduction (`seed=42`, `events=100000` -> `tmp_repro_p00`)
- `python run_pipeline.py --events 100000 --seed 42 --output tmp_repro_p00`: **11.99s** (internal `runtime_seconds: 9.23s`).
- `python build_dashboard.py --output tmp_repro_p00` (with `static/dashboard.html` backed up and restored): **1.25s**. Note: `build_dashboard.py` hardcodes writing to `static/dashboard.html` regardless of `--output`.
- `enterprise.model_lab.main('tmp_repro_p00')`, `enterprise.replay.main('tmp_repro_p00')`, `enterprise.workbook.write('tmp_repro_p00')`: **25.46s** combined.
- **Deterministic financial & v1 parity:** All 11 core SQLite tables (`config`, `tariffs`, `customers`, `partners`, `events`, `invoices`, `payments`, `commissions`, `settlements`, `reconciliation_snapshot`, `exceptions_snapshot`), `cases` core columns, `summary.json` KPIs, `control_verification`, v1 fraud (`Rules`, `Isolation Forest`, `Hybrid` fixed & equal-budget), `enterprise.replay` 4-batch verification, and `dashboard.html` JSON payload matched **100% identically** ([reproduction_diff.json](file:///F:/RevenueGuard_v3/docs/evidence/baseline/reproduction_diff.json)).
- **ML / version differences observed:** In `enterprise.model_lab`, `LogisticRegression` validation AP matched (`0.358874`, diff `0.0`), while `HistGradientBoostingClassifier` differed between original `scikit-learn==1.8.0` (val AP `0.466046`, seed-42 test AP `0.487649`) and local `scikit-learn==1.9.1` (val AP `0.486514`, seed-42 test AP `0.534907`). Both selected `Gradient boosting`.
- **Excel workbook cached values:** `enterprise.workbook.write()` emits Excel formulas without cached calculation values (`data_only=True` reads `None`), whereas `outputs/RevenueGuard_Reconciliation.xlsx` contains pre-evaluated cached values (`0` variance) required by `test_workbook_cached_values`.
- **Analyst SQL (`sql/analyst_queries.sql`):** Executed all 5 queries read-only against `outputs/assurance.sqlite`: returned `56`, `105`, `70`, `3`, and `16` rows cleanly.
- **Browser tests (`tests/browser_qa.py`, `tests/browser_enterprise.py`):** **NOT RUN** (missing `playwright` Python package). Manual command once Playwright + Chromium are available:
  `$env:CHROMIUM_PATH='C:\Program Files\Google\Chrome\Application\chrome.exe'; python tests/browser_qa.py; python tests/browser_enterprise.py` (warning: both overwrite `docs/*.png`).

## 5. Test Audit: Reliance on Bundled Files
1. [tests/test_revenueguard.py](file:///F:/RevenueGuard_v3/tests/test_revenueguard.py) and [tests/test_enterprise.py](file:///F:/RevenueGuard_v3/tests/test_enterprise.py) hardcode `OUT = ROOT / 'outputs'` instead of honoring `RG_OUTPUT` or generating fresh fixtures.
2. `test_workbook_cached_values` depends on pre-cached formula values in `outputs/RevenueGuard_Reconciliation.xlsx` that `openpyxl` alone cannot produce.
3. [tests/browser_qa.py](file:///F:/RevenueGuard_v3/tests/browser_qa.py) and [tests/browser_enterprise.py](file:///F:/RevenueGuard_v3/tests/browser_enterprise.py) default `CHROMIUM_PATH` to `/usr/bin/chromium` (Linux path), overwrite `docs/*.png`, and `browser_enterprise.py` asserts hardcoded `40.7%` from the v2 `model_lab` output.

## 6. Known Gaps & Synthetic Output Distribution Plan
- **Known gaps:**
  1. **SQL Server:** Source-only migration script (`sqlserver/migrate.py`) uses `assert` for parity, skips `cases`/`case_history`/`posting_proposals`/`fraud_scores`, and has never been run against live SQL Server.
  2. **Native BI:** No `.pbip`/`.pbix` built or refreshed in Power BI Desktop.
  3. **Auth & Security:** `serve.py` has no authentication, sessions, CSRF tokens, or RBAC; relies on `X-RG-Local: 1` header and self-reported `actor`/`maker`/`checker` strings.
  4. **Control & ETL scope:** Missing tariff handling uses `JOIN` (could drop events without fallback/quarantine if a tariff were absent); `replay.py` has no staging/quarantine/late-arrival correction ledger.
  5. **ML & Simulator:** Single synthetic generator; `model_lab` sensitive to `scikit-learn` minor version (`1.8.0` vs `1.9.1`).
  6. **Browser tests:** `browser_enterprise.py` bridges requests via `TestClient` rather than testing a live Uvicorn server.
- **Synthetic demo output distribution plan:**
  - `.gitignore` excludes binary runtime databases (`*.sqlite`, `*.db`), `.joblib` models, `.env*` (except `.env.example`), `.venv/`, and temporary reproduction directories (`reproduced/`, `tmp_repro*/`) so large mutable binaries do not bloat git history.
  - Full 100k demo outputs are either regenerated deterministically locally via `run_pipeline.py --events 100000 --seed 42 --output <dir>` (plus `enterprise.model_lab`, `enterprise.replay`, `enterprise.workbook`) or distributed separately as checksum-verified release archive assets (paired with `outputs/manifest.json` SHA-256 verification). Note that `.github/workflows/ci.yml` currently relies on `outputs/assurance.sqlite` being present in the repo; Phase 11 will update CI to generate or fetch fixtures cleanly.
