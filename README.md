<div align="center">

# RevenueGuard AI `v3.0`

### Telecom Revenue Assurance, Financial Control Governance & Risk Analytics Workbench

[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](#quick-start)
[![FastAPI v3](https://img.shields.io/badge/API-FastAPI%20v3-009688?logo=fastapi&logoColor=white)](#security-rbac--governance)
[![Next.js 15](https://img.shields.io/badge/Frontend-Next.js%2015%20App%20Router-0F172A?logo=next.js&logoColor=white)](#enterprise-web-workbench-web)
[![SQL Server 2025](https://img.shields.io/badge/SQL%20Server%202025-Parity%20%2B%20CRUD%20Verified-CC2927)](#dual-database-engine-sqlite--live-sql-server-2025)
[![Power BI Desktop](https://img.shields.io/badge/Power%20BI-.pbip%20%2F%20TMDL%20Verified-F2C811?logo=powerbi&logoColor=black)](#business-intelligence-power-bi-desktop--excel)
[![Tests](https://img.shields.io/badge/Pytest-48%2F48%20Passed-16A34A)](#verification--testing)
[![Secret Scan](https://img.shields.io/badge/Secret%20Scan-0%20Findings-0D9488)](#verification--testing)

*Exact integer-paisa reconciliation · Point-in-time batch ETL · Versioned controls (`RA01`–`RA16`) · Preventive maker-checker gate (`PG01`–`PG06`) · Leak-free hybrid fraud ML · Evidence-grounded AI copilot*

[Overview](#verified-golden-snapshot-seed42--100000-events) · [Architecture](#system-architecture) · [Controls](#assurance-control-catalog--preventive-gate) · [SQL Server 2025](#dual-database-engine-sqlite--live-sql-server-2025) · [ML Governance](#leak-free-fraud--risk-ml-governance) · [Security & RBAC](#security-rbac--governance) · [Workbench UI](#enterprise-web-workbench-web) · [Quick Start](#quick-start) · [Verification](#verification--testing)

</div>

---

> [!IMPORTANT]
> **Independent Synthetic-Data Portfolio Project** — Created by **Tanzeel Ur Rahman**. This repository is **not** a JazzWorld product, does not use real telecom CDRs or customer data, and is not a production-certified financial system. It simulates telecom usage, tariffs, billing, payments, partner commissions, and settlements from `2026-09-01` through `2026-12-14` under a strict single snapshot cutoff (`2026-12-15 00:00:00` exclusive).
>
> **Core Financial Semantics:** All monetary math uses exact integer **paisa** (`100 paisa = PKR 1.00`), converted to `PKR` strictly at display/export boundaries. **Exposure families are non-additive** (never summed into a single grand total). Potential exposure is not confirmed recovery; ML risk scores are human triage signals, never automated customer blocks or confirmed fraud.

---

## Executive Visual Proof (Native Power BI Desktop `.pbip`)

<p align="center">
  <img src="docs/evidence/powerbi_overview.png" alt="RevenueGuard AI Native Power BI Executive Overview" width="100%" />
</p>

<details>
<summary><strong>View Native Power BI Desktop DAX QA Verification Screenshot</strong></summary>
<br />
<p align="center">
  <img src="docs/evidence/powerbi_dax_qa.png" alt="RevenueGuard AI Native Power BI DAX QA Verification" width="100%" />
</p>
</details>

---

## Why RevenueGuard AI v3?

Telecom revenue assurance fails in predictable ways: many-to-many SQL join fan-out silently inflating revenue totals, floating-point drift across millions of micro-transactions, overlapping exposure buckets added into misleading "total loss" headlines, target leakage in fraud benchmarks, and unverified LLM summaries hallucinating rupee figures.

RevenueGuard AI v3 addresses every layer as a cohesive, auditable engineering system:

- **Zero Fan-Out, Exact Integer Accounting:** Every source event maps to exactly one reconciliation row (`100,000` events → `100,000` reconciliation rows). Child ledgers (`invoices`, `payments`, `commissions`, `settlements`) are aggregated prior to joining; tariff lookups resolve deterministically by effective date; missing tariffs are preserved and flagged explicitly (`RA00`) rather than dropped in inner joins.
- **Dual-Engine SQL Parity (SQLite + Live Microsoft SQL Server 2025):** Identical row-level reconciliation results verified live on **Microsoft SQL Server 2025 RTM** via ODBC Driver 18 (`0` row diffs across `100,000` recon rows and `8,304` exceptions), plus full authenticated FastAPI v3 CRUD (`RG_DB_PROVIDER=sqlserver`), `UPDLOCK, HOLDLOCK` concurrency control, and T-SQL `INSTEAD OF UPDATE, DELETE` append-only audit triggers.
- **End-to-End Governance & Preventive Controls:** Authenticated `HttpOnly` sessions, CSRF protection, deny-by-default RBAC (`Viewer`, `Analyst`, `Manager`, `Admin`), optimistic locking (`409` on stale updates), maker-checker separation of duties (`PG01`–`PG06`), and an immutable `simulated_correction_ledger` — never mutating immutable source ledgers.
- **Leak-Free ML + Unseen Attack Resilience:** Strictly causal operational features, chronological Train → Validation → Holdout Test splits, frozen validation thresholds, equal review-budget comparisons, probability calibration (`Brier 0.01281`), PSI drift alerts, and a leak-free unsupervised `IsolationForest` channel that recovers unseen burst-fraud recall (`43.75%` ISO / `31.25%` Hybrid vs `0.0%` supervised-only).
- **Evidence-Grounded Investigation Copilot:** Read-only deterministic evidence retriever paired with a strict numeric and citation verifier, stale-snapshot (`409`) detection, prompt-injection stripping, and graceful fallback when external LLM adapters are unavailable or malformed.

---

## System Architecture

```mermaid
flowchart LR
  subgraph SRC["1. Immutable Source Ledgers"]
    E["events · tariffs · customers · partners"]
    L["invoices · payments · commissions · settlements"]
  end

  subgraph ETL["2. Point-in-Time Data Platform"]
    STG["Staging & Schema Validation<br/>revenueguard/etl.py"]
    Q["Quarantine & Watermarks<br/>Idempotent Batch Replay"]
  end

  subgraph DB["3. Dual Verified Storage Engines"]
    SQLITE["SQLite Demo Engine<br/>Controls RA01–RA16<br/>BEFORE UPDATE/DELETE Triggers"]
    MSSQL["Microsoft SQL Server 2025<br/>Migrations 001–004 · T-SQL Procs<br/>INSTEAD OF Triggers · Row Parity"]
  end

  subgraph INTEL["4. Analytics, ML & Grounded AI"]
    ML["Leak-Free ML Governance<br/>Calibrated LR · HistGB · IsolationForest<br/>PSI Drift & Model Registry"]
    AI["Evidence-Grounded Copilot<br/>Read-Only Tools · Citation Verifier<br/>Prompt-Injection Guard"]
    BI["Native Power BI (.pbip / TMDL)<br/>Formula-Verified Excel Packs<br/>Safe CSV/XLSX Exports"]
  end

  subgraph APP["5. Authenticated Application Layer"]
    API["FastAPI v3 (127.0.0.1:8000)<br/>HttpOnly Sessions · CSRF · RBAC<br/>Maker-Checker · Correction Ledger"]
    WEB["Next.js 15 App Router (web/)<br/>12 Enterprise Views · BFF Proxy<br/>Offline HTML Fallback"]
  end

  E --> STG
  L --> STG
  STG --> Q
  Q --> SQLITE
  Q --> MSSQL
  SQLITE --> API
  MSSQL --> API
  SQLITE --> ML
  SQLITE --> BI
  MSSQL --> BI
  ML --> API
  AI --> API
  API --> WEB
```

---

## Verified Golden Snapshot (`seed=42`, `100,000` Events)

All golden metrics are deterministic, verified row-by-row across SQLite, live SQL Server 2025, FastAPI v3, Excel, and native Power BI Desktop (`2.161.732.0`).

### Top-Level Snapshot Invariants

| Indicator | Verified Value | Exact Paisa / Semantics |
|---|---:|---|
| Rated source events (`events`) | **`100,000`** | `14,285` customers · `150` partners · `2026-09-01` to `2026-12-14` |
| Snapshot cutoff | **`2026-12-15 00:00:00`** | Single exclusive upper bound for all ledgers & maturity checks |
| Expected rated charges | **`PKR 37,980,806.40`** | `3,798,080,640` paisa (effective-dated tariff × units) |
| Primary billed charges | **`PKR 37,604,024.94`** | `3,760,402,494` paisa (earliest invoice per event) |
| Gross billed charges (incl. duplicates) | **`PKR 37,831,382.27`** | `3,783,138,227` paisa |
| Total SQL control exceptions | **`8,304`** | Across **`8,103`** distinct events (`0` false alerts, `0` missed) |
| **Potential revenue leakage (`RA01 + RA02`)** | **`PKR 466,815.83`** | `46,681,583` paisa (**`1.2291%`** of expected charges) |
| **Customer overcharge (`RA03 + RA04`)** | **`PKR 321,033.48`** | `32,103,348` paisa (`1,198` flags · refund/credit liability) |
| **Overdue receivables (`RA05`)** | **`PKR 858,588.65`** | `85,858,865` paisa (`3,528` flags · credit/collections exposure) |
| **Commission cost exposure (`RA06 + RA07`)** | **`PKR 15,609.93`** | `1,560,993` paisa (`956` flags · partner payout leakage) |
| **Partner settlement shortfall (`RA08`)** | **`PKR 105,828.86`** | `10,582,886` paisa (`700` flags · interconnect/partner shortfall) |
| Operational Hybrid fraud holdout alerts | **`969`** | `27,669` holdout test events · `495` planted positives |

> **Non-Additive Exposure Rule:** Never sum `Revenue leakage`, `Customer overcharge`, `Overdue receivable`, `Commission cost`, and `Partner settlement` into one total — they represent distinct accounting directions (lost revenue, customer credit liability, cash-collection delay, partner cost, and settlement shortfall) and can overlap on the same event.

---

## Assurance Control Catalog & Preventive Gate

### Core Golden Controls (`RA01`–`RA08`) — Verified Against Planted Ground Truth

| Control | Name | Financial Family | Planted | Flagged | Precision / Recall | Verified Exposure |
|---|---|---|---:|---:|---:|---:|
| **`RA01`** | Missing mature invoice (`>24h` SLA) | Revenue leakage | `778` | `778` | `100% / 100%` | `PKR 306,852.65` |
| **`RA02`** | Primary invoice underbilling | Revenue leakage | `1,144` | `1,144` | `100% / 100%` | `PKR 159,963.18` |
| **`RA03`** | Primary invoice overbilling | Customer overcharge | `596` | `596` | `100% / 100%` | `PKR 93,676.15` |
| **`RA04`** | Duplicate invoice issuance | Customer overcharge | `602` | `602` | `100% / 100%` | `PKR 227,357.33` |
| **`RA05`** | Overdue unpaid/short-paid invoice | Overdue receivable | `3,528` | `3,528` | `100% / 100%` | `PKR 858,588.65` |
| **`RA06`** | Retail commission overpayment | Commission cost | `580` | `580` | `100% / 100%` | `PKR 8,004.07` |
| **`RA07`** | Duplicate commission posting | Commission cost | `376` | `376` | `100% / 100%` | `PKR 7,605.86` |
| **`RA08`** | Partner settlement shortfall | Partner settlement | `700` | `700` | `100% / 100%` | `PKR 105,828.86` |

### Extended v2 Assurance Catalog (`RA00`, `RA09`–`RA16`) & Preventive Gate (`PG01`–`PG06`)

- **Data Quality Guard (`RA00`):** Explicitly surfaces events with missing effective tariffs instead of silently dropping rows.
- **Extended v2 Controls (`RA09`–`RA16`):** Defined in [controls.py](revenueguard/controls.py) with version metadata, severity, ownership, assumptions, and false-positive conditions covering tax-rate drift (`RA09`), bundle/discount over-application (`RA10`), roaming/interconnect rate variance (`RA11`), credit-note/refund abuse (`RA12`), prepaid balance mismatch (`RA13`), unallocated payments (`RA14`), dormant-partner payout anomalies (`RA15`), and late-arriving billing spikes (`RA16`).
- **Preventive Posting Gate (`PG01`–`PG06`):** Evaluates proposed invoice or commission adjustments before approval:
  - `PG01` blocks duplicate invoice proposals · `PG02` validates exact tariff amount
  - `PG03` enforces Retail-only commission eligibility · `PG04` blocks duplicate commissions · `PG05` validates exact commission basis points
  - `PG06` blocks duplicate concurrent approvals via transactional lock + partial unique index (`WHERE status = 'Approved'`)

---

## Dual Database Engine (SQLite + Live SQL Server 2025)

RevenueGuard AI supports zero-config **SQLite demo mode** alongside verified **Microsoft SQL Server 2025 enterprise mode**:

| Capability | SQLite Demo Mode | Live SQL Server 2025 Mode (`RG_DB_PROVIDER=sqlserver`) |
|---|---|---|
| Schema & Migrations | Auto-initialized `assurance.sqlite` | Versioned SHA-256 migrations `001`–`004` ([sqlserver/migrations/](sqlserver/migrations/)) |
| Row-Level Golden Parity | Reference baseline (`100,000` / `8,304`) | **VERIFIED PASS** — `0` diffs across `100,000` recon rows & `8,304` exceptions |
| Reporting & Query Plans | `EXPLAIN QUERY PLAN` indexed lookups | Covering indexes (`003`) + T-SQL procs (`usp_AssuranceExposure`, `usp_ControlDetail`) + XML plans |
| Full v3 App CRUD | `SQLiteProvider` (auth, cases, proposals, audit) | `SQLServerProvider` (`pyodbc`, TLS policy guard, `UPDLOCK, HOLDLOCK`, optimistic locking) |
| Append-Only Audit Protection | `BEFORE UPDATE` / `BEFORE DELETE` triggers | `INSTEAD OF UPDATE, DELETE` triggers on all 5 audit/ledger tables (`004`) |

- **Evidence:** [sqlserver_parity.json](docs/evidence/sqlserver_parity.json), [sqlserver_query_plans.json](docs/evidence/sqlserver_query_plans.json), [phase01_sqlserver_live_test.txt](docs/evidence/phase01_sqlserver_live_test.txt), [sqlserver/README.md](sqlserver/README.md).

---

## Leak-Free Fraud & Risk ML Governance

Evaluated strictly on chronological holdout data (`27,669` test events, `495` positives, `1.789%` prevalence) using `v2.0-causal-9num-3cat` operational features (guarded by `assert_no_feature_leakage`, rejecting simulator labels, scenario IDs, exposure amounts, and future lookups):

### Seed-42 Holdout Benchmark (Equal Review Budget: `691` Alerts = `2.5%` Alert Rate)

| Model | Precision | Recall | F1 | ROC-AUC | Avg Precision | Calibration / Role |
|---|---:|---:|---:|---:|---:|---|
| **Calibrated Logistic Regression** | `31.98%` | `44.65%` | `0.373` | `0.809` | `0.424` | Sigmoid calibrated (`Brier 0.01281`, `17.93x` lift) |
| **HistGradientBoosting** | `41.39%` | `57.78%` | `0.482` | `0.840` | `0.535` | Strongest on seen patterns (`21.42x` fixed lift) |
| **Hybrid Supervised + Unsupervised Anomaly** | `36.76%` | `51.31%` | `0.428` | `0.828` | `0.316` | Adds leak-free `IsolationForest` trained strictly on `train_mask` |

### Distribution-Shift Stress Holdout (`seed=2026` + Unseen `sim_box_burst_unseen` Pattern)

| Detector (Frozen Validation Threshold) | Overall Holdout Recall | Overall ROC-AUC | Unseen `sim_box_burst_unseen` Recall |
|---|---:|---:|---:|
| Pure Supervised `HistGradientBoosting` | `33.01%` | `0.622` | `0.00%` *(known blind spot of supervised-only models)* |
| Unsupervised `IsolationForest` (train-only) | — | — | **`43.75%`** |
| **Hybrid Supervised + Unsupervised Anomaly** | **`44.66%`** | **`0.867`** | **`31.25%`** |

- Includes **Population Stability Index (PSI)** feature & score drift monitoring (`OK` / `WARNING` / `CRITICAL`), model registry lifecycle (`challenger` → `approved` → `rolled_back` gated to `Manager`), and a live read-only **Behavioral Triage Preview** (`auto_block_permitted: false`).
- **Evidence:** [phase08_ml_benchmark.json](docs/evidence/phase08_ml_benchmark.json), [model_card.md](docs/model_card.md).

---

## Security, RBAC & Governance

- **Server-Side Principal Identity:** Sessions use cryptographically random tokens stored as SHA-256 hashes in `auth_sessions` and delivered via `HttpOnly`, `SameSite=Lax` cookies (`rg_session`), with per-session `X-CSRF-Token` verified on all state-mutating requests. Request bodies enforce Pydantic `extra="forbid"` to block spoofed `actor`/`maker`/`checker` fields.
- **Brute-Force & Export Safety:** Per-IP/username login rate limiting (`429`), strict parameterized SQL (`?` placeholders only), allow-listed export filenames (blocking path traversal), and server-side CSV formula-injection neutralization (`=`, `+`, `-`, `@` prefixed with `'`).
- **Separation of Duties Matrix:**

| Capability | Viewer | Analyst | Manager | Admin |
|---|:---:|:---:|:---:|:---:|
| Executive KPIs, Controls, ETL Runs & Audit Logs | Yes | Yes | Yes | Yes |
| Case Briefs & Formula-Safe CSV/JSON Exports (`exports:read`) | Yes | Yes | Yes | **Denied** |
| Case Updates (Assigned Only) & Evidence-Grounded AI Copilot | No | Yes | Yes | **Denied** |
| Submit Preventive Posting Proposals (Maker) | No | Yes | Yes | **Denied** |
| Approve/Reject Proposals (Independent Checker), Reassign Cases, ML Registry | No | No | **Yes** | **Denied** |
| Provision Local Accounts & Assign Roles (`admin:users`) | No | No | No | **Yes** |

> Maker and Checker can never be the same principal (`user_id` and case-insensitive username checked server-side, returning `403`). Approved proposals write an immutable entry to `simulated_correction_ledger` without altering source events or invoices.

---

## Enterprise Web Workbench (`web/`)

Built with **Next.js 15 App Router**, **React 19**, **TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`)**, and **Tailwind CSS** behind a same-origin BFF rewrite proxy (`/api/v3/*` → `127.0.0.1:8000`) with zero client-side token storage, enterprise `tabular-nums` typography, accessible focus rings, `prefers-reduced-motion`, and custom light/dark/stable-gutter scrollbars.

| Route | View | Key Capabilities |
|---|---|---|
| `/login` | **Authentication** | Split-screen Sign In & First-time Admin setup with password visibility toggle |
| `/` | **Executive Overview** | 4 semantic KPI cards, interactive daily Expected vs Billed SVG chart, clickable regional leakage bars, control drill-through |
| `/revenue-assurance` | **Source-to-Bill (`RA01`–`RA04`)** | Gross leakage vs customer overcharge breakdown with regional distribution |
| `/reconciliation` | **Downstream Controls (`RA05`–`RA08`)** | Overdue receivables, retail commission exposure, and partner settlement shortfalls |
| `/fraud` | **Fraud Intelligence** | Tabbed Frozen Threshold vs Equal Review Budget tables + live read-only Behavioral Triage Preview |
| `/controls` | **Control Catalog** | Filterable `RA01`–`RA16` versioned catalog with assumptions & false-positive conditions |
| `/investigations` | **Investigations & Case View Tray** | Filterable case queue + right-hand tabbed slide-over tray (`Overview`, `Evidence & Brief`, `AI Copilot`, `Transition`) |
| `/approvals` | **Preventive Approvals** | Live governance SLA KPIs, maker proposal submission (`PG01`–`PG06`), status filters, independent Manager approve/reject |
| `/data-ops` | **Data Operations & ETL** | Watermark status, incremental batch run table, quarantine summary breakdown |
| `/exports` | **BI & Exports** | Formula-safe CSV/JSON downloads + live Parameterized Exposure Cross-Check (`Aggregate = Detail Verified`) |
| `/audit` | **Audit History** | Searchable tabbed Governance Audit vs Authentication Audit with JSON state previews |
| `/admin` | **Admin & Users** | Local user provisioning, directory, and live RBAC Separation-of-Duties Policy Matrix |

- **Offline Fallback Preserved:** `static/dashboard.html` and `static/enterprise.html` remain fully operational for zero-install preview.
- **Build & Production SSR Verification:** `tsc --noEmit` (`0` errors), `next lint` (`0` warnings/errors), `next build` (exit `0` in `24s`), and `next start` verified **`13/13` HTTP `200 OK`** across all 12 routes + `/api/v3/health` proxy ([phase07_web_build.txt](docs/evidence/phase07_web_build.txt)).

---

## Business Intelligence (Power BI Desktop & Excel)

- **Native Power BI Project (`.pbip`):** [bi/RevenueGuard.pbip](bi/RevenueGuard.pbip) with text-versioned TMDL semantic model ([bi/as.SemanticModel/](bi/as.SemanticModel/)) and report layout ([bi/as.Report/](bi/as.Report/)). Verified natively in Power BI Desktop `2.161.732.0` including `RA01` filter denominator invariance (`Expected Charges PKR` stays `PKR 37,980,806.40` while `Potential Leakage PKR` narrows to `PKR 306,852.65`).
- **Formula-Verified Excel Assurance Workbook:** Generated with live Excel formulas, cached values, and zero `#REF!`/`#DIV/0!`/`#VALUE!` errors.
- **Scheduled Parameterized Reporting Packs:** CLI generator (`python -m revenueguard.reporting`) produces idempotent CSV + XLSX packs with SHA-256 manifests and aggregate-to-detail integer-paisa parity verification ([docs/reporting_runbook.md](docs/reporting_runbook.md)).

---

## Measured Local Performance Benchmarks

Measured locally on Windows 11 (`Python 3.14.3`, `100,000` events / `8,304` exceptions — see [phase11_benchmarks.json](docs/evidence/phase11_benchmarks.json)):

| Endpoint / Operation | Samples | p50 | p95 | Max | Query Plan Highlight |
|---|---:|---:|---:|---:|---|
| `GET /api/v3/health` | `25` | `3.31 ms` | `3.87 ms` | `4.42 ms` | Lightweight liveness probe |
| `GET /api/v3/cases/RA01-24` | `15` | `15.69 ms` | `17.10 ms` | `37.40 ms` | `SEARCH invoices USING INDEX ix_invoices_event` |
| `GET /api/v3/cases?limit=50` | `15` | `26.84 ms` | `41.97 ms` | `47.33 ms` | `SEARCH c USING INDEX ix_cases_status` |
| `GET /api/v3/overview?region=Islamabad` | `10` | `88.33 ms` | `109.91 ms` | `113.79 ms` | Indexed filter aggregation |
| `GET /api/v3/overview` (full 100k) | `10` | `147.62 ms` | `172.94 ms` | `203.92 ms` | Full `reconciliation_snapshot` scan |

---

## Quick Start

### 1. Zero-Install Offline Preview
Open [static/dashboard.html](static/dashboard.html) directly in any browser — no server or dependencies required.

### 2. Simple Local Full-Stack Demo (SQLite Mode — No Docker)
**Terminal 1 — Authenticated FastAPI v3 Backend (`127.0.0.1:8000`):**
```powershell
pip install -r requirements.txt
.\scripts\deploy_local.ps1
```
*(Or run `python serve_v3.py` directly. Legacy v2 workbench remains available via `python serve.py` at `/enterprise`.)*

**Terminal 2 — Next.js 15 Enterprise Workbench (`http://localhost:3000`):**
```powershell
cd web
npm install
npm run dev
```
Open `http://localhost:3000/login`, use **First-time Admin setup** to create your local Admin account, provision an Analyst/Manager account on `/admin`, and explore all 12 views.

### 3. Live Microsoft SQL Server 2025 Mode
```powershell
$env:RG_DB_PROVIDER = "sqlserver"
$env:RG_SQLSERVER_CONNECTION = "Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=RevenueGuard_Dev;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"

# Migrate golden snapshot + apply versioned migrations 001..004 + verify row-level parity
python -m sqlserver.migrate --source outputs/assurance.sqlite

# Launch FastAPI v3 directly against SQL Server 2025
python serve_v3.py
```
See [sqlserver/README.md](sqlserver/README.md) for TLS policy rules, query plan capture, and rollback behavior.

### 4. Native Power BI Desktop & Scheduled Reporting Packs
- **Power BI Desktop:** Open [bi/RevenueGuard.pbip](bi/RevenueGuard.pbip) in Power BI Desktop on Windows (see [bi/README.md](bi/README.md)).
- **Scheduled Reporting Pack:**
  ```powershell
  python -m revenueguard.reporting --db outputs/assurance.sqlite --out runtime/reports
  ```
- **Point-in-Time Incremental ETL Replay (on a disposable copy):**
  ```powershell
  python -m revenueguard.etl_cli replay-sqlite --source outputs/assurance.sqlite --target runtime/etl_replay.sqlite
  ```

---

## Verification & Testing

```powershell
# Full Python test suite (46 SQLite/security/ML/ETL/BI/copilot/reporting tests)
$env:OPENBLAS_NUM_THREADS='1'; $env:OMP_NUM_THREADS='1'
python -m pytest -v

# Full 48/48 suite including live disposable-DB Microsoft SQL Server 2025 parity + v3 app CRUD tests
$env:RG_SQLSERVER_ADMIN_CONNECTION='Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=master;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;'
python -m pytest -v

# Repository secret scan (0 findings)
python scripts/secret_scan.py

# Frontend strict TypeScript, ESLint, and production Next.js build
cd web
npm run typecheck
npm run lint
$env:NODE_OPTIONS='--max-old-space-size=1024'
npm run build
```

---

## Repository Structure

```text
RevenueGuard_v3/
├── revenueguard/                # Core v3 platform: generator, controls (RA01-RA16), ETL, ML governance, reporting
│   └── api/                     # FastAPI v3: app, SQLite & SQLServer providers, RBAC, security, governance, copilot, observability
├── enterprise/                  # Preserved v2 case workflow, preventive gate (PG01-PG06), briefs, workbook exporter
├── sql/                         # SQLite reconciliation views (controls.sql, controls_v3.sql)
├── sqlserver/                   # T-SQL migrations (001-004), reporting procs, typed loader, row-level parity suite
├── bi/                          # Native Power BI Desktop project (RevenueGuard.pbip, TMDL semantic model, report)
├── web/                         # Next.js 15 App Router enterprise UI (12 pages, shared UI system, BFF proxy)
├── static/                      # Zero-install offline HTML dashboards (v2 reference preserved)
├── scripts/                     # Simple local deploy script (deploy_local.ps1), backup/restore, secret scan
├── outputs/                     # Preserved immutable golden seed-42 snapshot & verification outputs
├── tests/                       # 48 automated unit, security, concurrency, ML, ETL, BI, copilot & live SQL Server tests
└── docs/
    ├── evidence/                # Raw measured test logs, parity JSONs, query plans, benchmarks, native Power BI screenshots
    ├── implementation/          # Phase 00–12 implementation records, baseline audit & architecture docs
    └── release/                 # Acceptance matrix, 3-5 min demo script, technical case study & 10 interview Q&As
```

---

## Portfolio Documentation Index

| Document | Purpose |
|---|---|
| [Release Acceptance Matrix](docs/release/acceptance-matrix.md) | Complete Phase 00–12 `PASS` / scope accounting with direct evidence links |
| [3–5 Minute Demo Script](docs/release/demo_script.md) | Structured live walkthrough for technical interviews |
| [1-Page Technical Case Study & CV Entry](docs/release/technical_case_study.md) | Concise engineering narrative and verified project bullets |
| [10 Technical Interview Q&As](docs/release/interview_qa.md) | Deep-dive answers on join fan-out, integer paisa, DAX, ETL, ML budgets, concurrency, and grounded AI |
| [Architecture](docs/implementation/architecture.md) · [Control Playbook](docs/control_playbook.md) · [Model Card](docs/model_card.md) · [Reporting Runbook](docs/reporting_runbook.md) | Detailed design, domain control definitions, ML governance, and operations guides |

---

## Explicit Scope Boundaries

- **Synthetic Data Only:** Independently simulated telecom data; not validated on real operator CDRs, live billing systems, or real fraud labels.
- **Database Integrity Boundary:** Both SQLite and SQL Server 2025 enforce append-only audit and correction-ledger triggers at the SQL/application layer; local triggers cannot prevent direct storage or `sa` tampering by a privileged host DBA.
- **Browser Visual E2E:** `tsc --noEmit`, `next lint`, production `next build`, API contracts, and `13/13` production `next start` SSR/proxy checks all pass; interactive Playwright/Chrome DevTools visual automation was not executed locally (Playwright not installed / Chrome remote debugging disabled).
- **Out-of-Scope External Services:** Docker Compose (omitted per project preference for simple native deployment), SSRS/SSIS/Oracle, live paid external LLM APIs, and 1M-event benchmarks on a 7.4 GB RAM workstation.
