-- SQLite implementation. Integer paisa; one evidence row per source event.
-- Aggregate each one-to-many ledger BEFORE joining (prevents fan-out/double counting).
CREATE VIEW event_rated AS
SELECT e.*, t.tariff_id, e.units*t.unit_price_paisa AS expected_paisa,
       CASE WHEN e.channel='Retail' THEN (e.units*t.unit_price_paisa*t.commission_bps+5000)/10000 ELSE 0 END AS expected_commission_paisa
FROM events e JOIN tariffs t ON t.product=e.product
 AND t.effective_date=(SELECT MAX(t2.effective_date) FROM tariffs t2 WHERE t2.product=e.product AND t2.effective_date<=date(e.event_ts));
CREATE VIEW invoice_totals AS
SELECT event_id, COUNT(*) invoice_count, SUM(amount_paisa) billed_paisa,
       MIN(invoice_id) primary_invoice_id FROM invoices GROUP BY event_id;
CREATE VIEW payment_totals AS
SELECT invoice_id, SUM(amount_paisa) paid_paisa FROM payments GROUP BY invoice_id;
CREATE VIEW commission_totals AS
SELECT event_id, COUNT(*) commission_count, SUM(amount_paisa) commission_paid_paisa FROM commissions GROUP BY event_id;
CREATE VIEW reconciled AS
SELECT e.*, COALESCE(i.invoice_count,0) invoice_count, COALESCE(i.billed_paisa,0) billed_paisa,
       COALESCE(pi.amount_paisa,0) primary_billed_paisa, pi.due_date,
       COALESCE(p.paid_paisa,0) paid_paisa,
       COALESCE(c.commission_count,0) commission_count, COALESCE(c.commission_paid_paisa,0) commission_paid_paisa,
       s.expected_paisa settlement_expected_paisa, s.received_paisa settlement_received_paisa,
       CASE WHEN datetime(e.event_ts,'+24 hours') <= (SELECT cutoff FROM config) THEN 1 ELSE 0 END AS billing_mature,
       CASE WHEN pi.due_date < date((SELECT cutoff FROM config)) THEN 1 ELSE 0 END AS payment_overdue
FROM event_rated e LEFT JOIN invoice_totals i ON i.event_id=e.event_id
LEFT JOIN invoices pi ON pi.invoice_id=i.primary_invoice_id LEFT JOIN payment_totals p ON p.invoice_id=pi.invoice_id
LEFT JOIN commission_totals c ON c.event_id=e.event_id LEFT JOIN settlements s ON s.event_id=e.event_id;
-- Mutually exclusive missing/underbilled/overbilled primary invoice controls.
-- Duplicate invoice and duplicate commission use their own control, not a second variance on the same money.
CREATE VIEW control_exceptions AS
SELECT event_id,'RA01' control_id,'Missing mature invoice' control_name,'Revenue leakage' family,expected_paisa exposure_paisa FROM reconciled WHERE invoice_count=0 AND billing_mature=1
UNION ALL SELECT event_id,'RA02','Underbilling','Revenue leakage',expected_paisa-primary_billed_paisa FROM reconciled WHERE invoice_count>0 AND primary_billed_paisa<expected_paisa
UNION ALL SELECT event_id,'RA03','Overbilling','Customer overcharge',primary_billed_paisa-expected_paisa FROM reconciled WHERE invoice_count>0 AND primary_billed_paisa>expected_paisa
UNION ALL SELECT event_id,'RA04','Duplicate invoice','Customer overcharge',billed_paisa-primary_billed_paisa FROM reconciled WHERE invoice_count>1
UNION ALL SELECT event_id,'RA05','Overdue payment','Overdue receivable',primary_billed_paisa-paid_paisa FROM reconciled WHERE payment_overdue=1 AND paid_paisa<primary_billed_paisa
UNION ALL SELECT event_id,'RA06','Commission overpayment','Commission cost',commission_paid_paisa-expected_commission_paisa FROM reconciled WHERE channel='Retail' AND commission_count<=1 AND commission_paid_paisa>expected_commission_paisa
UNION ALL SELECT event_id,'RA07','Duplicate commission','Commission cost',MAX(commission_paid_paisa-expected_commission_paisa,0) FROM reconciled WHERE commission_count>1
UNION ALL SELECT event_id,'RA08','Settlement shortfall','Partner settlement',settlement_expected_paisa-settlement_received_paisa FROM reconciled WHERE settlement_received_paisa<settlement_expected_paisa;
