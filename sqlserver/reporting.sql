-- Reference SSRS dataset / analyst report procedure. Not tested in SQL Server.
CREATE OR ALTER PROCEDURE dbo.usp_AssuranceExposure @StartDate date, @EndDate date, @Region varchar(40)=NULL AS
BEGIN
 SET NOCOUNT ON;
 IF @StartDate IS NULL OR @EndDate IS NULL OR @StartDate>@EndDate THROW 50001,'Invalid report dates',1;
 SELECT x.control_id,x.family,COUNT_BIG(*) AS exception_count,SUM(x.exposure_paisa) AS exposure_paisa,CAST(SUM(x.exposure_paisa)/100.0 AS decimal(20,2)) AS exposure_pkr
 FROM dbo.control_exceptions_reference x JOIN dbo.events e ON e.event_id=x.event_id
 WHERE e.event_ts>=@StartDate AND e.event_ts<DATEADD(day,1,@EndDate) AND (@Region IS NULL OR e.region=@Region)
 GROUP BY x.control_id,x.family ORDER BY x.control_id;
END;
GO
