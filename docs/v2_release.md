# RevenueGuard AI v2.0 | Release evidence

## What changed
- Supervised model lab with Logistic Regression and Gradient Boosting; selected by validation AP. Equal-alert-budget comparison and frozen-threshold metrics on the original time-held-out data. Second 50,000-event simulation with seed 137, scoring only the chronological holdout; no new fitting or threshold tuning. Day-block bootstrap intervals. Models require labeled historical fraud and are not real-world validated. Original unsupervised hybrid remains the operational review queue.
- Incremental immutable historical ledger ingestion in four ordered cutoff batches. Atomic transaction, batch hash and idempotent replay. Full control snapshot refresh per batch handles aging/due-date transitions. Final reconciliation and exception rows compared in both directions with the original snapshot using SQL EXCEPT. This is not streaming, CDC, or incremental calculation of each control.
- Preventive review gate with six validation rules, rejection/blocking, independent maker/checker identity strings, and append-only audit rows. Approval is simulated and does not post to the ledger. No identity authentication or production RBAC.
- Deterministic investigation brief with control-specific guidance and source row IDs. It is not LLM-generated or a root cause finding.
- Eight-sheet Excel workbook, all 8,304 exception rows, formula-based totals, 16 independent evidence recomputations and cached calculations. Source financial categories kept separate.
- Typed Power BI import kit and SQL Server migration/SSRS reference procedure; neither native Microsoft product tested here. Docker and CI definitions supplied, not executed on Docker/GitHub.

## Run locally
```
python -m venv .venv
# Activate environment, then:
pip install -r requirements.txt
python serve.py
```
Open http://127.0.0.1:8000/enterprise or use the link on the command center. Use case RA01-24 for a sample brief. Event 24 has no invoice and expected amount 35,000 paisa. Submit a proposal with that amount, then approve using a different name. Incorrect amounts are blocked; a second approved posting for the same event is blocked. The source ledger is never modified.

## Reproduce
The included base database contains exactly 100,000 events (seed 42). Keep originals and rebuild into a new folder. To regenerate the base snapshot, use `python run_pipeline.py --events 100000 --seed 42 --output reproduced`, then `python build_dashboard.py --output reproduced`. The v2 extension modules accept `main(out=...)` in Python (`enterprise.model_lab`, `enterprise.replay`, `enterprise.workbook` via `write(out)`) and should be run in that order on the new snapshot. The replay refuses to overwrite its existing database. The workbook generator produces formula cells; Excel recalculates when opened (delivered copy has precomputed cached results). `RG_OUTPUT` can point the API to the regenerated folder; the static dashboard must be rebuilt for the corresponding snapshot.

## Docker and CI
Build `docker build -t revenueguard .`; run `docker run --rm -p 127.0.0.1:8000:8000 revenueguard`. Container is demo-only, with transient writes unless output storage is mounted; do not expose publicly. Docker engine was not available for a build test. GitHub Actions file runs pytest on the included snapshot, but no CI workflow has been executed remotely. No data has been uploaded to an external repo.

## Research references
TM Forum: https://www.tmforum.org/revenue-assurance/
AWS: https://aws.amazon.com/blogs/industries/revolutionizing-telecom-revenue-assurance-the-aws-ai-driven-framework-for-next-generation-solutions/
Microsoft: https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview
Microsoft CSV import: https://learn.microsoft.com/en-us/power-bi/connect-data/service-comma-separated-value-files

## Verification
See `v2_test_results.txt`. The new UI browser test used a browser request bridge to the actual FastAPI TestClient because local URL navigation was blocked by the environment. The v1 standalone browser test ran normally. Workbook formulas were recalculated, cached and validated; all ten executive differences, eight control and sixteen evidence variances were zero. All eight sheets were visually reviewed using rendered previews.
