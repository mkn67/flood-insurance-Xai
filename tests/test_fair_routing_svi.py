"""SPEC.md §11 mandatory test: SVI quartile fairness audit contract."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.phase4_run_pretest import compute_svi_fairness_audit


def test_svi_fairness_audit_reports_four_quartiles_and_valid_rates():
    rng = np.random.default_rng(42)
    n = 400
    frame = pd.DataFrame({
        "id": [f"id_{i:04d}" for i in range(n)],
        "svi_rpl_themes": rng.uniform(0.0, 1.0, size=n),
        "width_usd_uncapped": rng.uniform(1000.0, 200_000.0, size=n),
        "covered": rng.random(n) < 0.90,
        "core_net_loss_real_2020": rng.uniform(1000.0, 250_000.0, size=n),
        "pred_usd_2020": rng.uniform(1000.0, 200_000.0, size=n),
    })
    out = compute_svi_fairness_audit(frame, serious_threshold=180_000.0, target_automation=0.80)
    assert list(out["svi_quartile"]) == ["Q1_Lowest", "Q2_LowMid", "Q3_HighMid", "Q4_Highest"]
    assert int(out["n_claims"].sum()) == n
    assert out["conformal_coverage"].between(0.0, 1.0).all()
    assert out["automation_rate"].between(0.0, 1.0).all()
    # Weighted overall automation rate equals floor(0.80 * n) / n
    obs_overall = float((out["automation_rate"] * out["n_claims"]).sum() / n)
    assert np.isclose(obs_overall, 0.80)
