"""Synthetic unit tests for Sprint 3 S3.1 (Pooled & Mondrian Conformal)."""

from __future__ import annotations

from pathlib import Path
import numpy as np

from scripts.phase3_conformal_static import (
    ALLOWED_SPLITS,
    apply_usd_bounds_and_cap,
    conformal_quantile,
    fit_pooled_and_mondrian,
)


def test_conformal_quantile_finite_sample():
    scores = np.arange(1, 101, dtype=np.float64)
    # ceil((100 + 1) * 0.90) / 100 = ceil(90.9) / 100 = 91 / 100 = 0.91
    q = conformal_quantile(scores, alpha=0.10)
    assert q == 91.0

    # Small sample cap at 1.0
    small_scores = np.array([1.0, 2.0, 3.0])
    # ceil(4 * 0.9) / 3 = 4 / 3 > 1.0 -> capped at 1.0 -> max(small_scores) = 3.0
    assert conformal_quantile(small_scores, alpha=0.10) == 3.0


def test_mondrian_fallback_when_stratum_below_200():
    rng = np.random.default_rng(42)
    cal_scores = np.concatenate(
        [
            rng.uniform(0.1, 1.0, size=250),   # Dense (>= 200)
            rng.uniform(1.0, 2.0, size=220),   # Moderate (>= 200)
            rng.uniform(5.0, 6.0, size=50),    # Sparse (< 200 -> fallback)
        ]
    )
    cal_tiers = np.array(["Dense"] * 250 + ["Moderate"] * 220 + ["Sparse"] * 50)

    q_pooled, mondrian = fit_pooled_and_mondrian(
        cal_scores=cal_scores,
        cal_tiers=cal_tiers,
        alpha=0.10,
        n_min_stratum=200,
    )

    assert mondrian["Dense"]["used_fallback"] is False
    assert mondrian["Moderate"]["used_fallback"] is False
    assert mondrian["Sparse"]["used_fallback"] is True
    assert mondrian["Sparse"]["n_cal"] == 50
    assert mondrian["Sparse"]["quantile"] == q_pooled


def test_zero_limit_guard_and_positive_limit_cap():
    lower_log = np.array([np.log1p(100.0), np.log1p(100.0), -5.0])
    upper_log = np.array([np.log1p(5000.0), np.log1p(5000.0), np.log1p(2000.0)])
    limits = np.array([0.0, 1500.0, 3000.0])

    lower_usd, upper_usd = apply_usd_bounds_and_cap(lower_log, upper_log, limits)

    # Zero-limit row must NOT be capped to 0
    assert np.isclose(upper_usd[0], 5000.0)
    # Positive-limit row MUST be capped to 1500.0
    assert np.isclose(upper_usd[1], 1500.0)
    # Negative lower_log must be clipped to >= 0.0
    assert lower_usd[2] == 0.0
    assert np.isclose(upper_usd[2], 2000.0)


def test_no_test_split_in_s3_1_script():
    assert "test" not in ALLOWED_SPLITS
    src = Path("scripts/phase3_conformal_static.py").read_text(encoding="utf-8")
    # Ensure the reader resolves the physically Test-free pretest parquet.
    assert "resolve_pretest_parquet" in src
    assert '["validation", "calibration"]' in src
    assert 'method="Pooled_V0"' in src
    assert 'method="Mondrian_V1"' in src
    assert "Pooled_V1" not in src
    assert "np.expm1(np.asarray(model.predict" in src
    assert "fit_diagnostic_not_evaluation" in src
