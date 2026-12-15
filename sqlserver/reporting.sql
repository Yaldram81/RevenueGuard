-- Parameterized SQL Server reporting procedures (requires verified dbo.control_exceptions_reference).
CREATE OR ALTER PROCEDURE dbo.usp_AssuranceExposure
    @StartDate date,
    @EndDate date,
    @Region varchar(40) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @StartDate IS NULL OR @EndDate IS NULL OR @StartDate > @EndDate
        THROW 50001, 'Invalid report dates', 1;

    SELECT x.control_id,
           x.family,
           COUNT_BIG(*) AS exception_count,
           SUM(x.exposure_paisa) AS exposure_paisa,
           CAST(SUM(x.exposure_paisa) / 100.0 AS decimal(20, 2)) AS exposure_pkr
    FROM dbo.control_exceptions_reference x
    JOIN dbo.events e ON e.event_id = x.event_id
    WHERE e.event_ts >= CAST(@StartDate AS datetime2(0))
      AND e.event_ts < DATEADD(day, 1, CAST(@EndDate AS datetime2(0)))
      AND (@Region IS NULL OR e.region = @Region)
    GROUP BY x.control_id, x.family
    ORDER BY x.control_id;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_ControlDetail
    @ControlId varchar(10),
    @StartDate date,
    @EndDate date,
    @Region varchar(40) = NULL,
    @TopN int = 100
AS
BEGIN
    SET NOCOUNT ON;
    IF @StartDate IS NULL OR @EndDate IS NULL OR @StartDate > @EndDate
        THROW 50001, 'Invalid report dates', 1;
    IF @TopN IS NULL OR @TopN < 1 OR @TopN > 5000
        THROW 50002, 'TopN must be between 1 and 5000', 1;

    SELECT TOP (@TopN)
           x.event_id,
           x.control_id,
           x.family,
           x.exposure_paisa,
           e.event_ts,
           e.region,
           e.product,
           e.channel,
           r.tariff_id,
           r.expected_paisa,
           r.primary_billed_paisa,
           r.paid_paisa
    FROM dbo.control_exceptions_reference x
    JOIN dbo.events e ON e.event_id = x.event_id
    JOIN dbo.reconciliation_snapshot_reference r ON r.event_id = x.event_id
    WHERE x.control_id = @ControlId
      AND e.event_ts >= CAST(@StartDate AS datetime2(0))
      AND e.event_ts < DATEADD(day, 1, CAST(@EndDate AS datetime2(0)))
      AND (@Region IS NULL OR e.region = @Region)
    ORDER BY x.exposure_paisa DESC, x.event_id ASC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_AssuranceExposureFiltered
    @StartDate date,
    @EndDate date,
    @Region varchar(40) = NULL,
    @Product varchar(30) = NULL,
    @Channel varchar(30) = NULL,
    @ControlId varchar(10) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @StartDate IS NULL OR @EndDate IS NULL OR @StartDate > @EndDate
        THROW 50001, 'Invalid report dates', 1;

    SELECT x.control_id,
           x.family,
           COUNT_BIG(*) AS exception_count,
           SUM(x.exposure_paisa) AS exposure_paisa,
           CAST(SUM(x.exposure_paisa) / 100.0 AS decimal(20, 2)) AS exposure_pkr
    FROM dbo.control_exceptions_reference x
    JOIN dbo.events e ON e.event_id = x.event_id
    WHERE e.event_ts >= CAST(@StartDate AS datetime2(0))
      AND e.event_ts < DATEADD(day, 1, CAST(@EndDate AS datetime2(0)))
      AND (@Region IS NULL OR e.region = @Region)
      AND (@Product IS NULL OR e.product = @Product)
      AND (@Channel IS NULL OR e.channel = @Channel)
      AND (@ControlId IS NULL OR x.control_id = @ControlId)
    GROUP BY x.control_id, x.family
    ORDER BY x.control_id;
END;
GO
