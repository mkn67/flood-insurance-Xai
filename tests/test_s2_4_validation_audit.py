import numpy as np
import pandas as pd
import pytest

from scripts.phase2_validation_audit import score_groups, validate_and_join, cliffs_delta, paired_error_comparison, serious_error_counts


def test_metrics_and_join_by_id():
    metadata = pd.DataFrame({"id": [1, 2], "county_fips": ["001", "002"],
                             "yearOfLoss": [2020, 2020], "eval_flood_event": ["A", "B"],
                             "core_net_loss_real_2020": [10., 100.]})
    predictions = {}
    for model, values in (("M0", [5., 80.]), ("M1", [8., 90.]), ("M2", [9., 95.])):
        column = "pred_m0_gamma_usd_2020" if model == "M0" else f"pred_{model.lower()}_usd_2020"
        predictions[model] = pd.DataFrame({"id": [2, 1], "split_4way": ["validation"] * 2,
                                            "core_net_loss_real_2020": [100., 10.],
                                            column: values[::-1]})
    tier = pd.DataFrame({"county_fips": ["001"], "county_tier": ["Dense"]})
    joined = validate_and_join(predictions, metadata, tier, 2)
    result = score_groups(joined, q90=50., n_min=2)
    m0 = result[(result.scope == "overall") & (result.model == "M0")].iloc[0]
    assert m0.n == 2 and m0.n_serious == 1
    assert m0.wape_ratio == pytest.approx(25 / 110)
    assert m0.mae_usd_2020 == pytest.approx(12.5)
    assert m0.serious_mae_usd_2020 == pytest.approx(20.)
    sparse = result[(result.scope == "county_tier") & (result.group == "Sparse")].iloc[0]
    assert sparse.below_n_min and sparse.n_serious == 1
    no_serious = result[(result.scope == "county_tier") & (result.group == "Dense")].iloc[0]
    assert no_serious.n_serious == 0 and np.isnan(no_serious.serious_mae_usd_2020)
    paired = paired_error_comparison(joined)
    m1_vs_m0 = paired[(paired.scope == "overall") & (paired.model_a == "M1") & (paired.model_b == "M0")].iloc[0]
    assert m1_vs_m0.paired_a_lower_error_rate == 1.0
    assert m1_vs_m0.cliffs_delta_abs_error_a_vs_b == pytest.approx(-0.5)
    predictions["M2"].loc[0, "core_net_loss_real_2020"] = 101.
    with pytest.raises(ValueError, match="target differs"):
        validate_and_join(predictions, metadata, tier, 2)


def test_cliffs_delta_ties_and_direction():
    assert cliffs_delta([1, 2], [2, 3]) == pytest.approx(-0.75)
    assert cliffs_delta([2, 3], [1, 2]) == pytest.approx(0.75)
    assert cliffs_delta([1, 1], [1, 1]) == 0.0


def test_ser_strict_threshold_both_directions_and_serious_boundary():
    y = pd.Series([99., 100., 100., 100., 100., 100., 100.])
    pred = pd.Series([0., 51., 50., 49., 149., 150., 151.])
    serious = y >= 100.
    numerator, denominator, rate = serious_error_counts(y, pred, serious)
    assert (numerator, denominator, rate) == (2, 6, pytest.approx(2 / 6))
    assert bool(serious.iloc[1])  # y equal to Q90 is Serious
    assert not bool(serious.iloc[0])
    empty = serious_error_counts(y, pred, y >= 101.)
    assert empty[:2] == (0, 0) and np.isnan(empty[2])
    with pytest.raises(ValueError, match="positive"):
        serious_error_counts(pd.Series([0.]), pd.Series([1.]), pd.Series([True]))


def test_ser_no_serious_group_is_na():
    frame = pd.DataFrame({"y_usd": [10.], "pred_m0": [8.], "pred_m1": [8.], "pred_m2": [8.],
                          "county_tier": ["Sparse"], "yearOfLoss": [2020], "eval_flood_event": ["A"]})
    result = score_groups(frame, q90=100., n_min=200)
    assert (result.n_serious == 0).all()
    assert (result.n_serious_errors == 0).all()
    assert result.ser_ratio.isna().all()
