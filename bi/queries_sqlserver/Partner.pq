let
    Source = Sql.Database(SqlServerHost, SqlServerDatabase),
    Data = Source{[Schema="dbo",Item="partners"]}[Data]
in
    Data
