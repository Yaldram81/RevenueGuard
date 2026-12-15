let
    Source = Csv.Document(File.Contents(DataFolder & "\Date.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}}, "en-US")
in
    Typed
