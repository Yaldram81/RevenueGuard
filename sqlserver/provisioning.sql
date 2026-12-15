-- Administrator provisioning script for dedicated local SQL Server Developer/Express instance.
-- Run as sysadmin/DBA ONLY for initial database & least-privilege login setup; do not run in production.
-- Replace placeholder password before executing if using SQL login instead of Windows Integrated Auth.

IF DB_ID('RevenueGuard_Dev') IS NULL
BEGIN
    CREATE DATABASE [RevenueGuard_Dev];
END;
GO

USE [RevenueGuard_Dev];
GO

-- Recommended least-privilege application read/reporting login (after schema migration completes):
-- 1. Provisioning/migration uses a schema-owner or db_ddladmin+db_datawriter+db_datareader dev user.
-- 2. Runtime reporting/read-only consumer uses rg_reader with SELECT on dbo views/tables and EXECUTE on reporting procs only.
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = 'rg_reader')
BEGIN
    CREATE USER [rg_reader] WITHOUT LOGIN;
END;
GO

-- Grant read-only & reporting execution permissions (safe to re-run after migration creates objects):
IF OBJECT_ID('dbo.reconciliation_snapshot_reference', 'V') IS NOT NULL
    GRANT SELECT ON dbo.reconciliation_snapshot_reference TO [rg_reader];
IF OBJECT_ID('dbo.control_exceptions_reference', 'V') IS NOT NULL
    GRANT SELECT ON dbo.control_exceptions_reference TO [rg_reader];
IF OBJECT_ID('dbo.reconciliation_v3', 'V') IS NOT NULL
    GRANT SELECT ON dbo.reconciliation_v3 TO [rg_reader];
IF OBJECT_ID('dbo.control_exceptions_v3', 'V') IS NOT NULL
    GRANT SELECT ON dbo.control_exceptions_v3 TO [rg_reader];
IF OBJECT_ID('dbo.usp_AssuranceExposure', 'P') IS NOT NULL
    GRANT EXECUTE ON dbo.usp_AssuranceExposure TO [rg_reader];
IF OBJECT_ID('dbo.usp_ControlDetail', 'P') IS NOT NULL
    GRANT EXECUTE ON dbo.usp_ControlDetail TO [rg_reader];
GO
