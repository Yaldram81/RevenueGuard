# Phase 11 | Deployment, Observability, Test Coverage and Resilience

- **Status:** **PASS (simple non-Docker local deployment, observability, backup/restore, secret scan, CI workflow, and 100k local benchmarks verified)** — Docker Compose intentionally omitted per user instruction (`no docker. deploy simply`); remote GitHub Actions execution awaits user push authorization; 1M-event benchmark not run due to local workstation RAM constraints.
- **Branch:** `phase-11-deployment-qa` (branched from `phase-10-enterprise-reporting`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Simple Local Deployment (`scripts/deploy_local.ps1`):**
   - Copies immutable seed `outputs/assurance.sqlite` into a writable `runtime/` folder only if absent, preserving case/proposal workflow state across restarts.
   - Binds strictly to loopback (`127.0.0.1:8000`); refuses non-loopback binding for local demo safety.
2. **Observability (`revenueguard/api/observability.py`, `revenueguard/api/app.py`):**
   - Structured JSON access logs (`request_id`, `method`, `path`, `status_code`, `latency_ms`) with zero credential/cookie logging.
   - RBAC-protected `GET /api/v3/metrics` returning HTTP request/error counts, p50/p95 latencies, ETL watermark/status, and SQLite single-writer concurrency disclaimer.
   - Graceful DB-offline `503` response on `/api/v3/ready`.
3. **Backup/Restore, Secret Scan & CI (`scripts/backup_restore.py`, `scripts/secret_scan.py`, `.github/workflows/ci.yml`):**
   - Online SQLite `backup()` + SHA-256 manifest + `PRAGMA integrity_check` + verified restore.
   - Tracked-file secret scanner (`0` findings).
   - Updated `.github/workflows/ci.yml` to run secret scan, deterministic fixture generation when `outputs/assurance.sqlite` is absent, `pytest`, and `web/` `typecheck`/`lint`/`build`.

## Measured 100k Local Benchmarks (`docs/evidence/phase11_benchmarks.json`)
Hardware: `Windows-11-10.0.26300-SP0`, `Python 3.14.3`, `12` logical CPUs, SQLite 100,000 events / 8,304 exceptions:

| Endpoint | Samples | p50 (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|
| `GET /api/v3/health` | 25 | 3.31 | 3.87 | 4.42 |
| `GET /api/v3/overview` | 10 | 147.62 | 172.94 | 203.92 |
| `GET /api/v3/overview?region=Islamabad` | 10 | 88.33 | 109.91 | 113.79 |
| `GET /api/v3/cases?limit=50` | 15 | 26.84 | 41.97 | 47.33 |
| `GET /api/v3/cases/RA01-24` | 15 | 15.69 | 17.10 | 37.40 |

## Test & Verification Evidence
- `python scripts/secret_scan.py`: Exit `0` — **0 findings**.
- `python scripts/benchmark_local.py`: Exit `0` — [phase11_benchmarks.json](file:///F:/RevenueGuard_v3/docs/evidence/phase11_benchmarks.json).
- `OPENBLAS_NUM_THREADS=1 python -m pytest tests/test_deployment_resilience.py -v`: Exit `0` — **2 passed in 9.78s** ([phase11_deploy_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase11_deploy_tests.txt)).
