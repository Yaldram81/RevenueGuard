# Phase 02 | Native Power BI and Excel Analyst Pack

- **Status:** **PASS (Verified Native in Power BI Desktop `2.161.732.0` on Windows + Excel Workbook Formula/Cache QA)**
- **Date (UTC):** 2026-12-15

## Scope & Deliverables
1. **Native Power BI Project (`bi/RevenueGuard.pbip`):**
   - Created natively in Power BI Desktop `2.161.732.0` using PBIR (`bi/as.Report/`) and TMDL (`bi/as.SemanticModel/`).
   - Imports all 10 typed tables (`Transactions`, `Exceptions`, `ExceptionDetail`, `Date`, `Region`, `Product`, `Channel`, `Control`, `Partner`, `FraudSnapshot`) via `DataFolder` Power Query parameter, with `Date` marked as Date Table, 15 single-direction `1:*` relationships (no fact-to-fact joins; `Control` related to `Exceptions` & `ExceptionDetail` only; `FraudSnapshot` disconnected), `_Measures` with 12 PKR/exposure/invariance measures, and `RevenueGuard_Assurance` theme.
   - Local caches (`.pbi/cache.abf`, `.pbi/localSettings.json`) excluded from Git via `.gitignore`; clean text PBIP definitions committed.
2. **Supporting BI Kit & SQL Server Path:**
   - [build_kit.py](file:///F:/RevenueGuard_v3/bi/build_kit.py), [tmdl_part1_tables_and_rels.tmdl](file:///F:/RevenueGuard_v3/bi/tmdl_part1_tables_and_rels.tmdl), [tmdl_measures.tmdl](file:///F:/RevenueGuard_v3/bi/tmdl_measures.tmdl), [dax_qa_queries.dax](file:///F:/RevenueGuard_v3/bi/dax_qa_queries.dax), [DATA_DICTIONARY.md](file:///F:/RevenueGuard_v3/bi/DATA_DICTIONARY.md), and optional SQL Server M templates in `bi/queries_sqlserver/`.
3. **Excel Workbook QA (`outputs/RevenueGuard_Reconciliation.xlsx`):**
   - Verified all 8 sheets, 10 Executive KPIs, 8 Control variances, 16 Evidence sample recomputations, 8 QA checks (`PASS`), and zero Excel formula error tokens (`tests/test_bi_and_workbook.py`).

## Native Verification Evidence
- Native DAX Query View screenshot: [powerbi_dax_qa.png](file:///F:/RevenueGuard_v3/docs/evidence/powerbi_dax_qa.png) — confirmed `100,000` rated events, `8,304` control exceptions, `PKR 37,980,806.40` expected charges, `PKR 466,815.83` potential leakage, and `RA01` filter invariance (`Rated Events = 100,000`).
- Native Report Overview screenshot: [powerbi_overview.png](file:///F:/RevenueGuard_v3/docs/evidence/powerbi_overview.png) (7 visuals with `RevenueGuard_Assurance` theme).
- Automated Python BI & Excel QA: `tests/test_bi_and_workbook.py` (**3 passed**).
