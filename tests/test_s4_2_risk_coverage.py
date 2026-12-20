import numpy as np
import pandas as pd
import pytest

from scripts.phase4_risk_coverage import (
    AUTOMATION_GRID,
    STRATEGIES,
    county_bootstrap_primary_contrast,
    evaluate_risk_coverage,
    summarize_partial_aurc,
)


def _claims(n=40):
    y = np.arange(100.0, 100.0 + n)
    pred = y + np.where(np.arange(n) % 2, 20.0, -10.0)
    return pd.DataFrame(
        {
            "id": [f"claim-{i:03}" for i in range(n)],
            "split_4way": "validation",
            "core_net_loss_real_2020": y,
            "pred_usd_2020": pred,
            "width_usd_uncapped": np.arange(n, dtype=float),
        }
    )


def test_rank_curves_use_all_strategies_and_spec_grid():
    rank, fixed = evaluate_risk_coverage(
        _claims(), serious_threshold_usd_2020=120.0, split="validation"
    )

    assert set(rank.strategy) == set(STRATEGIES)
    assert tuple(sorted(rank.target_automation_rate.unique())) == AUTOMATION_GRID
    assert len(rank) == len(STRATEGIES) * len(AUTOMATION_GRID)
    assert fixed.empty
    assert set(rank.evaluation_role) == {"pretest_diagnostic"}
    assert (rank.n_auto_accept == np.floor(rank.target_automation_rate * 40)).all()
    aurc = summarize_partial_aurc(rank)
    assert set(aurc.strategy) == set(STRATEGIES)
    assert np.isfinite(aurc[["pAURC_WAPE", "pAURC_SER"]].to_numpy()).all()


def test_random_ranking_is_deterministic_and_input_order_independent():
    claims = _claims()
    first, _ = evaluate_risk_coverage(
        claims, serious_threshold_usd_2020=120.0, split="validation", seed=31
    )
    second, _ = evaluate_risk_coverage(
        claims.sample(frac=1, random_state=7),
        serious_threshold_usd_2020=120.0,
        split="validation",
        seed=31,
    )
    a = first.loc[first.strategy.eq("Random"), ["target_automation_rate", "wape_ratio"]]
    b = second.loc[second.strategy.eq("Random"), ["target_automation_rate", "wape_ratio"]]
    assert np.allclose(a.wape_ratio, b.wape_ratio)


def test_fixed_tau_reports_observed_automation_separately():
    rank, fixed = evaluate_risk_coverage(
        _claims(),
        serious_threshold_usd_2020=120.0,
        split="validation",
        fixed_tau={"Predicted-Loss": 120.0},
    )

    row = fixed.iloc[0]
    assert row.strategy == "Predicted-Loss"
    assert row.tau == 120.0
    assert np.isnan(row.target_automation_rate)
    assert row.automation_rate == row.n_auto_accept / row.n_claims
    assert 0 < row.automation_rate < 1
    assert len(rank) == len(STRATEGIES) * len(AUTOMATION_GRID)


def test_dual_confidence_requires_registered_positive_rq2():
    with pytest.raises(ValueError, match="requires the registered SHAP"):
        evaluate_risk_coverage(
            _claims(),
            serious_threshold_usd_2020=120.0,
            split="validation",
            rq2_positive=True,
            shap_weight=0.2,
        )


def test_test_split_is_rejected_before_scoring():
    claims = _claims()
    claims["split_4way"] = "test"
    with pytest.raises(ValueError, match="only Validation or Calibration"):
        evaluate_risk_coverage(
            claims, serious_threshold_usd_2020=120.0, split="test"
        )


def test_paurc_rejects_incomplete_automation_grid():
    rank, _ = evaluate_risk_coverage(
        _claims(), serious_threshold_usd_2020=120.0, split="validation"
    )
    rank = rank.loc[rank.target_automation_rate.ne(0.85)]
    with pytest.raises(ValueError, match="complete SPEC"):
        summarize_partial_aurc(rank)


def test_primary_county_bootstrap_is_deterministic_and_pretest_only():
    claims = _claims(60)
    claims["county_fips"] = [f"{i % 6:05}" for i in range(len(claims))]
    # Deliberately shift DataFrame index to verify positional reset safety.
    claims.index = np.arange(100, 160)
    first = county_bootstrap_primary_contrast(
        claims,
        serious_threshold_usd_2020=130.0,
        split="validation",
        n_boot=20,
    )
    second = county_bootstrap_primary_contrast(
        claims,
        serious_threshold_usd_2020=130.0,
        split="validation",
        n_boot=20,
    )
    pd.testing.assert_frame_equal(first, second)
    assert first.loc[0, "n_counties"] == 6
    assert first.loc[0, "automation_rate"] == 0.80
    assert "serious_share_error_ratio_difference_cqr_minus_predicted_ci_lower" in first.columns
    assert "serious_share_error_ratio_difference_cqr_minus_predicted_ci_upper" in first.columns
    assert "serious_share_error_ratio_difference_mean" in first.columns
