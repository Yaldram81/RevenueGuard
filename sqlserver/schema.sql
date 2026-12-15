-- Execute only against a fresh, dedicated SQL Server database. No DROP/DELETE.
CREATE TABLE dbo.config(cutoff datetime2 NOT NULL);
CREATE TABLE dbo.tariffs(tariff_id varchar(40) PRIMARY KEY,product varchar(30) NOT NULL,effective_date date NOT NULL,unit_price_paisa bigint NOT NULL CHECK(unit_price_paisa>0),commission_bps int NOT NULL CHECK(commission_bps BETWEEN 0 AND 10000),UNIQUE(product,effective_date));
CREATE TABLE dbo.customers(customer_id bigint PRIMARY KEY,home_region varchar(40) NOT NULL,activation_date date NOT NULL);
CREATE TABLE dbo.partners(partner_id bigint PRIMARY KEY,region varchar(40) NOT NULL);
CREATE TABLE dbo.events(event_id bigint PRIMARY KEY,event_ts datetime2 NOT NULL,customer_id bigint NOT NULL REFERENCES dbo.customers(customer_id),product varchar(30) NOT NULL,channel varchar(30) NOT NULL,region varchar(40) NOT NULL,partner_id bigint NOT NULL REFERENCES dbo.partners(partner_id),units bigint NOT NULL CHECK(units>0),failed_attempts int NOT NULL CHECK(failed_attempts>=0),device_changed int NOT NULL CHECK(device_changed IN(0,1)));
CREATE TABLE dbo.invoices(invoice_id bigint PRIMARY KEY,event_id bigint NOT NULL REFERENCES dbo.events(event_id),invoice_date date NOT NULL,due_date date NOT NULL,amount_paisa bigint NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE dbo.payments(payment_id bigint PRIMARY KEY,invoice_id bigint NOT NULL REFERENCES dbo.invoices(invoice_id),payment_date date NOT NULL,amount_paisa bigint NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE dbo.commissions(commission_id bigint PRIMARY KEY,event_id bigint NOT NULL REFERENCES dbo.events(event_id),partner_id bigint NOT NULL REFERENCES dbo.partners(partner_id),posting_date date NOT NULL,amount_paisa bigint NOT NULL CHECK(amount_paisa>=0));
CREATE TABLE dbo.settlements(settlement_id bigint PRIMARY KEY,event_id bigint UNIQUE NOT NULL REFERENCES dbo.events(event_id),partner_id bigint NOT NULL REFERENCES dbo.partners(partner_id),settlement_date date NOT NULL,expected_paisa bigint NOT NULL CHECK(expected_paisa>=0),received_paisa bigint NOT NULL CHECK(received_paisa>=0));
CREATE INDEX ix_events_date ON dbo.events(event_ts);
CREATE INDEX ix_invoices_event ON dbo.invoices(event_id);
CREATE INDEX ix_payments_invoice ON dbo.payments(invoice_id);
CREATE INDEX ix_commissions_event ON dbo.commissions(event_id);
