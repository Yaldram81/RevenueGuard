"""Lightweight repository secret scanner for local QA and CI."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PRIVATE_KEY", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GITHUB_PAT", re.compile(r"\bghp_[A-Za-z0-9]{36}\b")),
    ("OPENAI_KEY", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("HARDCODED_SQL_PWD", re.compile(r"(?i)\b(pwd|password)\s*=\s*(?!\*\*\*|\s*;|\s*$)[^\s;\"']{8,}")),
]

SKIP_PREFIXES = ("tests/", "docs/", ".env.example", "scripts/secret_scan.py", "web/package-lock.json")
TEXT_EXTS = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".yml", ".yaml", ".sql", ".ps1", ".md", ".txt", ".pq", ".dax", ".tmdl"}


def scan_repo(root: Path = ROOT) -> list[dict[str, str]]:
    out = subprocess.check_output(["git", "ls-files"], cwd=root, text=True)
    findings: list[dict[str, str]] = []
    for rel in out.splitlines():
        if not rel or rel.startswith(SKIP_PREFIXES):
            continue
        p = root / rel
        if not p.is_file() or p.suffix.lower() not in TEXT_EXTS:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for name, pat in PATTERNS:
                if pat.search(line):
                    findings.append({"file": rel, "line": str(lineno), "rule": name})
    return findings


def main() -> int:
    findings = scan_repo()
    if findings:
        print(f"SECRET_SCAN_FAILED: {len(findings)} finding(s):", findings)
        return 1
    print("SECRET_SCAN_PASS: 0 findings across tracked source/config files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
