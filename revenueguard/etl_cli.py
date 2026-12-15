"""Reusable CLI for point-in-time RevenueGuard ETL ingestion, replay, and QA reporting."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from revenueguard.etl import (
    TABLE_ORDER,
    get_etl_status,
    ingest_batch,
    init_etl_db,
    replay_from_sqlite,
)

ROOT = Path(__file__).resolve().parents[1]


def _load_batch_dir(batch_dir: Path) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    manifest_path = batch_dir / "manifest.json"
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )
    tables: dict[str, list[dict[str, Any]]] = {}
    for tbl in TABLE_ORDER:
        csv_path = batch_dir / f"{tbl}.csv"
        if csv_path.exists():
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                tables[tbl] = list(csv.DictReader(fh))
    return tables, manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a new ETL SQLite database")
    p_init.add_argument("--db", required=True)
    p_init.add_argument("--cutoff", default="2026-09-01 00:00:00")

    p_ing = sub.add_parser("ingest-dir", help="Ingest a CSV batch directory atomically")
    p_ing.add_argument("--db", required=True)
    p_ing.add_argument("--batch-id", required=True)
    p_ing.add_argument("--cutoff", required=True)
    p_ing.add_argument("--dir", required=True)
    p_ing.add_argument("--allow-backfill", action="store_true")

    p_rep = sub.add_parser("replay-sqlite", help="Replay 4 golden cutoff batches from SQLite source")
    p_rep.add_argument("--source", default=str(ROOT / "outputs" / "assurance.sqlite"))
    p_rep.add_argument("--target", required=True)

    p_st = sub.add_parser("status", help="Show ETL watermark, batch history, and quarantine summary")
    p_st.add_argument("--db", required=True)
    p_st.add_argument("--out", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "init":
        init_etl_db(Path(args.db), args.cutoff)
        print(json.dumps({"status": "initialized", "db": args.db, "cutoff": args.cutoff}))
        return 0

    if args.cmd == "ingest-dir":
        tables, manifest = _load_batch_dir(Path(args.dir))
        res = ingest_batch(
            Path(args.db),
            args.batch_id,
            args.cutoff,
            tables,
            allow_backfill=args.allow_backfill,
            expected_counts=manifest.get("expected_counts"),
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "replay-sqlite":
        res = replay_from_sqlite(Path(args.source), Path(args.target))
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "status":
        res = get_etl_status(Path(args.db))
        txt = json.dumps(res, indent=2)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(txt, encoding="utf-8")
        print(txt)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
