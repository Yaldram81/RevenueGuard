let
    Source = Csv.Document(File.Contents(DataFolder & "\Exceptions.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"region", type text}, {"product", type text}, {"channel", type text}, {"control_id", type text}, {"family", type text}, {"count", Int64.Type}, {"exposure_paisa", Int64.Type}}, "en-US")
in
    Typed
