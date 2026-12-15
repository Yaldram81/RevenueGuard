# Technical Case Study: RevenueGuard AI (`v3.0.0-demo`)

## Problem
Telecom billing ecosystems split usage events, effective-dated rate cards, invoices, payments, retail commissions, and partner settlements across separate ledgers. Naive SQL joins create many-to-many fan-out (inflating revenue or exposure), floating-point arithmetic introduces rounding drift, inner joins silently drop missing-tariff events, and unauthenticated investigation tools lack maker-checker separation and auditability.

## Solution Architecture
RevenueGuard AI is an independent, synthetic-data business assurance workbench built in Python, SQLite, Microsoft SQL Server 2025, FastAPI, Next.js/TypeScript, and native Power BI Desktop:
- **Exact Integer Paisa Reconciliation:** All monetary arithmetic uses `BIGINT`/integer paisa (`100 paisa = PKR 1`). Child ledgers (`invoices`, `payments`, `commissions`) are pre-aggregated before joining to rated usage events, guaranteeing exactly 1 reconciliation row per source event (`100,000` rows, `0` fan-out).
- **Live SQL Server 2025 Parity:** Versioned T-SQL migrations (`001`–`003`) with singleton cutoff, `OUTER APPLY` missing-tariff detection (`RA00`), covering indexes, parameterized reporting procedures, and bidirectional row-level parity verification (`0` diffs across `100,000` reconciliation rows and `8,304` exception tuples).
- **Native Power BI & Excel Pack:** Star-schema `.pbip` model (`Date`, `Region`, `Product`, `Channel`, `Control`, `Partner` → `Transactions`, `Exceptions`, `ExceptionDetail`, plus disconnected `FraudSnapshot`) verified natively in Power BI Desktop `2.161.732.0` via DAX Query View (`100,000` events, `8,304` exceptions, `PKR 37,980,806.40` expected, `PKR 466,815.83` potential leakage, `RA01` filter invariance).
- **Point-in-Time ETL & Versioned Controls (`RA01`–`RA16`):** Staging provenance (`row_sha256`), schema/FK/tariff/cutoff quarantine, 4-batch replay parity, and allow-listed versioned controls distinguishing `skipped`/`failed` runs from `0` exceptions.
- **Security, Governance & Grounded Copilot:** Server-managed `HttpOnly` sessions, `X-CSRF-Token`, login rate limiting, deny-by-default RBAC (`Viewer`, `Analyst`, `Manager`, `Admin`), partial-unique-index concurrent approval protection, immutable `governance_audit` & `simulated_correction_ledger`, leak-free ML calibration/drift governance, and a read-only citation-verified investigation copilot with deterministic fallback.

## Verified Results & Honest Limitations
- **Golden Fixture (`seed=42`, `100,000` events):** `3,798,080,640` expected paisa (`PKR 37,980,806.40`), `46,681,583` revenue leakage paisa (`PKR 466,815.83`, `1.2291%`), `8,304` exceptions across `8,103` distinct events; `0` diffs between SQLite, 4-batch ETL replay, SQL Server 2025, Power BI Desktop, and Excel workbook.
- **Limitations:** Synthetic simulator data only (not real-world fraud or JazzWorld data); `next build` worker phase and Playwright E2E were blocked by local Windows RAM pressure (while `tsc`, `eslint`, and API contracts passed); SSRS/SSIS/Oracle and live external LLM providers were not executed.

---

## Verified CV / Resume Entry
> **RevenueGuard AI — Telecom Revenue Assurance & Risk Analytics Workbench (Independent Portfolio Project)**
> - Built an end-to-end synthetic telecom assurance platform (`100,000` events, `PKR 37.98M` simulated rated revenue) using integer-paisa SQL reconciliation that pre-aggregates child ledgers to prevent join fan-out, detecting `8,304` control exceptions (`PKR 466.8k` potential revenue leakage across `RA01`–`RA02`) with `0` missed/false alerts on planted scenarios.
> - Engineered versioned SQL Server 2025 migrations (`pyodbc`/ODBC Driver 18) with bidirectional row-level parity verification (`0` diffs across `100,000` rows and `8,304` exceptions), XML query-plan benchmarks, and a native Power BI Desktop `.pbip`/TMDL star-schema report verified via DAX QA queries.
> - Implemented point-in-time batch ETL with quarantine & replay idempotence, a `RA01`–`RA16` versioned control catalog, an authenticated FastAPI backend (sessions, CSRF, RBAC, concurrent maker-checker approvals, immutable audit), leak-free fraud model calibration/drift monitoring, and a citation-verified read-only investigation copilot.
