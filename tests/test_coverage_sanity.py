"""SPEC.md §11 mandatory test: exchangeable coverage ~0.90±0.01 & ACI gamma=0 == V2."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.phase3_cqr import apply_cqr_bounds_and_cap, cqr_scores, fit_mondrian_cqr
from scripts.phase3_rolling_origin import run_cqr_aci_delayed


def test_exchangeable_synthetic_coverage_near_90_pct():
    """On exchangeable i.i.d. data, V2 CQR must achieve coverage within 0.90 +/- 0.01."""
    rng = np.random.default_rng(42)
    n_cal, n_test = 4000, 4000
    y_cal = np.exp(rng.normal(9.5, 0.8, size=n_cal))
    y_test = np.exp(rng.normal(9.5, 0.8, size=n_test))
    q_lo_cal = np.full(n_cal, 8.8)
    q_hi_cal = np.full(n_cal, 10.2)
    q_lo_test = np.full(n_test, 8.8)
    q_hi_test = np.full(n_test, 10.2)
    tiers_cal = np.array(["Dense"] * 2000 + ["Moderate"] * 1000 + ["Sparse"] * 1000)
    tiers_test = rng.choice(["Dense", "Moderate", "Sparse"], size=n_test, p=[0.5, 0.25, 0.25])

    scores = cqr_scores(np.log1p(y_cal), q_lo_cal, q_hi_cal)
    _, info = fit_mondrian_cqr(scores, tiers_cal, alpha=0.10, n_min_stratum=200)
    corr = np.array([info[t]["quantile"] for t in tiers_test])
    lo, hi, _ = apply_cqr_bounds_and_cap(q_lo_test, q_hi_test, corr, np.full(n_test, 1e9))
    cov = float(np.mean((y_test >= lo) & (y_test <= hi)))
    assert abs(cov - 0.90) <= 0.01, f"Expected exchangeable coverage 0.90±0.01, got {cov:.4f}"


def test_aci_gamma_zero_matches_v2_cqr_identically():
    """SPEC.md §11: ACI with gamma=0 must match V2 Mondrian CQR exactly."""
    rng = np.random.default_rng(123)
    n_cal, n_dev = 600, 400
    cal_tiers = np.array(["Dense"] * 250 + ["Moderate"] * 250 + ["Sparse"] * 100)  # Sparse < 200 -> fallback
    cal_scores = rng.normal(0.0, 0.5, size=n_cal)
    _, v2_info = fit_mondrian_cqr(cal_scores, cal_tiers, alpha=0.10, n_min_stratum=200)

    dev_tiers = rng.choice(["Dense", "Moderate", "Sparse"], size=n_dev)
    dev_q05 = rng.normal(8.5, 0.3, size=n_dev)
    dev_q95 = dev_q05 + rng.uniform(1.0, 2.0, size=n_dev)
    dev_y = np.expm1(rng.uniform(dev_q05 - 0.3, dev_q95 + 0.3))
    dev_lim = np.where(rng.random(n_dev) < 0.05, 0.0, rng.uniform(1e4, 1e6, size=n_dev))
    dev_df = pd.DataFrame({
        "id": [f"d{i:04d}" for i in range(n_dev)],
        "loss_date": pd.date_range("2021-01-01", periods=n_dev, freq="D"),
        "core_net_loss_real_2020": dev_y,
        "total_limit_real_2020": dev_lim,
    })

    corr_v2 = np.array([v2_info[t]["quantile"] for t in dev_tiers])
    lo2, hi2, wu2 = apply_cqr_bounds_and_cap(dev_q05, dev_q95, corr_v2, dev_lim)
    lo4, hi4, wu4, cov4, alpha_used = run_cqr_aci_delayed(
        cal_scores=cal_scores,
        cal_tiers=cal_tiers,
        dev_df=dev_df,
        dev_q05=dev_q05,
        dev_q95=dev_q95,
        dev_tiers=dev_tiers,
        alpha=0.10,
        n_min_stratum=200,
        maturity_days=180,
        gamma=0.0,
    )
    assert np.allclose(lo4, lo2, rtol=0, atol=1e-12)
    assert np.allclose(hi4, hi2, rtol=0, atol=1e-12)
    assert np.allclose(wu4, wu2, rtol=0, atol=1e-12)
    assert np.allclose(alpha_used, 0.10)
    assert np.array_equal(cov4, (dev_y >= lo2) & (dev_y <= hi2))
