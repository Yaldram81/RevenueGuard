# Phase 07 | Professional Enterprise Frontend (`web/`)

- **Status:** **BLOCKED (host OS commit-memory exhaustion during `next build` worker phase & Playwright not installed)** — `web/` Next.js 15 App Router workspace (12 pages), strict TypeScript types, same-origin BFF rewrite proxy, `AuthProvider`, `AppShell`, `FilterBar`, and backend API contracts are implemented; `tsc --noEmit`, `next lint`, webpack compilation, and backend API contract tests all **PASS**, while final `next build` page-data collection and Playwright browser E2E are **BLOCKED / NOT RUN** pending free host memory and Playwright installation.
- **Branch:** `phase-07-frontend` (branched from `phase-06-case-governance`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Backend v3 Endpoints (`revenueguard/api/app.py`, `serve_v3.py`):**
   - Added RBAC-protected `GET /api/v3/overview` (live filtered KPIs from `reconciliation_snapshot` & `exceptions_snapshot`), `GET /api/v3/fraud/summary` (fixed chronological holdout), and `GET /api/v3/audit/recent`.
   - Preserved `static/dashboard.html` and `static/enterprise.html` offline/v2 fallback untouched.
2. **Next.js App Router Enterprise Workspace (`web/`):**
   - Locked compatible versions in `web/package.json` (`next@15.2.4`, `react@19.0.0`, `tailwindcss@3.4.17`, `typescript@5.8.2`, `lucide-react@0.475.0`).
   - Same-origin reverse proxy in `web/next.config.ts` (`/api/v3/:path*` -> `http://127.0.0.1:8000/api/v3/:path*`) so `HttpOnly` session cookies work with zero client-side token storage; CSRF token kept strictly in React memory.
   - 12 responsive enterprise routes: `/login`, `/` (Executive Overview), `/revenue-assurance`, `/reconciliation`, `/fraud`, `/controls`, `/investigations`, `/approvals`, `/data-ops`, `/exports`, `/audit`, `/admin`.
   - Cool slate/navy/teal theme, sharp borders, `tabular-nums` PKR formatting, visible `SYNTHETIC DATA · NOT JAZZWORLD · DEMO` banner, URL-synced filters (`FilterBar`), collapsible desktop sidebar + mobile drawer, WCAG focus rings, and `prefers-reduced-motion`.

## Test & Verification Evidence
- `python -m pytest tests/test_frontend_api_contracts.py -v`: Exit `0` — **1 passed in 3.93s** (verifies `/api/v3/overview` golden invariants `100,000` events / `3,798,080,640` expected paisa / `8,304` exceptions / `46,681,583` leakage paisa, region filter narrowing, fixed fraud holdout `969` alerts, and audit log).
- `cd web && npm run typecheck` (`tsc --noEmit`): Exit `0` — **PASS (0 errors)**.
- `cd web && npm run lint` (`next lint`): Exit `0` — **PASS (`No ESLint warnings or errors`)**.
- `cd web && npm run build`: Compiled webpack cleanly (`✓ Compiled successfully`), then exited `1` during page-data worker collection due to Windows host memory commit exhaustion (`FATAL ERROR: AlignedAlloc Allocation failed` / `Committing semi space failed` at ~12–31 MB while background SQL Server/Power BI installers were running).
- Playwright browser E2E & desktop/mobile screenshots: **NOT RUN / BLOCKED** (requires `playwright` + free host memory).

## Manual Verification Commands (once RAM is free)
```powershell
# Terminal 1: start authenticated v3 backend
python serve_v3.py

# Terminal 2: build and run Next.js frontend
cd web
npm run typecheck
npm run lint
npm run build
npm run start
```
