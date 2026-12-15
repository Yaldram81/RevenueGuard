"""QA tests for Power BI import kit, Power Query scripts, DAX/TMDL specs, and Excel workbook."""
from __future__ import annotations

import json
from pathlib import Path
from openpyxl import load_workbook
import pandas as pd

from bi import build_kit

ROOT = Path(__file__).resolve().parents[1]
EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}


def test_bi_kit_build_and_referential_coverage(tmp_path):
    """Build BI kit into an isolated temp directory and verify all 10 tables and golden totals."""
    totals = build_kit.main(out=ROOT / "outputs", bi_root=tmp_path)
    assert totals == {
        "events": 100000,
        "exceptions": 8304,
        "expected_paisa": 3798080640,
        "leakage_paisa": 46681583,
    }

    expected_tables = [
        "Transactions",
        "Exceptions",
        "ExceptionDetail",
        "Date",
        "Region",
        "Product",
        "Channel",
        "Control",
        "Partner",
        "FraudSnapshot",
    ]
    for name in expected_tables:
        assert (tmp_path / "data" / f"{name}.csv").is_file()
        pq_path = tmp_path / "queries" / f"{name}.pq"
        assert pq_path.is_file()
        pq_text = pq_path.read_text(encoding="utf-8")
        assert 'Encoding=65001' in pq_text
        assert '"en-US"' in pq_text

    # SQL Server fallback M scripts generated cleanly
    for sql_name in ["Transactions.pq", "Exceptions.pq", "Partner.pq"]:
        sql_pq = (tmp_path / "queries_sqlserver" / sql_name).read_text(encoding="utf-8")
        assert "Sql.Database(SqlServerHost, SqlServerDatabase)" in sql_pq

    # Verify detail rows reconcile exactly to aggregate Exceptions
    exc_agg = pd.read_csv(tmp_path / "data" / "Exceptions.csv")
    exc_det = pd.read_csv(tmp_path / "data" / "ExceptionDetail.csv")
    assert len(exc_det) == int(exc_agg["count"].sum()) == 8304
    assert int(exc_det["exposure_paisa"].sum()) == int(exc_agg["exposure_paisa"].sum())

    # Theme JSON valid
    theme = json.loads((tmp_path / "theme.json").read_text(encoding="utf-8"))
    assert theme["name"] == "RevenueGuard Assurance"
    assert len(theme["dataColors"]) >= 6


def test_tmdl_and_dax_qa_definitions():
    """Verify TMDL measures and DAX QA queries cover all required golden metrics and invariants."""
    tmdl = (ROOT / "bi" / "tmdl_measures.tmdl").read_text(encoding="utf-8")
    for measure in [
        "Rated Events",
        "Expected Charges PKR",
        "Primary Billed PKR",
        "Control Exceptions",
        "Potential Leakage PKR",
        "Leakage Rate",
        "Overdue Receivable PKR",
        "Customer Overcharge PKR",
        "Commission Cost PKR",
        "Settlement Shortfall PKR",
        "Snapshot Banner",
    ]:
        assert f"measure '{measure}'" in tmdl

    dax = (ROOT / "bi" / "dax_qa_queries.dax").read_text(encoding="utf-8")
    assert 'Control[control_id] = "RA01"' in dax
    assert "COUNTROWS(ExceptionDetail)" in dax


def test_excel_workbook_formulas_cached_values_and_no_errors():
    """Verify all 10 Executive KPIs, 8 Controls, 16 Evidence checks, 8 QA checks, and zero formula errors."""
    wb_val = load_workbook(ROOT / "outputs" / "RevenueGuard_Reconciliation.xlsx", data_only=True)
    assert wb_val.sheetnames == [
        "Read me",
        "Executive",
        "Controls",
        "Daily",
        "Exceptions",
        "Evidence sample",
        "Model lab",
        "QA checks",
    ]

    # Executive: 10 KPIs, zero difference in column D (rows 5..14)
    for r in range(5, 15):
        assert wb_val["Executive"].cell(r, 4).value == 0

    # Controls: 8 controls (rows 5..12), zero variance in column H
    for r in range(5, 13):
        assert wb_val["Controls"].cell(r, 8).value == 0

    # Evidence sample: 16 rows (2 per control, rows 5..20), zero variance in column G
    for r in range(5, 21):
        assert wb_val["Evidence sample"].cell(r, 7).value == 0

    # QA checks: 8 rows (rows 5..12), all PASS
    for r in range(5, 13):
        assert wb_val["QA checks"].cell(r, 8).value == "PASS"

    # Scan all cells across all sheets for any Excel error token
    for name in wb_val.sheetnames:
        ws = wb_val[name]
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str):
                    assert val not in EXCEL_ERRORS, f"Formula error {val} in sheet {name}"
    wb_val.close()

    wb_frm = load_workbook(ROOT / "outputs" / "RevenueGuard_Reconciliation.xlsx", data_only=False)
    for r in range(5, 15):
        assert str(wb_frm["Executive"].cell(r, 2).value).startswith("=")
    for r in range(5, 13):
        assert str(wb_frm["Controls"].cell(r, 4).value).startswith("=COUNTIF(")
    for r in range(5, 21):
        assert str(wb_frm["Evidence sample"].cell(r, 5).value).startswith("=MAX(")
    wb_frm.close()
