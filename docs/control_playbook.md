# Analyst control playbook

Snapshot cutoff: 15 December 2026 at 00:00; no postings on or after cutoff. All controls are detective except database constraints. The 24h missing-invoice grace and 7-day payment terms are invented demo policies, not JazzWorld policies. Payments to duplicate invoices are excluded from primary-invoice receivable analysis; the demo never creates such payments. Settlement scope is eligible retail events with a matured 3-day settlement date.

| ID | Check | Financial interpretation | Proposed owner | Corrective action |
|---|---|---|---|---|
| RA01 | Mature usage has no invoice | Expected rated charge | Billing operations | Validate mediation and invoice queue; reprocess if approved |
| RA02 | Primary invoice below rate card | Expected less invoiced | Pricing / billing | Compare tariff versions, approved discounts and rating logic |
| RA03 | Primary invoice above rate card | Invoiced less expected (absolute excess) | Customer operations | Verify contract, correct invoice/credit after approval |
| RA04 | Multiple invoices for event | Additional invoices | Billing operations | Review source IDs and idempotency; reverse duplicate with authorization |
| RA05 | Mature primary invoice balance unpaid | Open receivable; not automatic loss | Collections / finance | Confirm timing, bank reference, allocation and disputed balance |
| RA06 | Excess retail commission | Excess against expected entitlement | Channel finance | Review partner contract and payout rule |
| RA07 | Multiple commission postings | Total less expected entitlement | Channel finance | Confirm duplicate posting and approve recovery/reversal |
| RA08 | Received settlement below approved amount | Partner remittance gap; may overlap billing | Partner operations | Obtain statement, reconcile exceptions and escalate |
| FR01 | Hybrid anomaly review | No confirmed loss amount | Fraud operations | Review source behavior and corroborating evidence before action |

## Investigation workflow

Open the workbench at localhost:8000, choose Investigations, filter category and severity (queue is ordered by severity), and open a case. Compare the rated source event, tariff and downstream postings. Use the assigned owner, analyst name, evidence note and appropriate status. An Open case can become Investigating or False positive. Investigating can become Resolved, Open or False positive. Resolved or False positive can be reopened into Investigating. Each change creates an append-only history row and increments the version. A stale write is rejected with HTTP 409. The demo records status, not confirmed cash recovery, and does not mutate financial snapshot figures. An authenticated enterprise workflow and immutable external audit store are future requirements.

## Preventive release checklist (proposed, not implemented except constraints)

1. Approve effective-dated tariff and rate changes; test representative usage at boundaries and promotion expiry.
2. Validate ledger feed completeness, row counts and batch checksums before billing; reject invalid or duplicate source primary keys.
3. Enforce maker-checker approval for commission configuration and settlement adjustments.
4. Define cutoff, grace, tolerance, approved exceptions and who can close them; test negative, duplicate and late records.
5. Validate new product billing, customer charges, reconciliation, charge reversals and rollback plan before launch.
6. Record risk owner, exposure methodology, evidence, recurrence and corrective action; report residual risk and age.

## Interview demonstration (5 minutes)

Show overview and filter a region. Explain why exposure categories must not be added. Open RA01 and RA02, explain independent tariff rating and grace. Open a case, show evidence and change its status. Show fraud analytics and explain why rules have higher precision at a smaller queue while hybrid improves matched-budget recall. Finish with limitations and production next steps. Do not claim real JazzWorld data, production use, guaranteed fraud detection or revenue recovered.
