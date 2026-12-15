"""Safe online SQLite backup and verified restore with SHA-256 and integrity checks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def backup_sqlite(source_db: Path, backup_db: Path) -> dict[str, str]:
    source_db = Path(source_db).resolve()
    backup_db = Path(backup_db).resolve()
    if not source_db.is_file():
        raise FileNotFoundError(f"Source database not found: {source_db}")
    backup_db.parent.mkdir(parents=True, exist_ok=True)
    if backup_db.exists():
        raise FileExistsError(f"Refusing to overwrite existing backup: {backup_db}")

    with sqlite3.connect(f"file:{source_db.as_posix()}?mode=ro", uri=True) as src, sqlite3.connect(backup_db) as dst:
        src.backup(dst)
        ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise RuntimeError(f"Backup integrity check failed: {ok}")
    digest = sha256_file(backup_db)
    meta = {"source": str(source_db), "backup": str(backup_db), "sha256": digest, "integrity": "ok"}
    backup_db.with_suffix(backup_db.suffix + ".sha256.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def restore_sqlite(backup_db: Path, target_db: Path, *, force: bool = False) -> dict[str, str]:
    backup_db = Path(backup_db).resolve()
    target_db = Path(target_db).resolve()
    if not backup_db.is_file():
        raise FileNotFoundError(f"Backup not found: {backup_db}")
    if target_db.exists() and not force:
        raise FileExistsError(f"Target exists ({target_db}); pass --force to overwrite.")

    meta_file = backup_db.with_suffix(backup_db.suffix + ".sha256.json")
    actual_sha = sha256_file(backup_db)
    if meta_file.exists():
        expected_sha = json.loads(meta_file.read_text(encoding="utf-8"))["sha256"]
        if actual_sha != expected_sha:
            raise ValueError(f"Backup checksum mismatch: expected {expected_sha}, got {actual_sha}")

    target_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{backup_db.as_posix()}?mode=ro", uri=True) as src, sqlite3.connect(target_db) as dst:
        src.backup(dst)
        ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise RuntimeError(f"Restored DB integrity check failed: {ok}")
    return {"restored": str(target_db), "sha256": actual_sha, "integrity": "ok"}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--source", required=True)
    b.add_argument("--dest", required=True)
    r = sub.add_parser("restore")
    r.add_argument("--backup", required=True)
    r.add_argument("--target", required=True)
    r.add_argument("--force", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "backup":
        print(json.dumps(backup_sqlite(Path(args.source), Path(args.dest)), indent=2))
    else:
        print(json.dumps(restore_sqlite(Path(args.backup), Path(args.target), force=args.force), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
