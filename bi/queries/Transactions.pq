let
    Source = Csv.Document(File.Contents(DataFolder & "\Transactions.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"region", type text}, {"product", type text}, {"channel", type text}, {"events", Int64.Type}, {"expected_paisa", Int64.Type}, {"primary_billed_paisa", Int64.Type}}, "en-US")
in
    Typed
