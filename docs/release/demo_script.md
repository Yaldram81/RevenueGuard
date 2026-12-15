# RevenueGuard AI v3 — 3-to-5 Minute Demo Script

> **Opening disclaimer (10s):** "RevenueGuard AI is my independent synthetic-data telecom revenue assurance portfolio project—not a JazzWorld dataset or production-certified finance system. All money is stored as integer paisa (`100 paisa = PKR 1`) and converted to PKR only at display/export boundaries."

### 1. Executive Assurance & Separate Exposure Families (45s)
- Open Power BI Desktop (`bi/RevenueGuard.pbip`) or `static/dashboard.html` / `/api/v3/overview`.
- Point to the golden snapshot (`100,000` rated events, `PKR 37,980,806.40` expected charges, `8,304` SQL exceptions across `8,103` distinct events).
- Highlight **Potential Revenue Leakage (`RA01 + RA02`) = `PKR 466,815.83` (`1.23%`)**, and explain **why we never sum exposure families**: overdue receivables (`PKR 858,588.65`), customer overcharges (`PKR 321,033.48`), partner settlements (`PKR 105,828.86`), and commission costs (`PKR 15,609.93`) are distinct financial concepts that can overlap.
- In Power BI, filter `Control[control_id] = RA01` and show `Control Exceptions` drops to `778` while `Rated Events` stays `100,000` (clean star schema, no fact-to-fact joins).

### 2. Investigating Case `RA01-24` & Evidence-Grounded Brief (60s)
- Open case `RA01-24` (Event `24`: `Bundle`, `USSD`, `Quetta`, tariff `Bundle-1`, expected `35,000 paisa` = `PKR 350.00`, `0` invoices after 24h SLA).
- Show the deterministic governance brief (`/api/v3/governance/cases/RA01-24/brief`) and read-only Copilot (`/api/v3/copilot/investigate`), pointing out stable evidence IDs (`case:RA01-24`, `event:24`), missing-evidence callout, and explicit warning that potential exposure is **not confirmed recovery**.

### 3. Preventive Gate, Concurrency & Maker-Checker Separation (60s)
- Submit an invalid proposal (`amount_paisa = 1` or duplicate event) → immediately **Blocked** (`PG02` / `PG01`).
- Submit a valid proposal as `analyst1` (`event_id = 24`, `35,000 paisa`) → `Pending`.
- Show that `analyst1` (and `admin1`) cannot approve it (`403`), and `manager1` cannot self-approve even if renamed.
- Approve as independent `manager1` → writes atomically to immutable `simulated_correction_ledger` & `governance_audit` while **never mutating source `invoices`**; a concurrent second approval is blocked by partial unique index `uq_posting_proposals_approved_event_kind`.

### 4. Engineering Depth: Live SQL Server 2025 Parity, ETL Replay & Fraud Limitations (60s)
- Show [sqlserver_parity.json](file:///F:/RevenueGuard_v3/docs/evidence/sqlserver_parity.json): live migration to **Microsoft SQL Server 2025** via ODBC Driver 18 with **0 row-level diffs** across `100,000` reconciliation rows and `8,304` exception tuples plus captured XML query plans.
- Mention 4-batch incremental ETL replay (`revenueguard/etl.py`): idempotent on identical hash, rejects altered bytes for same `batch_id`, quarantines invalid/orphan/post-cutoff rows.
- Close on Fraud ML (`docs/evidence/phase08_ml_benchmark.json`): Hybrid operational queue (`969` alerts, `18.6%` precision, `36.4%` recall), Calibrated LogReg Brier `0.01281`, and the honest stress-test finding (`0.0%` recall on unseen `sim_box_burst_unseen`) explaining why fraud scores are human triage signals and never auto-block customers.
