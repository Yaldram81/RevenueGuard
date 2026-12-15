let
    Source = Csv.Document(File.Contents(DataFolder & "\Partner.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"partner_id", Int64.Type}, {"region", type text}}, "en-US")
in
    Typed
