"""Phase 08 tests: leak-free feature guards, drift PSI alerts, calibration, registry, and scoring API."""
from __future__ import annotations

from pathlib import Path
import shutil
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
import pytest

from revenueguard.api.app import create_app
from revenueguard.api.settings import Settings
from revenueguard.fraud import CAT, NUM
from revenueguard.ml_governance import (
    assert_no_feature_leakage,
    compute_drift_report,
    compute_psi,
    list_registered_models,
    register_model_version,
    run_benchmark_and_stress,
    score_event_readonly,
    transition_model_status,
)

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DB = ROOT / "outputs" / "assurance.sqlite"
LABELS_GZ = ROOT / "outputs" / "simulation_labels.csv.gz"


def test_feature_leakage_guard_and_psi_drift_alerts():
    assert_no_feature_leakage(NUM + CAT)
    with pytest.raises(ValueError):
        assert_no_feature_leakage(NUM + ["fraud_label"])
    with pytest.raises(ValueError):
        assert_no_feature_leakage(NUM + ["billing_scenario"])

    rng = np.random.default_rng(7)
    ref = pd.DataFrame({
        "log_units": rng.normal(2.0, 0.5, 1000),
        "log_amount": rng.normal(5.0, 0.5, 1000),
        "failed_attempts": rng.poisson(0.2, 1000),
        "prior_gap_hours": rng.uniform(1, 100, 1000),
    })
    ref_scores = rng.uniform(0.0, 0.5, 1000)

    # Identical distribution -> OK
    ok_rep = compute_drift_report(ref, ref.copy(), ref_scores, ref_scores.copy(), threshold=0.49)
    assert ok_rep["status"] == "OK"
    assert compute_psi(ref["log_units"].to_numpy(), ref["log_units"].to_numpy()) < 0.01

    # Shifted distribution & elevated scores -> CRITICAL drift alert
    shifted = ref.copy()
    shifted["log_units"] = shifted["log_units"] + 3.0
    cur_scores = rng.uniform(0.6, 1.0, 1000)
    crit_rep = compute_drift_report(ref, shifted, ref_scores, cur_scores, threshold=0.49)
    assert crit_rep["status"] == "CRITICAL"
    assert any(a["metric"] == "psi:log_units" for a in crit_rep["alerts"])
    assert any(a["metric"] == "psi:score" for a in crit_rep["alerts"])


def test_benchmark_calibration_stress_holdout_and_registry(tmp_path):
    res = run_benchmark_and_stress(GOLDEN_DB, LABELS_GZ, seed=42)
    assert res["synthetic"] is True
    assert len(res["expanding_cv"]) == 2

    cal = res["seed42_benchmark"]["Calibrated Logistic Regression"]
    assert cal["is_probability_calibrated"] is True
    assert 0.0 <= cal["brier_score"] <= 0.25
    assert len(cal["reliability_bins"]) >= 2
    assert cal["equal_budget"]["alerts"] == 691

    sh = res["shifted_stress_holdout"]
    assert sh["n_holdout"] > 0
    assert "drift_report" in sh
    assert len(res["failure_modes"]) >= 3

    # Registry challenger -> approved -> rolled_back
    db = tmp_path / "ml.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    reg = register_model_version(
        db,
        model_version="gb-challenger-v3",
        model_family="HistGradientBoosting",
        seed=42,
        threshold=res["seed42_benchmark"]["Gradient Boosting"]["fixed_threshold"]["threshold"],
        metrics=res["seed42_benchmark"]["Gradient Boosting"]["fixed_threshold"],
    )
    assert reg["status"] == "challenger"
    app_row = transition_model_status(db, "gb-challenger-v3", "approved", "manager1")
    assert app_row["status"] == "approved"
    rb_row = transition_model_status(db, "gb-challenger-v3", "rolled_back", "manager1")
    assert rb_row["status"] == "rolled_back"
    assert len(list_registered_models(db)) == 1


def test_ml_scoring_and_registry_api(tmp_path):
    db = tmp_path / "ml_api.sqlite"
    shutil.copy2(GOLDEN_DB, db)
    register_model_version(db, model_version="lr-cal-v3", model_family="LogisticRegression", seed=42, threshold=0.5, metrics={})

    app = create_app(
        Settings(
            output_dir=ROOT / "outputs",
            db_path=db,
            db_provider="sqlite",
            session_ttl_seconds=3600,
            cookie_secure=False,
            cors_origins=("http://127.0.0.1:3000",),
            login_max_attempts=5,
            login_window_seconds=300,
            max_body_bytes=1_048_576,
        )
    )
    admin = TestClient(app)
    admin.post("/api/v3/auth/setup", json={"username": "admin1", "password": "AdminPassword123!"})
    a_csrf = admin.post("/api/v3/auth/login", json={"username": "admin1", "password": "AdminPassword123!"}).json()["csrf_token"]
    admin.post("/api/v3/admin/users", json={"username": "manager1", "password": "ManagerPassword123!", "role": "Manager"}, headers={"X-CSRF-Token": a_csrf})

    mgr = TestClient(app)
    m_csrf = mgr.post("/api/v3/auth/login", json={"username": "manager1", "password": "ManagerPassword123!"}).json()["csrf_token"]

    # Read-only scoring preview never auto-blocks
    sc = mgr.post(
        "/api/v3/ml/score-preview",
        json={"failed_attempts": 5, "device_changed": 1, "away_from_home": 1, "night": 1},
        headers={"X-CSRF-Token": m_csrf},
    )
    assert sc.status_code == 200
    assert sc.json()["human_review_priority"] == "High"
    assert sc.json()["not_confirmed_fraud"] is True
    assert sc.json()["auto_block_permitted"] is False

    # Manager approves challenger; Admin is denied (403)
    assert admin.post("/api/v3/ml/registry/lr-cal-v3/transition", json={"status": "approved"}, headers={"X-CSRF-Token": a_csrf}).status_code == 403
    ok = mgr.post("/api/v3/ml/registry/lr-cal-v3/transition", json={"status": "approved"}, headers={"X-CSRF-Token": m_csrf})
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert len(mgr.get("/api/v3/ml/registry").json()["items"]) == 1
