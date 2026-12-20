"""SPEC.md §11 mandatory test: ranking uses uncapped USD width (no cap artifact)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.phase3_cqr import apply_cqr_bounds_and_cap
from scripts.phase4_risk_coverage import evaluate_risk_coverage


def test_uncapped_width_ranking_is_invariant_to_policy_limit_cap():
    """Capping upper bound at a small policy limit must NOT alter reliability ranking."""
    q05 = np.array([8.0, 9.0, 9.5, 10.0, 10.5])
    q95 = np.array([8.5, 9.8, 10.6, 11.4, 12.2])
    corr = np.full(5, 0.2)
    lim_uncapped = np.full(5, 1e12)
    lim_tight_cap = np.array([10_000.0, 10_000.0, 10_000.0, 10_000.0, 10_000.0])

    _, _, wu_a = apply_cqr_bounds_and_cap(q05, q95, corr, lim_uncapped)
    _, _, wu_b = apply_cqr_bounds_and_cap(q05, q95, corr, lim_tight_cap)
    assert np.allclose(wu_a, wu_b), "Uncapped width must not change when policy limit caps upper bound"

    frame_a = pd.DataFrame({
        "id": [f"c{i}" for i in range(5)],
        "split_4way": ["validation"] * 5,
        "core_net_loss_real_2020": [5_000.0, 15_000.0, 30_000.0, 60_000.0, 120_000.0],
        "pred_usd_2020": [4_800.0, 14_000.0, 28_000.0, 55_000.0, 110_000.0],
        "width_usd_uncapped": wu_a,
    })
    frame_b = frame_a.assign(width_usd_uncapped=wu_b)
    rc_a, _ = evaluate_risk_coverage(frame_a, serious_threshold_usd_2020=100_000.0, split="validation")
    rc_b, _ = evaluate_risk_coverage(frame_b, serious_threshold_usd_2020=100_000.0, split="validation")
    pd.testing.assert_frame_equal(
        rc_a.loc[rc_a.strategy.eq("CQR USD-width")].reset_index(drop=True),
        rc_b.loc[rc_b.strategy.eq("CQR USD-width")].reset_index(drop=True),
    )


def test_zero_limit_does_not_collapse_upper_bound():
    lo, hi, wu = apply_cqr_bounds_and_cap([9.0], [10.0], 0.1, [0.0])
    assert hi[0] > lo[0] > 0.0
    assert np.isclose(wu[0], hi[0] - lo[0])
