-- Reference T-SQL adaptation, NOT executed on SQL Server.
-- Assumes tables in dbo with corresponding names/columns, DATE/DATETIME2 types,
-- BIGINT paisa/IDs, single cutoff in dbo.config, UNIQUE(product,effective_date),
-- one settlement per event and independently validated source cutoff.
CREATE OR ALTER VIEW dbo.reconciliation_snapshot_reference AS
WITH invoice_totals AS (SELECT event_id, COUNT_BIG(*) invoice_count, SUM(CAST(amount_paisa AS BIGINT)) billed_paisa, MIN(invoice_id) primary_invoice_id FROM dbo.invoices GROUP BY event_id),
payment_totals AS (SELECT invoice_id,SUM(CAST(amount_paisa AS BIGINT)) paid_paisa FROM dbo.payments GROUP BY invoice_id),
commission_totals AS (SELECT event_id,COUNT_BIG(*) commission_count,SUM(CAST(amount_paisa AS BIGINT)) commission_paid_paisa FROM dbo.commissions GROUP BY event_id)
SELECT e.*,t.tariff_id,CAST(e.units AS BIGINT)*t.unit_price_paisa AS expected_paisa,
CASE WHEN e.channel='Retail' THEN (CAST(e.units AS BIGINT)*t.unit_price_paisa*t.commission_bps+5000)/10000 ELSE 0 END expected_commission_paisa,
COALESCE(i.invoice_count,0) invoice_count,COALESCE(i.billed_paisa,0) billed_paisa,COALESCE(pi.amount_paisa,0) primary_billed_paisa,pi.due_date,COALESCE(p.paid_paisa,0) paid_paisa,
COALESCE(c.commission_count,0) commission_count,COALESCE(c.commission_paid_paisa,0) commission_paid_paisa,s.expected_paisa settlement_expected_paisa,s.received_paisa settlement_received_paisa,
CASE WHEN DATEADD(hour,24,e.event_ts)<=(SELECT cutoff FROM dbo.config) THEN 1 ELSE 0 END billing_mature,
CASE WHEN pi.due_date<CAST((SELECT cutoff FROM dbo.config) AS date) THEN 1 ELSE 0 END payment_overdue
FROM dbo.events e
CROSS APPLY (SELECT TOP (1) tariff_id,unit_price_paisa,commission_bps FROM dbo.tariffs t WHERE t.product=e.product AND t.effective_date<=CAST(e.event_ts AS date) ORDER BY t.effective_date DESC) t
LEFT JOIN invoice_totals i ON i.event_id=e.event_id LEFT JOIN dbo.invoices pi ON pi.invoice_id=i.primary_invoice_id LEFT JOIN payment_totals p ON p.invoice_id=pi.invoice_id LEFT JOIN commission_totals c ON c.event_id=e.event_id LEFT JOIN dbo.settlements s ON s.event_id=e.event_id;
GO
CREATE OR ALTER VIEW dbo.control_exceptions_reference AS
SELECT event_id,'RA01' control_id,'Revenue leakage' family,expected_paisa exposure_paisa FROM dbo.reconciliation_snapshot_reference WHERE invoice_count=0 AND billing_mature=1
UNION ALL SELECT event_id,'RA02','Revenue leakage',expected_paisa-primary_billed_paisa FROM dbo.reconciliation_snapshot_reference WHERE invoice_count>0 AND primary_billed_paisa<expected_paisa
UNION ALL SELECT event_id,'RA03','Customer overcharge',primary_billed_paisa-expected_paisa FROM dbo.reconciliation_snapshot_reference WHERE invoice_count>0 AND primary_billed_paisa>expected_paisa
UNION ALL SELECT event_id,'RA04','Customer overcharge',billed_paisa-primary_billed_paisa FROM dbo.reconciliation_snapshot_reference WHERE invoice_count>1
UNION ALL SELECT event_id,'RA05','Overdue receivable',primary_billed_paisa-paid_paisa FROM dbo.reconciliation_snapshot_reference WHERE payment_overdue=1 AND paid_paisa<primary_billed_paisa
UNION ALL SELECT event_id,'RA06','Commission cost',commission_paid_paisa-expected_commission_paisa FROM dbo.reconciliation_snapshot_reference WHERE channel='Retail' AND commission_count<=1 AND commission_paid_paisa>expected_commission_paisa
UNION ALL SELECT event_id,'RA07','Commission cost',CASE WHEN commission_paid_paisa>expected_commission_paisa THEN commission_paid_paisa-expected_commission_paisa ELSE 0 END FROM dbo.reconciliation_snapshot_reference WHERE commission_count>1
UNION ALL SELECT event_id,'RA08','Partner settlement',settlement_expected_paisa-settlement_received_paisa FROM dbo.reconciliation_snapshot_reference WHERE settlement_received_paisa<settlement_expected_paisa;
GO
