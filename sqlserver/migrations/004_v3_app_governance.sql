-- Migration 004: v3 Authenticated sessions, RBAC users, case workflow, preventive posting gate,
-- simulated correction ledger, and append-only audit triggers for full SQL Server application mode.

IF OBJECT_ID('dbo.auth_users', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.auth_users(
        user_id varchar(40) NOT NULL CONSTRAINT PK_dbo_auth_users PRIMARY KEY,
        username varchar(64) NOT NULL CONSTRAINT UQ_dbo_auth_users_username UNIQUE,
        role varchar(20) NOT NULL CONSTRAINT CK_dbo_auth_users_role CHECK (role IN ('Viewer', 'Analyst', 'Manager', 'Admin')),
        password_hash varchar(255) NOT NULL,
        is_active int NOT NULL CONSTRAINT DF_dbo_auth_users_active DEFAULT 1 CONSTRAINT CK_dbo_auth_users_active CHECK (is_active IN (0, 1)),
        created_at varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.auth_sessions', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.auth_sessions(
        session_id varchar(40) NOT NULL CONSTRAINT PK_dbo_auth_sessions PRIMARY KEY,
        token_hash varchar(128) NOT NULL CONSTRAINT UQ_dbo_auth_sessions_token UNIQUE,
        user_id varchar(40) NOT NULL CONSTRAINT FK_dbo_auth_sessions_user REFERENCES dbo.auth_users(user_id),
        csrf_token varchar(128) NOT NULL,
        expires_at varchar(40) NOT NULL,
        revoked_at varchar(40) NULL,
        created_at varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.auth_audit_log', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.auth_audit_log(
        audit_id bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_dbo_auth_audit_log PRIMARY KEY,
        actor_user_id varchar(40) NULL,
        action varchar(40) NOT NULL,
        target_id varchar(64) NULL,
        detail nvarchar(500) NOT NULL,
        created_at varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.cases', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.cases(
        case_id varchar(64) NOT NULL CONSTRAINT PK_dbo_cases PRIMARY KEY,
        event_id bigint NOT NULL CONSTRAINT FK_dbo_cases_event REFERENCES dbo.events(event_id),
        control_id varchar(20) NOT NULL,
        category varchar(60) NOT NULL,
        title nvarchar(255) NOT NULL,
        exposure_paisa bigint NULL,
        severity varchar(20) NOT NULL,
        status varchar(30) NOT NULL CONSTRAINT CK_dbo_cases_status CHECK (status IN ('Open', 'Investigating', 'Resolved', 'False positive')),
        assignee nvarchar(80) NOT NULL CONSTRAINT DF_dbo_cases_assignee DEFAULT '',
        created_at varchar(40) NOT NULL,
        updated_at varchar(40) NOT NULL,
        version int NOT NULL CONSTRAINT DF_dbo_cases_version DEFAULT 0
    );
    CREATE INDEX ix_cases_status ON dbo.cases(status);
    CREATE INDEX ix_cases_event ON dbo.cases(event_id);
END;

IF OBJECT_ID('dbo.case_history', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.case_history(
        history_id bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_dbo_case_history PRIMARY KEY,
        case_id varchar(64) NOT NULL CONSTRAINT FK_dbo_case_history_case REFERENCES dbo.cases(case_id),
        old_status varchar(30) NOT NULL,
        new_status varchar(30) NOT NULL,
        actor nvarchar(120) NOT NULL,
        note nvarchar(500) NOT NULL,
        changed_at varchar(40) NOT NULL,
        old_assignee nvarchar(80) NOT NULL CONSTRAINT DF_dbo_case_history_old DEFAULT '',
        new_assignee nvarchar(80) NOT NULL CONSTRAINT DF_dbo_case_history_new DEFAULT ''
    );
    CREATE INDEX ix_case_history_case ON dbo.case_history(case_id);
END;

IF OBJECT_ID('dbo.posting_proposals', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.posting_proposals(
        id varchar(64) NOT NULL CONSTRAINT PK_dbo_posting_proposals PRIMARY KEY,
        event_id bigint NOT NULL CONSTRAINT FK_dbo_posting_proposals_event REFERENCES dbo.events(event_id),
        kind varchar(20) NOT NULL CONSTRAINT CK_dbo_posting_proposals_kind CHECK (kind IN ('invoice', 'commission')),
        amount_paisa bigint NOT NULL CONSTRAINT CK_dbo_posting_proposals_amount CHECK (amount_paisa > 0),
        maker nvarchar(80) NOT NULL,
        maker_user_id varchar(40) NULL,
        checker nvarchar(80) NULL,
        checker_user_id varchar(40) NULL,
        reason nvarchar(500) NOT NULL,
        status varchar(20) NOT NULL CONSTRAINT CK_dbo_posting_proposals_status CHECK (status IN ('Pending', 'Blocked', 'Approved', 'Rejected')),
        created_at varchar(40) NOT NULL,
        decided_at varchar(40) NULL,
        decision_note nvarchar(500) NULL
    );
END;

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = 'uq_posting_proposals_approved_event_kind'
      AND object_id = OBJECT_ID('dbo.posting_proposals')
)
BEGIN
    CREATE UNIQUE INDEX uq_posting_proposals_approved_event_kind
        ON dbo.posting_proposals(event_id, kind)
        WHERE status = 'Approved';
END;

IF OBJECT_ID('dbo.posting_audit', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.posting_audit(
        id bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_dbo_posting_audit PRIMARY KEY,
        proposal_id varchar(64) NOT NULL CONSTRAINT FK_dbo_posting_audit_proposal REFERENCES dbo.posting_proposals(id),
        actor nvarchar(120) NOT NULL,
        status varchar(20) NOT NULL,
        note nvarchar(500) NOT NULL,
        at varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.governance_audit', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.governance_audit(
        audit_id bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_dbo_governance_audit PRIMARY KEY,
        request_id varchar(64) NOT NULL,
        entity_type varchar(40) NOT NULL,
        entity_id varchar(64) NOT NULL,
        action varchar(60) NOT NULL,
        actor_user_id varchar(40) NOT NULL,
        actor_username nvarchar(80) NOT NULL,
        before_json nvarchar(max) NOT NULL,
        after_json nvarchar(max) NOT NULL,
        created_at varchar(40) NOT NULL
    );
END;

IF OBJECT_ID('dbo.simulated_correction_ledger', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.simulated_correction_ledger(
        correction_id varchar(40) NOT NULL CONSTRAINT PK_dbo_corr_ledger PRIMARY KEY,
        proposal_id varchar(64) NOT NULL CONSTRAINT UQ_dbo_corr_ledger_proposal UNIQUE CONSTRAINT FK_dbo_corr_ledger_proposal REFERENCES dbo.posting_proposals(id),
        event_id bigint NOT NULL CONSTRAINT FK_dbo_corr_ledger_event REFERENCES dbo.events(event_id),
        kind varchar(20) NOT NULL CONSTRAINT CK_dbo_corr_ledger_kind CHECK (kind IN ('invoice', 'commission')),
        amount_paisa bigint NOT NULL CONSTRAINT CK_dbo_corr_ledger_amount CHECK (amount_paisa > 0),
        maker_user_id varchar(40) NOT NULL,
        checker_user_id varchar(40) NOT NULL,
        snapshot_cutoff varchar(40) NOT NULL,
        created_at varchar(40) NOT NULL,
        CONSTRAINT UQ_dbo_corr_ledger_event_kind UNIQUE (event_id, kind)
    );
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_auth_audit_append_only
ON dbo.auth_audit_log
INSTEAD OF UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    RAISERROR('Auth audit history is append-only', 16, 1);
    ROLLBACK TRANSACTION;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_case_history_append_only
ON dbo.case_history
INSTEAD OF UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    RAISERROR('Case history is append-only', 16, 1);
    ROLLBACK TRANSACTION;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_posting_audit_append_only
ON dbo.posting_audit
INSTEAD OF UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    RAISERROR('Posting audit history is append-only', 16, 1);
    ROLLBACK TRANSACTION;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_governance_audit_append_only
ON dbo.governance_audit
INSTEAD OF UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    RAISERROR('Governance audit history is append-only', 16, 1);
    ROLLBACK TRANSACTION;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_corr_ledger_append_only
ON dbo.simulated_correction_ledger
INSTEAD OF UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    RAISERROR('Simulated correction ledger is immutable', 16, 1);
    ROLLBACK TRANSACTION;
END;
GO
