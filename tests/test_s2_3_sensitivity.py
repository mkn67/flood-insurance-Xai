from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import yaml

from scripts.phase2_models import s2_3_feature_names
from scripts.phase2_sensitivity import fit_sensitivity, predict_sensitivity, summarize_sensitivity, _target_and_mask


def synthetic_rows(config, model):
    names = s2_3_feature_names(config, model)
    rows = []
    for split, count in (("train", 36), ("validation", 12)):
        for i in range(count):
            row = {name: float(i % 7) for name in names}
            row.update(id=len(rows), split_4way=split, yearOfLoss=2018 if split == "train" else 2020,
                       loss_date="2020-01-01", total_net_loss_real_2020=float(10 + i % 8),
                       building_damage_ratio=float(i % 5) / 3)
            rows.append(row)
    return pd.DataFrame(rows)


@pytest.mark.parametrize("model", ["M1", "M2"])
@pytest.mark.parametrize("branch", ["icc", "dr"])
def test_sensitivity_targets_reload_and_validation_only(tmp_path: Path, model: str, branch: str):
    config = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    rows = synthetic_rows(config, model)
    bundle, predictions, counts = fit_sensitivity(rows, config, model, branch)
    assert tuple(bundle["features"]) == s2_3_feature_names(config, model)
    assert counts["train_eligible"] == 36 and counts["validation_eligible"] == 12
    assert set(predictions.split_4way) == {"validation"}
    assert np.isfinite(predictions.predicted).all() and (predictions.predicted >= 0).all()
    path = tmp_path / "bundle.joblib"
    joblib.dump(bundle, path)
    restored = joblib.load(path)
    np.testing.assert_allclose(predict_sensitivity(restored, rows[rows.split_4way == "validation"]),
                               predictions.predicted)
    changed = rows.copy()
    changed.loc[changed.split_4way == "validation", bundle["target"]] *= 2
    # Validation targets may select a different candidate, but train-only category vocabulary is unchanged.
    bundle_changed, _, _ = fit_sensitivity(changed, config, model, branch)
    assert bundle_changed["preprocessor"].categories == bundle["preprocessor"].categories
    with pytest.raises(ValueError):
        fit_sensitivity(rows.assign(split_4way="test"), config, model, branch)
    with pytest.raises(ValueError):
        predict_sensitivity(restored, rows.assign(split_4way="test"))


def test_dr_missing_and_gt_one_group_are_separate():
    config = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    rows = synthetic_rows(config, "M1")
    rows.loc[0, "building_damage_ratio"] = np.nan
    target, eligible = _target_and_mask(rows, "dr")
    assert not eligible[0] and eligible[1]
    pred = pd.DataFrame({"building_damage_ratio": [0.5, 1.2], "predicted": [0.4, 1.0],
                         "dr_gt_1": [False, True]})
    summary = summarize_sensitivity(pred, "dr", "M1")
    assert [row["group"] for row in summary] == ["all_eligible", "dr_le_1", "dr_gt_1"]
    assert summary[0]["mae"] == pytest.approx(0.15)
    assert all(row["unit"] == "ratio" and np.isnan(row["wape_ratio"]) for row in summary)


def test_icc_log_retransformation_formula():
    from scripts.phase2_models import s2_3_to_usd
    np.testing.assert_allclose(s2_3_to_usd(np.log1p([9.0, 19.0]), 1.0), [9.0, 19.0])
    np.testing.assert_allclose(s2_3_to_usd(np.log([10.0, 20.0]), 1.5), [14.0, 29.0])


def test_validation_category_does_not_enter_train_preprocessing():
    config = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    rows = synthetic_rows(config, "M1")
    rows["ratedFloodZone"] = "A"
    rows.loc[rows.split_4way.eq("validation"), "ratedFloodZone"] = "UNSEEN"
    bundle, _, _ = fit_sensitivity(rows, config, "M1", "icc")
    assert bundle["preprocessor"].categories["ratedFloodZone"] == ["A"]
