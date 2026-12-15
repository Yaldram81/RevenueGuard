-- SQLite v3 edge-case-safe views: preserves v2 controls.sql intact while adding
-- explicit missing-tariff handling (LEFT JOIN, no silent drop) and strict cutoff filtering.
CREATE VIEW IF NOT EXISTS event_rated_v3 AS
SELECT e.*,
       t.tariff_id,
       CASE WHEN t.tariff_id IS NULL THEN 1 ELSE 0 END AS missing_tariff,
       CASE WHEN t.tariff_id IS NOT NULL THEN e.units * t.unit_price_paisa ELSE NULL END AS expected_paisa,
       CASE
           WHEN t.tariff_id IS NULL THEN NULL
           WHEN e.channel = 'Retail' THEN (e.units * t.unit_price_paisa * t.commission_bps + 5000) / 10000
           ELSE 0
       END AS expected_commission_paisa
FROM events e
LEFT JOIN tariffs t
  ON t.product = e.product
 AND t.effective_date = (
     SELECT MAX(t2.effective_date)
     FROM tariffs t2
     WHERE t2.product = e.product
       AND t2.effective_date <= date(e.event_ts)
 )
WHERE e.event_ts < (SELECT cutoff FROM config);

CREATE VIEW IF NOT EXISTS invoice_totals_v3 AS
SELECT event_id, COUNT(*) AS invoice_count, SUM(amount_paisa) AS billed_paisa, MIN(invoice_id) AS primary_invoice_id
FROM invoices
WHERE invoice_date < date((SELECT cutoff FROM config))
GROUP BY event_id;

CREATE VIEW IF NOT EXISTS payment_totals_v3 AS
SELECT invoice_id, SUM(amount_paisa) AS paid_paisa
FROM payments
WHERE payment_date < date((SELECT cutoff FROM config))
GROUP BY invoice_id;

CREATE VIEW IF NOT EXISTS commission_totals_v3 AS
SELECT event_id, COUNT(*) AS commission_count, SUM(amount_paisa) AS commission_paid_paisa
FROM commissions
WHERE posting_date < date((SELECT cutoff FROM config))
GROUP BY event_id;

CREATE VIEW IF NOT EXISTS reconciled_v3 AS
SELECT e.*,
       COALESCE(i.invoice_count, 0) AS invoice_count,
       COALESCE(i.billed_paisa, 0) AS billed_paisa,
       COALESCE(pi.amount_paisa, 0) AS primary_billed_paisa,
       pi.due_date,
       COALESCE(p.paid_paisa, 0) AS paid_paisa,
       COALESCE(c.commission_count, 0) AS commission_count,
       COALESCE(c.commission_paid_paisa, 0) AS commission_paid_paisa,
       s.expected_paisa AS settlement_expected_paisa,
       s.received_paisa AS settlement_received_paisa,
       CASE WHEN datetime(e.event_ts, '+24 hours') <= (SELECT cutoff FROM config) THEN 1 ELSE 0 END AS billing_mature,
       CASE WHEN pi.due_date < date((SELECT cutoff FROM config)) THEN 1 ELSE 0 END AS payment_overdue
FROM event_rated_v3 e
LEFT JOIN invoice_totals_v3 i ON i.event_id = e.event_id
LEFT JOIN invoices pi ON pi.invoice_id = i.primary_invoice_id
LEFT JOIN payment_totals_v3 p ON p.invoice_id = pi.invoice_id
LEFT JOIN commission_totals_v3 c ON c.event_id = e.event_id
LEFT JOIN settlements s ON s.event_id = e.event_id AND s.settlement_date < date((SELECT cutoff FROM config));

CREATE VIEW IF NOT EXISTS control_exceptions_v3 AS
SELECT event_id, 'RA00' AS control_id, 'Missing tariff' AS control_name, 'Data quality' AS family, 0 AS exposure_paisa
FROM reconciled_v3 WHERE missing_tariff = 1
UNION ALL SELECT event_id, 'RA01', 'Missing mature invoice', 'Revenue leakage', expected_paisa
FROM reconciled_v3 WHERE missing_tariff = 0 AND invoice_count = 0 AND billing_mature = 1
UNION ALL SELECT event_id, 'RA02', 'Underbilling', 'Revenue leakage', expected_paisa - primary_billed_paisa
FROM reconciled_v3 WHERE missing_tariff = 0 AND invoice_count > 0 AND primary_billed_paisa < expected_paisa
UNION ALL SELECT event_id, 'RA03', 'Overbilling', 'Customer overcharge', primary_billed_paisa - expected_paisa
FROM reconciled_v3 WHERE missing_tariff = 0 AND invoice_count > 0 AND primary_billed_paisa > expected_paisa
UNION ALL SELECT event_id, 'RA04', 'Duplicate invoice', 'Customer overcharge', billed_paisa - primary_billed_paisa
FROM reconciled_v3 WHERE invoice_count > 1
UNION ALL SELECT event_id, 'RA05', 'Overdue payment', 'Overdue receivable', primary_billed_paisa - paid_paisa
FROM reconciled_v3 WHERE payment_overdue = 1 AND paid_paisa < primary_billed_paisa
UNION ALL SELECT event_id, 'RA06', 'Commission overpayment', 'Commission cost', commission_paid_paisa - expected_commission_paisa
FROM reconciled_v3 WHERE missing_tariff = 0 AND channel = 'Retail' AND commission_count <= 1 AND commission_paid_paisa > expected_commission_paisa
UNION ALL SELECT event_id, 'RA07', 'Duplicate commission', 'Commission cost', MAX(commission_paid_paisa - expected_commission_paisa, 0)
FROM reconciled_v3 WHERE missing_tariff = 0 AND commission_count > 1
UNION ALL SELECT event_id, 'RA08', 'Settlement shortfall', 'Partner settlement', settlement_expected_paisa - settlement_received_paisa
FROM reconciled_v3 WHERE settlement_received_paisa < settlement_expected_paisa;
