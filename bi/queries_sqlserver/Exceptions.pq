let
    Source = Sql.Database(SqlServerHost, SqlServerDatabase),
    Data = Source{[Schema="dbo",Item="control_exceptions_reference"]}[Data]
in
    Data
