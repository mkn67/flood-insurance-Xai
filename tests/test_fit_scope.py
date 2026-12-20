"""SPEC.md §11 mandatory test: fit scope isolation (Train-only fit, Cal-only conformal)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.phase2_models import S23Preprocessor
from scripts.phase3_cqr import fit_cqr_quantile_models, predict_cqr_quantiles, select_rolling_origin_fold


def test_preprocessor_refuses_non_train_fit():
    df = pd.DataFrame({
        "split_4way": ["train", "validation"],
        "f_num": [1.0, 2.0],
        "f_cat": ["A", "B"],
    })
    pre = S23Preprocessor(("f_num", "f_cat"))
    with pytest.raises(ValueError, match="only fit on train"):
        pre.fit(df)


def test_preprocessor_refuses_test_transform():
    tr = pd.DataFrame({"split_4way": ["train", "train"], "f_num": [1.0, 2.0], "f_cat": ["A", "B"]})
    te = pd.DataFrame({"split_4way": ["test"], "f_num": [3.0], "f_cat": ["C"]})
    pre = S23Preprocessor(("f_num", "f_cat")).fit(tr)
    with pytest.raises(ValueError, match="Forbidden split"):
        pre.transform(te)


def test_cqr_quantile_models_refuse_calibration_or_test_fit():
    df = pd.DataFrame({
        "split_4way": ["calibration", "calibration"],
        "y_log_core_real": [9.0, 10.0],
        "f_num": [1.0, 2.0],
    })
    with pytest.raises(ValueError, match="restricted to rolling-fold Train"):
        fit_cqr_quantile_models(df, ["f_num"], n_estimators=5, num_leaves=2)

    df_test = df.assign(split_4way="test")
    with pytest.raises(ValueError, match="restricted to rolling-fold Train"):
        fit_cqr_quantile_models(df_test, ["f_num"], n_estimators=5, num_leaves=2)


def test_cqr_prediction_rejects_test_split():
    tr = pd.DataFrame({
        "split_4way": ["train"] * 20,
        "y_log_core_real": np.linspace(8.0, 11.0, 20),
        "f_num": np.linspace(0.0, 1.0, 20),
    })
    bundle = fit_cqr_quantile_models(tr, ["f_num"], n_estimators=5, num_leaves=2)
    te = tr.iloc[:2].assign(split_4way="test")
    with pytest.raises(ValueError, match="Test"):
        predict_cqr_quantiles(bundle, te)


def test_rolling_origin_rejects_test_split():
    df = pd.DataFrame({
        "yearOfLoss": [2015, 2018, 2019, 2023],
        "split_4way": ["train", "train", "train", "test"],
    })
    with pytest.raises(ValueError, match="Test"):
        select_rolling_origin_fold(df, 1)
