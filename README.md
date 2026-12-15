# RevenueGuard AI v2.0

**Release upgrade:** see [v2 release evidence and run instructions](docs/v2_release.md). Start at `http://127.0.0.1:8000/enterprise` after running `python serve.py`. The original v1 snapshot and dashboard below remain unchanged. The new challenger is experimental and the original queue remains intact.

- [Power BI import kit](bi/README.md)
- [SQL Server migration kit](sqlserver/README.md)
- [Excel reconciliation workbook](outputs/RevenueGuard_Reconciliation.xlsx)

---

# RevenueGuard AI

**Telecom revenue assurance, risk analytics and investigation workbench**

Independent portfolio project by Tanzeel Ur Rahman. Built using a synthetic telecom ledger; this is not a JazzWorld product, dataset or engagement. The snapshot simulates September 1–December 14, 2026. All monetary amounts are Pakistani rupees (PKR), represented internally as integer paisa. No real revenue recovery or confirmed fraud is claimed.

![Assurance overview](docs/overview.png)

## Quick start

The package includes the full precomputed snapshot, a browser dashboard, a working local API, trained Isolation Forest and all source files. For an immediate preview, double-click `static/dashboard.html` in a browser. This works offline, including filters and read-only sample investigation evidence. No installation is necessary for the preview.

For the **full investigation queue and persistent case updates**, open a terminal in the extracted project directory. Python 3.13 was used for the verified run; Python 3.11–3.13 with compatible pinned packages is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python serve.py
```

On Linux/macOS, use `source .venv/bin/activate` instead. Open `http://127.0.0.1:8000` for the dashboard or `/docs` for OpenAPI. The local server is intentionally not exposed to the network. To stop it, press Ctrl+C. Do not expose it publicly without authentication, authorization and security hardening.

### Reproduce the full experiment

```bash
python run_pipeline.py --events 100000 --seed 42 --output reproduced
python build_dashboard.py --output reproduced
python -m pytest -q
```

The shipped automated tests check the original `outputs` snapshot. To serve the reproduced snapshot, set `RG_OUTPUT=reproduced` (PowerShell: `$env:RG_OUTPUT='reproduced'`) before running `python serve.py`. Rebuild the dashboard for whichever snapshot you serve. A different seed or dataset size changes the figures; use the original seed for comparison. Existing databases are not silently overwritten. For a fresh default dashboard after reproducing, run `python build_dashboard.py --output outputs` and unset `RG_OUTPUT`.

Optional browser smoke test: install Playwright and Chromium and run `python tests/browser_qa.py`; the test expects the shipped default snapshot. It uses `CHROMIUM_PATH` if set. The browser QA in the delivered build used Chromium.

## Results (actual executed run)

| Indicator | Value |
|---|---:|
| Source events | 100,000 |
| Simulated customer accounts | 14,285 |
| Business partners | 150 |
| Expected charges | PKR 37,980,806.40 |
| Potential revenue leakage (RA01 + RA02) | PKR 466,815.83 (1.2291% of expected charges) |
| Customer overcharge (RA03 + RA04) | PKR 321,033.48 |
| Overdue receivables (RA05) | PKR 858,588.65 |
| Commission cost exposure (RA06 + RA07) | PKR 15,609.93 |
| Partner settlement shortfall (RA08) | PKR 105,828.86 |
| SQL exceptions | 8,304 across 8,103 unique source events |
| Hybrid fraud review alerts | 969 (holdout only) |
| Total case records | 9,273 |

**Do not add the risk family amounts together.** They represent different financial concepts and can overlap. Revenue leakage is an estimate of gross missing or underbilled charges; it is not realized recovery. An overdue balance may eventually be collected. Overbilling represents customer exposure, not missing revenue. Fraud alerts have no assigned monetary loss.

## Architecture

```mermaid
flowchart LR
  A[Customers / partners] --> B[Usage event ledger]
  T[Effective-dated tariffs] --> C[Independent expected charge]
  B --> C
  B --> D[Invoices and payments]
  B --> E[Commissions and settlements]
  C --> F[SQL reconciliation]
  D --> F
  E --> F
  B --> G[Causal behavioral features]
  G --> H[Rules and Isolation Forest]
  F --> I[Case workbench]
  H --> I
  F --> J[Analyst KPIs and exports]
  H --> J
  I --> K[Persistent audit history]
```

- **Data layer:** normalized SQLite ledgers, constrained integer values and foreign keys, indexed source keys, effective-dated tariffs, independent simulator labels kept outside the operational database.
- **Assurance:** aggregate invoices, payments and commissions before joining to event records; avoid multiplying money via one-to-many joins. Independently rate usage and calculate retail commissions from the applicable tariff. Materialize one reconciliation row per source event.
- **ML:** chronological training, calibration and holdout; rules baseline, Isolation Forest and a predeclared 70/30 percentile hybrid and equal-review-budget comparison. Training uses unlabeled data; scenario labels are for evaluation only.
- **Operations:** queryable investigation queue, status/owner filters, source evidence and postings, notes, guarded state transitions, optimistic locking, append-only history enforced by database triggers. Actor names are self-reported, not authenticated.
- **BI:** date, product and region filters; trend visualization, control registry, leakage decomposition, precision-recall curves, case details, downloadable CSV exports. See `docs/power_bi.md` for native Power BI reconstruction.

## Fraud experiment

| Model | Frozen threshold alerts | Precision | Recall | Average precision | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Rules | 263 | 45.6% | 24.2% | 0.238 | 0.754 |
| Isolation Forest | 1,056 | 15.1% | 32.1% | 0.165 | 0.741 |
| Hybrid | 969 | 18.6% | 36.4% | 0.262 | 0.762 |

The holdout comprises 27,669 events and 495 planted fraud positives (1.79% prevalence). The hybrid flagged 180 true positives and 789 false positives, while missing 315 positives. It is not reliable enough to automatically block customers. In a retrospective comparison at the same 691-review budget, hybrid precision/recall was 24.0%/33.5%, rules 21.1%/29.5%, and Isolation Forest 18.5%/25.9%. Rule score ties reduce the frozen-threshold baseline alert count; the equal-budget comparison breaks ties by chronological order, and is not an operational threshold. Read `docs/model_card.md` for limitations and drift.

![Fraud evaluation](docs/fraud.png)

## Repository map

| Path | Content |
|---|---|
| `revenueguard/generate.py` | Reproducible independent ledger simulator |
| `revenueguard/database.py` | Schema, integrity constraints, case seed and audit triggers |
| `sql/controls.sql` | Executed SQLite financial controls |
| `sql/sql_server_reference.sql` | Illustrative T-SQL port (not executed on SQL Server) |
| `sql/analyst_queries.sql` | Executable analyst reconciliation and KPI queries |
| `revenueguard/fraud.py` | Causal features, rules, Isolation Forest, calibration, metrics |
| `run_pipeline.py` | End-to-end CLI |
| `serve.py` | FastAPI application and investigation endpoints |
| `static/dashboard.html` | Self-contained read-only preview |
| `build_dashboard.py` | Build preview from actual output files |
| `outputs/assurance.sqlite` | 100,000-event source and control database |
| `outputs/*.csv`, `*.csv.gz` | BI data, model scores and evaluation labels |
| `outputs/summary.json` | All computed metrics, split and control verification |
| `outputs/isolation_forest.joblib` | Fitted preprocessing and model (load only trusted artifacts) |
| `outputs/manifest.json` | SHA-256 checksums of original snapshot artifacts |
| `tests/` | Automated API/database/metric and browser verification |
| `docs/` | Methods, BI, investigation playbook, screenshots |

## Relevance to business assurance

RevenueGuard demonstrates source-to-bill completeness, tariff accuracy, duplicate detection, collections reconciliation, partner settlement checks, controls documentation, anomaly investigation and stakeholder-ready reporting. The implementation is inspired by public guidance from [TM Forum Revenue Assurance](https://www.tmforum.org/revenue-assurance/) and [AWS's telecom assurance framework](https://aws.amazon.com/blogs/industries/revolutionizing-telecom-revenue-assurance-the-aws-ai-driven-framework-for-next-generation-solutions/). [Oracle NetSuite's telecom revenue leakage overview](https://www.netsuite.com/portal/resource/articles/accounting/revenue-leakage-telecom.shtml) also informed the separation of pricing and billing risk. These are conceptual references, not a claim of standards certification or access to proprietary frameworks.

## Scope and limitations

A runnable, tested **portfolio prototype**, not production-certified finance software. Assumes one original invoice per event, one retail commission obligation per event, and one approved settlement per eligible retail event. Excludes refunds, taxes, bundle allocations, partial billing cycles, regulatory accounting, complex contractual settlements, streaming ingestion and identity integration. The deterministic controls perfectly match the injected eligible anomalies by construction, not through external validation. Production would require independent source controls, financial sign-off, real-world labeled and unlabeled data, maker-checker approval, IAM, monitoring, validated financial definitions, SLAs, load/security testing and a formal recovery ledger. The project uses SQLite; a SQL Server query port and Power BI instructions are included, but neither enterprise SQL Server nor Power BI Desktop was available to run here.
