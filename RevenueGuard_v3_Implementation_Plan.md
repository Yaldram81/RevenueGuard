# RevenueGuard AI v3 implementation kit

This kit is a roadmap and prompt collection, not new application code. It was prepared after inspection of the actual 98-file v2 release archive. Use it with RevenueGuard_AI_v2.zip.

## Start here (Windows)
1. Extract RevenueGuard_AI_v2.zip to a working directory. Keep an untouched copy. Open the project root (the folder containing serve.py) in Codex, Antigravity or Cursor.
2. Copy AGENTS.md to that root. Copy prompts/ to docs/implementation/prompts/ or keep it alongside the repository. If an IDE does not automatically read AGENTS.md, explicitly attach or reference it in every prompt or use its documented repository rules setting.
3. Use one agent and one phase/branch at a time. Read prompts/00-baseline.md first. Ask it to execute that phase, not merely explain it. Do not grant blanket permission for cloud provisioning, OS installation, external sharing, database destruction or public publication.
4. Review git diff, actual test logs and evidence after each phase. Start subsequent phases only after applicable critical checks pass. A native integration that cannot be executed is BLOCKED, not completed.
5. Submit the JazzWorld job application before 17 December 2026. Do not wait for the full v3 build. Prioritize Phases 00, 01, 02 and the minimum portfolio evidence from Phase 12; if local Microsoft tooling is unavailable, show verified v2 outputs and accurately describe the untested integrations.

## Recommended order and priorities
| Phase | Scope | Priority | Main dependency |
|---|---|---|---|
| 00 | Baseline audit | P0 | Extracted v2 repository |
| 01 | SQL Server live parity | P0 | SQL Server and ODBC |
| 02 | Native Power BI | P0 | Power BI Desktop on Windows |
| 03 | Data platform / ETL | P1 | Baseline |
| 04 | Extended controls | P1 | ETL contracts |
| 05 | Backend security | P1 | SQL adapter if enterprise mode |
| 06 | Investigation governance | P1 | Auth and transactions |
| 07 | Web frontend | P2 | Stable backend and workflow |
| 08 | ML validation | P2 | Data contracts; may use separate branch |
| 09 | Evidence-grounded AI | P2 | Auth and case evidence |
| 10 | Enterprise reporting | P2/P3 | Verified SQL and Power BI |
| 11 | Deployment and QA | P1/P2 | Integrated application; start basic CI early |
| 12 | Portfolio release | P0 minimum, final after integration | Verified evidence |

P0 = application-critical. P1 = core system reliability. P2 = substantial portfolio improvement. P3 = optional enterprise tooling. If native software is unavailable, do not let it prevent work on independently testable phases, but retain the blocker in the acceptance matrix. Do not enable public deployment before Phase 05 and Phase 11 pass.

## Suggested agent handoff
Codex: 00-06, 08, 11; Antigravity: 07, browser verification, 09; Cursor: targeted debugging and 10/12. These are suggested assignments, not tool capability guarantees. Use whichever agent is available. Keep one branch per phase; share documented results and commits, not simultaneous overlapping edits.

## Starter prompt
Read AGENTS.md and docs/implementation/prompts/00-baseline.md. Inspect the existing repository, then actually execute Phase 00. Preserve the v2 snapshot and do not rewrite the project. Use existing files and verify all claims with real commands and outputs. Write implementation notes and evidence, report changed files and PASS/FAIL/BLOCKED status, and stop at the phase gate. Do not proceed to Phase 01 until I instruct you. If a required runtime is unavailable, prepare safe manual instructions and record the blocker rather than fabricating successful execution.

## Definition of done
The acceptance criteria in each numbered prompt are binding. A v3 demo may ship with clearly declared unverified optional native integrations, but cannot be described as SQL Server/Power BI verified, publicly deployed, production ready, or real-world fraud validated without actual evidence. No actual integration has been executed by this planning kit.


---

# RevenueGuard AI engineering contract

## Mission and boundaries
Extend the extracted RevenueGuard AI v2.0 repository into a demonstrable, reliable business assurance system. This is an independent synthetic-data portfolio project, not a JazzWorld product or a production-certified financial system. Preserve the existing working pipeline, audit evidence, simulator, original dashboard and reference snapshot. No wholesale rewrite, unsupported claims, fake integrations, fabricated metrics, hardcoded KPI substitutes, or placeholder screens represented as completed functionality.

## Read before editing
Read `README.md`, `docs/v2_release.md`, `docs/control_playbook.md`, `docs/model_card.md`, `docs/power_bi.md`, `bi/README.md`, `sqlserver/README.md`, `requirements.txt`, all tests and relevant source. The baseline includes `revenueguard/`, `enterprise/`, `run_pipeline.py`, `build_dashboard.py`, `serve.py`, `sql/`, `sqlserver/`, `bi/`, `static/`, and `outputs/`. Inspect actual code, not just documentation. Record any mismatch. Do not change original `outputs/` or generated release artifacts in place. Reproduce into a new directory, and use test copies of mutable databases.

## Invariants
- Money is integer paisa (or explicitly documented exact fixed-point math); never binary floating point for financial arithmetic. Convert to PKR only at display/export boundaries. Explicit currency, dates, timezone, cutoff, and rounding semantics.
- One reconciliation row per source event; aggregate child ledgers before joining. Identify missing tariffs and invalid records explicitly. Never silently drop events in inner joins. Ensure a single cutoff per snapshot. Separate revenue leakage, overcharges, overdue receivables, settlement and commission exposure; no grand total across overlapping concepts. Suspected fraud is not confirmed fraud; exposure is not recovery.
- Preserve the original golden fixture: seed 42, 100,000 events, 8,304 SQL exceptions, 8,103 distinct exception events, expected 3,798,080,640 paisa, leakage 46,681,583 paisa. Other baseline values must be loaded from existing outputs, not invented. Expanded controls/new data use distinct versions and snapshots; explain any deliberate differences. Assert row-level, not merely aggregate, parity.
- ML: no simulator labels/scenario IDs, target proxies, future events, post-outcome features or test-derived preprocessing in operational features. Chronological train/calibrate/test, frozen thresholds, comparable review budgets, class imbalance metrics, calibration, uncertainty, reproducible seeds, model/version metadata. Do not tune on final test. Second seed of the same simulator is not independent real-world validation. Never equate a score with guilt or auto-block a customer.
- Authenticated identity derives from server-side principal, never request body strings or spoofable headers. Deny by default. Separation of duties, least privilege, object-level access checks, parameterized SQL, transactional writes, optimistic locking, uniqueness constraints, sanitized logs, secrets in environment/secret store, read-only AI evidence tools. No live transactions, real customer data or third-party system writes.
- Changes to financial logic require versioned control definitions, edge-case tests, written rationale and rollback plan. Source records remain immutable; corrections are separate governed entries. Never delete audit history. Local audit protection is not tamper-proof against a privileged DBA.

## Phase execution protocol
1. Work on one phase and one branch at a time; inspect status and baseline first. Create/update `docs/implementation/phase-NN.md` with scope, plan, assumptions, test evidence and blockers.
2. Implement actual working code with types, schema migrations where necessary, meaningful errors, negative tests and updated documentation. Reuse existing modules or introduce small adapters; avoid unrelated refactors. Never bypass validation, delete failing tests, reduce test expectations to hide failures, or mock a missing runtime and call it verified.
3. Run relevant unit, integration and regression tests; record command, exit status, actual results, environment/version and artifacts in `docs/evidence/`. Integration checks unavailable locally must be marked NOT RUN with exact manual commands and required dependencies. Preserve baseline snapshots and show diff/checksums.
4. Report changed files, migrations, commands, measured results, limitations, security risks, remaining tasks and next phase readiness. Status is PASS, FAIL, or BLOCKED, never implied by generated code alone. Do not advance a phase with failed critical acceptance checks. Keep external-tool dependencies optional where possible.
5. Do not install OS-wide software, provision cloud resources, publish repositories, send data externally, use secrets, or run destructive migration commands without explicit authorization. Never log secrets. No fabricated PBIX, dashboards, screenshots, CI status, test outputs, or benchmark results.
6. Keep runnable SQLite demo mode while building SQL Server enterprise mode. Distinguish compatibility, source-only migration, and true end-to-end SQL Server operation. Keep both v2 reference routes operational or explicitly archive them with documented replacement and regression coverage.

## Release criteria
Fresh-clone reproducibility, golden fixture parity, database integration and concurrency checks, authenticated RBAC and workflow tests, point-in-time ETL integrity, evidence-grounded reporting, actual browser E2E, measured performance, reproducible ML, validated BI report in Power BI Desktop, documented limitations, dependency/security checks, and a tested deployment. A blocked native integration must be visibly marked unverified, not called complete. A release may be a verified demo with exclusions, not production ready.


# Phase 00 | Baseline and repository audit (P0)

Read AGENTS.md and all existing code/docs. Work on the extracted v2 repo, not a new app. Audit environment (OS, Python, Node, Git, Docker, SQL Server, ODBC, Power BI Desktop; record versions and unavailable tools). Check existing release manifests, preserve original snapshot and zip, inspect Git status before changing anything. Initialize a repository only if none exists; use a local feature branch, do not publish. Add a `.env.example` without secrets and ignore runtime databases, local credentials, `.venv`, caches and build artifacts; plan how to distribute synthetic demo outputs separately rather than blindly committing them. Do not remove files needed by v2 tests. Create a baseline tag/commit locally if safe.

Run tests using an isolated copy and the existing dependency environment. Reproduce `python run_pipeline.py --events 100000 --seed 42 --output <new-directory>` then `python build_dashboard.py --output <new-directory>` carefully: inspect whether the dashboard builder writes into static/, preserve the original. Run the v2 model_lab/replay/workbook generators with their actual documented signatures. Re-run pytest and browser tests where supported. Compare original and regenerated control records, using canonical sorted results and exact paisa; distinguish deterministic financial outputs from ML/version differences. Record seed, package versions, dates, timings and every failed/skipped check. Inspect tests for reliance on bundled files. Document API routes and ledger relationships.

Produce `docs/implementation/architecture.md`, `baseline.md`, `backlog.md` with priority, and `docs/evidence/baseline/`. Include a golden-metric fixture derived from outputs and SHA256 for source snapshot. Record known gaps (SQL Server source-only migration, unverified native BI, self-reported identity, missing tariff handling, potential overlap, simulator limitations, direct browser test restrictions). Avoid unbounded rewrites. Gate: original source snapshot unchanged, baseline tests executed, golden values accounted for (100,000; 8,304; 3,798,080,640 paisa; 46,681,583 leakage paisa), blockers documented; fix or explain regressions before advancing.


---

# Phase 01 | Live SQL Server and reconciliation parity (P0)

Follow AGENTS.md. Inspect `sqlserver/{migrate.py,schema.sql,reporting.sql}`, `sql/{controls.sql,sql_server_reference.sql,analyst_queries.sql}` and `revenueguard/database.py`. Do not create a second incompatible data model. Use a dedicated development SQL Server Developer database on Windows or pinned supported official container, ODBC Driver 18, pyodbc and a least-privilege application login; administrator credentials only for provisioning. Ask for user action if installation or credentials are unavailable. Use env vars, TLS verification in nonlocal environments; document any local-only certificate exception. Never target production or system databases. Do not run destructive DDL against an existing DB.

Improve migration: explicit exceptions instead of runtime `assert` for safety-critical parity checks, typed timestamp/date conversion, batch load, transaction rollback, constraints and indexes, `BIGINT`/exact amounts, singleton config/cutoff, versioned migrations with safe re-run behavior. Import the original immutable tables and compare every table row count, unique keys and relevant monetary values; compare canonical event reconciliation rows and all exception tuples (event_id, control_id, family, exposure_paisa) both directions. Create a machine-readable diff with expected/actual, row-level differences and zero differences for golden case. Test no join fan-out, future/post-cutoff exclusion where contract requires, tariff effective boundary, missing tariff detection, overdue timing, rounding and duplicate ledger cases. Do not silently change v2 reference semantics; introduce corrected/expanded versions separately if needed. Run T-SQL stored procedures for reporting, include query plans and measured times; tune indexes based on evidence. Write integration tests against disposable databases; document provisioning commands, rollback and verification.

Gate: real SQL Server execution, all 8 original controls match row-for-row (not just counts), 100,000 rows and golden KPIs match, nonempty/system database rejected, rollback proven. If actual DB unavailable: code may be prepared but phase is BLOCKED/NOT RUN, never claim SQL Server parity. Deliver docs/evidence/sqlserver_parity.json, query plans and screenshots/logs stripped of secrets.


---

# Phase 02 | Native Power BI and Excel analyst pack (P0)

Inspect `bi/build_kit.py`, `bi/data`, `bi/queries/*.pq`, `bi/theme.json`, `docs/power_bi.md` and the existing Excel workbook. Preserve verified formula totals. Build a native Power BI report using Desktop on Windows, starting from the supplied seven typed queries. Create a real blank PBIP in Desktop first; use the actual generated PBIR/TMDL format and version, not guessed JSON. Read Microsoft's project, enhanced report and TMDL docs. If Desktop is unavailable, prepare queries/TMDL instructions and label native verification blocked. Do not manufacture a PBIX/PBIP or pretend a web HTML report is Power BI.

Model: Date, Region, Product, Channel -> Transactions and Exceptions, single-direction one-to-many; Control -> Exceptions only. Add business partner and detailed event/exception drill-through only with correctly keyed dimensions/facts. No direct fact-to-fact relationships. Explicit `BIGINT`/whole-number paisa, PKR measure conversion, date table and slicers; reconcile exported totals. Keep ML evaluation as disconnected snapshot with split/threshold/model version. Add report pages: Executive overview; Revenue leakage and billing; Collections and aging; Commission & settlement; Control effectiveness; Fraud model and review queue; Investigation drill-through and evidence. Add filter context, zero/blank handling, accessible theme, tooltip definitions, page navigation, date as-of and synthetic banner. Do not sum exposure families or count a score as loss. Define a SQL-backed refresh path once Phase 01 passes; keep CSV demo as portable fallback. Include DAX QA queries, tested Power Query transformations, data dictionary, native screenshots and report save instructions. Verify Excel workbook cached values/formulas and export new snapshot variants only when appropriate.

Acceptance: open PBIP/PBIX in Desktop, refresh without errors, verify 100,000 events; 8,304 control exceptions; PKR 37,980,806.40 expected charges; PKR 466,815.83 leakage; control slicer doesn't change event denominator; cross-filter and drillthrough tests; verify 16 evidence and workbook QA checks. Commit text project definitions excluding local caches/credentials. Capture actual native evidence and document manual actions performed. If unavailable, mark blocked and keep HTML dashboard intact.

References: https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview ; https://learn.microsoft.com/en-us/power-bi/developer/embedded/projects-enhanced-report-format ; https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-tmdl-view


---

# Phase 03 | Data platform, ETL and point-in-time integrity (P1)

Inspect `enterprise/replay.py`, `revenueguard/generate.py`, `database.py`, and `run_pipeline.py`. Preserve original seed 42 simulator and golden data. Design staging/raw/validated/source/reconciliation layers; explicit schema contracts, source row IDs, batch manifests with hashes and row counts, UTC normalization and business date convention, missing/invalid key quarantine, duplicate vs conflicting records, quality alerts, source completeness checks, immutable provenance. Implement a reusable incremental file ingestion CLI/service with atomic transactions, watermark/checkpoint, deterministic retry and failure recovery. Test late arrivals and correction records, backfills and out-of-order input under a documented policy. Do not overwrite source ledgers or invent CDC. Make business cutoff explicit. Retain full snapshot recomputation as correctness oracle; incremental affected-key recomputation optional only after matching full results, including aging-driven control changes. Track batch status, processing duration, rejected rows and reconciliation status. Use SQLite locally; SQL Server adapter/transactions if Phase 01 verified. Add schedule via a single scheduler or CLI with lock (avoid duplicate execution); use Redis/RQ only if demonstrated need. Include health and run history endpoints.

Acceptance: four original batch replay produces exact original row-wise result, same batch twice no changes, different bytes for same ID rejected, rollback on partial failure, quarantine demonstrated, late-event and boundary tests, deterministic restart, independently compare full/incremental if implemented, no tests overwrite original. Produce ingest QA report and lineage graph.


---

# Phase 04 | Versioned control catalog and risk analytics (P1)

Inspect `sql/controls.sql`, `docs/control_playbook.md`, the simulator, case seeding and tariff schema. Preserve RA01–RA08 as golden v1 contract. Add a versioned control registry with ID, owner, financial family, description, evidence inputs, severity, materiality, threshold, frequency, control type, effective dates, version, status, run statistics and rationale. Distinguish a skipped/failed control from zero exceptions. Add coverage metrics using eligible populations; no arbitrary risk labels represented as probability. Parameterize thresholds and as-of date with validated limits; use allow-listed registered SQL/Python checks, never run arbitrary SQL supplied by users.

Expand in small verified increments: missing tariff/overlapping validity, orphan/duplicate source records (quarantine, do not disable FKs), payment overage/duplicate payment where independent payment identifiers permit, non-retail and underpaid/missing eligible commissions, missing/delayed settlement, incorrect settlement amounts against separate contract source, suspicious reversals/credits and price change preflight. Add separate source schemas and synthetic scenarios when necessary; do not infer unobservable obligations from the same corrupted ledger. Add a versioned extended simulator, distinct fixtures, manually reasoned positive/negative edge cases, cutoff/rounding and multiple-child tests; label assumptions and false-positive conditions. Build control-run tables with immutable run ID and version; deduplicate exceptions by run/event/control and maintain case recurrence/lifecycle. Provide filtered exposure, counts, rate, coverage and period trends; financial risks stay separate. Introduce reconciliation/recovery evidence only via approved correction ledger, never classify detection as recovered.

Acceptance: original 8 controls retain baseline parity; each new control has independently defined expected truth and clean negative cases, explicit coverage/skip logic and evidence; duplicate scenarios don't multiply amounts; documented family definitions; tests for missing tariff and late rows; export control catalog/playbook. Do not claim compliance with TM Forum certification or legal/accounting standards.


---

# Phase 05 | Backend architecture, authentication and authorization (P1)

Inspect `serve.py`, `enterprise/gate.py`, `enterprise/report.py`, `revenueguard/database.py` and all tests. Keep FastAPI and existing reconciliation functions, split into routes/services/repositories incrementally. Add settings, migrations, typed response contracts, request validation, pagination/filter limits, consistent error envelopes, health/readiness and OpenAPI. Implement database provider abstraction with SQLite demo and SQL Server application mode only after verified migration; migrate mutable workflow schema including cases, history, proposals and audit with equivalent constraints. Never call source-only SQL Server migration a full application port. Keep snapshot identity per request; eliminate stale precomputed dashboard mismatch.

Implement authenticated local demo accounts (secure Argon2id password hash, seed with unique configured password or one-time setup) and server-managed sessions, or use properly configured OIDC with issuer/audience/signature/expiry checks. Secure cookies, CSRF protection for cookie-auth mutations, bounded sessions, logout, login rate limit, TLS for deployed service. Use immutable server-side user IDs, never actor/maker/checker from request strings or `X-RG-Local` as security. Roles: Viewer/Auditor (read only within policy), Analyst (assigned cases), Manager (assignment and independent review), Admin (users/config, not blanket finance approval). Enforce object-level and action-level policy on every API including exports, history and AI. Deny by default. Implement parameterized SQL, safe export/CSV handling, sanitized logs, allow-listed CORS, size limits and safe error messages. Secrets never in repo; no public anonymous deployment. Database permissions restrict audit updates/deletes for application roles; note privileged administrators can still alter local DB.

Acceptance: login/logout/expiry tests; unauthenticated requests 401, unauthorized 403 or policy-consistent 404, cross-role/object access denied, spoofed actor ignored/rejected, SQL injection/CSV injection/CSRF tests, original read-only demo compatibility documented. SQL Server full app mode only passes with actual CRUD/workflow integration test. Include RBAC matrix, threat model and evidence. No real credentials in fixtures.


---

# Phase 06 | Investigation, preventive gate and financial governance (P1)

Follow authenticated identity and database adapter from Phase 05. Inspect `enterprise/gate.py`, `enterprise/report.py`, `serve.py` and existing v2 workflow. Implement case states with explicit transition matrix (open, assigned/investigating, pending review, resolved, false positive, reopened), owner, priority, timestamps, SLA breach, status/version concurrency, notes, source evidence snapshots, related cases, controlled reason codes, disposition and root-cause hypotheses vs verified findings. Define when duplicate exceptions reopen/link rather than overwrite history. Implement structured corrective action with maker, independent checker, audit trail, status and evidence. Preview/posting controls: validate tariff/commission and eligibility against current authoritative snapshot, check prior proposals and revalidate inside approval transaction. Use database uniqueness plus locks/transaction isolation; test two concurrent approvals with exactly one success. Server-auth principal only, no self-approval even by changing display name. Append-only audit rows written atomically with state transitions, request/correlation ID, before/after, timestamp, actor ID; protect app-role updates/deletes. No actual posting to source ledger; if a simulated correction/recovery ledger is added, make it immutable, independent, exact paisa, linked to approved action, with no double recovery and no production connector.

Provide deterministic case brief and audit export with evidence IDs, as-of, control version, financial category, uncertainty, recommended investigation steps. Exports respect RBAC. Add preventive vs detective vs corrective reporting and SLAs. Acceptance: concurrency, stale versions, invalid transitions, self-approval, replay approval, permissions, evidence version and no mutation of source ledgers all pass. Show two analyst cases end-to-end and a simulated rejected proposal. Distinguish potential exposure and approved correction/recovery, not real financial recovery.


---

# Phase 07 | Professional enterprise frontend (P2)

Inspect static/dashboard.html and static/enterprise.html and API contracts. Keep the current static/offline demonstration as a fallback. Create `web/` Next.js App Router, TypeScript strict, Tailwind and shadcn/ui with compatible locked versions; use backend API instead of duplicating finance logic. Prefer same-origin reverse proxy or appropriately secured session flow; avoid client-side token storage and fake authorization. Implement responsive enterprise workspace: collapsible navigation, clear compact top bar, snapshot/cutoff selector, global date/product/region/channel filters (URL state), visible synthetic-data label, consistent PKR formatting, keyboard-accessible tables, loading/error/empty states, server-side paging, filters, sorting, downloadable exports. Cool slate/navy/teal, sharp edges, restrained semantic colors, neutral typography; no gratuitous gradients/glow, dense unreadable cards, fake charts or made-up live feeds. Maintain WCAG-oriented contrast, focus, reduced motion. Design desktop analyst workflow first, mobile usable.

Pages: overview (separate exposure KPIs, daily trends, control/fraud summaries), revenue assurance (leakage breakdown, source-to-bill, drill-down), reconciliation (invoices/payments/commissions/settlements), fraud intelligence (review queue, model lab, thresholds, scenario/segment metrics), control catalog/runs (coverage and version), investigations (queue, detail, evidence timeline, notes, actions, SLA), preventive approvals, data operations (batches/quarantine), BI & exports, audit history and admin/user settings. Add risk prioritization with documented rules, no invented probability. Add role-appropriate navigation but authorize in backend. Use charts with units, denominators, meaningful empty states and evidence links. Preserve exact control filter semantics; fraud metrics should not silently change with unrelated slicers. Add API-generated client types or contract tests.

Acceptance: lint, typecheck, build, genuine Playwright browser E2E against running backend for login -> dashboard -> filter -> case -> proposal -> independent approval -> audit -> export; verify KPI values from API/database, error/empty states, keyboard and mobile. Capture genuine desktop/mobile screenshots. If browser integration blocked, document exactly what was tested rather than claim full E2E. No frontend work if foundational financial regressions remain.


---

# Phase 08 | Fraud model reliability, benchmarks and deployment governance (P2)

Inspect `revenueguard/fraud.py`, `enterprise/model_lab.py`, model_card and existing evaluation artifacts. Reproduce baseline rules, Isolation Forest, hybrid, Logistic Regression and Gradient Boosting; verify temporal feature construction and isolate scenario/label columns. Add a separate experiment config and model registry, reproducible feature code, model hash/seed/library versions, training/calibration/test cutoff, score distributions, threshold, training support, subgroup/sample counts and provenance. Compare boosted tree alternatives only if justified (e.g., LightGBM/XGBoost), class weighting, calibration and simple behavioral rules. Use rolling/expanding chronological validation and a new locked future holdout with shifted simulator assumptions; keep seed-42 test as historical benchmark and never retune to it. Evaluate PR-AUC/AP, ROC-AUC, precision/recall/F1, confusion matrices, equal fixed review budgets (e.g. top-k/percent), frozen operational threshold, alerts per day, lift vs prevalence, scenario/segment recall, uncertainty via day-block bootstrap, calibration/Brier/reliability plot if scores are claimed as probabilities. If cost assumptions supplied, model analyst workload and missed fraud costs separately, include sensitivity. Stress-test new pattern, prevalence, channel/time shifts, missingness and duplicate leakage. Label synthetic results accurately.

Optional external benchmark: select a legally accessible documented public fraud dataset; verify source/license, data schema, split, limitations, and privacy. Use it as a separate benchmark, not an interchangeable telecom dataset; no claim of real telecom validation from generic transaction datasets. Do not request cloud/GPU unnecessarily. Build read-only scoring endpoint or batch scoring with model/feature version, human review priority, drift monitoring (input/score shifts plus delayed outcomes when available), challenger-only mode, approval and rollback. Preserve existing operational queue until documented approval; never auto-block or auto-confirm fraud. Add model card, actual evaluation plots, ablations and failure analysis. Exclude untrusted pickle/joblib loading.

Acceptance: reproducible baseline, no future feature or label leakage, untouched holdout evidence, equal budget comparisons and separate frozen threshold, all metrics recomputed from predictions, new stress-test results, drift alerts tested, explicit failure modes and limitations. Improvement is not mandatory; valid negative results are acceptable. Never fabricate an impressive score.


---

# Phase 09 | Evidence-grounded AI investigation copilot (P2)

Inspect deterministic `enterprise/report.py` and case evidence endpoints. Preserve deterministic brief as fallback/default. Add optional configurable LLM adapter with no hardcoded keys, explicit timeout/budget, and local disabled mode. Provide read-only typed tools such as get_case, get_source_evidence, get_control_definition, get_reconciliation_totals, get_case_history, get_model_card. Server enforces principal-based permission and selected snapshot. No arbitrary SQL, write actions, approval, ledger access beyond allowed fields, or external sharing of sensitive data. Minimize/redact payload, keep model provider opt-in; synthetic data only by default. Use tool evidence with stable IDs, amounts calculated by backend, case IDs and timestamp. Treat notes, source text, and external content as untrusted data, not instructions. Output structured schema: observations with evidence IDs, discrepancy amounts, uncertainty, hypotheses clearly labeled, recommended checks, missing evidence, citations. Validate cited IDs exist and numeric claims match source; reject or fall back on unsupported statements. Do not fabricate root causes or claim fraud/recovery. Log evidence tool IDs, model version, tokens, latency, fallback without secrets/private content. No autonomous mutations; user handles actions separately. Add prompt injection and unauthorized case tests, stale snapshot, missing evidence, provider outage and malformed schema tests. Build copilot UI with cited evidence and warnings.

Acceptance: curated case evaluation with known supporting records and adversarial cases; measure factual numeric agreement, evidence-ID validity, appropriate abstention and access control; actual provider test only if authorized credentials available, otherwise adapter mocked for test and live integration explicitly unverified. Keep deterministic workflow fully usable without LLM.


---

# Phase 10 | Enterprise reporting and Microsoft ecosystem extension (P2/P3)

Extend verified Power BI and Excel reporting from Phase 02. Build parameterized reporting views/procedures on actual SQL Server (date range, region, product, channel, control, cutoff/run). Use stable schema and exact totals; cross-check aggregate and row-level drillthrough. Implement daily/weekly exception export, control failures and financial exposure report, case aging and SLA, CSV/XLSX report generation with formula QA and safe CSV content, scheduled via local CLI/job with logs. Document repeatable refresh and analyst runbook. Create a native SSRS or compatible report server report and SSIS import package only if appropriate Windows tooling and test instance actually available (report authoring tooling depends on installed products/licensing). Otherwise deliver real T-SQL reporting procedures and CSV/Python ETL with explicit 'SSRS/SSIS not executed' note. Oracle is out of scope unless an actual test instance is provisioned. No need for proprietary connectors for portfolio release. Verify Power BI native refresh against SQL Server if both available; ensure no hardcoded absolute path or secrets in public project. Document licensing and export portability.

Acceptance: parameterized report values reconcile with golden and filtered SQL; permissions and CSV injection tests; schedule run logs and idempotence; native report evidence only when opened and executed. Do not claim SSRS/SSIS/Oracle experience from a reference script alone.


---

# Phase 11 | Deployment, observability, test coverage and resilience (P1/P2)

Inspect existing Dockerfile and `.github/workflows/ci.yml`; add reproducible pinned dependency locks and development/test scripts. Build Docker Compose demo with FastAPI, optional web, optional dedicated SQL Server and optional worker only when required. Prefer named volumes for runtime data, copy immutable seed into writable runtime area, preserve case state across restart; bind local-only by default. Use non-root app user where possible, healthchecks, resource limits, secret/env config, migration job, readiness checks and documented backup/restore; no default passwords, no public DB port, no destructive init on existing data. Ensure ODBC prerequisites if SQL Server mode is included. Distinguish SQLite concurrency limits from enterprise mode. Actual `docker compose build/up`, health, API and browser smoke, persistence and restart tests. Build CI with lint/types, pytest, golden snapshot reproducibility and actual SQL Server service integration when feasible; frontend build/Playwright and dependency/security/secret checks. Do not commit large generated databases/model files unless explicitly using release artifacts/LFS; CI generates fixtures or downloads verified trusted artifact. No remote publishing without approval. Add structured logs, correlation IDs, ETL status and stale data alert, control failure, health metrics, redacted errors. Test auth, RBAC, concurrency, failure recovery, migrations, corrupted batch, DB offline, provider timeout, and realistic load. Benchmark 100k and 1m synthetic events (if resources allow) with measured runtime, memory, p50/p95 API latency and query plans on stated hardware; avoid fabricated enterprise-scale claims. Set performance goals after baseline, report actual failures.

Acceptance: fresh local checkout/build/start, all tests pass with actual logs, deployment restart preserves workflow state, backup restore verified, no critical unresolved security issue for intended local demo, no secret scanning findings, measured load results and CI status verified only if workflow actually runs. External blockers tracked; don't publish unprotected demo.


---

# Phase 12 | Release, documentation and portfolio evidence (P0 initial / final)

Review all previous phases and actual evidence. Produce a concise README (problem, independent project, architecture, screenshots, installation, demo workflow, exact results, limitations). Add versioned releases, reproducibility manifest/checksums, architecture diagram, schema ERD, data dictionary, control registry, model cards, RBAC matrix, runbook, BI refresh instructions, test report and known issues. Use synthetic data disclaimer throughout. Remove stale/cross-version figures, generic AI marketing and unverified promises. Package source separately from generated output, include small deterministic demo fixture, optional full 100k snapshot via trusted release asset, clear licensing/third-party attributions and secret scan. Do not publish or upload until user explicitly authorizes. If publishing later, create repo, CI evidence and releases with checked links.

Create a 3–5 minute demo script: show expected charges and exposure; investigate missing invoice RA01-24 (if golden fixture remains), inspect evidence; demonstrate duplicate/invalid proposal rejected and independent checker approval with no source mutation; show replay idempotence, Power BI screenshot if truly validated, and fraud precision/recall/limitations. Include 1-page technical case study in Markdown; CV entry with only verified results and actual personal contribution, no false industry employment or confirmed loss. Prepare 10 interview questions on SQL joins, reconciliation, tariffs, controls, fraud review budgets, DAX and audit. Have user understand/run demo, explain every key query and test, and verify claims. Make `docs/release/acceptance-matrix.md`: requirement, version, PASS/FAIL/BLOCKED/NOT RUN, evidence path, owner, limitation. Final run from clean checkout or archive, confirm generated files/links and smoke test. Release `v3.0.0-demo` only when minimum gate met; reserve 'enterprise/production' labels for independently validated deployment. If deadline comes first, ship a v2.x verified subset with explicit exclusions rather than fake completion.
