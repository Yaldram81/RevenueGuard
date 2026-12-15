# Native Power BI Import & PBIP Build Kit (Windows)

> **Native Verification Status:** **BLOCKED / NOT RUN** — Power BI Desktop is not installed on this workstation yet. This kit provides tested CSV/M data sources, SQL Server M templates, TMDL measures, DAX QA queries, and theme definitions, **not a manufactured PBIX/PBIP**.

## 1. Create the Native PBIP in Power BI Desktop
1. Open **Power BI Desktop** (Windows) and enable **Power BI Project (.pbip)** and **TMDL view** preview features if needed, or save a blank report as `bi/RevenueGuard.pbip` (which generates the native `.SemanticModel` TMDL + `.Report` PBIR folder structure).
2. Create a Text Power Query parameter named `DataFolder` set to the absolute Windows path of `bi/data` (no trailing slash, e.g., `F:\RevenueGuard_v3\bi\data`).
3. Create 10 blank queries (`Transactions`, `Exceptions`, `ExceptionDetail`, `Date`, `Region`, `Product`, `Channel`, `Control`, `Partner`, `FraudSnapshot`) and paste the matching `bi/queries/*.pq` scripts into Advanced Editor. Close & Apply.
4. *(Optional SQL Server refresh path after Phase 01 passes)*: Create parameters `SqlServerHost` and `SqlServerDatabase` and swap `Transactions`, `Exceptions`, `Partner` with `bi/queries_sqlserver/*.pq`.
5. Configure single-direction `1:*` relationships (no fact-to-fact relationships):
   - `Date[date]`, `Region[region]`, `Product[product]`, `Channel[channel]` -> `Transactions`, `Exceptions`, `ExceptionDetail`
   - `Control[control_id]` -> `Exceptions[control_id]`, `ExceptionDetail[control_id]` **only**
   - `Partner[partner_id]` -> `ExceptionDetail[partner_id]`
   - Mark `Date` as Date Table (`Date[date]`). Leave `FraudSnapshot` disconnected.
6. Open **TMDL View** and apply [tmdl_measures.tmdl](file:///F:/RevenueGuard_v3/bi/tmdl_measures.tmdl). Import [theme.json](file:///F:/RevenueGuard_v3/bi/theme.json) via **View > Themes > Browse for themes**.

## 2. Seven Required Report Pages
1. **Executive overview**: KPIs (`Rated Events`, `Expected Charges PKR`, `Potential Leakage PKR`, `Leakage Rate`, `Control Exceptions`), separate family cards (no grand sum), daily trend, `Snapshot Banner`.
2. **Revenue leakage and billing**: `RA01` + `RA02` breakdown by region/product/channel and `RA03` + `RA04` overcharge separation.
3. **Collections and aging**: `Overdue Receivable PKR` (`RA05`), region/product splits.
4. **Commission & settlement**: `Commission Cost PKR` (`RA06` + `RA07`) and `Settlement Shortfall PKR` (`RA08`) by `Partner`.
5. **Control effectiveness**: `Control` slicer + `RA01`–`RA08` table verifying `Rated Events` stays `100,000` when filtering `Control`.
6. **Fraud model and review queue**: Disconnected `FraudSnapshot` visual (`Rules`, `Isolation Forest`, `Hybrid` precision/recall/AP/ROC-AUC, split & version metadata).
7. **Investigation drill-through and evidence**: Drill-through target on `Control[control_id]` / `Partner[partner_id]` showing `ExceptionDetail` rows (`event_id`, `event_ts`, `exposure_paisa`).

## 3. Native Verification & Git Hygiene
- Run all 4 queries in [dax_qa_queries.dax](file:///F:/RevenueGuard_v3/bi/dax_qa_queries.dax) in **DAX Query View** and confirm:
  - `Rated Events = 100,000`, `Control Exceptions = 8,304`, `Expected Charges PKR = 37,980,806.40`, `Potential Leakage PKR = 466,815.83`.
  - Filtering `Control[control_id] = "RA01"` changes `Control Exceptions` to `778` while keeping `Rated Events = 100,000`.
- Save screenshots into `docs/evidence/powerbi_*.png` and commit `.pbip` text definitions excluding `.pbi/localSettings.json` and cache/credential files.
