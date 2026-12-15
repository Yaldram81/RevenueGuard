let
    Source = Csv.Document(File.Contents(DataFolder & "\Control.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"control_id", type text}, {"family", type text}}, "en-US")
in
    Typed
