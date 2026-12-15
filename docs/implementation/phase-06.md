# Phase 06 | Investigation, Preventive Gate and Financial Governance

- **Status:** **PASS**
- **Branch:** `phase-06-case-governance` (branched from `phase-05-backend-security`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Case Governance State Machine (`revenueguard/api/governance.py`):**
   - Companion `case_governance` table with explicit transition matrix (`open`, `assigned_investigating`, `pending_review`, `resolved`, `false_positive`, `reopened`), `owner_username`, `priority`, `sla_due_at`, `sla_breached`, controlled `reason_code` and `disposition`, separate `root_cause_hypothesis` vs `verified_finding`, immutable `evidence_snapshot_json`, `control_version`, and optimistic locking (`version`).
   - `case_links` links sibling cases on the same `event_id`; `handle_duplicate_exception_recurrence` reopens closed cases without overwriting history.
2. **Preventive Posting Gate & Immutable Simulated Correction Ledger (`revenueguard/api/repositories.py`, `governance.py`):**
   - Enforces database-level uniqueness via partial unique index `uq_posting_proposals_approved_event_kind` (`WHERE status = 'Approved'`) plus `BEGIN IMMEDIATE` transaction isolation and in-transaction revalidation.
   - Prevents self-approval via immutable `maker_user_id == principal.user_id` even if the user's username/display name changes.
   - Atomically appends to `simulated_correction_ledger` (`UNIQUE(event_id, kind)`, `BEFORE UPDATE`/`BEFORE DELETE` immutability triggers) and `governance_audit` (with `request_id`, `before_json`, `after_json`, `actor_user_id`) on approval without ever mutating source ledgers (`events`, `invoices`, `payments`, `commissions`, `settlements`).
3. **Deterministic Brief, Audit Export & Governance Reporting (`revenueguard/api/app.py`):**
   - Added RBAC-protected `/api/v3/governance/cases/{case_id}` (`GET`/`PATCH`), `/brief`, `/audit-export`, `/recurrence`, and `/api/v3/governance/reporting/summary` (preventive vs detective vs corrective & SLA reporting, explicitly separating potential exposure from simulated approved corrections).

## Test & Verification Evidence
- `python -m pytest -v` ([phase06_governance_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase06_governance_tests.txt)): **36 passed, 1 skipped** (includes `tests/test_case_governance.py` proving concurrent approval uniqueness, stale version `409`, invalid transitions `422`, self-approval blocked after rename `403`, replay approval `422`, recurrence reopen, immutable audit/correction triggers, zero source ledger mutation, two end-to-end analyst cases, and a simulated rejected proposal).
