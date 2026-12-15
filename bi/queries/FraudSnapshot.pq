let
    Source = Csv.Document(File.Contents(DataFolder & "\FraudSnapshot.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"model", type text}, {"n", type text}, {"positives", Int64.Type}, {"alerts", Int64.Type}, {"precision", type number}, {"recall", type number}, {"f1", type number}, {"false_positive_rate", type number}, {"average_precision", type number}, {"roc_auc", type number}, {"tp", Int64.Type}, {"fp", Int64.Type}, {"tn", Int64.Type}, {"fn", Int64.Type}, {"threshold", type number}, {"validation_alert_rate", type number}, {"test_alert_rate", type number}, {"split_test_events", type text}, {"target_alert_rate", type text}, {"operational_model", type text}, {"model_version", type text}}, "en-US")
in
    Typed
