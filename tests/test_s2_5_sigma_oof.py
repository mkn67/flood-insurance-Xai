from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import yaml

from scripts.phase2_models import s2_3_feature_names
from scripts.phase2_sigma_oof import make_oof, fit_sigma, predict_sigma, FLOOR_LOG


def test_oof_years_scale_and_reload(tmp_path: Path):
    cfg = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    features = s2_3_feature_names(cfg, "M2")
    records = []
    for year in range(2015, 2020):
        for i in range(12):
            row = {name: float(i % 4) for name in features}
            row.update(id=len(records), split_4way="train", yearOfLoss=year,
                       y_log_core_real=np.log1p(10 + i + year - 2015))
            records.append(row)
    rows = pd.DataFrame(records)
    oof = make_oof(rows, features, 42, 3, 5)
    assert len(oof) == 48 and set(oof.yearOfLoss) == {2016, 2017, 2018, 2019}
    assert (oof.fold_train_end_year == oof.yearOfLoss - 1).all()
    np.testing.assert_allclose(oof.abs_log_residual_oof,
                               np.abs(oof.y_log_core_real - oof.pred_log_oof))
    bundle = fit_sigma(rows, oof, features, 42, 3, 5)
    sigma, floored = predict_sigma(bundle, rows.iloc[:5])
    assert np.isfinite(sigma).all() and (sigma >= FLOOR_LOG).all()
    assert floored.dtype == bool
    path = tmp_path / "sigma.joblib"
    joblib.dump(bundle, path)
    np.testing.assert_allclose(predict_sigma(joblib.load(path), rows.iloc[:5])[0], sigma)
    with pytest.raises(ValueError):
        make_oof(rows.assign(split_4way="test"), features, 42, 3, 5)


def test_fold_preprocessing_does_not_learn_holdout(monkeypatch):
    cfg = yaml.safe_load(Path("configs/config.yaml").read_text(encoding="utf-8"))
    features = s2_3_feature_names(cfg, "M2")
    categorical = features[0]
    rows = []
    for year in range(2015, 2020):
        for i in range(8):
            row = {name: float(i) for name in features}
            row[categorical] = f"only_{year}"
            row.update(id=len(rows), split_4way="train", yearOfLoss=year,
                       y_log_core_real=np.log1p(10 + i))
            rows.append(row)
    frame = pd.DataFrame(rows)
    seen = []
    from scripts.phase2_sigma_oof import S23Preprocessor
    original = S23Preprocessor.fit
    def checked(self, history):
        seen.append((int(history.yearOfLoss.max()), set(history[categorical])))
        return original(self, history)
    monkeypatch.setattr(S23Preprocessor, "fit", checked)
    make_oof(frame, features, 42, 3, 3)
    assert [year for year, _ in seen] == [2015, 2016, 2017, 2018]
    assert all(f"only_{year + 1}" not in levels for year, levels in seen)
