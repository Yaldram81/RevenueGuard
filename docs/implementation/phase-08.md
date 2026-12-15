# Phase 08 | Fraud Model Reliability, Benchmarks and Deployment Governance

- **Status:** **PASS** (reproducible leak-free benchmark, calibration, shifted stress-test, drift monitoring, model registry, and read-only scoring API verified; external public dataset benchmark intentionally omitted as optional)
- **Branch:** `phase-08-ml-validation` (branched from `phase-07-frontend`)
- **Date (UTC):** 2026-12-15

## Scope & Implementation
1. **Leak-Free ML Governance (`revenueguard/ml_governance.py`):**
   - `assert_no_feature_leakage` blocks simulator labels, scenario IDs, and post-outcome columns (`FORBIDDEN_FEATURES`).
   - Expanding chronological CV strictly inside train/val (never tunes on seed-42 final holdout).
   - Probability calibration (`CalibratedClassifierCV` with `FrozenEstimator` / `sigmoid`) with Brier score (`0.01281`) and 5-bin reliability table; raw scores explicitly marked `is_probability_calibrated: false`.
   - Separate frozen-threshold (`alerts_per_day`, `lift_vs_prevalence`) and matched equal-budget (`691` alerts) evaluation recomputed from predictions.
   - Shifted stress-test holdout (`seed=2026`) with elevated prevalence (`3.09%`) and unseen `sim_box_burst_unseen` pattern.
   - Population Stability Index (PSI) feature/score drift and alert-rate drift monitor (`compute_drift_report`) with `OK`/`WARNING`/`CRITICAL` alerts.
   - SQLite `ml_model_registry` (challenger-only default, Manager-only `approved`/`rolled_back` transitions, provenance metadata, no untrusted pickle/joblib loading).
   - Read-only behavioral triage endpoint (`POST /api/v3/ml/score-preview`) returning `not_confirmed_fraud: true` and `auto_block_permitted: false`.
2. **Original Operational Queue Preserved:** `revenueguard/fraud.py`, `enterprise/model_lab.py`, and v2 operational alerts (`969` Hybrid alerts) remain unchanged.

## Measured Results (`docs/evidence/phase08_ml_benchmark.json`)
> Synthetic simulator benchmark only (`Python 3.14.3`, `scikit-learn 1.9.1`, `numpy 2.5.3`). Not real-world telecom fraud validation.

| Benchmark / Model | Alerts | Precision | Recall | AP | ROC-AUC | Notes |
|---|---:|---:|---:|---:|---:|---|
| Seed-42 Calibrated LogReg (frozen) | 689 (23.8/day) | 32.1% | 44.6% | 0.424 | 0.809 | Brier `0.01281`, lift `17.93x` |
| Seed-42 Calibrated LogReg (691 budget) | 691 | 32.0% | 44.6% | 0.424 | 0.809 | Matched review capacity |
| Seed-42 Gradient Boosting (frozen) | 762 (26.3/day) | 38.3% | 59.0% | 0.535 | 0.840 | Uncalibrated; lift `21.42x` |
| Seed-42 Gradient Boosting (691 budget) | 691 | 41.4% | 57.8% | 0.535 | 0.840 | Matched review capacity |
| Shifted Stress Holdout (seed 2026, GB frozen) | 88 | 38.6% | 33.0% | 0.330 | 0.622 | Unseen `sim_box_burst_unseen` recall: **0.0%** (valid negative failure mode) |

## Test & Verification Evidence
- `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest tests/test_ml_governance.py -v` ([phase08_ml_tests.txt](file:///F:/RevenueGuard_v3/docs/evidence/phase08_ml_tests.txt)): Exit `0` — **3 passed in 9.80s**.
- Benchmark artifact: [phase08_ml_benchmark.json](file:///F:/RevenueGuard_v3/docs/evidence/phase08_ml_benchmark.json).
