"""Phase 10: Parameterized enterprise reporting, safe CSV/XLSX packs, and idempotent scheduled CLI."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Any

from openpyxl import Workbook

from revenueguard.api.security import sanitize_csv_cell
from revenueguard.database import connect

ROOT = Path(__file__).resolve().parents[1]


def query_parameterized_exposure(
    db_path: Path,
    *,
    start_date: str = "",
    end_date: str = "",
    region: str = "",
    product: str = "",
    channel: str = "",
    control_id: str = "",
) -> dict[str, Any]:
    """Query aggregate control exposure and row-level drillthrough with exact paisa cross-check."""
    where = ["1=1"]
    args: list[Any] = []
    if start_date:
        where.append("date(e.event_ts) >= ?")
        args.append(start_date)
    if end_date:
        where.append("date(e.event_ts) <= ?")
        args.append(end_date)
    if region:
        where.append("e.region = ?")
        args.append(region)
    if product:
        where.append("e.product = ?")
        args.append(product)
    if channel:
        where.append("e.channel = ?")
        args.append(channel)
    if control_id:
        where.append("x.control_id = ?")
        args.append(control_id)
    clause = " AND ".join(where)

    with connect(db_path) as c:
        cutoff = str(c.execute("SELECT cutoff FROM config").fetchone()[0])
        agg_rows = [
            dict(r)
            for r in c.execute(
                f"SELECT x.control_id, x.control_name, x.family, COUNT(*) AS exception_count, "
                f"SUM(x.exposure_paisa) AS exposure_paisa "
                f"FROM exceptions_snapshot x JOIN events e ON e.event_id = x.event_id "
                f"WHERE {clause} GROUP BY x.control_id, x.control_name, x.family ORDER BY x.control_id",
                args,
            ).fetchall()
        ]
        detail_rows = [
            dict(r)
            for r in c.execute(
                f"SELECT x.event_id, x.control_id, x.control_name, x.family, x.exposure_paisa, "
                f"e.event_ts, e.region, e.product, e.channel, e.partner_id "
                f"FROM exceptions_snapshot x JOIN events e ON e.event_id = x.event_id "
                f"WHERE {clause} ORDER BY x.event_id, x.control_id",
                args,
            ).fetchall()
        ]
        case_aging = [
            dict(r)
            for r in c.execute(
                "SELECT category, status, severity, COUNT(*) AS case_count, "
                "COALESCE(SUM(exposure_paisa), 0) AS exposure_paisa "
                "FROM cases GROUP BY category, status, severity ORDER BY category, status, severity"
            ).fetchall()
        ]

    # Cross-check aggregate vs row-level drillthrough
    agg_count = sum(int(r["exception_count"]) for r in agg_rows)
    agg_paisa = sum(int(r["exposure_paisa"]) for r in agg_rows)
    det_count = len(detail_rows)
    det_paisa = sum(int(r["exposure_paisa"]) for r in detail_rows)
    if agg_count != det_count or agg_paisa != det_paisa:
        raise RuntimeError(
            f"Aggregate vs drillthrough mismatch: agg=({agg_count},{agg_paisa}) != det=({det_count},{det_paisa})"
        )

    return {
        "snapshot_cutoff": cutoff,
        "filters": {
            "start_date": start_date,
            "end_date": end_date,
            "region": region,
            "product": product,
            "channel": channel,
            "control_id": control_id,
        },
        "reconciled_aggregate_vs_detail": True,
        "controls": agg_rows,
        "detail_rows": detail_rows,
        "case_aging": case_aging,
    }


def _write_safe_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> str:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(fieldnames)
        for row in rows:
            w.writerow([sanitize_csv_cell(row.get(k, "")) for k in fieldnames])
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_report_xlsx(path: Path, report: dict[str, Any]) -> str:
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Control_Summary"
    ws_sum.append(["Control ID", "Control Name", "Family", "Exception Count", "Exposure (paisa)", "Exposure (PKR)"])
    for idx, r in enumerate(report["controls"], start=2):
        ws_sum.append([
            r["control_id"],
            r["control_name"],
            r["family"],
            int(r["exception_count"]),
            int(r["exposure_paisa"]),
            f"=E{idx}/100",
        ])
    last = max(2, len(report["controls"]) + 1)
    ws_sum.append(["CHECK_COUNT", "", "", f"=SUM(D2:D{last})", "", ""])

    ws_age = wb.create_sheet("Case_Aging_SLA")
    ws_age.append(["Category", "Status", "Severity", "Case Count", "Exposure (paisa)"])
    for r in report["case_aging"]:
        ws_age.append([r["category"], r["status"], r["severity"], int(r["case_count"]), int(r["exposure_paisa"])])

    wb.save(path)
    wb.close()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_report_pack(
    db_path: Path,
    out_dir: Path,
    *,
    cadence: str = "daily",
    start_date: str = "",
    end_date: str = "",
    region: str = "",
    product: str = "",
    channel: str = "",
    control_id: str = "",
    force: bool = False,
) -> dict[str, Any]:
    """Generate idempotent CSV/XLSX report pack with manifest and structured JSONL run log."""
    t0 = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "report_run_log.jsonl"

    report = query_parameterized_exposure(
        db_path,
        start_date=start_date,
        end_date=end_date,
        region=region,
        product=product,
        channel=channel,
        control_id=control_id,
    )
    run_key_src = json.dumps(
        {"cadence": cadence, "cutoff": report["snapshot_cutoff"], "filters": report["filters"]},
        sort_keys=True,
    )
    run_key = hashlib.sha256(run_key_src.encode("utf-8")).hexdigest()[:16]
    pack_dir = out_dir / f"{cadence}_{run_key}"
    manifest_path = pack_dir / "report_manifest.json"

    if manifest_path.exists() and not force:
        entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_key": run_key,
            "cadence": cadence,
            "status": "already_generated",
            "pack_dir": str(pack_dir),
        }
        with log_path.open("a", encoding="utf-8") as lf:
            lf.write(json.dumps(entry) + "\n")
        return entry

    pack_dir.mkdir(parents=True, exist_ok=True)
    h_ctrl = _write_safe_csv(
        pack_dir / "control_exposure_summary.csv",
        ["control_id", "control_name", "family", "exception_count", "exposure_paisa"],
        report["controls"],
    )
    h_det = _write_safe_csv(
        pack_dir / "exception_export.csv",
        ["event_id", "control_id", "control_name", "family", "exposure_paisa", "event_ts", "region", "product", "channel", "partner_id"],
        report["detail_rows"],
    )
    h_age = _write_safe_csv(
        pack_dir / "case_aging_sla.csv",
        ["category", "status", "severity", "case_count", "exposure_paisa"],
        report["case_aging"],
    )
    h_xlsx = _write_report_xlsx(pack_dir / "RevenueGuard_Report_Pack.xlsx", report)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    manifest = {
        "run_key": run_key,
        "cadence": cadence,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "snapshot_cutoff": report["snapshot_cutoff"],
        "filters": report["filters"],
        "reconciled_aggregate_vs_detail": True,
        "detail_row_count": len(report["detail_rows"]),
        "controls_count": len(report["controls"]),
        "elapsed_ms": elapsed_ms,
        "sha256": {
            "control_exposure_summary.csv": h_ctrl,
            "exception_export.csv": h_det,
            "case_aging_sla.csv": h_age,
            "RevenueGuard_Report_Pack.xlsx": h_xlsx,
        },
        "notes": "SSRS/SSIS/Oracle not executed; generated via Python/SQLite reporting pack with safe CSV escaping.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    log_entry = {
        "timestamp_utc": manifest["generated_at_utc"],
        "run_key": run_key,
        "cadence": cadence,
        "status": "generated",
        "detail_row_count": manifest["detail_row_count"],
        "elapsed_ms": elapsed_ms,
        "pack_dir": str(pack_dir),
    }
    with log_path.open("a", encoding="utf-8") as lf:
        lf.write(json.dumps(log_entry) + "\n")
    return log_entry


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default=str(ROOT / "outputs" / "assurance.sqlite"))
    p.add_argument("--out", required=True)
    p.add_argument("--cadence", choices=["daily", "weekly", "full"], default="daily")
    p.add_argument("--start-date", default="")
    p.add_argument("--end-date", default="")
    p.add_argument("--region", default="")
    p.add_argument("--product", default="")
    p.add_argument("--channel", default="")
    p.add_argument("--control-id", default="")
    p.add_argument("--force", action="store_true")
    args = p.parse_args(argv)
    res = generate_report_pack(
        Path(args.db),
        Path(args.out),
        cadence=args.cadence,
        start_date=args.start_date,
        end_date=args.end_date,
        region=args.region,
        product=args.product,
        channel=args.channel,
        control_id=args.control_id,
        force=args.force,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
