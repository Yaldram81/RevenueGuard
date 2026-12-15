# Phase 04 | Versioned Control Catalog and Risk Analytics

- **Status:** **PASS**
- **Branch:** `phase-04-assurance-controls` (branched from `phase-03-data-platform`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Versioned Control Registry & Allow-Listed Runner (`revenueguard/controls.py`):**
   - Preserves `RA01`–`RA08` (`v1.0.0`) with exact golden parity (`8,304` exceptions, `46,681,583` leakage paisa).
   - Adds `RA09`–`RA16` (`v2.0.0`): missing/overlapping tariff (`RA09`), payment overage/duplicate payment (`RA10`), non-retail commission (`RA11`), missing/underpaid retail commission (`RA12`), missing/delayed retail settlement (`RA13`), settlement mismatch against separate `partner_contracts` (`RA14`), suspicious credits/reversals in `adjustments` (`RA15`), and tariff change preflight (`RA16`).
   - Records immutable `control_runs`, `control_run_stats` (explicitly distinguishing `skipped` / `failed` from `0` exceptions and tracking `eligible_population` & `coverage_rate`), and `control_run_exceptions` (deduplicated by `(run_id, event_id, control_id)` with `recurrence_count`).
   - Enforces parameter validation (`threshold_paisa` bounds, ISO `as_of_cutoff`, allow-listed `control_id`s only — never arbitrary user SQL).
   - Separates `approved_correction_ledger` from detection exposure; never claims TM Forum or legal/accounting compliance.
2. **Extended v2 Simulator (`revenueguard/generate_v2.py`):**
   - Preserves `revenueguard/generate.py` (`seed=42`) untouched while generating a separate extended fixture (`partner_contracts`, `adjustments`, positive & clean negative cases for `RA09`–`RA16`).
3. **API & Catalog Export (`serve.py`, `docs/evidence/control_catalog_v2.json`):**
   - Added `GET /api/controls/catalog`, `GET /api/controls/runs`, and `GET /api/controls/analytics` (keeping financial families strictly separate).

## Test & Verification Evidence
- `python -m pytest -v` ([phase04_control_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase04_control_tests.txt)): **30 passed, 1 skipped** (4 new Phase 04 suites verifying golden parity, skip-vs-zero distinction, recurrence tracking, `RA09`–`RA16` positive/negative truth, parameter validation, recovery ledger separation, catalog export, and `/api/controls/*` endpoints).
- Exported catalog: [control_catalog_v2.json](file:///F:/RevenueGuard_v3/docs/evidence/control_catalog_v2.json).
