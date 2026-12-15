-- Executable against outputs/assurance.sqlite. All source amounts are integer paisa.
-- 1. Source-to-bill reconciliation by control and region.
SELECT e.region, x.control_id, x.control_name, COUNT(*) AS exceptions,
       ROUND(SUM(x.exposure_paisa)/100.0,2) AS exposure_pkr
FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id
GROUP BY e.region,x.control_id,x.control_name ORDER BY e.region,exposure_pkr DESC;
-- 2. Daily revenue, primary bills and potential leakage (no many-to-many join).
WITH charges AS (SELECT date(event_ts) AS day, SUM(expected_paisa) expected, SUM(primary_billed_paisa) billed FROM reconciliation_snapshot GROUP BY date(event_ts)),
leakage AS (SELECT date(e.event_ts) AS day, SUM(x.exposure_paisa) leakage FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id WHERE x.family='Revenue leakage' GROUP BY date(e.event_ts))
SELECT c.day,c.expected/100.0 AS expected_pkr,c.billed/100.0 AS billed_pkr,COALESCE(l.leakage,0)/100.0 AS leakage_pkr,100.0*COALESCE(l.leakage,0)/NULLIF(c.expected,0) AS leakage_percent FROM charges c LEFT JOIN leakage l ON c.day=l.day ORDER BY c.day;
-- 3. Rank highest-value leakage exceptions within each region.
WITH ranked AS (SELECT e.region,x.event_id,x.control_id,x.exposure_paisa,ROW_NUMBER() OVER(PARTITION BY e.region ORDER BY x.exposure_paisa DESC,x.event_id) AS rank_in_region FROM exceptions_snapshot x JOIN events e ON e.event_id=x.event_id WHERE x.family='Revenue leakage')
SELECT region,event_id,control_id,exposure_paisa/100.0 AS exposure_pkr,rank_in_region FROM ranked WHERE rank_in_region<=10;
-- 4. Collection ageing on primary invoices only.
SELECT CASE WHEN julianday(date((SELECT cutoff FROM config)))-julianday(due_date)<=7 THEN '1-7' WHEN julianday(date((SELECT cutoff FROM config)))-julianday(due_date)<=30 THEN '8-30' ELSE '31+' END AS days_overdue_band,COUNT(*) AS invoices,SUM(primary_billed_paisa-paid_paisa)/100.0 AS receivable_pkr FROM reconciliation_snapshot WHERE payment_overdue=1 AND paid_paisa<primary_billed_paisa GROUP BY days_overdue_band;
-- 5. Investigation backlog, no misleading combined financial total.
SELECT category,status,severity,COUNT(*) AS cases FROM cases GROUP BY category,status,severity ORDER BY category,status,severity;
