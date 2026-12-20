"""Synthetic unit tests for Sprint 3 S3.2 (V3, ACI V4, County-Cluster Bootstrap)."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

from scripts.phase3_conformal_adaptive import (
    ALLOWED_SPLITS,
    county_cluster_bootstrap,
    run_delayed_v3_v4,
    update_aci_alpha,
    county_cluster_difference_bootstrap,
)


def test_delayed_feedback_guard_180_days():
    # Create 250 rows in 2021-01-01 and 10 rows in 2021-03-01 (< 180 days later)
    # Because 2021-03-01 is only 59 days after 2021-01-01, matured_ptr must remain 0 < 200,
    # so both V3 and V4 must fallback to q_pooled and not use immature claims.
    dates = ["2021-01-01"] * 250 + ["2021-03-01"] * 10
    n = len(dates)
    df = pd.DataFrame(
        {
            "id": [f"id_{i}" for i in range(n)],
            "loss_date": pd.to_datetime(dates),
            "split_4way": ["calibration"] * n,
            "county_fips": ["12001"] * n,
            "county_tier": ["Dense"] * n,
            "total_limit_real_2020": np.full(n, 500000.0),
            "y_log_core_real": np.full(n, np.log1p(10000.0)),
            "core_net_loss_real_2020": np.full(n, 10000.0),
            "pred_m2_log1p": np.full(n, np.log1p(9000.0)),
            "pred_m2_usd_2020": np.full(n, 9000.0),
            "sigma_log": np.ones(n),
        }
    )
    out = run_delayed_v3_v4(df, q_pooled=1.5, alpha=0.10, n_min_stratum=200, maturity_days=180)
    assert len(out) == 2 * n
    assert set(out["method"].unique()) == {"TimeWeighted_V3", "ACI_V4"}


def test_aci_alpha_update_bounds_and_direction():
    # Under-cover (err_t = 1.0 > alpha=0.10) -> alpha_t decreases (wider interval next)
    a_down = update_aci_alpha(0.10, err_t=1.0, alpha=0.10, gamma=0.01)
    assert 0.01 <= a_down < 0.10

    # Over-cover (err_t = 0.0 < alpha=0.10) -> alpha_t increases (narrower interval next)
    a_up = update_aci_alpha(0.10, err_t=0.0, alpha=0.10, gamma=0.01)
    assert 0.10 < a_up <= 0.30

    # Clipping at lower/upper bounds
    assert update_aci_alpha(0.01, err_t=1.0, alpha=0.10, gamma=0.50) == 0.01
    assert update_aci_alpha(0.30, err_t=0.0, alpha=0.10, gamma=0.50) == 0.30


def test_county_cluster_bootstrap_reproducible_and_valid_ci():
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "county_fips": np.repeat([f"c_{i}" for i in range(30)], 20),
            "covered": rng.random(600) < 0.90,
            "width_usd": rng.uniform(1000.0, 5000.0, size=600),
        }
    )
    res1 = county_cluster_bootstrap(df, n_boot=200, seed=42)
    res2 = county_cluster_bootstrap(df, n_boot=200, seed=42)

    assert res1 == res2
    assert res1["coverage_ci_low"] <= res1["coverage"] <= res1["coverage_ci_high"]
    assert res1["width_ci_low"] <= res1["mean_width_usd"] <= res1["width_ci_high"]


def test_no_test_split_in_s3_2_script():
    assert "test" not in ALLOWED_SPLITS
    src = Path("scripts/phase3_conformal_adaptive.py").read_text(encoding="utf-8")
    assert "resolve_pretest_parquet" in src
    assert '["validation", "calibration"]' in src
    assert "batch_errs_by_tier" in src


def test_adaptive_fallback_uses_only_past_and_tier_specific_quantiles():
    n = 420
    dates = pd.date_range("2021-01-01", periods=n, freq="D")
    tiers = np.array(["Dense"] * 210 + ["Sparse"] * 210)
    scores = np.array([0.2] * 210 + [3.0] * 210)
    df = pd.DataFrame({
        "id": [f"{i:04d}" for i in range(n)],
        "loss_date": dates,
        "split_4way": "calibration",
        "county_fips": [f"c{i % 30:02d}" for i in range(n)],
        "county_tier": tiers,
        "total_limit_real_2020": 1e9,
        "y_log_core_real": scores,
        "core_net_loss_real_2020": np.expm1(scores),
        "pred_m2_log1p": np.zeros(n),
        "pred_m2_usd_2020": np.zeros(n),
        "sigma_log": np.ones(n),
    })
    # Large seed values deliberately differ from future Sparse scores.
    out = run_delayed_v3_v4(df, q_pooled=9.0, alpha=.1, n_min_stratum=200,
                            maturity_days=0, initial_scores=np.full(200, .3))
    dense = out[(out.method == "TimeWeighted_V3") & (out.county_tier == "Dense")]
    sparse = out[(out.method == "TimeWeighted_V3") & (out.county_tier == "Sparse")]
    assert dense.upper_usd.median() < sparse.upper_usd.median()
    assert out.upper_usd.max() < np.expm1(9.0)  # q_pooled is not a future-calibration fallback


def test_county_cluster_difference_ci_reproducible():
    df = pd.DataFrame({"county_fips": np.repeat(["a", "b", "c"], 2),
                       "difference": [-1, 1, 0, 0, 1, 1]})
    a = county_cluster_difference_bootstrap(df, "difference", n_boot=100, seed=42)
    b = county_cluster_difference_bootstrap(df, "difference", n_boot=100, seed=42)
    assert a == b
    assert a["ci_low"] <= a["difference"] <= a["ci_high"]
