-- Migration 003: Covering nonclustered indexes for T-SQL reconciliation and reporting queries.
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_tariffs_product_eff' AND object_id = OBJECT_ID('dbo.tariffs'))
    CREATE INDEX ix_tariffs_product_eff ON dbo.tariffs(product, effective_date DESC) INCLUDE (tariff_id, unit_price_paisa, commission_bps);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_events_ts_region_cov' AND object_id = OBJECT_ID('dbo.events'))
    CREATE INDEX ix_events_ts_region_cov ON dbo.events(event_ts, region) INCLUDE (product, channel, units, partner_id, customer_id);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_invoices_event_cov' AND object_id = OBJECT_ID('dbo.invoices'))
    CREATE INDEX ix_invoices_event_cov ON dbo.invoices(event_id) INCLUDE (amount_paisa, due_date, invoice_date);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_payments_invoice_cov' AND object_id = OBJECT_ID('dbo.payments'))
    CREATE INDEX ix_payments_invoice_cov ON dbo.payments(invoice_id) INCLUDE (amount_paisa, payment_date);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_commissions_event_cov' AND object_id = OBJECT_ID('dbo.commissions'))
    CREATE INDEX ix_commissions_event_cov ON dbo.commissions(event_id) INCLUDE (amount_paisa, posting_date);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_settlements_event_cov' AND object_id = OBJECT_ID('dbo.settlements'))
    CREATE INDEX ix_settlements_event_cov ON dbo.settlements(event_id) INCLUDE (expected_paisa, received_paisa, settlement_date);
GO
