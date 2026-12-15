# Phase 02 | Native Power BI and Excel Analyst Pack

- **Status:** **BLOCKED / NOT RUN (native Power BI Desktop)** — BI import kit, 10 typed Power Query scripts, SQL Server Power Query templates, TMDL measures, DAX QA queries, Data Dictionary, and full Excel workbook formula/cache QA tests are completed and verified; native `.pbip`/`.pbix` creation & refresh in Power BI Desktop awaits Desktop installation on Windows.
- **Branch:** `phase-02-power-bi` (branched from `phase-01-sqlserver-parity`)
- **Date (UTC):** 2026-12-15

## Scope & Plan
1. Extend `bi/build_kit.py` while preserving all v2 golden aggregates (`100,000` events, `8,304` exceptions, `3,798,080,640` expected paisa, `46,681,583` leakage paisa) and existing HTML dashboard intact.
2. Add `Partner` dimension, `ExceptionDetail` drill-through fact (`8,304` rows), and disconnected `FraudSnapshot` evaluation table, plus optional `bi/queries_sqlserver/*.pq` templates.
3. Author ready-to-apply `bi/tmdl_measures.tmdl` (TMDL View), `bi/dax_qa_queries.dax` (DAX Query View), `bi/DATA_DICTIONARY.md`, and step-by-step Desktop `.pbip` instructions in `bi/README.md`.
4. Verify all 8 sheets, 10 Executive KPIs, 8 Control variances, 16 Evidence sample recomputations, 8 QA checks, and absence of Excel error tokens in `outputs/RevenueGuard_Reconciliation.xlsx`.
5. Do **not** manufacture or guess a `.pbix` or `.pbip` JSON file without Power BI Desktop.

## Test & Verification Evidence
- `python bi/build_kit.py`: Exit `0` — verified dimension coverage (`Date`, `Region`, `Product`, `Channel`, `Control`, `Partner`) and all 4 golden aggregates.
- `python -m pytest -v` ([phase02_bi_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase02_bi_tests.txt)): Exit `0` — **22 passed, 1 skipped in 12.49s** (includes `tests/test_bi_and_workbook.py`: BI kit build, TMDL/DAX QA checks, 10 Executive KPIs, 8 Control variances, 16 Evidence checks, 8 QA checks, zero Excel formula errors).
- Native Power BI Desktop `.pbip` creation, refresh, slicer/drill-through checks, and screenshots: **NOT RUN / BLOCKED** until Power BI Desktop finishes installing.

## Phase 02 Gate Checklist
- [x] Typed Power Query M scripts (CSV + SQL Server templates), TMDL measures, DAX QA queries, Data Dictionary, and Excel workbook QA verified
- [x] HTML dashboard (`static/dashboard.html`) and v2 outputs preserved untouched
- [ ] Blank `.pbip` created in Power BI Desktop, refreshed without errors, 7 pages built, DAX QA verified, and native screenshots captured — **BLOCKED (awaiting Power BI Desktop)**
