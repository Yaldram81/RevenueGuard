# RevenueGuard AI (`v3.0.0-demo`)

**Telecom revenue assurance, risk analytics, and investigation governance workbench**

> **Disclaimer:** Independent synthetic-data portfolio project by Tanzeel Ur Rahman. Not a JazzWorld product, dataset, or production-certified financial system. Simulates 1 Sep–14 Dec 2026 (cutoff `2026-12-15 00:00:00` exclusive). All monetary values are integer paisa (`100 paisa = PKR 1`), converted to PKR only at display/export boundaries. Potential exposure is not confirmed recovery; fraud scores are triage signals, not confirmed fraud.

![Native Power BI Executive Overview](docs/evidence/powerbi_overview.png)

## Verified Golden Snapshot Results (`seed=42`, `100,000` events)

| Indicator | Verified Value |
|---|---:|
| Rated source events (`events`) | `100,000` (`14,285` customers, `150` partners) |
| Expected charges | `PKR 37,980,806.40` (`3,798,080,640` paisa) |
| Potential revenue leakage (`RA01 + RA02`) | `PKR 466,815.83` (`46,681,583` paisa · `1.2291%`) |
| Customer overcharge (`RA03 + RA04`) | `PKR 321,033.48` (`1,198` flags) |
| Overdue receivables (`RA05`) | `PKR 858,588.65` (`3,528` flags) |
| Commission cost exposure (`RA06 + RA07`) | `PKR 15,609.93` (`956` flags) |
| Partner settlement shortfall (`RA08`) | `PKR 105,828.86` (`700` flags) |
| SQL control exceptions | `8,304` across `8,103` distinct events |
| Operational Hybrid fraud alerts (holdout) | `969` (`27,669` test events, `495` planted positives) |
| **SQL Server 2025 parity & v3 CRUD** | **PASS** — `0` diffs across `100,000` recon rows & `8,304` exceptions + full FastAPI v3 CRUD & triggers |
| **Native Power BI Desktop `.pbip` DAX QA** | **PASS** — exact match + `RA01` filter denominator invariance |
| **Full Automated Test Suite** | **PASS** — `48/48` pytest (including live SQL Server 2025), `tsc`, `next lint`, `next build`, `13/13` prod SSR/proxy, `0` secret findings |

**Do not sum exposure families together.** Each family measures a distinct financial concept that can overlap.

## Architecture Overview

```mermaid
flowchart LR
  SRC["Immutable Ledgers<br/>(events, tariffs, invoices, payments,<br/>commissions, settlements)"] --> ETL["Point-in-Time ETL<br/>revenueguard/etl.py<br/>Staging · Quarantine · Watermarks"]
  ETL --> SQLITE["SQLite Demo Store<br/>+ Controls RA01–RA16"]
  ETL --> MSSQL["SQL Server 2025 Verified Parity<br/>sqlserver/migrations/ + T-SQL Procs"]
  SQLITE --> PBI["Native Power BI (.pbip / TMDL)<br/>+ Formula-Verified Excel Pack"]
  SQLITE --> API["Authenticated FastAPI v3<br/>Sessions · CSRF · RBAC · Governance<br/>Simulated Correction Ledger · Grounded Copilot"]
  API --> WEB["Next.js Enterprise UI (web/)<br/>+ Offline Fallback (static/dashboard.html)"]
```

## Quick Start (Simple Local Deployment — No Docker)

1. **Offline preview (zero install):** open `static/dashboard.html` in any browser.
2. **Authenticated v3 API (local-only `127.0.0.1:8000`):**
   ```powershell
   .\scripts\deploy_local.ps1
   ```
   Open `http://127.0.0.1:8000/docs` for OpenAPI, or run `python serve.py` for the v2 reference workbench (`/enterprise`).
3. **Native Power BI Desktop:** open [RevenueGuard.pbip](bi/RevenueGuard.pbip) in Power BI Desktop on Windows (see [bi/README.md](bi/README.md)).
4. **Live SQL Server 2025 migration & parity:** see [sqlserver/README.md](sqlserver/README.md).
5. **Scheduled CSV/XLSX reporting packs:** see [docs/reporting_runbook.md](docs/reporting_runbook.md).

## Key Documentation & Portfolio Artifacts
- [Release Acceptance Matrix (`v3.0.0-demo`)](docs/release/acceptance-matrix.md) — exact `PASS` / `BLOCKED` / `NOT RUN` status for all 12 phases
- [3–5 Minute Demo Script](docs/release/demo_script.md)
- [1-Page Technical Case Study & CV Entry](docs/release/technical_case_study.md)
- [10 Technical Interview Q&As](docs/release/interview_qa.md)
- [Architecture](docs/implementation/architecture.md) · [Baseline Audit](docs/implementation/baseline.md) · [SQL Server 2025 Parity](docs/implementation/phase-01.md) · [Power BI Native Pack](docs/implementation/phase-02.md) · [RBAC & Threat Model](docs/implementation/phase-05.md) · [ML Governance](docs/implementation/phase-08.md)

## Explicit Scope Boundaries
- **Synthetic data only:** Independent portfolio project; not validated on real telecom CDRs, live billing systems, or real fraud labels.
- **Database modes:** Supports both runnable SQLite demo mode and live-verified **SQL Server 2025** enterprise mode (`RG_DB_PROVIDER=sqlserver`, `001`–`004` migrations, RBAC, maker-checker, and `INSTEAD OF UPDATE, DELETE` append-only triggers). Local DB triggers cannot prevent direct storage/SA tampering by a privileged host DBA.
- **Frontend verification (`web/`):** `tsc --noEmit`, `next lint`, production `next build`, API contracts, and `13/13` production `next start` SSR/proxy checks all **PASS**; automated Playwright/Chrome DevTools visual E2E is **NOT RUN** locally (Playwright not installed / Chrome remote debugging disabled).
- **Out-of-scope external services:** Docker Compose (omitted per user preference), SSRS/SSIS/Oracle, live paid external LLM APIs, and 1M-event benchmarks (7.4 GB RAM workstation).
