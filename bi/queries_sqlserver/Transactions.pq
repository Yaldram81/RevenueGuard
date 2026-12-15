let
    Source = Sql.Database(SqlServerHost, SqlServerDatabase),
    Data = Source{[Schema="dbo",Item="reconciliation_snapshot_reference"]}[Data],
    Selected = Table.SelectColumns(Data, {"event_id","event_ts","region","product","channel","partner_id","expected_paisa","primary_billed_paisa"})
in
    Selected
