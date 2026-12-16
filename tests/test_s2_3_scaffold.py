"""Synthetic checks for the S2.3 data boundary."""

from pathlib import Path

import pandas as pd
import pytest
import yaml

import joblib
import numpy as np

from scripts.phase2_models import (read_s2_3_rows, s2_3_feature_names,
                                   _s2_3_train, predict_s2_3_bundle, s2_3_to_usd)


def test_s2_3_allowlists_and_lockbox(tmp_path: Path):
    config = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    m1 = s2_3_feature_names(config, "M1")
    m2 = s2_3_feature_names(config, "M2")
    assert m1 == tuple(config["features"]["openfema_features"])
    assert m2 == (*m1, *config["features"]["svi_features"], *config["features"]["noaa_features"])
    assert len(m1) == 33 and len(m2) == 50

    rows = []
    for index, split in enumerate(("train", "validation", "calibration", "test")):
        row = {name: 1.0 for name in m2}
        row.update(id=index, loss_date=f"202{index}-01-01", split_4way=split,
                   y_log_core_real=1.0, core_net_loss_real_2020=2.0)
        rows.append(row)
    master = tmp_path / "synthetic.parquet"
    pd.DataFrame(rows).to_parquet(master, index=False)
    result = read_s2_3_rows(master, config, "M2")
    assert result["split_4way"].tolist() == ["train", "validation", "calibration"]
    assert "eval_flood_event" not in result.columns
    with pytest.raises(ValueError):
        s2_3_feature_names(config, "M3")


def test_s2_3_fit_reload_and_calibration_isolation(tmp_path: Path):
    config = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    names = s2_3_feature_names(config, "M2")
    records = []
    for split, count in (("train", 36), ("validation", 12), ("calibration", 12)):
        for i in range(count):
            loss = float(10 + i % 9 + (split == "calibration") * 100)
            record = {name: float(i % 7) for name in names}
            record.update(id=len(records), loss_date=f"2020-01-{i % 28 + 1:02d}",
                          split_4way=split, core_net_loss_real_2020=loss,
                          y_log_core_real=np.log1p(loss))
            records.append(record)
    frame = pd.DataFrame(records)
    bundle, predictions = _s2_3_train(frame, config, "M2", candidates=(3,))
    changed = frame.copy()
    changed.loc[changed.split_4way == "calibration", "core_net_loss_real_2020"] = 9999.0
    changed.loc[changed.split_4way == "calibration", "y_log_core_real"] = np.log1p(9999.0)
    bundle2, predictions2 = _s2_3_train(changed, config, "M2", candidates=(3,))
    assert bundle["validation_wape"] == bundle2["validation_wape"]
    np.testing.assert_allclose(predictions["validation"]["pred_m2_usd_2020"],
                               predictions2["validation"]["pred_m2_usd_2020"])
    path = tmp_path / "model.joblib"
    joblib.dump(bundle, path)
    restored = joblib.load(path)
    np.testing.assert_allclose(predict_s2_3_bundle(restored, frame[frame.split_4way == "validation"]),
                               predictions["validation"]["pred_m2_usd_2020"])
    with pytest.raises(ValueError):
        _s2_3_train(frame.assign(split_4way="test"), config, "M2", candidates=(3,))
    with pytest.raises(ValueError):
        predict_s2_3_bundle(restored, frame.assign(split_4way="test"))


def test_s2_3_usd_retransformation():
    np.testing.assert_allclose(s2_3_to_usd(np.log1p([9.0, 19.0])), [9.0, 19.0])
    np.testing.assert_allclose(s2_3_to_usd(np.log([10.0, 20.0]), 1.5), [14.0, 29.0])
