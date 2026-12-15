# RevenueGuard AI — 10 Technical Interview Questions & Answers

1. **How do you prevent many-to-many join fan-out when reconciling events against invoices, payments, and commissions?**
   - Pre-aggregate every child ledger to the grain of its parent key *before* joining (`invoice_totals` grouped by `event_id`, `payment_totals` grouped by `invoice_id`, `commission_totals` grouped by `event_id`), and materialize 1 row per `event_id` with a `UNIQUE` index on `reconciliation_snapshot(event_id)`.

2. **Why is money stored as integer paisa (`BIGINT`) instead of `FLOAT` or `REAL`?**
   - Binary floating point (`IEEE 754`) cannot represent base-10 fractions like `0.01` exactly, causing penny/paisa drift across sums and comparisons. Storing integer paisa guarantees exact equality (`primary_billed_paisa < expected_paisa`) and deterministic half-up commission rounding (`(units * price * bps + 5000) / 10000`), converting to PKR only at display/export boundaries.

3. **Why must revenue leakage, overdue receivables, customer overcharges, commissions, and partner settlements NEVER be summed into one grand total?**
   - They measure distinct, overlapping financial concepts: an overcharged invoice (`RA03`) can also be overdue (`RA05`), and a retail partner settlement shortfall (`RA08`) overlaps billed revenue. Summing them double-counts cash flows and conflates customer liability, uncollected receivables, and cost leakage.

4. **How do effective-dated tariffs work, and what happens if a tariff is missing?**
   - Each event matches the latest `effective_date <= date(event_ts)` per product. In v2 (`sql/controls.sql`), an `INNER JOIN` / `CROSS APPLY` would silently drop an event with no prior tariff; in v3 (`sql/controls_v3.sql`, `dbo.reconciliation_v3`), `LEFT JOIN` / `OUTER APPLY` preserves the event row with `missing_tariff = 1` and emits an explicit `RA00` / `RA09` data-quality exception.

5. **Why does filtering `Control[control_id] = "RA01"` in Power BI keep `Rated Events = 100,000`?**
   - Because `Control` relates single-directionally (`1:*`) to `Exceptions` and `ExceptionDetail` **only**, never to `Transactions` (and there is no fact-to-fact relationship). Thus filtering a control slices exception numerators without distorting the rated-event denominator.

6. **How do you guarantee point-in-time integrity for late arrivals and out-of-order batches?**
   - Every snapshot has a single exclusive `cutoff` (`config.cutoff`). `revenueguard/etl.py` normalizes timestamps to UTC, quarantines records `>= cutoff` (`POST_CUTOFF_RECORD`), rejects out-of-order cutoffs unless `allow_backfill=True`, rejects differing bytes for an already-applied `batch_id`, and recomputes the full reconciliation snapshot so late payments properly clear aging controls (`RA05`).

7. **Why do you evaluate fraud models using BOTH a frozen validation threshold and an equal-review-budget comparison?**
   - A frozen validation quantile (`97.5%`) measures real operational behavior including alert-volume drift on the future holdout (`2.5%` → `3.5%`), whereas equal-budget ranking (`691` alerts per model) isolates ranking quality when score ties or drift make models produce different alert counts.

8. **What did your shifted stress-test reveal about supervised fraud models?**
   - On `seed=2026` with an injected unseen `sim_box_burst_unseen` pattern, frozen-threshold Gradient Boosting overall recall dropped from `59.0%` to `33.0%` and unseen-pattern recall was **`0.0%`**, proving why supervised models trained on historical labels must be paired with behavioral/unsupervised triage and must never auto-block customers.

9. **How do you prevent self-approval and double-approval races in the preventive posting gate?**
   - Identity comes strictly from the server-side authenticated `Principal` (`maker_user_id != principal.user_id`, immune to username renames). Approvals run inside `BEGIN IMMEDIATE` transactions that revalidate `gate_checks` and are backed by a partial unique index `uq_posting_proposals_approved_event_kind` (`WHERE status = 'Approved'`) plus `UNIQUE(event_id, kind)` on `simulated_correction_ledger`, guaranteeing at most one concurrent approval succeeds.

10. **How does the AI investigation copilot prevent hallucinations, prompt injection, and unauthorized actions?**
    - It is strictly read-only with 6 typed backend tools enforcing RBAC and snapshot cutoff (`409` on stale cutoff). Free-text notes are excluded from LLM instructions, and `verify_copilot_output` checks that every cited `evidence_id` exists, `discrepancy_paisa` matches the backend exactly, and no banned claims (`"confirmed fraud"`, `"confirmed recovery"`) appear—falling back to the deterministic brief on any violation or provider outage.
