let
    Source = Csv.Document(File.Contents(DataFolder & "\ExceptionDetail.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"event_id", Int64.Type}, {"control_id", type text}, {"control_name", type text}, {"family", type text}, {"exposure_paisa", Int64.Type}, {"event_ts", type datetime}, {"region", type text}, {"product", type text}, {"channel", type text}, {"partner_id", Int64.Type}, {"exposure_pkr", type text}}, "en-US")
in
    Typed
