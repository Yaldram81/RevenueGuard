"""Row-level parity verification, secret sanitization, and explicit migration exceptions."""
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any


class MigrationError(RuntimeError):
    """Base error for SQL Server schema migration and parity verification."""


class UnsafeTargetDatabaseError(MigrationError):
    """Raised when targeting a system database or violating TLS policy."""


class NonEmptyDatabaseError(MigrationError):
    """Raised when targeting a non-empty database without safe re-run eligibility."""


class MigrationChecksumError(MigrationError):
    """Raised when an applied migration script checksum no longer matches disk."""


class ParityVerificationError(MigrationError):
    """Raised when SQLite and SQL Server tables, reconciliation rows, or exceptions differ."""


_SECRET_PAIR_RE = re.compile(
    r"(?i)\b(pwd|password|secret|access_token|accesstoken|token)\s*=\s*([^;]*)"
)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ".", "(local)", "(localdb)"}


def sanitize_connection_string(cs: str) -> str:
    """Return connection string with credential secrets masked for safe logging."""
    if not cs:
        return ""
    return _SECRET_PAIR_RE.sub(lambda m: f"{m.group(1)}=***", cs)


def parse_connection_kv(cs: str) -> dict[str, str]:
    """Parse an ODBC semicolon-delimited connection string into lower-cased keys."""
    parsed: dict[str, str] = {}
    for part in cs.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            key = k.strip().lower()
            if key:
                parsed[key] = v.strip()
    return parsed


def is_local_server(server_value: str) -> bool:
    """Return True if the ODBC Server/Addr targets a local machine instance."""
    host = server_value.strip().lower()
    if host.startswith("tcp:"):
        host = host[4:]
    host = host.split(",")[0].split("\\")[0].strip()
    return host in _LOCAL_HOSTS or host.startswith("(localdb)")


def validate_tls_policy(cs: str) -> dict[str, Any]:
    """Enforce verified TLS for non-local SQL Server targets; document local exceptions."""
    kv = parse_connection_kv(cs)
    server = kv.get("server") or kv.get("addr") or kv.get("address") or ""
    local = is_local_server(server)
    encrypt = kv.get("encrypt", "").lower()
    trust_cert = kv.get("trustservercertificate", "").lower()
    if not local:
        if encrypt in {"no", "false", "0", "optional"}:
            raise UnsafeTargetDatabaseError(
                "Non-local SQL Server connections must enable TLS (Encrypt=yes/strict)."
            )
        if trust_cert in {"yes", "true", "1"}:
            raise UnsafeTargetDatabaseError(
                "Non-local SQL Server connections must verify server certificates (remove TrustServerCertificate=yes)."
            )
    return {
        "local_server": local,
        "encrypt": encrypt or "driver-default",
        "trust_server_certificate": trust_cert or "driver-default",
        "local_cert_exception": bool(local and trust_cert in {"yes", "true", "1"}),
    }


def _norm_val(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return int(v)
    return v


def _norm_row(row: Any) -> tuple[Any, ...]:
    return tuple(_norm_val(x) for x in row)


TABLE_CHECKS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "config": (None, ()),
    "tariffs": ("tariff_id", ("unit_price_paisa", "commission_bps")),
    "customers": ("customer_id", ()),
    "partners": ("partner_id", ()),
    "events": ("event_id", ("units", "failed_attempts", "device_changed")),
    "invoices": ("invoice_id", ("amount_paisa",)),
    "payments": ("payment_id", ("amount_paisa",)),
    "commissions": ("commission_id", ("amount_paisa",)),
    "settlements": ("settlement_id", ("expected_paisa", "received_paisa")),
}


def verify_table_parity(sqlite_conn: Any, target_cursor: Any) -> list[dict[str, Any]]:
    """Compare row counts, unique key counts, and monetary/numeric sums across all 9 source tables."""
    results: list[dict[str, Any]] = []
    for table, (pk_col, sum_cols) in TABLE_CHECKS.items():
        agg_parts_sq = ["COUNT(*)"]
        agg_parts_ms = ["COUNT_BIG(*)"]
        if pk_col:
            agg_parts_sq.append(f"COUNT(DISTINCT {pk_col})")
            agg_parts_ms.append(f"COUNT_BIG(DISTINCT {pk_col})")
        for col in sum_cols:
            agg_parts_sq.append(f"COALESCE(SUM({col}), 0)")
            agg_parts_ms.append(f"COALESCE(SUM(CAST({col} AS bigint)), 0)")

        sq_row = tuple(
            int(x)
            for x in sqlite_conn.execute(
                f"SELECT {', '.join(agg_parts_sq)} FROM {table}"
            ).fetchone()
        )
        ms_row = tuple(
            int(x)
            for x in target_cursor.execute(
                f"SELECT {', '.join(agg_parts_ms)} FROM dbo.{table}"
            ).fetchone()
        )
        matched = sq_row == ms_row
        labels = ["row_count"] + ([f"distinct_{pk_col}"] if pk_col else []) + [
            f"sum_{c}" for c in sum_cols
        ]
        results.append(
            {
                "table": table,
                "matched": matched,
                "expected": dict(zip(labels, sq_row)),
                "actual": dict(zip(labels, ms_row)),
            }
        )
    return results


RECON_COLS = (
    "event_id",
    "tariff_id",
    "expected_paisa",
    "expected_commission_paisa",
    "invoice_count",
    "billed_paisa",
    "primary_billed_paisa",
    "due_date",
    "paid_paisa",
    "commission_count",
    "commission_paid_paisa",
    "settlement_expected_paisa",
    "settlement_received_paisa",
    "billing_mature",
    "payment_overdue",
)


def verify_reconciliation_parity(
    sqlite_conn: Any, target_cursor: Any, sample_limit: int = 25
) -> dict[str, Any]:
    """Compare canonical sorted reconciliation rows between SQLite snapshot and SQL Server view."""
    col_sql = ", ".join(RECON_COLS)
    sq_rows = [
        _norm_row(r)
        for r in sqlite_conn.execute(
            f"SELECT {col_sql} FROM reconciliation_snapshot ORDER BY event_id"
        ).fetchall()
    ]
    ms_rows = [
        _norm_row(r)
        for r in target_cursor.execute(
            f"SELECT {col_sql} FROM dbo.reconciliation_snapshot_reference ORDER BY event_id"
        ).fetchall()
    ]

    sq_map = {r[0]: r for r in sq_rows}
    ms_map = {r[0]: r for r in ms_rows}
    missing_ids = sorted(set(sq_map) - set(ms_map))
    extra_ids = sorted(set(ms_map) - set(sq_map))
    value_mismatches = []
    for eid in sorted(set(sq_map) & set(ms_map)):
        if sq_map[eid] != ms_map[eid]:
            diff_fields = {
                RECON_COLS[idx]: {"expected": sq_map[eid][idx], "actual": ms_map[eid][idx]}
                for idx in range(len(RECON_COLS))
                if sq_map[eid][idx] != ms_map[eid][idx]
            }
            value_mismatches.append({"event_id": eid, "fields": diff_fields})

    matched = not missing_ids and not extra_ids and not value_mismatches
    return {
        "matched": matched,
        "expected_rows": len(sq_rows),
        "actual_rows": len(ms_rows),
        "missing_in_sqlserver_count": len(missing_ids),
        "extra_in_sqlserver_count": len(extra_ids),
        "value_mismatch_count": len(value_mismatches),
        "missing_in_sqlserver_sample": missing_ids[:sample_limit],
        "extra_in_sqlserver_sample": extra_ids[:sample_limit],
        "value_mismatch_sample": value_mismatches[:sample_limit],
    }


def verify_exceptions_parity(
    sqlite_conn: Any, target_cursor: Any, sample_limit: int = 50
) -> dict[str, Any]:
    """Compare exception tuples (event_id, control_id, family, exposure_paisa) in both directions."""
    sq_rows = [
        (int(r[0]), str(r[1]), str(r[2]), int(r[3]))
        for r in sqlite_conn.execute(
            "SELECT event_id, control_id, family, exposure_paisa FROM exceptions_snapshot "
            "ORDER BY event_id, control_id"
        ).fetchall()
    ]
    ms_rows = [
        (int(r[0]), str(r[1]), str(r[2]), int(r[3]))
        for r in target_cursor.execute(
            "SELECT event_id, control_id, family, exposure_paisa FROM dbo.control_exceptions_reference "
            "ORDER BY event_id, control_id"
        ).fetchall()
    ]

    sq_set = set(sq_rows)
    ms_set = set(ms_rows)
    missing_in_ms = sorted(sq_set - ms_set)
    extra_in_ms = sorted(ms_set - sq_set)

    # Control-level summaries for both sides
    sq_ctrl: dict[str, dict[str, int]] = {}
    for eid, cid, fam, exp in sq_rows:
        entry = sq_ctrl.setdefault(cid, {"count": 0, "exposure_paisa": 0})
        entry["count"] += 1
        entry["exposure_paisa"] += exp

    ms_ctrl: dict[str, dict[str, int]] = {}
    for eid, cid, fam, exp in ms_rows:
        entry = ms_ctrl.setdefault(cid, {"count": 0, "exposure_paisa": 0})
        entry["count"] += 1
        entry["exposure_paisa"] += exp

    control_diffs = []
    for cid in sorted(set(sq_ctrl) | set(ms_ctrl)):
        e_val = sq_ctrl.get(cid, {"count": 0, "exposure_paisa": 0})
        a_val = ms_ctrl.get(cid, {"count": 0, "exposure_paisa": 0})
        control_diffs.append(
            {
                "control_id": cid,
                "expected": e_val,
                "actual": a_val,
                "matched": e_val == a_val,
            }
        )

    matched = (
        len(sq_rows) == len(sq_set)
        and len(ms_rows) == len(ms_set)
        and not missing_in_ms
        and not extra_in_ms
    )
    return {
        "matched": matched,
        "expected_count": len(sq_rows),
        "actual_count": len(ms_rows),
        "expected_distinct_events": len({r[0] for r in sq_rows}),
        "actual_distinct_events": len({r[0] for r in ms_rows}),
        "missing_in_sqlserver_count": len(missing_in_ms),
        "extra_in_sqlserver_count": len(extra_in_ms),
        "missing_in_sqlserver_sample": [
            {"event_id": r[0], "control_id": r[1], "family": r[2], "exposure_paisa": r[3]}
            for r in missing_in_ms[:sample_limit]
        ],
        "extra_in_sqlserver_sample": [
            {"event_id": r[0], "control_id": r[1], "family": r[2], "exposure_paisa": r[3]}
            for r in extra_in_ms[:sample_limit]
        ],
        "controls": control_diffs,
    }


def run_parity_suite(
    sqlite_conn: Any, target_cursor: Any, metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Run full table, reconciliation, exception, and golden KPI parity checks; raise on mismatch."""
    tables = verify_table_parity(sqlite_conn, target_cursor)
    recon = verify_reconciliation_parity(sqlite_conn, target_cursor)
    exc = verify_exceptions_parity(sqlite_conn, target_cursor)

    sq_exp, sq_leak = sqlite_conn.execute(
        "SELECT (SELECT SUM(expected_paisa) FROM reconciliation_snapshot), "
        "(SELECT COALESCE(SUM(exposure_paisa), 0) FROM exceptions_snapshot WHERE family='Revenue leakage')"
    ).fetchone()
    ms_exp = int(
        target_cursor.execute(
            "SELECT SUM(expected_paisa) FROM dbo.reconciliation_snapshot_reference"
        ).fetchone()[0]
        or 0
    )
    ms_leak = int(
        target_cursor.execute(
            "SELECT COALESCE(SUM(exposure_paisa), 0) FROM dbo.control_exceptions_reference WHERE family='Revenue leakage'"
        ).fetchone()[0]
        or 0
    )

    kpis = {
        "expected_paisa": {"expected": int(sq_exp or 0), "actual": ms_exp, "matched": int(sq_exp or 0) == ms_exp},
        "leakage_paisa": {"expected": int(sq_leak or 0), "actual": ms_leak, "matched": int(sq_leak or 0) == ms_leak},
    }

    all_passed = (
        all(t["matched"] for t in tables)
        and recon["matched"]
        and exc["matched"]
        and kpis["expected_paisa"]["matched"]
        and kpis["leakage_paisa"]["matched"]
    )
    report = {
        "status": "PASS" if all_passed else "FAIL",
        "metadata": metadata or {},
        "tables": tables,
        "reconciliation": recon,
        "exceptions": exc,
        "kpis": kpis,
    }
    if not all_passed:
        raise ParityVerificationError(
            f"SQL Server parity failed: tables_ok={all(t['matched'] for t in tables)}, "
            f"recon_ok={recon['matched']}, exc_ok={exc['matched']}, "
            f"missing_exc={exc['missing_in_sqlserver_count']}, extra_exc={exc['extra_in_sqlserver_count']}"
        )
    return report
