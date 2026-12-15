-- Migration 002: Expanded v3 views (explicit missing-tariff detection & point-in-time cutoff filtering)
-- Preserves v2 dbo.reconciliation_snapshot_reference / dbo.control_exceptions_reference untouched.
CREATE OR ALTER VIEW dbo.reconciliation_v3 AS
WITH cfg AS (
    SELECT cutoff, CAST(cutoff AS date) AS cutoff_date FROM dbo.config
),
invoice_totals AS (
    SELECT i.event_id,
           COUNT_BIG(*) AS invoice_count,
           SUM(CAST(i.amount_paisa AS bigint)) AS billed_paisa,
           MIN(i.invoice_id) AS primary_invoice_id
    FROM dbo.invoices i
    CROSS JOIN cfg
    WHERE i.invoice_date < cfg.cutoff_date
    GROUP BY i.event_id
),
payment_totals AS (
    SELECT p.invoice_id,
           SUM(CAST(p.amount_paisa AS bigint)) AS paid_paisa
    FROM dbo.payments p
    CROSS JOIN cfg
    WHERE p.payment_date < cfg.cutoff_date
    GROUP BY p.invoice_id
),
commission_totals AS (
    SELECT c.event_id,
           COUNT_BIG(*) AS commission_count,
           SUM(CAST(c.amount_paisa AS bigint)) AS commission_paid_paisa
    FROM dbo.commissions c
    CROSS JOIN cfg
    WHERE c.posting_date < cfg.cutoff_date
    GROUP BY c.event_id
)
SELECT e.*,
       t.tariff_id,
       CASE WHEN t.tariff_id IS NULL THEN 1 ELSE 0 END AS missing_tariff,
       CASE WHEN t.tariff_id IS NOT NULL THEN CAST(e.units AS bigint) * t.unit_price_paisa ELSE NULL END AS expected_paisa,
       CASE
           WHEN t.tariff_id IS NULL THEN NULL
           WHEN e.channel = 'Retail' THEN (CAST(e.units AS bigint) * t.unit_price_paisa * t.commission_bps + 5000) / 10000
           ELSE CAST(0 AS bigint)
       END AS expected_commission_paisa,
       COALESCE(i.invoice_count, 0) AS invoice_count,
       COALESCE(i.billed_paisa, 0) AS billed_paisa,
       COALESCE(pi.amount_paisa, 0) AS primary_billed_paisa,
       pi.due_date,
       COALESCE(p.paid_paisa, 0) AS paid_paisa,
       COALESCE(c.commission_count, 0) AS commission_count,
       COALESCE(c.commission_paid_paisa, 0) AS commission_paid_paisa,
       s.expected_paisa AS settlement_expected_paisa,
       s.received_paisa AS settlement_received_paisa,
       CASE WHEN DATEADD(hour, 24, e.event_ts) <= cfg.cutoff THEN 1 ELSE 0 END AS billing_mature,
       CASE WHEN pi.due_date < cfg.cutoff_date THEN 1 ELSE 0 END AS payment_overdue
FROM dbo.events e
CROSS JOIN cfg
OUTER APPLY (
    SELECT TOP (1) t.tariff_id, t.unit_price_paisa, t.commission_bps
    FROM dbo.tariffs t
    WHERE t.product = e.product
      AND t.effective_date <= CAST(e.event_ts AS date)
    ORDER BY t.effective_date DESC
) t
LEFT JOIN invoice_totals i ON i.event_id = e.event_id
LEFT JOIN dbo.invoices pi ON pi.invoice_id = i.primary_invoice_id
LEFT JOIN payment_totals p ON p.invoice_id = pi.invoice_id
LEFT JOIN commission_totals c ON c.event_id = e.event_id
LEFT JOIN dbo.settlements s ON s.event_id = e.event_id AND s.settlement_date < cfg.cutoff_date
WHERE e.event_ts < cfg.cutoff;
GO

CREATE OR ALTER VIEW dbo.control_exceptions_v3 AS
SELECT event_id, 'RA00' AS control_id, 'Data quality' AS family, CAST(0 AS bigint) AS exposure_paisa
FROM dbo.reconciliation_v3 WHERE missing_tariff = 1
UNION ALL
SELECT event_id, 'RA01', 'Revenue leakage', expected_paisa
FROM dbo.reconciliation_v3 WHERE missing_tariff = 0 AND invoice_count = 0 AND billing_mature = 1
UNION ALL
SELECT event_id, 'RA02', 'Revenue leakage', expected_paisa - primary_billed_paisa
FROM dbo.reconciliation_v3 WHERE missing_tariff = 0 AND invoice_count > 0 AND primary_billed_paisa < expected_paisa
UNION ALL
SELECT event_id, 'RA03', 'Customer overcharge', primary_billed_paisa - expected_paisa
FROM dbo.reconciliation_v3 WHERE missing_tariff = 0 AND invoice_count > 0 AND primary_billed_paisa > expected_paisa
UNION ALL
SELECT event_id, 'RA04', 'Customer overcharge', billed_paisa - primary_billed_paisa
FROM dbo.reconciliation_v3 WHERE invoice_count > 1
UNION ALL
SELECT event_id, 'RA05', 'Overdue receivable', primary_billed_paisa - paid_paisa
FROM dbo.reconciliation_v3 WHERE payment_overdue = 1 AND paid_paisa < primary_billed_paisa
UNION ALL
SELECT event_id, 'RA06', 'Commission cost', commission_paid_paisa - expected_commission_paisa
FROM dbo.reconciliation_v3 WHERE missing_tariff = 0 AND channel = 'Retail' AND commission_count <= 1 AND commission_paid_paisa > expected_commission_paisa
UNION ALL
SELECT event_id, 'RA07', 'Commission cost',
       CASE WHEN commission_paid_paisa > expected_commission_paisa THEN commission_paid_paisa - expected_commission_paisa ELSE 0 END
FROM dbo.reconciliation_v3 WHERE missing_tariff = 0 AND commission_count > 1
UNION ALL
SELECT event_id, 'RA08', 'Partner settlement', settlement_expected_paisa - settlement_received_paisa
FROM dbo.reconciliation_v3 WHERE settlement_received_paisa < settlement_expected_paisa;
GO
