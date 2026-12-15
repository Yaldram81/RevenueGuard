# Phase 09 | Evidence-Grounded AI Investigation Copilot

- **Status:** **PASS (deterministic default + mocked LLM adapter verification)**; live external LLM provider integration explicitly **NOT RUN / UNVERIFIED** (no external provider credentials configured; local deterministic mode is default).
- **Branch:** `phase-09-ai-copilot` (branched from `phase-08-ml-validation`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Read-Only Typed Evidence Toolbox (`revenueguard/api/copilot.py`):**
   - `CopilotToolbox` enforces principal RBAC (`cases:brief`) and authoritative snapshot cutoff (`StaleSnapshotError` -> `409 Conflict`).
   - Six read-only tools with stable evidence IDs (`get_case`, `get_source_evidence`, `get_control_definition`, `get_reconciliation_totals`, `get_case_history`, `get_model_card`); omits untrusted free-text notes from LLM instructions to prevent prompt injection; zero write actions, zero arbitrary SQL, zero autonomous approvals.
2. **Verification & Safe Fallback:**
   - `verify_copilot_output` enforces exact numeric agreement on `discrepancy_paisa`, 100% existence of every cited `evidence_id`, and rejects banned claims (`"confirmed fraud"`, `"confirmed recovery"`, `"money recovered"`, `"auto-blocked"`).
   - Any citation hallucination, numeric mismatch, banned claim, provider outage (`TimeoutError`), or malformed schema automatically falls back to `build_deterministic_output` (`mode: "deterministic_fallback"`) with explicit `fallback_reason`.
   - Every invocation logs `tool_evidence_ids`, `model_version`, `tokens`, `latency_ms`, and `fallback_used` to `copilot_audit_log` without secrets or raw private notes.
3. **API & UI (`revenueguard/api/app.py`, `web/src/app/investigations/page.tsx`):**
   - Added RBAC/CSRF-protected `POST /api/v3/copilot/investigate` and integrated a read-only "Evidence-Grounded Copilot" panel into the Investigations UI displaying citations, mode, discrepancy amount, and synthetic/non-recovery warnings.

## Test & Verification Evidence
- `OPENBLAS_NUM_THREADS=1 python -m pytest tests/test_ai_copilot.py -v` ([phase09_copilot_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase09_copilot_tests.txt)): Exit `0` — **2 passed** (curated `RA01-24` & `FR01` evaluation, 401/403/404/409 access & stale-snapshot checks, prompt injection isolation, valid `llm_verified` adapter, plus 5 adversarial fallback cases: hallucinated citation, numeric mismatch, banned claim, provider timeout, and malformed schema).
- `cd web && npm run typecheck && npm run lint`: Exit `0` — **0 TypeScript errors, 0 ESLint warnings/errors**.
