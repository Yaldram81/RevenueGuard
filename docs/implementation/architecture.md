# RevenueGuard AI — Baseline Architecture (v2.0)

> Synthetic-data portfolio project. Not affiliated with JazzWorld; not production-certified financial software. All monetary arithmetic uses integer paisa (`100 paisa = PKR 1`), converted to PKR only at display/export boundaries.

## 1. End-to-End Pipeline & Data Flow

```mermaid
flowchart LR
  GEN["revenueguard/generate.py<br/>Seeded simulator (n=100,000, seed=42)"] --> DB["revenueguard/database.py<br/>SQLite source tables + sql/controls.sql"]
  DB --> SNAP["reconciliation_snapshot (100,000 rows)<br/>exceptions_snapshot (8,304 rows)"]
  SNAP --> ML["revenueguard/fraud.py<br/>Causal features + Rules + IsolationForest + Hybrid"]
  SNAP --> CASE["cases (9,273 rows) + case_history"]
  ML --> CASE
  SNAP --> EXPORTS["CSV / JSON / GZ exports + static/dashboard.html"]
  EXPORTS --> V2ML["enterprise/model_lab.py<br/>LogReg + HistGB + Seed 137"]
  DB --> V2RPL["enterprise/replay.py<br/>4-batch cutoff replay"]
  EXPORTS --> V2XL["enterprise/workbook.py<br/>8-sheet Excel workbook"]
  EXPORTS --> V2BI["bi/build_kit.py<br/>7 typed CSVs + .pq + theme.json"]
  SNAP --> API["serve.py (FastAPI)"]
  CASE --> API
  API --> GATE["enterprise/gate.py + enterprise/report.py"]
```

## 2. Ledger Schema & Relationships (`revenueguard/database.py`, `sql/controls.sql`)

All source tables live in SQLite (`outputs/assurance.sqlite`) with `PRAGMA foreign_keys=ON`.

| Table / View | Key & Foreign Keys | Cardinality / Semantics |
|---|---|---|
| `config` | `cutoff TEXT` | Single cutoff row (`2026-12-15 00:00:00`, exclusive upper bound). |
| `tariffs` | `PK(tariff_id)`, `UNIQUE(product, effective_date)` | Effective-dated rate card (`unit_price_paisa > 0`, `commission_bps` 0..10000). 8 rows (2 effective dates x 4 products). |
| `customers` | `PK(customer_id)` | `home_region`, `activation_date`. 14,285 rows. |
| `partners` | `PK(partner_id)` | `region`. 150 rows. |
| `events` | `PK(event_id)`, `FK(customer_id)`, `FK(partner_id)` | Rated usage source events (`units > 0`, `failed_attempts >= 0`, `device_changed IN (0,1)`). 100,000 rows. |
| `invoices` | `PK(invoice_id)`, `FK(event_id)` | Zero, one, or multiple invoices per event (`MIN(invoice_id)` = primary invoice). 99,815 rows. |
| `payments` | `PK(payment_id)`, `FK(invoice_id)` | Payments linked to invoices (`payment_date < cutoff`). 94,887 rows. |
| `commissions` | `PK(commission_id)`, `FK(event_id)`, `FK(partner_id)` | Retail commission postings; may have duplicates. 32,258 rows. |
| `settlements` | `PK(settlement_id)`, `UNIQUE FK(event_id)`, `FK(partner_id)` | At most one settlement record per eligible mature retail event. 30,928 rows. |
| `reconciliation_snapshot` | `UNIQUE(event_id)` | Materialized from `reconciled` view (`sql/controls.sql`): aggregates `invoices`, `payments`, and `commissions` *before* joining to `event_rated`, guaranteeing 1 row per source event and preventing fan-out. |
| `exceptions_snapshot` | `(event_id, control_id)` | Materialized from `control_exceptions` view (`RA01`–`RA08`). 8,304 rows across 8,103 unique events. |
| `cases` | `PK(case_id)`, `UNIQUE(event_id, control_id)`, `FK(event_id)` | 8,304 SQL exception cases + 969 `FR01` hybrid fraud review cases = 9,273 rows. Optimistic concurrency via `version`. |
| `case_history` | `PK(history_id)`, `FK(case_id)` | Append-only audit log protected by `BEFORE UPDATE` and `BEFORE DELETE` triggers. |
| `fraud_scores` | `PK FK(event_id)` | Holdout scores (27,669 rows): `rules_score`, `isolation_forest_score`, `hybrid_score`, `hybrid_alert`, `score_percentile`, `risk_indicators`. |
| `posting_proposals` | `PK(id)`, `FK(event_id)` | Created lazily by `enterprise/gate.py` (`Pending`, `Blocked`, `Approved`, `Rejected`). |
| `posting_audit` | `PK(id)`, `FK(proposal_id)` | Append-only gate audit protected by `BEFORE UPDATE`/`BEFORE DELETE` triggers. |

### Control Families (Kept Separate — Never Summed)
1. **Revenue leakage (`RA01` + `RA02`)**: `RA01` Missing mature invoice (`invoice_count = 0 AND billing_mature = 1`, 24h SLA), `RA02` Underbilling (`primary_billed_paisa < expected_paisa`).
2. **Customer overcharge (`RA03` + `RA04`)**: `RA03` Overbilling (`primary_billed_paisa > expected_paisa`), `RA04` Duplicate invoice (`billed_paisa - primary_billed_paisa` where `invoice_count > 1`).
3. **Overdue receivable (`RA05`)**: `primary_billed_paisa - paid_paisa` where `payment_overdue = 1 AND paid_paisa < primary_billed_paisa`.
4. **Commission cost (`RA06` + `RA07`)**: `RA06` Commission overpayment (`channel = 'Retail' AND commission_count <= 1 AND commission_paid_paisa > expected_commission_paisa`), `RA07` Duplicate commission (`MAX(commission_paid_paisa - expected_commission_paisa, 0)` where `commission_count > 1`).
5. **Partner settlement (`RA08`)**: `settlement_expected_paisa - settlement_received_paisa` where `settlement_received_paisa < settlement_expected_paisa`.
6. **Fraud review (`FR01`)**: Operational holdout alerts from Hybrid (70% Isolation Forest validation percentile + 30% Rule percentile), `exposure_paisa = NULL`.

## 3. FastAPI Routes (`serve.py`)

`serve.py` reads `RG_OUTPUT` (default `outputs/`) and opens `DB = OUTPUT / 'assurance.sqlite'`.

| Method | Route | Purpose | Guard / Auth in v2 |
|---|---|---|---|
| `GET` | `/` | Serves `static/dashboard.html` with `const live=true` and `/enterprise` link injected | None (public local) |
| `GET` | `/enterprise` | Serves `static/enterprise.html` | None (public local) |
| `GET` | `/api/health` | Returns `{"status": "ok", "synthetic": true, "mode": "local demo"}` | None |
| `GET` | `/api/cases` | Paginated, filtered queue (`status`, `category`, `region`, `product`, `start`, `end`, `q`, `limit`, `offset`) | None |
| `GET` | `/api/cases/{case_id}` | Case detail, `reconciliation_snapshot`, `fraud_scores`, ledger rows, `case_history` | None |
| `PATCH` | `/api/cases/{case_id}` | Case transition (`ALLOWED` map), optimistic lock (`version`), appends `case_history` | `X-RG-Local: 1` header only; self-reported `actor` string |
| `GET` | `/api/cases/{case_id}/brief` | Deterministic plain-text investigation brief via `enterprise.report.brief` | None |
| `GET` | `/api/export/{name}` | Allow-listed CSV/GZ/JSON file download from `OUTPUT` | Allow-list only |
| `GET` | `/api/model-lab` | Returns `OUTPUT/model_lab/evaluation.json` | None |
| `GET` | `/api/replay` | Returns `OUTPUT/replay/verification.json` | None |
| `GET` | `/api/posting-proposals` | Lists up to 100 `posting_proposals` | None |
| `POST` | `/api/posting-proposals` | Validates PG01–PG06 via `enterprise.gate.submit` and records proposal | `X-RG-Local: 1` header; self-reported `maker` string |
| `POST` | `/api/posting-proposals/{pid}/decision` | Approves/rejects via `enterprise.gate.decide` (case-insensitive `maker != checker`) | `X-RG-Local: 1` header; self-reported `checker` string |

## 4. Reference / Unverified Artifacts in v2
- **SQL Server (`sqlserver/schema.sql`, `sqlserver/migrate.py`, `sqlserver/reporting.sql`, `sql/sql_server_reference.sql`)**: Source-only migration + T-SQL reference views/proc; not executed against SQL Server in v2 or locally in Phase 00 (no SQL Server / ODBC Driver 18 available).
- **Power BI (`bi/build_kit.py`, `bi/queries/*.pq`, `bi/data/*.csv`, `bi/theme.json`, `docs/power_bi.md`)**: Typed CSV + Power Query M kit; not opened or verified in Power BI Desktop.
- **Containers / CI (`Dockerfile`, `.github/workflows/ci.yml`)**: Defined for Python 3.13; not executed locally (Docker unavailable) or remotely.
