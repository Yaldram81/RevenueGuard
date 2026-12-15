let
    Source = Csv.Document(File.Contents(DataFolder & "\Channel.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"channel", type text}}, "en-US")
in
    Typed
