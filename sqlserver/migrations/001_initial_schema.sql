-- Migration 001: Initial RevenueGuard source ledger schema with singleton config and integer paisa constraints.
IF OBJECT_ID('dbo.schema_migrations', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.schema_migrations(
        migration_id varchar(64) NOT NULL CONSTRAINT PK_dbo_schema_migrations PRIMARY KEY,
        description varchar(200) NOT NULL,
        checksum char(64) NOT NULL,
        applied_at datetime2(0) NOT NULL CONSTRAINT DF_schema_migrations_applied_at DEFAULT SYSUTCDATETIME()
    );
END;

IF OBJECT_ID('dbo.config', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.config(
        config_id tinyint NOT NULL CONSTRAINT PK_dbo_config PRIMARY KEY CONSTRAINT DF_dbo_config_id DEFAULT 1,
        cutoff datetime2(0) NOT NULL,
        CONSTRAINT CK_dbo_config_singleton CHECK (config_id = 1)
    );
END;

IF OBJECT_ID('dbo.tariffs', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.tariffs(
        tariff_id varchar(40) NOT NULL CONSTRAINT PK_dbo_tariffs PRIMARY KEY,
        product varchar(30) NOT NULL,
        effective_date date NOT NULL,
        unit_price_paisa bigint NOT NULL CONSTRAINT CK_dbo_tariffs_price CHECK (unit_price_paisa > 0),
        commission_bps int NOT NULL CONSTRAINT CK_dbo_tariffs_bps CHECK (commission_bps BETWEEN 0 AND 10000),
        CONSTRAINT UQ_dbo_tariffs_product_date UNIQUE (product, effective_date)
    );
END;

IF OBJECT_ID('dbo.customers', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.customers(
        customer_id bigint NOT NULL CONSTRAINT PK_dbo_customers PRIMARY KEY,
        home_region varchar(40) NOT NULL,
        activation_date date NOT NULL
    );
END;

IF OBJECT_ID('dbo.partners', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.partners(
        partner_id bigint NOT NULL CONSTRAINT PK_dbo_partners PRIMARY KEY,
        region varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.events', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.events(
        event_id bigint NOT NULL CONSTRAINT PK_dbo_events PRIMARY KEY,
        event_ts datetime2(0) NOT NULL,
        customer_id bigint NOT NULL CONSTRAINT FK_dbo_events_customer REFERENCES dbo.customers(customer_id),
        product varchar(30) NOT NULL,
        channel varchar(30) NOT NULL,
        region varchar(40) NOT NULL,
        partner_id bigint NOT NULL CONSTRAINT FK_dbo_events_partner REFERENCES dbo.partners(partner_id),
        units bigint NOT NULL CONSTRAINT CK_dbo_events_units CHECK (units > 0),
        failed_attempts int NOT NULL CONSTRAINT CK_dbo_events_failed CHECK (failed_attempts >= 0),
        device_changed int NOT NULL CONSTRAINT CK_dbo_events_device CHECK (device_changed IN (0, 1))
    );
    CREATE INDEX ix_events_date ON dbo.events(event_ts);
END;

IF OBJECT_ID('dbo.invoices', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.invoices(
        invoice_id bigint NOT NULL CONSTRAINT PK_dbo_invoices PRIMARY KEY,
        event_id bigint NOT NULL CONSTRAINT FK_dbo_invoices_event REFERENCES dbo.events(event_id),
        invoice_date date NOT NULL,
        due_date date NOT NULL,
        amount_paisa bigint NOT NULL CONSTRAINT CK_dbo_invoices_amount CHECK (amount_paisa >= 0)
    );
    CREATE INDEX ix_invoices_event ON dbo.invoices(event_id);
END;

IF OBJECT_ID('dbo.payments', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.payments(
        payment_id bigint NOT NULL CONSTRAINT PK_dbo_payments PRIMARY KEY,
        invoice_id bigint NOT NULL CONSTRAINT FK_dbo_invoices_payment_invoice REFERENCES dbo.invoices(invoice_id),
        payment_date date NOT NULL,
        amount_paisa bigint NOT NULL CONSTRAINT CK_dbo_payments_amount CHECK (amount_paisa >= 0)
    );
    CREATE INDEX ix_payments_invoice ON dbo.payments(invoice_id);
END;

IF OBJECT_ID('dbo.commissions', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.commissions(
        commission_id bigint NOT NULL CONSTRAINT PK_dbo_commissions PRIMARY KEY,
        event_id bigint NOT NULL CONSTRAINT FK_dbo_commissions_event REFERENCES dbo.events(event_id),
        partner_id bigint NOT NULL CONSTRAINT FK_dbo_commissions_partner REFERENCES dbo.partners(partner_id),
        posting_date date NOT NULL,
        amount_paisa bigint NOT NULL CONSTRAINT CK_dbo_commissions_amount CHECK (amount_paisa >= 0)
    );
    CREATE INDEX ix_commissions_event ON dbo.commissions(event_id);
END;

IF OBJECT_ID('dbo.settlements', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.settlements(
        settlement_id bigint NOT NULL CONSTRAINT PK_dbo_settlements PRIMARY KEY,
        event_id bigint NOT NULL CONSTRAINT UQ_dbo_settlements_event UNIQUE CONSTRAINT FK_dbo_settlements_event REFERENCES dbo.events(event_id),
        partner_id bigint NOT NULL CONSTRAINT FK_dbo_settlements_partner REFERENCES dbo.partners(partner_id),
        settlement_date date NOT NULL,
        expected_paisa bigint NOT NULL CONSTRAINT CK_dbo_settlements_expected CHECK (expected_paisa >= 0),
        received_paisa bigint NOT NULL CONSTRAINT CK_dbo_settlements_received CHECK (received_paisa >= 0)
    );
END;
GO
