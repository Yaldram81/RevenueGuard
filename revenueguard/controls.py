"""Versioned control catalog, allow-listed execution engine, coverage metrics, and analytics."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time
from typing import Any, Callable
import uuid

from revenueguard.database import connect

ROOT = Path(__file__).resolve().parents[1]

EXTENDED_SCHEMA = """
CREATE TABLE IF NOT EXISTS partner_contracts (
    contract_id TEXT PRIMARY KEY,
    partner_id INTEGER NOT NULL REFERENCES partners(partner_id),
    settlement_rate_bps INTEGER NOT NULL CHECK (settlement_rate_bps BETWEEN 0 AND 10000),
    effective_from TEXT NOT NULL,
    effective_to TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adjustments (
    adjustment_id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    kind TEXT NOT NULL CHECK (kind IN ('credit', 'reversal')),
    amount_paisa INTEGER NOT NULL CHECK (amount_paisa > 0),
    posted_at TEXT NOT NULL,
    approved_by TEXT
);

CREATE TABLE IF NOT EXISTS control_registry (
    control_id TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    name TEXT NOT NULL,
    owner TEXT NOT NULL,
    financial_family TEXT NOT NULL,
    description TEXT NOT NULL,
    evidence_inputs TEXT NOT NULL,
    severity TEXT NOT NULL,
    materiality_paisa INTEGER NOT NULL,
    default_threshold_paisa INTEGER NOT NULL,
    frequency TEXT NOT NULL,
    control_type TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    status TEXT NOT NULL CHECK (status IN ('Active', 'Retired')),
    rationale TEXT NOT NULL,
    false_positive_conditions TEXT NOT NULL,
    assumptions TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS control_runs (
    run_id TEXT PRIMARY KEY,
    as_of_cutoff TEXT NOT NULL,
    control_set_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    params_json TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS control_run_stats (
    run_id TEXT NOT NULL REFERENCES control_runs(run_id),
    control_id TEXT NOT NULL,
    control_version TEXT NOT NULL,
    run_status TEXT NOT NULL CHECK (run_status IN ('completed', 'skipped', 'failed')),
    skip_reason TEXT,
    eligible_population INTEGER NOT NULL DEFAULT 0,
    flagged_count INTEGER NOT NULL DEFAULT 0,
    total_exposure_paisa INTEGER NOT NULL DEFAULT 0,
    coverage_rate REAL NOT NULL DEFAULT 0.0,
    elapsed_ms REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (run_id, control_id)
);

CREATE TABLE IF NOT EXISTS control_run_exceptions (
    run_id TEXT NOT NULL REFERENCES control_runs(run_id),
    event_id INTEGER NOT NULL,
    control_id TEXT NOT NULL,
    control_version TEXT NOT NULL,
    family TEXT NOT NULL,
    exposure_paisa INTEGER NOT NULL,
    recurrence_count INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (run_id, event_id, control_id)
);

CREATE TABLE IF NOT EXISTS approved_correction_ledger (
    correction_id TEXT PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    control_id TEXT NOT NULL,
    approved_amount_paisa INTEGER NOT NULL CHECK (approved_amount_paisa > 0),
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL
);
"""

FAMILY_DEFINITIONS: dict[str, str] = {
    "Revenue leakage": "Unbilled mature usage (RA01), primary invoice underbilling (RA02).",
    "Customer overcharge": "Primary invoice overbilling (RA03), duplicate invoices (RA04), payment overages/duplicates (RA10).",
    "Overdue receivable": "Mature primary invoice unpaid balance past due date (RA05); not automatic revenue loss.",
    "Commission cost": "Retail commission overpayment (RA06), duplicate commissions (RA07), non-retail commissions (RA11), missing/underpaid retail commissions (RA12).",
    "Partner settlement": "Settlement shortfall (RA08), missing/delayed retail settlement (RA13), settlement contract mismatch (RA14).",
    "Credit & reversal risk": "Unapproved or excessive credit/reversal postings (RA15).",
    "Data quality": "Missing or overlapping effective-dated tariffs (RA09).",
    "Preventive governance": "Price/tariff change preflight checks (RA16).",
}


@dataclass(frozen=True)
class ControlDefinition:
    control_id: str
    version: str
    name: str
    owner: str
    financial_family: str
    description: str
    evidence_inputs: str
    severity: str
    materiality_paisa: int
    default_threshold_paisa: int
    frequency: str
    control_type: str
    effective_from: str
    effective_to: str | None
    status: str
    rationale: str
    false_positive_conditions: str
    assumptions: str
    required_tables: tuple[str, ...] = ("events", "tariffs", "invoices", "payments", "commissions", "settlements")


CheckFn = Callable[[sqlite3.Connection, str, int], tuple[int, list[tuple[int, int]]]]


def _check_v1_sql(control_id: str, eligible_sql: str) -> CheckFn:
    def _run(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
        elig = int(conn.execute(eligible_sql, (cutoff,)).fetchone()[0])
        rows = conn.execute(
            "SELECT event_id, exposure_paisa FROM control_exceptions "
            "WHERE control_id = ? AND exposure_paisa >= ? ORDER BY event_id",
            (control_id, threshold_paisa),
        ).fetchall()
        return elig, [(int(r[0]), int(r[1])) for r in rows]

    return _run


def _check_ra09(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Missing or overlapping tariff for events before cutoff."""
    elig = int(conn.execute("SELECT COUNT(*) FROM events WHERE event_ts < ?", (cutoff,)).fetchone()[0])
    rows = conn.execute(
        """
        WITH matched AS (
            SELECT e.event_id,
                   (SELECT COUNT(*) FROM tariffs t
                    WHERE t.product = e.product
                      AND t.effective_date <= date(e.event_ts)
                      AND t.effective_date = (
                          SELECT MAX(t2.effective_date) FROM tariffs t2
                          WHERE t2.product = e.product AND t2.effective_date <= date(e.event_ts)
                      )) AS match_cnt
            FROM events e
            WHERE e.event_ts < ?
        )
        SELECT event_id, 0 AS exposure_paisa
        FROM matched
        WHERE match_cnt <> 1
        ORDER BY event_id
        """,
        (cutoff,),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra10(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Payment overage or duplicate payment on primary invoice."""
    cutoff_d = cutoff[:10]
    elig = int(
        conn.execute(
            "SELECT COUNT(*) FROM invoices i JOIN events e ON e.event_id=i.event_id "
            "WHERE e.event_ts < ? AND i.invoice_date < ?",
            (cutoff, cutoff_d),
        ).fetchone()[0]
    )
    rows = conn.execute(
        """
        WITH inv AS (
            SELECT event_id, MIN(invoice_id) AS primary_invoice_id
            FROM invoices WHERE invoice_date < ? GROUP BY event_id
        ),
        pay AS (
            SELECT invoice_id, COUNT(*) AS pay_cnt, SUM(amount_paisa) AS paid_paisa
            FROM payments WHERE payment_date < ? GROUP BY invoice_id
        )
        SELECT inv.event_id, MAX(p.paid_paisa - i.amount_paisa, 0) AS exposure_paisa
        FROM inv
        JOIN invoices i ON i.invoice_id = inv.primary_invoice_id
        JOIN pay p ON p.invoice_id = i.invoice_id
        WHERE p.paid_paisa > i.amount_paisa OR p.pay_cnt > 1
        ORDER BY inv.event_id
        """,
        (cutoff_d, cutoff_d),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra11(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Non-retail events receiving commission postings."""
    cutoff_d = cutoff[:10]
    elig = int(
        conn.execute(
            "SELECT COUNT(*) FROM events WHERE event_ts < ? AND channel <> 'Retail'", (cutoff,)
        ).fetchone()[0]
    )
    rows = conn.execute(
        """
        SELECT e.event_id, SUM(c.amount_paisa) AS exposure_paisa
        FROM events e
        JOIN commissions c ON c.event_id = e.event_id AND c.posting_date < ?
        WHERE e.event_ts < ? AND e.channel <> 'Retail'
        GROUP BY e.event_id
        HAVING SUM(c.amount_paisa) > 0
        ORDER BY e.event_id
        """,
        (cutoff_d, cutoff),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra12(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Missing or underpaid eligible retail commissions."""
    cutoff_d = cutoff[:10]
    elig = int(
        conn.execute(
            "SELECT COUNT(*) FROM events WHERE event_ts < ? AND channel = 'Retail'", (cutoff,)
        ).fetchone()[0]
    )
    rows = conn.execute(
        """
        WITH comm AS (
            SELECT event_id, SUM(amount_paisa) AS paid_comm
            FROM commissions WHERE posting_date < ? GROUP BY event_id
        )
        SELECT e.event_id,
               ((e.units * t.unit_price_paisa * t.commission_bps + 5000) / 10000) - COALESCE(c.paid_comm, 0) AS exposure_paisa
        FROM events e
        JOIN tariffs t ON t.product = e.product
          AND t.effective_date = (
              SELECT MAX(t2.effective_date) FROM tariffs t2
              WHERE t2.product = e.product AND t2.effective_date <= date(e.event_ts)
          )
        LEFT JOIN comm c ON c.event_id = e.event_id
        WHERE e.event_ts < ?
          AND e.channel = 'Retail'
          AND COALESCE(c.paid_comm, 0) < ((e.units * t.unit_price_paisa * t.commission_bps + 5000) / 10000)
        ORDER BY e.event_id
        """,
        (cutoff_d, cutoff),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra13(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Missing or delayed retail settlement beyond 3-day SLA."""
    cutoff_d = cutoff[:10]
    elig = int(
        conn.execute(
            "SELECT COUNT(*) FROM events WHERE event_ts < ? AND channel = 'Retail' AND date(event_ts, '+3 days') < ?",
            (cutoff, cutoff_d),
        ).fetchone()[0]
    )
    rows = conn.execute(
        """
        SELECT e.event_id, e.units * t.unit_price_paisa AS exposure_paisa
        FROM events e
        JOIN tariffs t ON t.product = e.product
          AND t.effective_date = (
              SELECT MAX(t2.effective_date) FROM tariffs t2
              WHERE t2.product = e.product AND t2.effective_date <= date(e.event_ts)
          )
        LEFT JOIN settlements s ON s.event_id = e.event_id AND s.settlement_date < ?
        WHERE e.event_ts < ?
          AND e.channel = 'Retail'
          AND date(e.event_ts, '+3 days') < ?
          AND s.settlement_id IS NULL
        ORDER BY e.event_id
        """,
        (cutoff_d, cutoff, cutoff_d),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra14(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Settlement expected amount mismatch against independent partner_contracts source."""
    cutoff_d = cutoff[:10]
    elig = int(
        conn.execute(
            "SELECT COUNT(*) FROM settlements s JOIN partner_contracts pc ON pc.partner_id = s.partner_id "
            "WHERE s.settlement_date < ? AND s.settlement_date BETWEEN pc.effective_from AND pc.effective_to",
            (cutoff_d,),
        ).fetchone()[0]
    )
    rows = conn.execute(
        """
        SELECT s.event_id,
               ABS(s.expected_paisa - ((e.units * t.unit_price_paisa * pc.settlement_rate_bps + 5000) / 10000)) AS exposure_paisa
        FROM settlements s
        JOIN events e ON e.event_id = s.event_id
        JOIN tariffs t ON t.product = e.product
          AND t.effective_date = (
              SELECT MAX(t2.effective_date) FROM tariffs t2
              WHERE t2.product = e.product AND t2.effective_date <= date(e.event_ts)
          )
        JOIN partner_contracts pc ON pc.partner_id = s.partner_id
          AND s.settlement_date BETWEEN pc.effective_from AND pc.effective_to
        WHERE s.settlement_date < ?
          AND s.expected_paisa <> ((e.units * t.unit_price_paisa * pc.settlement_rate_bps + 5000) / 10000)
        ORDER BY s.event_id
        """,
        (cutoff_d,),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra15(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Unapproved or excessive credits/reversals from adjustments ledger."""
    elig = int(conn.execute("SELECT COUNT(*) FROM adjustments WHERE posted_at < ?", (cutoff,)).fetchone()[0])
    rows = conn.execute(
        """
        WITH inv AS (
            SELECT event_id, SUM(amount_paisa) AS billed_paisa
            FROM invoices GROUP BY event_id
        )
        SELECT a.event_id, SUM(a.amount_paisa) AS exposure_paisa
        FROM adjustments a
        LEFT JOIN inv ON inv.event_id = a.event_id
        WHERE a.posted_at < ?
          AND (a.approved_by IS NULL OR TRIM(a.approved_by) = '' OR a.amount_paisa > COALESCE(inv.billed_paisa, 0))
        GROUP BY a.event_id
        ORDER BY a.event_id
        """,
        (cutoff,),
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


def _check_ra16(conn: sqlite3.Connection, cutoff: str, threshold_paisa: int) -> tuple[int, list[tuple[int, int]]]:
    """Tariff preflight: >25% single-step price jump or non-positive rate."""
    elig = int(conn.execute("SELECT COUNT(*) FROM tariffs").fetchone()[0])
    rows = conn.execute(
        """
        WITH ordered AS (
            SELECT product, effective_date, unit_price_paisa,
                   LAG(unit_price_paisa) OVER (PARTITION BY product ORDER BY effective_date) AS prev_price,
                   ROW_NUMBER() OVER (ORDER BY product, effective_date) AS seq_id
            FROM tariffs
        )
        SELECT seq_id AS event_id, ABS(unit_price_paisa - prev_price) AS exposure_paisa
        FROM ordered
        WHERE prev_price IS NOT NULL
          AND (unit_price_paisa * 100 > prev_price * 125 OR unit_price_paisa * 100 < prev_price * 75)
        ORDER BY seq_id
        """
    ).fetchall()
    return elig, [(int(r[0]), int(r[1])) for r in rows if int(r[1]) >= threshold_paisa]


CONTROL_CATALOG: list[ControlDefinition] = [
    ControlDefinition("RA01", "1.0.0", "Missing mature invoice", "Billing operations", "Revenue leakage", "Mature usage event (>24h SLA) has no invoice.", "events, invoices, tariffs", "High", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Prevent unbilled revenue from mediation/billing drops.", "Events within 24h SLA grace or intentional free promo.", "24h grace SLA; integer paisa rating."),
    ControlDefinition("RA02", "1.0.0", "Underbilling", "Pricing / billing", "Revenue leakage", "Primary invoice billed below effective tariff.", "events, invoices, tariffs", "High", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Detect rating/discount misconfigurations.", "Unmodeled approved customer discounts.", "Primary invoice is MIN(invoice_id)."),
    ControlDefinition("RA03", "1.0.0", "Overbilling", "Customer operations", "Customer overcharge", "Primary invoice billed above effective tariff.", "events, invoices, tariffs", "Medium", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Protect customers from overcharges and disputes.", "Legitimate taxes/surcharges not in demo rate card.", "No taxes modeled in synthetic rate card."),
    ControlDefinition("RA04", "1.0.0", "Duplicate invoice", "Billing operations", "Customer overcharge", "More than one invoice posted for a single event.", "invoices", "High", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Prevent double-billing from batch retries.", "Split installment billing not modeled.", "One primary invoice per usage event."),
    ControlDefinition("RA05", "1.0.0", "Overdue payment", "Collections / finance", "Overdue receivable", "Primary invoice unpaid past 7-day due date.", "invoices, payments", "Medium", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Track aged receivables separately from leakage.", "In-transit bank clearing near cutoff.", "7-day payment terms; overdue is not automatic loss."),
    ControlDefinition("RA06", "1.0.0", "Commission overpayment", "Channel finance", "Commission cost", "Single retail commission exceeds tariff entitlement.", "events, commissions, tariffs", "Low", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Prevent partner commission leakage.", "Manual bonus incentives outside tariff.", "Half-up bps rounding on retail events."),
    ControlDefinition("RA07", "1.0.0", "Duplicate commission", "Channel finance", "Commission cost", "Multiple commission postings for one event.", "commissions, tariffs", "Medium", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Prevent duplicate partner payouts.", "Clawback/re-issue pairs.", "One commission obligation per retail event."),
    ControlDefinition("RA08", "1.0.0", "Settlement shortfall", "Partner operations", "Partner settlement", "Partner remittance below approved settlement.", "settlements", "Medium", 10000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Monitor partner cash remittance gaps.", "Timing differences in multi-day bank wires.", "3-day retail settlement cycle."),
    ControlDefinition("RA09", "2.0.0", "Missing or overlapping tariff", "Pricing governance", "Data quality", "Usage event has zero or multiple effective tariffs.", "events, tariffs", "High", 0, 0, "Per-batch", "Detective", "2026-09-01", None, "Active", "Prevent silent rating drops from inner joins.", "New product pre-launch test traffic.", "Exactly one effective tariff per product/date.", ("events", "tariffs")),
    ControlDefinition("RA10", "2.0.0", "Payment overage or duplicate payment", "Collections / finance", "Customer overcharge", "Primary invoice has duplicate payments or over-payment.", "invoices, payments", "Medium", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Detect double collections and unallocated overpayments.", "Intentional advance wallet top-ups.", "Independent payment_id per payment."),
    ControlDefinition("RA11", "2.0.0", "Non-retail commission posting", "Channel finance", "Commission cost", "Commission posted on non-Retail channel event.", "events, commissions", "High", 1000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Block ineligible channel payouts.", "Special affiliate campaigns.", "Only Retail channel earns commission."),
    ControlDefinition("RA12", "2.0.0", "Missing or underpaid retail commission", "Channel finance", "Commission cost", "Eligible Retail event missing or underpaid commission.", "events, commissions, tariffs", "Medium", 1000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Ensure partner payout completeness.", "Commission holdbacks for fraud review.", "Retail events require full tariff commission."),
    ControlDefinition("RA13", "2.0.0", "Missing or delayed retail settlement", "Partner operations", "Partner settlement", "Mature Retail event (>3d) missing settlement record.", "events, settlements, tariffs", "High", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Detect unremitted mature retail partner obligations.", "Public holiday settlement extensions.", "3-day SLA from event date."),
    ControlDefinition("RA14", "2.0.0", "Settlement contract mismatch", "Partner operations", "Partner settlement", "Settlement expected amount disagrees with partner contract.", "settlements, partner_contracts, tariffs", "High", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Verify settlement obligations against independent contract terms.", "Temporary promotional contract overrides.", "Requires separate partner_contracts table.", ("settlements", "partner_contracts", "events", "tariffs")),
    ControlDefinition("RA15", "2.0.0", "Suspicious credit or reversal", "Revenue assurance", "Credit & reversal risk", "Unapproved credit/reversal or credit exceeding billed amount.", "adjustments, invoices", "High", 5000, 0, "Daily", "Detective", "2026-09-01", None, "Active", "Detect unauthorized write-offs and revenue leakage.", "Bulk outage goodwill credits approved outside table.", "Requires separate adjustments table.", ("adjustments", "invoices")),
    ControlDefinition("RA16", "2.0.0", "Tariff change preflight", "Pricing governance", "Preventive governance", "Tariff change exceeds +/-25% single-step threshold.", "tariffs", "High", 0, 0, "On-change", "Preventive", "2026-09-01", None, "Active", "Catch decimal/unit rating errors before billing launch.", "Intentional promotional bundle repricing.", "Compares consecutive effective dates per product.", ("tariffs",)),
]

CATALOG_MAP: dict[str, ControlDefinition] = {c.control_id: c for c in CONTROL_CATALOG}

ALLOW_LISTED_CHECKS: dict[str, CheckFn] = {
    "RA01": _check_v1_sql("RA01", "SELECT COUNT(*) FROM events WHERE event_ts < ? AND datetime(event_ts, '+24 hours') <= ?".replace("<= ?", "<= (SELECT cutoff FROM config)")),
    "RA02": _check_v1_sql("RA02", "SELECT COUNT(*) FROM invoices i JOIN events e ON e.event_id=i.event_id WHERE e.event_ts < ?"),
    "RA03": _check_v1_sql("RA03", "SELECT COUNT(*) FROM invoices i JOIN events e ON e.event_id=i.event_id WHERE e.event_ts < ?"),
    "RA04": _check_v1_sql("RA04", "SELECT COUNT(*) FROM events WHERE event_ts < ?"),
    "RA05": _check_v1_sql("RA05", "SELECT COUNT(*) FROM invoices i JOIN events e ON e.event_id=i.event_id WHERE e.event_ts < ? AND i.due_date < date((SELECT cutoff FROM config))"),
    "RA06": _check_v1_sql("RA06", "SELECT COUNT(*) FROM events WHERE event_ts < ? AND channel = 'Retail'"),
    "RA07": _check_v1_sql("RA07", "SELECT COUNT(*) FROM events WHERE event_ts < ? AND channel = 'Retail'"),
    "RA08": _check_v1_sql("RA08", "SELECT COUNT(*) FROM settlements WHERE settlement_date < date(?)"),
    "RA09": _check_ra09,
    "RA10": _check_ra10,
    "RA11": _check_ra11,
    "RA12": _check_ra12,
    "RA13": _check_ra13,
    "RA14": _check_ra14,
    "RA15": _check_ra15,
    "RA16": _check_ra16,
}


def sync_control_registry(conn: sqlite3.Connection) -> None:
    """Ensure extended schema and upsert allow-listed control catalog metadata."""
    conn.executescript(EXTENDED_SCHEMA)
    for c in CONTROL_CATALOG:
        conn.execute(
            """
            INSERT OR REPLACE INTO control_registry (
                control_id, version, name, owner, financial_family, description, evidence_inputs,
                severity, materiality_paisa, default_threshold_paisa, frequency, control_type,
                effective_from, effective_to, status, rationale, false_positive_conditions, assumptions
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c.control_id, c.version, c.name, c.owner, c.financial_family, c.description,
                c.evidence_inputs, c.severity, c.materiality_paisa, c.default_threshold_paisa,
                c.frequency, c.control_type, c.effective_from, c.effective_to, c.status,
                c.rationale, c.false_positive_conditions, c.assumptions,
            ),
        )


def run_control_suite(
    db_path: Path,
    *,
    as_of_cutoff: str | None = None,
    threshold_paisa: int = 0,
    include_controls: list[str] | None = None,
    control_set_version: str = "2.0.0",
) -> dict[str, Any]:
    """Execute allow-listed controls with validated parameters and immutable run history."""
    if not (0 <= threshold_paisa <= 10_000_000):
        raise ValueError("threshold_paisa must be between 0 and 10,000,000")
    if include_controls is not None:
        unknown = sorted(set(include_controls) - set(CATALOG_MAP))
        if unknown:
            raise ValueError(f"Unknown or non-allow-listed control_id(s): {unknown}")

    run_id = f"crun-{uuid.uuid4().hex[:12]}"
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with connect(db_path) as conn:
        existing_tables = {
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").fetchall()
        }
        sync_control_registry(conn)
        cutoff = as_of_cutoff or str(conn.execute("SELECT cutoff FROM config").fetchone()[0])
        # Validate ISO timestamp
        datetime.fromisoformat(cutoff.replace("Z", "+00:00"))
        prior_exc = {
            (r[0], r[1]): int(r[2])
            for r in conn.execute(
                "SELECT event_id, control_id, MAX(recurrence_count) FROM control_run_exceptions GROUP BY event_id, control_id"
            ).fetchall()
        }

        conn.execute(
            "INSERT INTO control_runs (run_id, as_of_cutoff, control_set_version, status, params_json, started_at) "
            "VALUES (?, ?, ?, 'running', ?, ?)",
            (run_id, cutoff, control_set_version, json.dumps({"threshold_paisa": threshold_paisa, "include_controls": include_controls}), started_at),
        )

        stats_out: list[dict[str, Any]] = []
        selected = set(include_controls) if include_controls is not None else set(CATALOG_MAP)

        for c in CONTROL_CATALOG:
            if c.control_id not in selected:
                conn.execute(
                    "INSERT INTO control_run_stats (run_id, control_id, control_version, run_status, skip_reason) "
                    "VALUES (?, ?, ?, 'skipped', 'Excluded by run parameter')",
                    (run_id, c.control_id, c.version),
                )
                stats_out.append({"control_id": c.control_id, "run_status": "skipped", "skip_reason": "Excluded by run parameter"})
                continue

            missing_tbls = [t for t in c.required_tables if t not in existing_tables]
            if missing_tbls:
                reason = f"Missing required source table(s): {', '.join(missing_tbls)}"
                conn.execute(
                    "INSERT INTO control_run_stats (run_id, control_id, control_version, run_status, skip_reason) "
                    "VALUES (?, ?, ?, 'skipped', ?)",
                    (run_id, c.control_id, c.version, reason),
                )
                stats_out.append({"control_id": c.control_id, "run_status": "skipped", "skip_reason": reason})
                continue

            t0 = time.perf_counter()
            try:
                elig, findings = ALLOW_LISTED_CHECKS[c.control_id](conn, cutoff, threshold_paisa)
                # Deduplicate by (run_id, event_id, control_id) keeping max exposure if repeated
                dedup: dict[int, int] = {}
                for eid, exp in findings:
                    dedup[eid] = max(dedup.get(eid, 0), exp)
                for eid, exp in sorted(dedup.items()):
                    rec = prior_exc.get((eid, c.control_id), 0) + 1
                    conn.execute(
                        "INSERT INTO control_run_exceptions (run_id, event_id, control_id, control_version, family, exposure_paisa, recurrence_count) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (run_id, eid, c.control_id, c.version, c.financial_family, exp, rec),
                    )
                flagged = len(dedup)
                total_exp = sum(dedup.values())
                cov = round(flagged / elig, 6) if elig > 0 else 0.0
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                conn.execute(
                    "INSERT INTO control_run_stats (run_id, control_id, control_version, run_status, eligible_population, flagged_count, total_exposure_paisa, coverage_rate, elapsed_ms) "
                    "VALUES (?, ?, ?, 'completed', ?, ?, ?, ?, ?)",
                    (run_id, c.control_id, c.version, elig, flagged, total_exp, cov, elapsed_ms),
                )
                stats_out.append({
                    "control_id": c.control_id,
                    "version": c.version,
                    "family": c.financial_family,
                    "run_status": "completed",
                    "eligible_population": elig,
                    "flagged_count": flagged,
                    "total_exposure_paisa": total_exp,
                    "coverage_rate": cov,
                })
            except Exception as exc:
                conn.execute(
                    "INSERT INTO control_run_stats (run_id, control_id, control_version, run_status, skip_reason) "
                    "VALUES (?, ?, ?, 'failed', ?)",
                    (run_id, c.control_id, c.version, str(exc)[:300]),
                )
                stats_out.append({"control_id": c.control_id, "run_status": "failed", "skip_reason": str(exc)[:300]})

        finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.execute("UPDATE control_runs SET status = 'completed', finished_at = ? WHERE run_id = ?", (finished_at, run_id))

    return {"run_id": run_id, "as_of_cutoff": cutoff, "control_set_version": control_set_version, "stats": stats_out}


def get_control_analytics(
    db_path: Path,
    *,
    family: str = "",
    control_id: str = "",
    start: str = "",
    end: str = "",
    region: str = "",
    product: str = "",
    channel: str = "",
) -> dict[str, Any]:
    """Return filtered exposure by family (never summed across families) and daily trends."""
    with connect(db_path) as conn:
        where = ["1=1"]
        args: list[Any] = []
        if family:
            where.append("x.family = ?")
            args.append(family)
        if control_id:
            where.append("x.control_id = ?")
            args.append(control_id)
        if region:
            where.append("e.region = ?")
            args.append(region)
        if product:
            where.append("e.product = ?")
            args.append(product)
        if channel:
            where.append("e.channel = ?")
            args.append(channel)
        if start:
            where.append("date(e.event_ts) >= ?")
            args.append(start)
        if end:
            where.append("date(e.event_ts) <= ?")
            args.append(end)

        clause = " AND ".join(where)
        families = [
            dict(r)
            for r in conn.execute(
                f"SELECT x.family, COUNT(*) AS count, SUM(x.exposure_paisa) AS exposure_paisa "
                f"FROM exceptions_snapshot x JOIN events e ON e.event_id = x.event_id "
                f"WHERE {clause} GROUP BY x.family ORDER BY x.family",
                args,
            ).fetchall()
        ]
        trends = [
            dict(r)
            for r in conn.execute(
                f"SELECT date(e.event_ts) AS date, x.family, COUNT(*) AS count, SUM(x.exposure_paisa) AS exposure_paisa "
                f"FROM exceptions_snapshot x JOIN events e ON e.event_id = x.event_id "
                f"WHERE {clause} GROUP BY date(e.event_ts), x.family ORDER BY date(e.event_ts), x.family",
                args,
            ).fetchall()
        ]
    return {"family_definitions": FAMILY_DEFINITIONS, "families": families, "trends": trends}


def export_control_catalog(dest_path: Path) -> Path:
    """Export versioned control catalog and family definitions to JSON."""
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": "2.0.0",
        "family_definitions": FAMILY_DEFINITIONS,
        "controls": [asdict(c) for c in CONTROL_CATALOG],
    }
    dest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return dest_path
