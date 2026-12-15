"""Phase 08: Leak-free ML validation, calibration, stress tests, drift monitoring, and model registry."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
from typing import Any

import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from revenueguard.database import connect
from revenueguard.fraud import ALERT_BUDGET, CAT, NUM, TRAIN_END, VAL_END, evaluate, features
from revenueguard.generate import generate

FORBIDDEN_FEATURES = {
    "fraud_label",
    "fraud_scenario",
    "billing_scenario",
    "payment_scenario",
    "commission_scenario",
    "settlement_scenario",
    "exposure_paisa",
    "control_id",
}

FEATURE_VERSION = "v2.0-causal-9num-3cat"

ML_REGISTRY_SCHEMA = """
CREATE TABLE IF NOT EXISTS ml_model_registry (
    model_version TEXT PRIMARY KEY,
    model_family TEXT NOT NULL,
    feature_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('challenger', 'approved', 'rolled_back')),
    seed INTEGER NOT NULL,
    train_cutoff TEXT NOT NULL,
    val_cutoff TEXT NOT NULL,
    threshold REAL NOT NULL,
    library_versions_json TEXT NOT NULL,
    artifact_sha256 TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    approved_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def assert_no_feature_leakage(feature_cols: list[str]) -> None:
    """Reject any simulator label, scenario ID, or post-outcome column in operational features."""
    leaked = sorted(set(feature_cols) & FORBIDDEN_FEATURES)
    if leaked:
        raise ValueError(f"Feature leakage detected: forbidden columns {leaked}")


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index (PSI) between reference and target numeric distributions."""
    expected = np.asarray(expected, dtype=float)
    actual = np.asarray(actual, dtype=float)
    if len(expected) == 0 or len(actual) == 0:
        return 0.0
    quantiles = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    if len(quantiles) < 3:
        return 0.0
    quantiles[0] = -np.inf
    quantiles[-1] = np.inf
    e_counts, _ = np.histogram(expected, bins=quantiles)
    a_counts, _ = np.histogram(actual, bins=quantiles)
    e_pct = np.clip(e_counts / max(1, len(expected)), 1e-6, 1.0)
    a_pct = np.clip(a_counts / max(1, len(actual)), 1e-6, 1.0)
    return float(np.sum((a_pct - e_pct) * np.log(a_pct / e_pct)))


def compute_drift_report(
    ref_df: pd.DataFrame,
    cur_df: pd.DataFrame,
    ref_scores: np.ndarray,
    cur_scores: np.ndarray,
    threshold: float,
    target_alert_rate: float = ALERT_BUDGET,
) -> dict[str, Any]:
    """Compute feature PSI, score PSI, and alert-rate drift with structured severity alerts."""
    feature_psi: dict[str, float] = {}
    alerts: list[dict[str, Any]] = []
    for col in ["log_units", "log_amount", "failed_attempts", "prior_gap_hours"]:
        if col in ref_df.columns and col in cur_df.columns:
            psi = round(compute_psi(ref_df[col].to_numpy(), cur_df[col].to_numpy()), 4)
            feature_psi[col] = psi
            if psi >= 0.25:
                alerts.append({"severity": "CRITICAL", "metric": f"psi:{col}", "value": psi, "threshold": 0.25})
            elif psi >= 0.10:
                alerts.append({"severity": "WARNING", "metric": f"psi:{col}", "value": psi, "threshold": 0.10})

    score_psi = round(compute_psi(ref_scores, cur_scores), 4)
    if score_psi >= 0.20:
        alerts.append({"severity": "CRITICAL", "metric": "psi:score", "value": score_psi, "threshold": 0.20})

    cur_alert_rate = float(np.mean(cur_scores > threshold)) if len(cur_scores) else 0.0
    rate_ratio = round(cur_alert_rate / max(1e-6, target_alert_rate), 3)
    if rate_ratio >= 1.5 or rate_ratio <= 0.5:
        alerts.append({"severity": "WARNING", "metric": "alert_rate_ratio", "value": rate_ratio, "target": 1.0})

    status = "CRITICAL" if any(a["severity"] == "CRITICAL" for a in alerts) else ("WARNING" if alerts else "OK")
    return {
        "status": status,
        "feature_psi": feature_psi,
        "score_psi": score_psi,
        "target_alert_rate": target_alert_rate,
        "observed_alert_rate": round(cur_alert_rate, 5),
        "alert_rate_ratio": rate_ratio,
        "alerts": alerts,
    }


def reliability_bins(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 5) -> list[dict[str, Any]]:
    """Compute calibration reliability bins for probability-calibrated models."""
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    out = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (probs >= lo) & (probs <= hi if i == n_bins - 1 else probs < hi)
        if mask.any():
            out.append(
                {
                    "bin": f"[{lo:.2f}, {hi:.2f}]",
                    "count": int(mask.sum()),
                    "mean_pred": round(float(probs[mask].mean()), 4),
                    "empirical_rate": round(float(y_true[mask].mean()), 4),
                }
            )
    return out


def generate_shifted_stress_holdout(n: int = 12000, seed: int = 2026) -> pd.DataFrame:
    """Synthetic shifted holdout with altered prevalence, channel mix, and unseen burst pattern."""
    tables, labels = generate(n=n, seed=seed)
    e = tables["events"].copy()
    rate = dict(zip(tables["tariffs"].tariff_id, tables["tariffs"].unit_price_paisa))
    e["expected_paisa"] = [
        int(u) * rate[f"{p}-{2 if ts[:10] >= '2026-10-20' else 1}"]
        for p, u, ts in zip(e["product"], e.units, e.event_ts)
    ]
    d = features(e, tables["customers"]).merge(
        labels[["event_id", "fraud_label", "fraud_scenario"]], on="event_id", validate="one_to_one", sort=False
    )
    # Apply distribution shift on holdout slice: inject unseen 'sim_box_burst' pattern & channel shift
    rng = np.random.default_rng(seed + 1)
    hold = d[d.ts >= VAL_END].copy().reset_index(drop=True)
    burst_mask = rng.random(len(hold)) < 0.015
    hold.loc[burst_mask, "fraud_label"] = 1
    hold.loc[burst_mask, "fraud_scenario"] = "sim_box_burst_unseen"
    hold.loc[burst_mask, "night"] = 1
    hold.loc[burst_mask, "prior_gap_hours"] = 0.05
    return hold


def run_benchmark_and_stress(
    snapshot_db: Path, labels_gz: Path, seed: int = 42
) -> dict[str, Any]:
    """Run leak-free expanding CV, calibration, equal-budget vs frozen threshold, and shifted stress tests."""
    assert_no_feature_leakage(NUM + CAT)
    with connect(snapshot_db) as c:
        snap = pd.read_sql_query("SELECT * FROM reconciliation_snapshot ORDER BY event_id", c)
        customers = pd.read_sql_query("SELECT * FROM customers", c)
    labels = pd.read_csv(labels_gz)
    d = features(snap, customers).merge(
        labels[["event_id", "fraud_label", "fraud_scenario"]], on="event_id", validate="one_to_one", sort=False
    )
    train_mask = d.ts < TRAIN_END
    val_mask = (d.ts >= TRAIN_END) & (d.ts < VAL_END)
    test_mask = d.ts >= VAL_END
    x = d[NUM + CAT]
    y = d.fraud_label.to_numpy()

    # 1. Expanding chronological CV strictly within train+val (never touches seed-42 test!)
    cv_cutoffs = ["2026-10-01", "2026-10-16", "2026-11-01"]
    expanding_cv = []
    for i in range(len(cv_cutoffs) - 1):
        tr = d.ts < cv_cutoffs[i]
        va = (d.ts >= cv_cutoffs[i]) & (d.ts < cv_cutoffs[i + 1])
        pipe = Pipeline(
            [
                ("prep", ColumnTransformer([("num", StandardScaler(), NUM), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT)])),
                ("clf", LogisticRegression(max_iter=300, class_weight="balanced", random_state=seed)),
            ]
        )
        pipe.fit(x[tr], y[tr])
        vs = pipe.predict_proba(x[va])[:, 1]
        expanding_cv.append(
            {
                "train_end": cv_cutoffs[i],
                "val_end": cv_cutoffs[i + 1],
                "train_n": int(tr.sum()),
                "val_n": int(va.sum()),
                "val_ap": round(float(average_precision_score(y[va], vs)), 4),
            }
        )

    # 2. Fit Logistic Regression (calibrated) and HistGradientBoosting on train, calibrate/threshold on val
    base_lr = Pipeline(
        [
            ("prep", ColumnTransformer([("num", StandardScaler(), NUM), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT)])),
            ("clf", LogisticRegression(max_iter=300, class_weight="balanced", random_state=seed)),
        ]
    )
    base_lr.fit(x[train_mask], y[train_mask])
    try:
        from sklearn.frozen import FrozenEstimator

        cal_lr = CalibratedClassifierCV(FrozenEstimator(base_lr), method="sigmoid")
    except ImportError:
        cal_lr = CalibratedClassifierCV(base_lr, method="sigmoid", cv="prefit")
    cal_lr.fit(x[val_mask], y[val_mask])

    gb = Pipeline(
        [
            ("prep", ColumnTransformer([("num", StandardScaler(), NUM), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT)])),
            ("clf", HistGradientBoostingClassifier(max_iter=120, max_leaf_nodes=15, min_samples_leaf=45, l2_regularization=2, class_weight="balanced", random_state=seed)),
        ]
    )
    gb.fit(x[train_mask], y[train_mask])

    test_df = d[test_mask].reset_index(drop=True)
    y_test = test_df.fraud_label.to_numpy()
    test_days = max(1, int(test_df.ts.dt.date.nunique()))
    k_budget = max(1, int(len(y_test) * ALERT_BUDGET))
    prevalence = float(y_test.mean())

    models_eval: dict[str, Any] = {}
    val_scores_map: dict[str, np.ndarray] = {}
    test_scores_map: dict[str, np.ndarray] = {}
    thresholds_map: dict[str, float] = {}

    for name, mdl, is_calibrated in [("Calibrated Logistic Regression", cal_lr, True), ("Gradient Boosting", gb, False)]:
        vs = mdl.predict_proba(x[val_mask])[:, 1]
        ts = mdl.predict_proba(test_df[NUM + CAT])[:, 1]
        thr = float(np.quantile(vs, 1 - ALERT_BUDGET))
        pred_fixed = ts > thr
        m_fixed = evaluate(y_test, ts, pred_fixed)
        m_fixed["threshold"] = thr
        m_fixed["alerts_per_day"] = round(m_fixed["alerts"] / test_days, 2)
        m_fixed["lift_vs_prevalence"] = round(m_fixed["precision"] / max(1e-6, prevalence), 2)

        rank = np.argsort(-ts, kind="stable")
        pred_eq = np.zeros(len(y_test), dtype=bool)
        pred_eq[rank[:k_budget]] = True
        m_eq = evaluate(y_test, ts, pred_eq)

        entry: dict[str, Any] = {
            "fixed_threshold": m_fixed,
            "equal_budget": m_eq,
            "is_probability_calibrated": is_calibrated,
        }
        if is_calibrated:
            entry["brier_score"] = round(float(brier_score_loss(y_test, ts)), 5)
            entry["reliability_bins"] = reliability_bins(y_test, ts)
        models_eval[name] = entry
        val_scores_map[name] = vs
        test_scores_map[name] = ts
        thresholds_map[name] = thr

    # 3. Leak-free unsupervised IsolationForest anomaly detector trained ONLY on train_mask operational features
    iso_pipe = Pipeline(
        [
            ("scale", StandardScaler()),
            ("iso", IsolationForest(n_estimators=120, contamination="auto", random_state=seed)),
        ]
    )
    iso_pipe.fit(x[train_mask][NUM])
    # Negate decision_function so higher score = more anomalous
    val_iso_scores = -iso_pipe.decision_function(x[val_mask][NUM])
    test_iso_scores = -iso_pipe.decision_function(test_df[NUM])
    iso_thr_frozen = float(np.quantile(val_iso_scores, 1 - ALERT_BUDGET))

    # Hybrid supervised + unsupervised anomaly triage score (normalized using validation quantiles only)
    val_gb = val_scores_map["Gradient Boosting"]
    val_gb_p95 = max(1e-6, float(np.quantile(val_gb, 0.95)))
    val_iso_p95 = max(1e-6, float(np.quantile(val_iso_scores, 0.95)))
    val_hyb = np.maximum(val_gb / val_gb_p95, val_iso_scores / val_iso_p95)
    test_hyb = np.maximum(test_scores_map["Gradient Boosting"] / val_gb_p95, test_iso_scores / val_iso_p95)
    hyb_thr_frozen = float(np.quantile(val_hyb, 1 - ALERT_BUDGET))

    hyb_fixed = evaluate(y_test, test_hyb, test_hyb > hyb_thr_frozen)
    hyb_fixed["threshold"] = hyb_thr_frozen
    hyb_fixed["alerts_per_day"] = round(hyb_fixed["alerts"] / test_days, 2)
    hyb_fixed["lift_vs_prevalence"] = round(hyb_fixed["precision"] / max(1e-6, prevalence), 2)
    hyb_rank = np.argsort(-test_hyb, kind="stable")
    hyb_pred_eq = np.zeros(len(y_test), dtype=bool)
    hyb_pred_eq[hyb_rank[:k_budget]] = True
    models_eval["Hybrid Supervised + Unsupervised Anomaly"] = {
        "fixed_threshold": hyb_fixed,
        "equal_budget": evaluate(y_test, test_hyb, hyb_pred_eq),
        "is_probability_calibrated": False,
    }

    # 4. Shifted stress holdout + drift report
    shifted = generate_shifted_stress_holdout(n=12000, seed=2026)
    sh_scores = gb.predict_proba(shifted[NUM + CAT])[:, 1]
    sh_thr = thresholds_map["Gradient Boosting"]
    sh_metrics = evaluate(shifted.fraud_label.to_numpy(), sh_scores, sh_scores > sh_thr)
    sh_iso_scores = -iso_pipe.decision_function(shifted[NUM])
    sh_hyb_scores = np.maximum(sh_scores / val_gb_p95, sh_iso_scores / val_iso_p95)
    sh_hyb_metrics = evaluate(shifted.fraud_label.to_numpy(), sh_hyb_scores, sh_hyb_scores > hyb_thr_frozen)

    unseen_mask = shifted.fraud_scenario == "sim_box_burst_unseen"
    unseen_recall = float(np.mean((sh_scores > sh_thr)[unseen_mask])) if unseen_mask.any() else 0.0
    unseen_iso_recall = float(np.mean((sh_iso_scores > iso_thr_frozen)[unseen_mask])) if unseen_mask.any() else 0.0
    unseen_hyb_recall = float(np.mean((sh_hyb_scores > hyb_thr_frozen)[unseen_mask])) if unseen_mask.any() else 0.0
    drift = compute_drift_report(
        d[val_mask], shifted, val_scores_map["Gradient Boosting"], sh_scores, sh_thr, ALERT_BUDGET
    )

    return {
        "synthetic": True,
        "disclaimer": "Synthetic simulator benchmark only; not real-world telecom fraud validation. Never auto-block customers.",
        "feature_version": FEATURE_VERSION,
        "seed": seed,
        "library_versions": {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__},
        "expanding_cv": expanding_cv,
        "seed42_benchmark": models_eval,
        "shifted_stress_holdout": {
            "seed": 2026,
            "n_holdout": len(shifted),
            "prevalence": round(float(shifted.fraud_label.mean()), 5),
            "frozen_threshold_metrics": sh_metrics,
            "hybrid_anomaly_frozen_metrics": sh_hyb_metrics,
            "unseen_sim_box_burst_recall": round(unseen_recall, 4),
            "unseen_sim_box_burst_iso_recall": round(unseen_iso_recall, 4),
            "unseen_sim_box_burst_hybrid_recall": round(unseen_hyb_recall, 4),
            "drift_report": drift,
        },
        "failure_modes": [
            "Purely supervised models miss unseen fraud patterns (sim_box_burst_unseen); pairing with unsupervised IsolationForest recovers partial unseen detection at higher alert volume.",
            "Chronological history features (prior_customer_events, prior_gap_hours) drift as account tenure grows.",
            "Synthetic simulator evaluation cannot substitute for real-world telecom CDR validation.",
        ],
    }


def register_model_version(
    db_path: Path,
    *,
    model_version: str,
    model_family: str,
    seed: int,
    threshold: float,
    metrics: dict[str, Any],
    artifact_sha256: str = "no-untrusted-pickle",
) -> dict[str, Any]:
    """Register a model version as challenger-only in ml_model_registry."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    libs = {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__}
    with connect(db_path) as c:
        c.executescript(ML_REGISTRY_SCHEMA)
        c.execute(
            """
            INSERT OR REPLACE INTO ml_model_registry (
                model_version, model_family, feature_version, status, seed,
                train_cutoff, val_cutoff, threshold, library_versions_json,
                artifact_sha256, metrics_json, created_at, updated_at
            ) VALUES (?, ?, ?, 'challenger', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                model_version,
                model_family,
                FEATURE_VERSION,
                seed,
                TRAIN_END,
                VAL_END,
                threshold,
                json.dumps(libs),
                artifact_sha256,
                json.dumps(metrics),
                now,
                now,
            ),
        )
        return dict(c.execute("SELECT * FROM ml_model_registry WHERE model_version = ?", (model_version,)).fetchone())


def transition_model_status(
    db_path: Path, model_version: str, new_status: str, actor: str
) -> dict[str, Any]:
    if new_status not in {"approved", "rolled_back"}:
        raise ValueError("Model transition must be 'approved' or 'rolled_back'")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(db_path) as c:
        c.executescript(ML_REGISTRY_SCHEMA)
        row = c.execute("SELECT * FROM ml_model_registry WHERE model_version = ?", (model_version,)).fetchone()
        if row is None:
            raise LookupError("Model version not found")
        c.execute(
            "UPDATE ml_model_registry SET status = ?, approved_by = ?, updated_at = ? WHERE model_version = ?",
            (new_status, actor, now, model_version),
        )
        return dict(c.execute("SELECT * FROM ml_model_registry WHERE model_version = ?", (model_version,)).fetchone())


def list_registered_models(db_path: Path) -> list[dict[str, Any]]:
    with connect(db_path) as c:
        c.executescript(ML_REGISTRY_SCHEMA)
        return [dict(r) for r in c.execute("SELECT * FROM ml_model_registry ORDER BY created_at DESC").fetchall()]


def score_event_readonly(event: dict[str, Any]) -> dict[str, Any]:
    """Read-only deterministic behavioral triage preview (never auto-blocks or modifies state)."""
    failed = int(event.get("failed_attempts", 0))
    dev = int(event.get("device_changed", 0))
    away = int(event.get("away_from_home", 0))
    night = int(event.get("night", 0))
    score = 1.5 * (failed >= 2) + 2.0 * (failed >= 4) + 1.5 * dev + 1.25 * away + 0.75 * night
    priority = "High" if score >= 3.0 else ("Medium" if score >= 1.5 else "Low")
    return {
        "model_version": "rules-triage-v2",
        "feature_version": FEATURE_VERSION,
        "triage_score": round(float(score), 3),
        "human_review_priority": priority,
        "is_probability": False,
        "not_confirmed_fraud": True,
        "auto_block_permitted": False,
    }
