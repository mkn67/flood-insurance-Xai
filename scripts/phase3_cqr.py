"""Pre-Test V2 Mondrian CQR primitives and guarded rolling-origin splits."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import lightgbm as lgb
import numpy as np
import pandas as pd

from scripts.phase2_models import S23Preprocessor


TIERS = ("Dense", "Moderate", "Sparse")
M2_CQR_N_ESTIMATORS = 111
M2_CQR_NUM_LEAVES = 15
M2_CQR_LEARNING_RATE = 0.05
FORBIDDEN_FEATURES = {
    "waterDepth", "buildingDamageAmount", "contentsDamageAmount", "causeOfDamage",
    "floodWaterDuration", "netBuildingPaymentAmount", "netContentsPaymentAmount",
    "netIccPaymentAmount", "amountPaidOnBuilding", "amountPaidOnContents",
    "amountPaidOnIcc", "asOfDate", "floodZoneCurrent",
    "nfipCommunityNumberCurrent", "floodEvent", "eval_flood_event",
}
ROLLING_FOLDS = {
    1: {"train": (2015, 2017), "calibration": (2018, 2018), "dev": (2019, 2019)},
    2: {"train": (2015, 2018), "calibration": (2019, 2019), "dev": (2020, 2020)},
    3: {"train": (2015, 2019), "calibration": (2020, 2020), "dev": (2021, 2022)},
}


def cqr_scores(
    y: Sequence[float], q_low: Sequence[float], q_high: Sequence[float]
) -> np.ndarray:
    """Return SPEC CQR nonconformity scores max(q_low-y, y-q_high)."""
    target = np.asarray(y, dtype=float)
    lower = np.asarray(q_low, dtype=float)
    upper = np.asarray(q_high, dtype=float)
    if target.ndim != 1 or target.shape != lower.shape or target.shape != upper.shape:
        raise ValueError("CQR target and quantile vectors must be aligned one-dimensional arrays")
    if not len(target) or not np.isfinite(target).all() or not np.isfinite(lower).all() or not np.isfinite(upper).all():
        raise ValueError("CQR inputs must be non-empty and finite")
    if (lower > upper).any():
        raise ValueError("Lower quantile predictions cannot exceed upper predictions")
    return np.maximum(lower - target, target - upper)


def conformal_quantile(scores: Sequence[float], alpha: float = 0.10) -> float:
    """Finite-sample split conformal quantile using ceil((n+1)*(1-alpha))."""
    values = np.asarray(scores, dtype=float)
    values = values[np.isfinite(values)]
    if not 0 < alpha < 1 or not len(values):
        raise ValueError("Conformal quantile requires scores and 0 < alpha < 1")
    k = min(len(values), math.ceil((len(values) + 1) * (1.0 - alpha)))
    return float(np.sort(values)[k - 1])


def fit_mondrian_cqr(
    scores: Sequence[float],
    tiers: Sequence[str],
    *,
    alpha: float = 0.10,
    n_min_stratum: int = 200,
    registered_tiers: Sequence[str] = TIERS,
) -> tuple[float, dict[str, dict[str, float | int | bool]]]:
    """Fit per-tier CQR corrections with pooled fallback below n_min_stratum."""
    values = np.asarray(scores, dtype=float)
    tier_values = np.asarray(tiers, dtype=object)
    if values.ndim != 1 or values.shape != tier_values.shape:
        raise ValueError("Calibration scores and tiers must be aligned vectors")
    if not np.isfinite(values).all() or n_min_stratum < 1:
        raise ValueError("Calibration scores must be finite and n_min_stratum positive")
    if not registered_tiers or len(set(registered_tiers)) != len(registered_tiers):
        raise ValueError("Registered tiers must be non-empty and unique")
    unknown = set(tier_values) - set(registered_tiers)
    if unknown:
        raise ValueError(f"Unknown county tier: {sorted(unknown)}")

    pooled = conformal_quantile(values, alpha)
    result: dict[str, dict[str, float | int | bool]] = {}
    for tier in registered_tiers:
        tier_scores = values[tier_values == tier]
        fallback = len(tier_scores) < n_min_stratum
        result[tier] = {
            "quantile": pooled if fallback else conformal_quantile(tier_scores, alpha),
            "n_cal": int(len(tier_scores)),
            "used_fallback": bool(fallback),
        }
    return pooled, result


def apply_cqr_bounds_and_cap(
    q_low_log: Sequence[float],
    q_high_log: Sequence[float],
    correction: Sequence[float] | float,
    total_limit_real_2020: Sequence[float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Expand CQR quantiles, invert log1p, and cap only positive policy limits."""
    lower = np.asarray(q_low_log, dtype=float)
    upper = np.asarray(q_high_log, dtype=float)
    limits = np.asarray(total_limit_real_2020, dtype=float)
    if lower.ndim != 1 or lower.shape != upper.shape or lower.shape != limits.shape:
        raise ValueError("CQR bounds and policy limits must be aligned vectors")
    correction_array = np.broadcast_to(np.asarray(correction, dtype=float), lower.shape)
    if not len(lower) or not np.isfinite(lower).all() or not np.isfinite(upper).all():
        raise ValueError("CQR quantiles must be non-empty and finite")
    if not np.isfinite(correction_array).all() or (lower > upper).any():
        raise ValueError("Invalid CQR correction or reversed base quantiles")

    lower_usd = np.maximum(np.expm1(lower - correction_array), 0.0)
    upper_uncapped = np.maximum(np.expm1(upper + correction_array), 0.0)
    positive_limit = np.isfinite(limits) & (limits > 0.0)
    upper_usd = np.where(positive_limit, np.minimum(upper_uncapped, limits), upper_uncapped)
    upper_usd = np.maximum(upper_usd, lower_usd)
    return lower_usd, upper_usd, upper_uncapped - lower_usd


def select_rolling_origin_fold(
    frame: pd.DataFrame,
    fold: int,
    *,
    expected_rows: Mapping[str, int] | None = None,
) -> dict[str, pd.DataFrame]:
    """Select calendar-year folds and fail if a required partition is incomplete."""
    if fold not in ROLLING_FOLDS:
        raise ValueError(f"Unknown rolling-origin fold: {fold}")
    required = {"yearOfLoss", "split_4way"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Rolling-origin input missing columns: {sorted(required - set(frame.columns))}")
    if frame.empty or frame["yearOfLoss"].isna().any():
        raise ValueError("Rolling-origin input must be non-empty with complete loss years")
    if not set(frame["split_4way"].dropna()).issubset({"train", "validation", "calibration"}):
        raise ValueError("Rolling-origin input includes Test, unknown, or null split values")

    spec = ROLLING_FOLDS[fold]
    selected = {
        name: frame.loc[frame.yearOfLoss.between(*year_range)].copy()
        for name, year_range in spec.items()
    }
    for name, part in selected.items():
        if part.empty:
            raise ValueError(f"Rolling-origin fold {fold} has empty {name} data")
        if expected_rows is not None and name in expected_rows and len(part) != expected_rows[name]:
            raise ValueError(
                f"Rolling-origin fold {fold} {name} is incomplete: "
                f"expected {expected_rows[name]}, received {len(part)}"
            )
    return selected


def fit_cqr_quantile_models(
    train: pd.DataFrame,
    features: Sequence[str],
    *,
    seed: int = 42,
    n_estimators: int = M2_CQR_N_ESTIMATORS,
    num_leaves: int = M2_CQR_NUM_LEAVES,
) -> dict:
    """Fit q05/q95 base models using only the supplied rolling-fold Train rows."""
    if train.empty or not features:
        raise ValueError("CQR training requires non-empty Train data and features")
    if "split_4way" not in train or set(train.split_4way.dropna()) != {"train"}:
        raise ValueError("CQR model fitting is restricted to rolling-fold Train rows")
    if "y_log_core_real" not in train:
        raise ValueError("CQR training requires y_log_core_real")
    forbidden = [
        feature for feature in features
        if feature in FORBIDDEN_FEATURES
        or feature.startswith("amountPaidOn")
        or feature.startswith("nonPaymentReason")
        or feature.lower().startswith("cpi")
    ]
    if forbidden:
        raise ValueError(f"CQR feature list contains forbidden post-loss inputs: {forbidden}")
    if n_estimators < 1 or num_leaves < 2:
        raise ValueError("Invalid quantile model configuration")
    y = pd.to_numeric(train.y_log_core_real, errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(y).all():
        raise ValueError("CQR Train target must be finite")

    preprocessor = S23Preprocessor(list(features)).fit(train)
    x_train = preprocessor.transform(train)
    models = {}
    for name, quantile in (("q05", 0.05), ("q95", 0.95)):
        model = lgb.LGBMRegressor(
            objective="quantile",
            alpha=quantile,
            n_estimators=n_estimators,
            learning_rate=M2_CQR_LEARNING_RATE,
            num_leaves=num_leaves,
            random_state=seed,
            deterministic=True,
            n_jobs=1,
            verbosity=-1,
        )
        model.fit(x_train, y, categorical_feature=list(preprocessor.categories))
        models[name] = model
    return {
        "models": models,
        "preprocessor": preprocessor,
        "features": tuple(features),
        "seed": seed,
        "n_estimators": n_estimators,
        "num_leaves": num_leaves,
        "quantiles": {"q05": 0.05, "q95": 0.95},
        "fit_scope": "rolling_fold_train_only",
    }


def predict_cqr_quantiles(
    bundle: Mapping,
    rows: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray]:
    """Predict frozen CQR base quantiles without fitting on Calibration/Dev rows."""
    if rows.empty:
        raise ValueError("CQR prediction input cannot be empty")
    if "split_4way" in rows and not set(rows.split_4way.dropna()).issubset(
        {"train", "validation", "calibration"}
    ):
        raise ValueError("CQR prediction input contains Test or unknown split labels")
    x = bundle["preprocessor"].transform(rows)
    low = np.asarray(bundle["models"]["q05"].predict(x), dtype=float)
    high = np.asarray(bundle["models"]["q95"].predict(x), dtype=float)
    return np.minimum(low, high), np.maximum(low, high)
