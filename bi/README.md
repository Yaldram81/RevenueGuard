# Native Power BI import kit (Windows)

Power BI Desktop is not available in the execution environment. This is a typed import kit, **not a PBIX or verified native report**. The HTML dashboard is the tested report. In Desktop:

1. Create a blank report; create a Text Power Query parameter named `DataFolder` pointing to the absolute Windows path of this `bi/data` directory (no trailing slash).
2. Create seven blank queries named Transactions, Exceptions, Date, Region, Product, Channel, Control. Paste the respective `queries/*.pq` into Advanced Editor. Close & Apply.
3. Set the Date, Region, Product and Channel dimensions on the one side of single-direction relationships to BOTH fact tables, by the matching fields. Relate Control[control_id] to Exceptions[control_id] only. Mark Date as date table. Never relate facts directly.
4. Create the DAX measures in `docs/power_bi.md` and import `theme.json` via View > Themes > Browse. Build the overview with Expected Charges, Potential Leakage, Leakage Rate and Control Exceptions cards; the separate exposure cards; daily trend; control table; date/region/product/channel slicers. Control filter should not change rated-event denominator.
5. Validate 100,000 rated events, 8,304 exceptions, PKR 37,980,806.40 expected charges and PKR 466,815.83 potential leakage. Save as `.pbix` or `.pbip` using Desktop.

Source: https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview and https://learn.microsoft.com/en-us/power-bi/connect-data/service-comma-separated-value-files (Firecrawl research).
