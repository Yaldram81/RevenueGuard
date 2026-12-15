# Phase 03 | Data Platform, ETL and Point-in-Time Integrity

- **Status:** **PASS** (SQLite ETL mode verified end-to-end; SQL Server ETL adapter awaits Phase 01 live SQL Server verification)
- **Branch:** `phase-03-data-platform` (branched from `phase-02-power-bi`)
- **Date (UTC):** 2026-12-15

## Scope & Architecture
1. **Layered ETL (`revenueguard/etl.py`, `revenueguard/etl_cli.py`):**
   - **Staging / Raw:** `etl_raw_staging` stores every staged row with `(batch_id, table_name, source_row_num, source_row_id, row_sha256, raw_json)` for immutable provenance.
   - **Validation & Quarantine:** `CONTRACTS` enforces required fields, integer types, non-negative/positive constraints, UTC timestamp normalization (`normalize_utc_ts`), business date normalization, `< cutoff` point-in-time boundary, foreign-key existence, and tariff availability. Invalid/orphan/post-cutoff/conflicting rows are routed to `etl_quarantine` with alerts in `etl_quality_alerts`.
   - **Source & Reconciliation Oracle:** Immutable append-only source tables (`tariffs`, `customers`, `partners`, `events`, `invoices`, `payments`, `commissions`, `settlements`) feed full snapshot recomputation (`reconciliation_snapshot`, `exceptions_snapshot`) as correctness oracle.
   - **Watermarks, Idempotence & Locks:** `etl_batches`, `etl_watermarks`, and `pipeline_lock` enforce single-process execution, idempotent retry on identical payload hash, `BatchConflictError` on differing payload bytes for the same `batch_id`, and atomic rollback on failure.
2. **Late-Arrival, Backfill & Correction Policy:**
   - Out-of-order cutoffs (`<= watermark`) raise `OutOfOrderBatchError` unless `allow_backfill=True`.
   - Late-arriving postings (e.g., late payments `< batch_cutoff`) are appended without mutating existing records and automatically refresh aging/overdue controls upon snapshot recomputation.
   - Corrections to existing immutable records are recorded in append-only `etl_corrections` rather than overwriting source ledgers.
3. **API Endpoints (`serve.py`):** Added `GET /api/etl/health` and `GET /api/etl/runs` while preserving all v2 routes.

## Data Lineage
```mermaid
flowchart LR
  CSV["Batch CSVs / SQLite Cutoffs<br/>+ manifest.json"] --> STG["etl_raw_staging<br/>(row_sha256, raw_json)"]
  STG -->|Schema, UTC, FK, Tariff, Cutoff| VAL{"Contract Check"}
  VAL -->|Invalid / Orphan / Post-Cutoff / Conflict| Q["etl_quarantine + etl_quality_alerts"]
  VAL -->|Valid & New| SRC["Immutable Source Ledgers"]
  VAL -->|Exact Duplicate PK+Hash| SKIP["Idempotent Skip"]
  SRC --> REC["reconciliation_snapshot + exceptions_snapshot<br/>(Full Snapshot Oracle)"]
  REC --> META["etl_batches + etl_watermarks + etl_batch_controls"]
  META --> API["GET /api/etl/health & /api/etl/runs"]
```

## Test & Verification Evidence
- `python -m pytest -v` ([phase03_etl_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase03_etl_tests.txt)): **26 passed, 1 skipped** (includes 4 new Phase 03 test suites covering 4-batch golden replay rowwise parity `100,000` events / `8,304` exceptions / `46,681,583` leakage paisa, idempotence, byte-conflict rejection, rollback, quarantine, UTC/late-arrival/backfill, file lock, CLI, and FastAPI endpoints).
- Ingest QA report artifact generated via `python -m revenueguard.etl_cli` in isolated verification (`docs/evidence/phase03_etl_qa.json`).
