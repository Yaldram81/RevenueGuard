# Phase 05 | Backend Architecture, Authentication and Authorization

- **Status:** **PASS (SQLite enterprise auth/RBAC mode)**; SQL Server application provider explicitly disabled (`NotImplementedError`) pending Phase 01 live SQL Server verification.
- **Branch:** `phase-05-backend-security` (branched from `phase-04-assurance-controls`)
- **Date (UTC):** 2026-12-15

## Architecture & Security Design (`revenueguard/api/`)
- **Settings (`settings.py`):** Environment-driven configuration (`RG_OUTPUT`, `RG_DB_PROVIDER`, `RG_SESSION_TTL_SECONDS`, `RG_COOKIE_SECURE`, `RG_CORS_ORIGINS`, `RG_LOGIN_MAX_ATTEMPTS`, `RG_MAX_BODY_BYTES`); zero hardcoded secrets.
- **Security (`security.py`):**
  - Memory-hard password hashing (`Argon2id` when `argon2-cffi` is installed, `scrypt` N=16384/r=8/p=1 + 16-byte CSPRNG salt + `hmac.compare_digest` built-in).
  - Server-managed sessions (`auth_sessions`) storing only SHA-256 token hashes; `HttpOnly`, `SameSite=Lax` cookie (`rg_session`), bounded TTL, explicit logout revocation.
  - Double-submit/session-bound `X-CSRF-Token` validation on all cookie-authenticated mutations.
  - Sliding-window login rate limiter (`429 Too Many Requests` after 5 failures).
  - Spreadsheet formula injection neutralization (`sanitize_csv_cell`) on CSV exports.
- **Repositories (`repositories.py`):** Parameterized SQLite repository + `SQLServerProvider` gate; immutable server-side principal (`user_id`, `username`) recorded on all case/proposal mutations (`maker_user_id`, `checker_user_id`); append-only `auth_audit_log` triggers; consistent `{"error": ...}` envelopes and `X-Request-Id` correlation headers.
- **v2 Demo Compatibility:** Original `serve.py` routes (`/`, `/enterprise`, `/api/cases`, `/api/posting-proposals`) remain operational for local offline/v2 regression tests, while all authenticated v3 endpoints live under `/api/v3/*` in `revenueguard/api/app.py`.

## RBAC Matrix (Deny by Default)

| Action / Endpoint | Viewer | Analyst | Manager | Admin |
|---|---|---|---|---|
| `GET /api/v3/cases`, `/cases/{id}`, `/brief` | Allow | Allow | Allow | Allow (read cases) |
| `PATCH /api/v3/cases/{id}` (assigned to self) | Deny (403) | Allow | Allow | Deny (403) |
| `PATCH /api/v3/cases/{id}` (unassigned / other owner / reassign) | Deny (403) | Deny (403) | Allow | Deny (403) |
| `POST /api/v3/posting-proposals` (submit) | Deny (403) | Allow | Allow | Deny (403) |
| `POST /api/v3/posting-proposals/{id}/decision` (approve/reject) | Deny (403) | Deny (403) | Allow (if `maker != checker`) | Deny (403) |
| `GET /api/v3/export/{name}` | Allow | Allow | Allow | Deny (403) |
| `GET / POST /api/v3/admin/users` | Deny (403) | Deny (403) | Deny (403) | Allow |

## Threat Model Summary
- **Spoofed identity / header bypass (`X-RG-Local`, `actor`/`maker`/`checker` body fields):** Mitigated by `StrictModel(extra="forbid")` (`422`), `rg_session` cookie validation (`401`), and server-derived `Principal`.
- **Privilege escalation / self-approval:** Mitigated by deny-by-default `ACTION_PERMISSIONS`, object-level `assignee` check for Analysts, `Admin` exclusion from financial approvals, and `maker_user_id != principal.user_id` check.
- **CSRF / Session theft:** Mitigated by `HttpOnly`, `SameSite=Lax`, `X-CSRF-Token` header check on mutations, and SHA-256 hashed session storage.
- **SQL injection / CSV formula injection / Path traversal:** Mitigated by parameterized SQLite queries, `sanitize_csv_cell`, and `ALLOWED_EXPORTS` + resolved parent directory check.
- **Residual local limitation:** Local privileged OS/DB administrators can still inspect or alter a local SQLite file directly outside the API.

## Test & Verification Evidence
- `python -m pytest -v` ([phase05_security_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase05_security_tests.txt)): **34 passed, 1 skipped** (includes 4 new Phase 05 suites covering 401/403/404/422/429 responses, login/logout/expiry, CSRF, rate limit, RBAC object/action matrix, separation of duties, SQLi, CSVi, and `SQLServerProvider` gate).

