# Model card: behavior-based fraud review

**Intended use:** analyst triage for synthetic telecom events. Never a final fraud finding, customer block, credit decision or employee accusation. No monetary losses are attributed to model scores. Fraud scores are not probabilities.

## Data and methodology

100,000 events are generated using seed 42. Simulated fraud scenarios are independent of billing/control anomaly labels, with a mix of stronger and subtle behavioral patterns and normal behavior that overlaps. The three chronological partitions contain 57,867 training, 14,464 calibration and 27,669 holdout events. Train ends November 1 exclusive; calibration ends November 16 exclusive. All features are available at the event time: log units and independently rated amount, failed attempts, device change, home-region mismatch, night activity, account age, historical event count and time since preceding customer event. The ordered event history uses prior events only, checked in the tests. No invoice exception labels or planted fraud labels enter the model.

Pipeline: robust scaling, one-hot encoding, Isolation Forest (140 trees, max_samples 512, seed 42). Fit on all training observations without labels; some contain planted fraud. Rule baseline is transparent weighted behavior. The hybrid combines 70% Isolation Forest validation-reference percentile and 30% rule percentile. This weighting is fixed by design; not optimized on holdout labels. The 97.5th validation quantile fixes a score threshold per model, with strict `>` tie handling. For equal budget diagnostics, rank test scores and select 691 events per model; score ties resolve in chronological input order. This retrospective test comparison is distinct from actual threshold deployment. The saved model is the fitted forest and preprocessing, not a standalone live scoring service: rebuild the full pipeline for reproducible calibration and hybrid scores.

## Results

See `outputs/summary.json` for confusion matrices, average precision, ROC AUC, alert rate, thresholds, precision-recall points and equal-budget ranking. The 1.79% test prevalence is a reference for interpreting average precision. Hybrid AP 0.262 vs rules 0.238 and forest 0.165. At a frozen threshold, hybrid precision 18.6%, recall 36.4%, 789 false alerts and 315 missed positives. Alert rate rose from 2.5% validation to 3.5% test; history features may drift with time. At a matched retrospective budget, hybrid detected 166 of 495 positives vs 146 rules and 128 forest. The rules baseline has higher precision under its much smaller frozen-threshold queue, so model selection depends on review capacity and cost.

## Operational guardrails and further work

- Human review required; source evidence and observed indicators are displayed, not claimed causal model explanations.
- Fraud severity is a review priority, with high priority based on the forest score's validation percentile at or above 99%; it is not a calibrated risk likelihood.
- Recalibrate alert budget and monitor alerts per 1,000 events, review precision, delayed outcomes, subgroup false positive rates, data quality and model drift before live use.
- Validate on multiple seeds, real de-identified data, unseen behavior, operational label delays and representative economic costs. This single seeded simulator experiment gives no real-world performance guarantee, and may favor its own anomaly assumptions.
- The simulation does not evaluate fairness across protected classes. Real deployments need appropriate fairness, privacy, retention, security, and legal review.
