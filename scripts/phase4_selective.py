"""Pre-Test S4.1 reliability ranking. This module never reads the Test split."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata


ROOT = Path(__file__).resolve().parents[1]
CONFORMAL = ROOT / "output/phase3_conformal_shap/predictions/fold2_dev_2020_cqr_intervals.parquet"
SHAP_ROWS = ROOT / "output/phase3_conformal_shap/predictions/s3_3_shap_validation_by_claim.parquet"
RQ2_DECISION = ROOT / "output/phase3_conformal_shap/tables/s3_4_rq2_decision.json"
OUT = ROOT / "output/phase4_selective/tables"


def _percentile_risk(values: np.ndarray) -> np.ndarray:
    return (rankdata(values, method="average") - 1.0) / max(len(values) - 1, 1)


def build_s4_1_validation_ranking() -> dict:
    """Build only on Validation; score uses causal Fold 2 V2 CQR uncapped width and prelocked RQ2 w."""
    conformal = pd.read_parquet(CONFORMAL)
    if set(conformal.method) != {"V2"} or set(conformal.yearOfLoss) != {2020}:
        raise ValueError("S4.1 requires causal Fold 2 Dev (2020) V2 Mondrian CQR intervals")
    conformal = conformal[["id", "width_usd_uncapped"]].copy()
    conformal["split_4way"] = "validation"
    if not conformal.id.is_unique:
        raise ValueError("S4.1 can only consume unique Validation intervals")
    shap = pd.read_parquet(SHAP_ROWS, columns=["id", "split_4way", "shap_model_local_cosine_instability"])
    if set(shap.split_4way) != {"validation"} or not shap.id.is_unique:
        raise ValueError("S4.1 can only consume unique Validation SHAP rows")
    decision = json.loads(RQ2_DECISION.read_text(encoding="utf-8"))
    w = float(decision["locked_w_for_s4_1"])
    retain = bool(decision["retain_shap_in_routing"])
    if not retain and w != 0.0:
        raise ValueError("SHAP cannot enter routing unless RQ2 is positive")

    frame = conformal.merge(shap, on=["id", "split_4way"], validate="one_to_one")
    width_risk = _percentile_risk(frame.width_usd_uncapped.to_numpy(float))
    shap_risk = _percentile_risk(frame.shap_model_local_cosine_instability.to_numpy(float))
    frame["width_risk_percentile"] = width_risk
    frame["shap_risk_percentile"] = shap_risk
    frame["shap_weight"] = w
    frame["reliability_risk_score"] = width_risk + (w * shap_risk if retain else 0.0)
    frame["reliability_rank"] = rankdata(frame.reliability_risk_score, method="ordinal")

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "s4_1_validation_ranking.parquet"
    metadata_path = OUT / "s4_1_locked_ranking_config.json"
    frame.to_parquet(output, index=False)
    metadata = {
        "task": "S4.1", "split": "validation", "test_accessed": False,
        "primary_width": "absolute USD 2020 uncapped Upper-Lower",
        "score_direction": "higher risk score is lower reliability; accept lowest scores",
        "tie_break": "average percentile rank; deterministic rank by score then input order for ordinal output",
        "missing_values": "fail closed; no row drops allowed",
        "retain_shap": retain, "shap_weight": w,
        "pretest_validation_ranking_only": True,
        "rq1_rolling_origin_complete": (ROOT / "output/phase3_conformal_shap/tables/rolling_origin_metadata.json").is_file(),
        "registered_cqr_baseline_available": bool(decision.get("registered_cqr_baseline_available", False)),
        "cqr_baseline_source": str(CONFORMAL.relative_to(ROOT).as_posix()),
        "test_release_ready": bool(decision.get("test_release_ready", False)),
        "rq2_decision_path": str(RQ2_DECISION.relative_to(ROOT)),
        "score_formula": "percentile_rank(width_usd_uncapped) + w*percentile_rank(shap_model_instability)" if retain
                         else "percentile_rank(width_usd_uncapped)",
        "test_unlock": False,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
    return {"rows": len(frame), "retain_shap": retain, "w": w,
            "ranking_path": str(output), "metadata_path": str(metadata_path)}


if __name__ == "__main__":
    print(build_s4_1_validation_ranking())
