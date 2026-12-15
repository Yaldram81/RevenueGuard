"""Generate import-ready Power BI data dimensions, typed Power Query M queries, and SQL Server templates."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from revenueguard.database import connect

INT64_COLS = {
    "events",
    "count",
    "expected_paisa",
    "primary_billed_paisa",
    "exposure_paisa",
    "event_id",
    "partner_id",
    "alerts",
    "positives",
    "tp",
    "fp",
    "tn",
    "fn",
}


def _pq_type(col: str) -> str:
    if col == "date":
        return "type date"
    if col == "event_ts":
        return "type datetime"
    if col in INT64_COLS:
        return "Int64.Type"
    if col in {"precision", "recall", "f1", "false_positive_rate", "average_precision", "roc_auc", "threshold", "validation_alert_rate", "test_alert_rate"}:
        return "type number"
    return "type text"


def _write_csv_and_pq(name: str, frame: pd.DataFrame, data_dir: Path, m_dir: Path) -> None:
    frame.to_csv(data_dir / f"{name}.csv", index=False)
    types = [f'{{"{col}", {_pq_type(col)}}}' for col in frame.columns]
    pq = (
        "let\n"
        f'    Source = Csv.Document(File.Contents(DataFolder & "\\{name}.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n'
        "    Headers = Table.PromoteHeaders(Source,[PromoteAllScalars=true]),\n"
        f'    Typed = Table.TransformColumnTypes(Headers, {{{", ".join(types)}}}, "en-US")\n'
        "in\n"
        "    Typed\n"
    )
    (m_dir / f"{name}.pq").write_text(pq, encoding="utf-8")


def _write_sqlserver_queries(sql_dir: Path) -> None:
    """Generate optional SQL Server-backed Power Query M templates (requires Phase 01 verified DB)."""
    sql_dir.mkdir(parents=True, exist_ok=True)
    queries = {
        "Transactions.pq": (
            'let\n'
            '    Source = Sql.Database(SqlServerHost, SqlServerDatabase),\n'
            '    Data = Source{[Schema="dbo",Item="reconciliation_snapshot_reference"]}[Data],\n'
            '    Selected = Table.SelectColumns(Data, {"event_id","event_ts","region","product","channel","partner_id","expected_paisa","primary_billed_paisa"})\n'
            'in\n'
            '    Selected\n'
        ),
        "Exceptions.pq": (
            'let\n'
            '    Source = Sql.Database(SqlServerHost, SqlServerDatabase),\n'
            '    Data = Source{[Schema="dbo",Item="control_exceptions_reference"]}[Data]\n'
            'in\n'
            '    Data\n'
        ),
        "Partner.pq": (
            'let\n'
            '    Source = Sql.Database(SqlServerHost, SqlServerDatabase),\n'
            '    Data = Source{[Schema="dbo",Item="partners"]}[Data]\n'
            'in\n'
            '    Data\n'
        ),
    }
    for fname, content in queries.items():
        (sql_dir / fname).write_text(content, encoding="utf-8")


def main(out: str | Path = ROOT / "outputs", bi_root: str | Path = ROOT / "bi") -> dict[str, int]:
    out = Path(out)
    bi_root = Path(bi_root)
    dest = bi_root / "data"
    mdir = bi_root / "queries"
    dest.mkdir(parents=True, exist_ok=True)
    mdir.mkdir(parents=True, exist_ok=True)

    t = pd.read_csv(out / "transaction_cube.csv")
    e = pd.read_csv(out / "exception_cube.csv")
    exc_detail = pd.read_csv(out / "control_exceptions.csv")
    exc_detail.insert(0, "date", exc_detail["event_ts"].astype(str).str.slice(0, 10))
    exc_detail["event_ts"] = exc_detail["event_ts"].astype(str)

    with connect(out / "assurance.sqlite") as c:
        partners = pd.read_sql_query("SELECT partner_id, region FROM partners ORDER BY partner_id", c)

    for field in ["date", "region", "product", "channel"]:
        if not set(e[field]) <= set(t[field]):
            raise ValueError(f"Dimension coverage failed for {field} in exception_cube.csv")
        if not set(exc_detail[field]) <= set(t[field]):
            raise ValueError(f"Dimension coverage failed for {field} in control_exceptions.csv")

    if not set(exc_detail["partner_id"]) <= set(partners["partner_id"]):
        raise ValueError("Partner dimension coverage failed for control_exceptions.csv")

    # Disconnected ML snapshot (fixed_threshold + metadata)
    fraud_df = pd.read_csv(out / "fraud_metrics.csv").rename(columns={"Unnamed: 0": "model"})
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    fraud_df["split_test_events"] = int(summary["metrics"]["split"]["test"])
    fraud_df["target_alert_rate"] = float(summary["metrics"]["split"]["target_alert_rate"])
    fraud_df["operational_model"] = str(summary["metrics"]["split"]["operational_model"])
    fraud_df["model_version"] = f"v2-iforest-{summary['meta']['seed']}"

    tables = [
        ("Transactions", t),
        ("Exceptions", e),
        ("Date", pd.DataFrame({"date": sorted(t["date"].unique())})),
        ("Region", pd.DataFrame({"region": sorted(t["region"].unique())})),
        ("Product", pd.DataFrame({"product": sorted(t["product"].unique())})),
        ("Channel", pd.DataFrame({"channel": sorted(t["channel"].unique())})),
        ("Control", e[["control_id", "family"]].drop_duplicates().sort_values("control_id")),
        ("Partner", partners),
        ("ExceptionDetail", exc_detail),
        ("FraudSnapshot", fraud_df),
    ]

    for name, data in tables:
        _write_csv_and_pq(name, data, dest, mdir)

    _write_sqlserver_queries(bi_root / "queries_sqlserver")

    events_sum = int(t["events"].sum())
    exc_sum = int(e["count"].sum())
    expected_sum = int(t["expected_paisa"].sum())
    leakage_sum = int(e.loc[e["family"] == "Revenue leakage", "exposure_paisa"].sum())

    if events_sum != 100000:
        raise ValueError(f"Expected 100000 rated events, got {events_sum}")
    if exc_sum != 8304:
        raise ValueError(f"Expected 8304 exceptions, got {exc_sum}")
    if expected_sum != 3798080640:
        raise ValueError(f"Expected 3798080640 expected_paisa, got {expected_sum}")
    if leakage_sum != 46681583:
        raise ValueError(f"Expected 46681583 leakage_paisa, got {leakage_sum}")

    theme = {
        "name": "RevenueGuard Assurance",
        "dataColors": ["#087F83", "#143447", "#CF9A43", "#577E9C", "#A44544", "#8E9DA6"],
        "background": "#F5F8FA",
        "foreground": "#143447",
        "tableAccent": "#087F83",
    }
    (bi_root / "theme.json").write_text(json.dumps(theme, indent=2), encoding="utf-8")
    print("BI kit: dimension coverage, Partner/ExceptionDetail/FraudSnapshot, and four golden aggregates verified.")
    return {
        "events": events_sum,
        "exceptions": exc_sum,
        "expected_paisa": expected_sum,
        "leakage_paisa": leakage_sum,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default=str(ROOT / "outputs"))
    p.add_argument("--bi-root", default=str(ROOT / "bi"))
    a = p.parse_args()
    main(out=a.output, bi_root=a.bi_root)
