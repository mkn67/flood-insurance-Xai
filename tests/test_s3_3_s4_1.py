"""Synthetic regression tests for SHAP instability and pre-Test routing rank."""

import numpy as np
import pandas as pd
from pathlib import Path

from scripts.phase3_shap import _local_instability
from scripts.phase3_shap_audit import _risk_at_coverage
from scripts.phase4_selective import _percentile_risk


def test_local_instability_is_zero_for_identical_runs():
    values = np.ones((20, 5, 3), dtype=np.float32)
    instability, center = _local_instability(values)
    assert np.allclose(instability, 0)
    assert np.allclose(center, 1)


def test_local_instability_detects_direction_changes_and_zero_vectors():
    values = np.zeros((4, 2, 2), dtype=np.float32)
    values[:, 0, :] = [[1, 0], [1, 0], [-1, 0], [-1, 0]]
    instability, _ = _local_instability(values)
    assert instability[0] > 0.9
    assert instability[1] == 0


def test_percentile_risk_is_monotone_and_tie_stable():
    risk = _percentile_risk(np.array([2.0, 1.0, 1.0, 3.0]))
    assert risk[1] == risk[2]
    assert risk[1] < risk[0] < risk[3]


def test_risk_metrics_use_usd_outcomes_and_deterministic_rank():
    frame = pd.DataFrame({
        "id": ["b", "a", "c", "d"],
        "core_net_loss_real_2020": [100., 100., 1000., 1000.],
        "pred_usd_ensemble_mean": [100., 80., 500., 800.],
        "pred_log_ensemble_mean": [4., 4., 7., 7.],
        "y_log_core_real": [4., 4., 7., 7.],
    })
    result = _risk_at_coverage(frame, np.array([0., 0., 1., 1.]), .5, 900.)
    assert result["automation"] == .5
    assert result["wape"] == .1
    assert np.isnan(result["ser"])


def test_shap_and_ranking_sources_exclude_test_rows():
    root = Path(__file__).resolve().parents[1]
    shap_source = (root / "scripts/phase3_shap.py").read_text(encoding="utf-8")
    ranking_source = (root / "scripts/phase4_selective.py").read_text(encoding="utf-8")
    assert '["train", "validation"]' in shap_source
    assert "resolve_pretest_parquet" in shap_source
    assert 'fold2_dev_2020_cqr_intervals.parquet' in ranking_source
    assert 'conformal["split_4way"] = "validation"' in ranking_source
    assert "width_usd_uncapped" in ranking_source
    assert "width_usd\"" not in ranking_source
