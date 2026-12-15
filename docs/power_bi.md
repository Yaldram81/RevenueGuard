# Power BI and Excel integration

The native `.pbix` file is not included; Power BI Desktop was not available for execution. These reproducible CSV exports, dimensional model and DAX examples enable a native report on Windows. The delivered HTML dashboard is already interactive and tested.

## Import and modelling

1. In Power BI Desktop, Get Data > Text/CSV: import `outputs/transaction_cube.csv` and `outputs/exception_cube.csv`; rename queries `Transactions` and `Exceptions`.
2. In Power Query set `date` to Date, `region`, `product`, `channel`, `control_id`, `family` to Text, amounts and counts to Whole Number (64-bit). Do not join the fact tables directly.
3. Create date, region, product, channel dimensions, with one-to-many single-direction relationships from dimension to both facts. A Control dimension can relate to Exceptions only. Create Date using `CALENDAR(DATE(2026,9,1),DATE(2026,12,14))`. Use distinct values from Transactions for region/product/channel; verify that all exception dimension keys exist in Transactions. Mark the calendar as a date table. Region and product slicers must use dimension fields rather than one fact.
4. Use the following DAX measures. Amounts are integer paisa converted to PKR only at display.

```dax
Expected Charges PKR = DIVIDE(SUM(Transactions[expected_paisa]),100)
Primary Billed PKR = DIVIDE(SUM(Transactions[primary_billed_paisa]),100)
Rated Events = SUM(Transactions[events])
Control Exceptions = SUM(Exceptions[count])
Potential Leakage PKR = CALCULATE(DIVIDE(SUM(Exceptions[exposure_paisa]),100), Exceptions[family] = "Revenue leakage")
Leakage Rate = DIVIDE([Potential Leakage PKR],[Expected Charges PKR])
Overdue Receivable PKR = CALCULATE(DIVIDE(SUM(Exceptions[exposure_paisa]),100), Exceptions[family] = "Overdue receivable")
Customer Overcharge PKR = CALCULATE(DIVIDE(SUM(Exceptions[exposure_paisa]),100), Exceptions[family] = "Customer overcharge")
Commission Cost PKR = CALCULATE(DIVIDE(SUM(Exceptions[exposure_paisa]),100), Exceptions[family] = "Commission cost")
Settlement Shortfall PKR = CALCULATE(DIVIDE(SUM(Exceptions[exposure_paisa]),100), Exceptions[family] = "Partner settlement")
```

Build cards for expected charges, potential leakage, leakage rate and exceptions. Add trend lines by calendar date, a control table using control ID, and separate cards for each family; no grand exposure total. Use `control_exceptions.csv` for detail and `fraud_metrics.csv` as a disconnected snapshot evaluation table. The operational fraud metrics are computed on the chronological holdout and should not change with overview filters. A flat exception extract can be filtered using Excel pivot tables or Power Query. Check unfiltered totals against README/summary.json before sharing.

Optional SQL Server adaptation: import normalized tables from SQLite via CSV exports or a validated connector. Use `sql/sql_server_reference.sql` to adapt the control views, verify equivalent data types, date cutoffs, unique keys and expected charge calculations. That script has not been run on SQL Server. SSIS/SSRS integration is a future extension rather than a claimed skill or completed deliverable.
