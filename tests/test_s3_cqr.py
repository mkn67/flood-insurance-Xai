import numpy as np
import pandas as pd
import pytest

from scripts.phase3_cqr import (
    apply_cqr_bounds_and_cap,
    cqr_scores,
    fit_cqr_quantile_models,
    fit_mondrian_cqr,
    predict_cqr_quantiles,
    select_rolling_origin_fold,
)


def test_cqr_score_matches_registered_formula():
    y = np.array([5.0, 12.0])
    lower = np.array([4.0, 10.0])
    upper = np.array([8.0, 11.0])
    np.testing.assert_array_equal(cqr_scores(y, lower, upper), [-1.0, 1.0])


def test_mondrian_quantiles_and_small_tier_fallback():
    scores = np.arange(10, dtype=float)
    tiers = np.array(["Dense"] * 8 + ["Sparse"] * 2)
    pooled, result = fit_mondrian_cqr(
        scores, tiers, alpha=0.2, n_min_stratum=3, registered_tiers=("Dense", "Sparse", "Moderate")
    )
    assert result["Dense"]["n_cal"] == 8
    assert result["Dense"]["used_fallback"] is False
    assert result["Sparse"]["quantile"] == pooled
    assert result["Sparse"]["used_fallback"] is True
    assert result["Moderate"]["used_fallback"] is True


def test_exchangeable_synthetic_cqr_coverage_is_near_nominal():
    rng = np.random.default_rng(42)
    calibration_noise = rng.normal(size=20_000)
    y_cal = calibration_noise
    q_low_cal = np.full(len(y_cal), -1.0)
    q_high_cal = np.full(len(y_cal), 1.0)
    correction = fit_mondrian_cqr(
        cqr_scores(y_cal, q_low_cal, q_high_cal),
        np.full(len(y_cal), "Dense"),
        n_min_stratum=200,
    )[1]["Dense"]["quantile"]
    dev_noise = rng.normal(size=20_000)
    covered = (dev_noise >= -1.0 - correction) & (dev_noise <= 1.0 + correction)
    assert abs(float(covered.mean()) - 0.90) < 0.015


def test_cap_only_applies_to_positive_policy_limits():
    lower, upper, width_uncapped = apply_cqr_bounds_and_cap(
        [0.0, 0.0], [2.0, 2.0], 0.0, [0.0, 1.0]
    )
    assert upper[0] == pytest.approx(np.expm1(2.0))
    assert upper[1] == pytest.approx(1.0)
    assert np.all(width_uncapped >= upper - lower)


def test_cqr_rejects_reversed_quantile_predictions():
    with pytest.raises(ValueError, match="Lower quantile"):
        cqr_scores([1.0], [2.0], [1.0])


def test_fold_selector_detects_incomplete_2021_2022_dev():
    frame = pd.DataFrame(
        {
            "yearOfLoss": [2015, 2020, 2021, 2022],
            "split_4way": ["train", "validation", "calibration", "calibration"],
            "id": ["a", "b", "c", "d"],
        }
    )
    with pytest.raises(ValueError, match="dev is incomplete"):
        select_rolling_origin_fold(frame, 3, expected_rows={"dev": 3})


def test_fold_selector_rejects_test_rows():
    frame = pd.DataFrame(
        {
            "yearOfLoss": [2021, 2023],
            "split_4way": ["calibration", "test"],
        }
    )
    with pytest.raises(ValueError, match="includes Test"):
        select_rolling_origin_fold(frame, 3)


def test_quantile_models_fit_only_supplied_pretest_train_rows():
    rng = np.random.default_rng(42)
    train = pd.DataFrame(
        {
            "split_4way": ["train"] * 40,
            "x": rng.normal(size=40),
            "y_log_core_real": rng.normal(size=40),
        }
    )
    bundle = fit_cqr_quantile_models(
        train, ["x"], seed=42, n_estimators=5, num_leaves=3
    )
    low, high = predict_cqr_quantiles(bundle, train.iloc[:7])
    assert len(low) == len(high) == 7
    assert np.isfinite(low).all() and np.isfinite(high).all()
    assert (low <= high).all()
    assert bundle["fit_scope"] == "rolling_fold_train_only"


def test_quantile_training_rejects_test_before_fit():
    train = pd.DataFrame(
        {
            "split_4way": ["train", "test"],
            "x": [0.0, 1.0],
            "y_log_core_real": [0.0, 1.0],
        }
    )
    with pytest.raises(ValueError, match="rolling-fold Train"):
        fit_cqr_quantile_models(train, ["x"])


def test_quantile_training_requires_fold_train_and_blocks_postloss_features():
    rows = pd.DataFrame(
        {
            "split_4way": ["calibration"] * 4,
            "waterDepth": [0.0, 1.0, 0.0, 1.0],
            "y_log_core_real": [0.0, 1.0, 2.0, 3.0],
        }
    )
    with pytest.raises(ValueError, match="restricted to rolling-fold Train"):
        fit_cqr_quantile_models(rows, ["waterDepth"])

    rows["split_4way"] = "train"
    with pytest.raises(ValueError, match="forbidden post-loss"):
        fit_cqr_quantile_models(rows, ["waterDepth"])
