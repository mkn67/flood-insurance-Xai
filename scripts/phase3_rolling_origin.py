"""Phase 3: Causal 3-Fold Rolling-Origin Conformal (V0-V4, registered V2 Mondrian CQR).

Strictly reads the physically Test-free `flood_master_pretest.parquet` (footer-verified).
Implements SPEC.md v5.2:
  - Section 3: 3-fold rolling-origin (2015-17/2018/2019, 2015-18/2019/2020, 2015-19/2020/2021-22)
  - Section 4 & 5: Uncertainty ladder V0 Pooled Split, V1 Mondrian Split, V2 Mondrian CQR,
    V3 Mondrian Time-Weighted (on CQR scores), V4 Mondrian Delayed-Feedback ACI (on CQR scores,
    180-day maturity queue, daily batch update so gamma=0 matches V2 identically).
  - Section 8: County-cluster bootstrap CI for primary contrast (V4 vs V0 at Sparse)
    and Holm correction for secondary contrasts.
  - Section 11: Final pre-Test Conformal fit on Train+Calibration (82,094 rows) plus
    drop-Hurricane-Ian Calibration sensitivity.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import yaml

from scripts.phase2_models import S23Preprocessor, _sql_literal, resolve_project_root, s2_3_feature_names, s2_3_to_usd
from scripts.phase3_cqr import (
    M2_CQR_LEARNING_RATE,
    M2_CQR_N_ESTIMATORS,
    M2_CQR_NUM_LEAVES,
    ROLLING_FOLDS,
    TIERS,
    apply_cqr_bounds_and_cap,
    conformal_quantile,
    cqr_scores,
    fit_mondrian_cqr,
)
from scripts.phase3_conformal_adaptive import (
    county_cluster_difference_bootstrap,
    update_aci_alpha,
    weighted_conformal_quantile,
)
from scripts.pretest_parquet import resolve_pretest_parquet


HALF_LIFE_GRID = (90.0, 180.0, 365.0, 730.0)
GAMMA_GRID = (0.0, 0.005, 0.01, 0.02, 0.05)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _fit_fold_tiers(train: pd.DataFrame) -> dict[str, str]:
    sub = train.loc[train["county_fips"].notna() & train["svi_e_hu"].notna() & (train["svi_e_hu"] > 0)]
    grouped = sub.groupby("county_fips", as_index=False).agg(
        n_claims=("id", "count"),
        hu=("svi_e_hu", "max"),
    )
    grouped["density"] = grouped["n_claims"] / grouped["hu"]
    p50 = float(grouped["density"].quantile(0.50))
    p95 = float(grouped["density"].quantile(0.95))
    tier_map: dict[str, str] = {}
    for _, row in grouped.iterrows():
        d = float(row["density"])
        if d >= p95:
            tier_map[str(row["county_fips"])] = "Dense"
        elif d >= p50:
            tier_map[str(row["county_fips"])] = "Moderate"
        else:
            tier_map[str(row["county_fips"])] = "Sparse"
    return tier_map


def _assign_tiers(df: pd.DataFrame, tier_map: dict[str, str]) -> np.ndarray:
    return df["county_fips"].astype(str).map(tier_map).fillna("Sparse").to_numpy(dtype=object)


def _fit_fold_lgbm(
    train: pd.DataFrame,
    features: tuple[str, ...],
    *,
    objective: str = "regression",
    alpha_q: float | None = None,
    seed: int = 42,
    n_estimators: int = M2_CQR_N_ESTIMATORS,
    num_leaves: int = M2_CQR_NUM_LEAVES,
) -> tuple[S23Preprocessor, lgb.LGBMRegressor]:
    # S23Preprocessor requires split_4way == {'train'} strictly during fit.
    train_fit = train.assign(split_4way="train")
    pre = S23Preprocessor(features).fit(train_fit)
    x_tr = pre.transform(train_fit)
    y_tr = train["y_log_core_real"].to_numpy(dtype=float)
    kwargs: dict[str, Any] = dict(
        objective=objective,
        n_estimators=n_estimators,
        learning_rate=M2_CQR_LEARNING_RATE,
        num_leaves=num_leaves,
        random_state=seed,
        deterministic=True,
        n_jobs=1,
        verbosity=-1,
    )
    if alpha_q is not None:
        kwargs["alpha"] = alpha_q
    model = lgb.LGBMRegressor(**kwargs)
    model.fit(x_tr, y_tr, categorical_feature=list(pre.categories))
    return pre, model


def run_cqr_aci_delayed(
    *,
    cal_scores: np.ndarray,
    cal_tiers: np.ndarray,
    dev_df: pd.DataFrame,
    dev_q05: np.ndarray,
    dev_q95: np.ndarray,
    dev_tiers: np.ndarray,
    alpha: float = 0.10,
    n_min_stratum: int = 200,
    maturity_days: int = 180,
    gamma: float = 0.01,
    alpha_min: float = 0.01,
    alpha_max: float = 0.30,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Delayed-feedback ACI on CQR scores with fixed calibration pool.

    When gamma == 0.0, alpha_by_tier remains identically equal to alpha, so every
    interval matches V2 Mondrian CQR to machine precision (SPEC.md §11).
    """
    n = len(dev_df)
    order = np.lexsort((dev_df["id"].astype(str).to_numpy(), pd.to_datetime(dev_df["loss_date"]).to_numpy(dtype="datetime64[D]")))
    loss_dates = pd.to_datetime(dev_df["loss_date"]).to_numpy(dtype="datetime64[D]")[order]
    matured_dates = loss_dates + np.timedelta64(maturity_days, "D")
    y_usd = dev_df["core_net_loss_real_2020"].to_numpy(dtype=float)[order]
    limits = dev_df["total_limit_real_2020"].to_numpy(dtype=float)[order]
    q05_ord = dev_q05[order]
    q95_ord = dev_q95[order]
    tiers_ord = dev_tiers[order]

    # Pre-sort calibration pools per tier for fast repeated conformal quantile lookups.
    sorted_pooled = np.sort(cal_scores[np.isfinite(cal_scores)])
    sorted_by_tier: dict[str, np.ndarray] = {}
    fallback_by_tier: dict[str, bool] = {}
    for tier in TIERS:
        s_t = cal_scores[(cal_tiers == tier) & np.isfinite(cal_scores)]
        if len(s_t) < n_min_stratum:
            sorted_by_tier[tier] = sorted_pooled
            fallback_by_tier[tier] = True
        else:
            sorted_by_tier[tier] = np.sort(s_t)
            fallback_by_tier[tier] = False

    def _fast_q(sorted_arr: np.ndarray, a: float) -> float:
        m = len(sorted_arr)
        k = min(m, max(1, math.ceil((m + 1) * (1.0 - a))))
        return float(sorted_arr[k - 1])

    alpha_by_tier = {tier: alpha for tier in TIERS}
    corr_ord = np.empty(n, dtype=float)
    cov_ord = np.zeros(n, dtype=bool)
    alpha_used_ord = np.empty(n, dtype=float)
    matured_ptr = 0

    unique_dates, starts, counts = np.unique(loss_dates, return_index=True, return_counts=True)
    for t, start, count in zip(unique_dates, starts, counts):
        batch_errs: dict[str, list[float]] = {tier: [] for tier in TIERS}
        while matured_ptr < start and matured_dates[matured_ptr] <= t:
            j = matured_ptr
            tj = tiers_ord[j] if tiers_ord[j] in TIERS else "Sparse"
            batch_errs[tj].append(float(not cov_ord[j]))
            matured_ptr += 1
        if gamma > 0.0:
            for tj, errs in batch_errs.items():
                if errs:
                    alpha_by_tier[tj] = update_aci_alpha(
                        alpha_by_tier[tj],
                        float(np.mean(errs)),
                        alpha=alpha,
                        gamma=gamma,
                        alpha_min=alpha_min,
                        alpha_max=alpha_max,
                    )
        end = start + count
        day_tiers = tiers_ord[start:end]
        for ti in TIERS:
            idx = np.arange(start, end)[day_tiers == ti]
            if not len(idx):
                continue
            a_t = alpha_by_tier[ti]
            q_t = _fast_q(sorted_by_tier[ti], a_t)
            corr_ord[idx] = q_t
            alpha_used_ord[idx] = a_t
            lo, hi, _ = apply_cqr_bounds_and_cap(q05_ord[idx], q95_ord[idx], q_t, limits[idx])
            cov_ord[idx] = (y_usd[idx] >= lo) & (y_usd[idx] <= hi)

    lo_ord, hi_ord, w_uncap_ord = apply_cqr_bounds_and_cap(q05_ord, q95_ord, corr_ord, limits)
    # Restore original row order of dev_df
    inv = np.empty(n, dtype=int)
    inv[order] = np.arange(n)
    return lo_ord[inv], hi_ord[inv], w_uncap_ord[inv], cov_ord[inv], alpha_used_ord[inv]


def _holm_adjust(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = np.argsort(pvals)
    adjusted = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, val)
        adjusted[idx] = running_max
    return adjusted.tolist()


def _bootstrap_two_sided_p(diff_series: np.ndarray, county_fips: np.ndarray, n_boot: int = 500, seed: int = 42) -> tuple[float, float, float, float]:
    df_tmp = pd.DataFrame({"county_fips": county_fips, "difference": diff_series})
    res = county_cluster_difference_bootstrap(df_tmp, "difference", n_boot=n_boot, seed=seed)
    # Approximate centered bootstrap p-value from normal SE of cluster bootstrap
    grouped = df_tmp.groupby("county_fips", sort=True)["difference"].agg(["sum", "count"])
    sums, counts = grouped["sum"].to_numpy(float), grouped["count"].to_numpy(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(sums), size=(n_boot, len(sums)))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    se = float(np.std(boot, ddof=1))
    if se <= 0 or not np.isfinite(se):
        p = 1.0 if res["difference"] == 0 else 0.0
    else:
        z = abs(res["difference"]) / se
        p = float(math.erfc(z / math.sqrt(2.0)))
    return res["difference"], res["ci_low"], res["ci_high"], p


def _cell_deviation(df: pd.DataFrame, nominal: float = 0.90) -> float:
    cell_cov = df.groupby(["yearOfLoss", "county_tier"])["covered"].mean()
    return float(np.mean(np.abs(cell_cov - nominal)))


def _eval_frame(
    dev_df: pd.DataFrame,
    dev_tiers: np.ndarray,
    method: str,
    fold: int,
    lo: np.ndarray,
    hi: np.ndarray,
    w_uncapped: np.ndarray,
    used_fallback: np.ndarray | bool,
    pred_usd: np.ndarray,
    *,
    hyperparam: str = "",
) -> pd.DataFrame:
    y_usd = dev_df["core_net_loss_real_2020"].to_numpy(dtype=float)
    cov = (y_usd >= lo) & (y_usd <= hi)
    fb_arr = np.full(len(dev_df), bool(used_fallback), dtype=bool) if np.isscalar(used_fallback) else np.asarray(used_fallback, dtype=bool)
    return pd.DataFrame(
        {
            "id": dev_df["id"].to_numpy(),
            "fold": fold,
            "yearOfLoss": dev_df["yearOfLoss"].to_numpy(),
            "loss_date": dev_df["loss_date"].to_numpy(),
            "county_fips": dev_df["county_fips"].to_numpy(),
            "county_tier": dev_tiers,
            "method": method,
            "hyperparam": hyperparam,
            "core_net_loss_real_2020": y_usd,
            "pred_usd_2020": pred_usd,
            "lower_usd": lo,
            "upper_usd": hi,
            "width_usd": hi - lo,
            "width_usd_uncapped": w_uncapped,
            "covered": cov,
            "used_fallback": fb_arr,
            "evaluation_role": "rolling_origin_dev",
        }
    )


def run_rolling_origin(project_root: Path | None = None, *, n_boot: int = 500) -> dict[str, Any]:
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    pretest_path = resolve_pretest_parquet(root, config)
    features = s2_3_feature_names(config, "M2")
    alpha = 1.0 - float(config["project"]["nominal_coverage"])
    nominal = float(config["project"]["nominal_coverage"])
    n_min = int(config["project"]["n_min_stratum"])
    maturity_days = int(config["project"]["maturity_days"])
    seed = int(config["project"]["seed"])

    cols = list(
        dict.fromkeys(
            [
                "id",
                "loss_date",
                "yearOfLoss",
                "split_4way",
                "county_fips",
                "eval_flood_event",
                "svi_e_hu",
                "svi_rpl_themes",
                "y_log_core_real",
                "core_net_loss_real_2020",
                "total_limit_real_2020",
                *features,
            ]
        )
    )
    select_sql = ", ".join('"' + c.replace('"', '""') + '"' for c in cols)
    with duckdb.connect() as con:
        all_df = con.execute(
            f"SELECT {select_sql} FROM read_parquet({_sql_literal(pretest_path.as_posix())}) "
            "WHERE split_4way IN ('train', 'validation', 'calibration') "
            "ORDER BY loss_date, id"
        ).fetchdf()

    expected_splits = {k: int(config["temporal_split"][k]["expected_rows"]) for k in ("train", "validation", "calibration")}
    actual_splits = all_df["split_4way"].value_counts().to_dict()
    if actual_splits != expected_splits:
        raise ValueError(f"Pre-Test split counts mismatch: {actual_splits} != {expected_splits}")

    fold_cache: dict[int, dict[str, Any]] = {}
    static_frames: list[pd.DataFrame] = []
    v3_grid_records: list[dict[str, Any]] = []
    v4_grid_records: list[dict[str, Any]] = []
    v3_grid_frames: dict[float, list[pd.DataFrame]] = {h: [] for h in HALF_LIFE_GRID}
    v4_grid_frames: dict[float, list[pd.DataFrame]] = {g: [] for g in GAMMA_GRID}

    for fold, spec in ROLLING_FOLDS.items():
        tr = all_df.loc[all_df.yearOfLoss.between(*spec["train"])].copy().reset_index(drop=True)
        cal = all_df.loc[all_df.yearOfLoss.between(*spec["calibration"])].copy().reset_index(drop=True)
        dev = all_df.loc[all_df.yearOfLoss.between(*spec["dev"])].copy().reset_index(drop=True)
        assert tr.yearOfLoss.max() < cal.yearOfLoss.min()
        assert cal.yearOfLoss.max() < dev.yearOfLoss.min()

        tier_map = _fit_fold_tiers(tr)
        cal_tiers = _assign_tiers(cal, tier_map)
        dev_tiers = _assign_tiers(dev, tier_map)

        # Fit point model + q05/q95 CQR quantile models strictly on fold Train.
        pre_pt, m_pt = _fit_fold_lgbm(tr, features, objective="regression", seed=seed)
        pre_q05, m_q05 = _fit_fold_lgbm(tr, features, objective="quantile", alpha_q=0.05, seed=seed)
        pre_q95, m_q95 = _fit_fold_lgbm(tr, features, objective="quantile", alpha_q=0.95, seed=seed)

        cal_safe = cal.assign(split_4way="calibration")
        dev_safe = dev.assign(split_4way="validation")
        cal_pred_log = m_pt.predict(pre_pt.transform(cal_safe))
        dev_pred_log = m_pt.predict(pre_pt.transform(dev_safe))
        dev_pred_usd = s2_3_to_usd(dev_pred_log, 1.0)

        cal_q05 = np.minimum(m_q05.predict(pre_q05.transform(cal_safe)), m_q95.predict(pre_q95.transform(cal_safe)))
        cal_q95 = np.maximum(m_q05.predict(pre_q05.transform(cal_safe)), m_q95.predict(pre_q95.transform(cal_safe)))
        dev_q05 = np.minimum(m_q05.predict(pre_q05.transform(dev_safe)), m_q95.predict(pre_q95.transform(dev_safe)))
        dev_q95 = np.maximum(m_q05.predict(pre_q05.transform(dev_safe)), m_q95.predict(pre_q95.transform(dev_safe)))

        # --- V0 Pooled Split & V1 Mondrian Split (absolute log residual) ---
        cal_abs = np.abs(cal["y_log_core_real"].to_numpy(float) - cal_pred_log)
        q_v0, v1_info = fit_mondrian_cqr(cal_abs, cal_tiers, alpha=alpha, n_min_stratum=n_min)
        dev_lim = dev["total_limit_real_2020"].to_numpy(float)

        lo0, hi0, wu0 = apply_cqr_bounds_and_cap(dev_pred_log, dev_pred_log, q_v0, dev_lim)
        static_frames.append(_eval_frame(dev, dev_tiers, "V0", fold, lo0, hi0, wu0, False, dev_pred_usd))

        q_v1_arr = np.array([v1_info[t]["quantile"] for t in dev_tiers], dtype=float)
        fb_v1_arr = np.array([v1_info[t]["used_fallback"] for t in dev_tiers], dtype=bool)
        lo1, hi1, wu1 = apply_cqr_bounds_and_cap(dev_pred_log, dev_pred_log, q_v1_arr, dev_lim)
        static_frames.append(_eval_frame(dev, dev_tiers, "V1", fold, lo1, hi1, wu1, fb_v1_arr, dev_pred_usd))

        # --- V2 Mondrian CQR ---
        s_cal_cqr = cqr_scores(cal["y_log_core_real"].to_numpy(float), cal_q05, cal_q95)
        q_v2_pooled, v2_info = fit_mondrian_cqr(s_cal_cqr, cal_tiers, alpha=alpha, n_min_stratum=n_min)
        q_v2_arr = np.array([v2_info[t]["quantile"] for t in dev_tiers], dtype=float)
        fb_v2_arr = np.array([v2_info[t]["used_fallback"] for t in dev_tiers], dtype=bool)
        lo2, hi2, wu2 = apply_cqr_bounds_and_cap(dev_q05, dev_q95, q_v2_arr, dev_lim)
        f_v2 = _eval_frame(dev, dev_tiers, "V2", fold, lo2, hi2, wu2, fb_v2_arr, dev_pred_usd)
        static_frames.append(f_v2)

        # Save fold 2 & 3 causal V2 CQR artifacts for S3.4 / S4.1 / S4.2
        fold_cache[fold] = {
            "f_v2": f_v2,
            "v2_info": v2_info,
            "v1_info": v1_info,
            "q_v0": q_v0,
            "q_v2_pooled": q_v2_pooled,
            "tier_map": tier_map,
            "n_train": len(tr),
            "n_cal": len(cal),
            "n_dev": len(dev),
        }

        # --- V3 Mondrian Time-Weighted (grid over half_life_days) on CQR scores ---
        cal_dates = pd.to_datetime(cal["loss_date"]).to_numpy(dtype="datetime64[D]")
        ref_date = pd.to_datetime(dev["loss_date"]).min().to_datetime64().astype("datetime64[D]")
        for hl in HALF_LIFE_GRID:
            lam = math.log(2.0) / hl
            w_all = np.exp(-lam * np.maximum(0.0, (ref_date - cal_dates).astype(float)))
            q_pool_w = weighted_conformal_quantile(s_cal_cqr, w_all, alpha=alpha)
            q_v3_tier = {}
            fb_v3_tier = {}
            for tier in TIERS:
                m_t = cal_tiers == tier
                if m_t.sum() < n_min:
                    q_v3_tier[tier] = q_pool_w
                    fb_v3_tier[tier] = True
                else:
                    q_v3_tier[tier] = weighted_conformal_quantile(s_cal_cqr[m_t], w_all[m_t], alpha=alpha)
                    fb_v3_tier[tier] = False
            q_v3_arr = np.array([q_v3_tier[t] for t in dev_tiers], dtype=float)
            fb_v3_arr = np.array([fb_v3_tier[t] for t in dev_tiers], dtype=bool)
            lo3, hi3, wu3 = apply_cqr_bounds_and_cap(dev_q05, dev_q95, q_v3_arr, dev_lim)
            f_v3 = _eval_frame(dev, dev_tiers, "V3", fold, lo3, hi3, wu3, fb_v3_arr, dev_pred_usd, hyperparam=f"hl={hl}")
            v3_grid_frames[hl].append(f_v3)
            v3_grid_records.append(
                {
                    "fold": fold,
                    "half_life_days": hl,
                    "mean_abs_cell_dev": _cell_deviation(f_v3, nominal),
                    "overall_coverage": float(f_v3["covered"].mean()),
                    "mean_width_usd": float(f_v3["width_usd"].mean()),
                }
            )

        # --- V4 Mondrian Delayed-Feedback ACI (grid over gamma) on CQR scores ---
        for g in GAMMA_GRID:
            lo4, hi4, wu4, cov4, _ = run_cqr_aci_delayed(
                cal_scores=s_cal_cqr,
                cal_tiers=cal_tiers,
                dev_df=dev,
                dev_q05=dev_q05,
                dev_q95=dev_q95,
                dev_tiers=dev_tiers,
                alpha=alpha,
                n_min_stratum=n_min,
                maturity_days=maturity_days,
                gamma=g,
            )
            f_v4 = _eval_frame(dev, dev_tiers, "V4", fold, lo4, hi4, wu4, fb_v2_arr, dev_pred_usd, hyperparam=f"gamma={g}")
            if g == 0.0:
                # SPEC §11 sanity assertion: ACI gamma=0 must match V2 identically.
                if not np.allclose(lo4, lo2, rtol=0, atol=1e-10) or not np.allclose(hi4, hi2, rtol=0, atol=1e-10):
                    raise AssertionError(f"Fold {fold}: ACI(gamma=0) does not match V2 CQR!")
            v4_grid_frames[g].append(f_v4)
            v4_grid_records.append(
                {
                    "fold": fold,
                    "gamma": g,
                    "mean_abs_cell_dev": _cell_deviation(f_v4, nominal),
                    "overall_coverage": float(f_v4["covered"].mean()),
                    "mean_width_usd": float(f_v4["width_usd"].mean()),
                }
            )

    # Select best V3 half_life_days and best V4 gamma by 3-fold mean abs (year, tier) coverage deviation.
    v3_grid_df = pd.DataFrame(v3_grid_records)
    v4_grid_df = pd.DataFrame(v4_grid_records)
    best_hl = float(
        v3_grid_df.groupby("half_life_days")["mean_abs_cell_dev"].mean().sort_values().index[0]
    )
    best_gamma = float(
        v4_grid_df.groupby("gamma")["mean_abs_cell_dev"].mean().sort_values().index[0]
    )

    all_dev = pd.concat(
        [*static_frames, *v3_grid_frames[best_hl], *v4_grid_frames[best_gamma]],
        ignore_index=True,
    )

    # Summary by (method, county_tier) and (year, county_tier)
    cell_rows = []
    for (method, yr, tier), part in all_dev.groupby(["method", "yearOfLoss", "county_tier"], sort=True):
        cell_rows.append(
            {
                "method": method,
                "yearOfLoss": int(yr),
                "county_tier": tier,
                "n": int(len(part)),
                "coverage": float(part["covered"].mean()),
                "gap_vs_90": float(part["covered"].mean() - nominal),
                "abs_gap_vs_90": float(abs(part["covered"].mean() - nominal)),
                "mean_width_usd": float(part["width_usd"].mean()),
                "median_width_usd": float(part["width_usd"].median()),
                "fallback_rate": float(part["used_fallback"].mean()),
            }
        )
    cell_df = pd.DataFrame(cell_rows)

    ladder_rows = []
    for method, part in all_dev.groupby("method", sort=True):
        cell_m = cell_df.loc[cell_df.method.eq(method)]
        sparse_m = part.loc[part.county_tier.eq("Sparse")]
        ladder_rows.append(
            {
                "method": method,
                "n_dev_total": int(len(part)),
                "overall_coverage": float(part["covered"].mean()),
                "sparse_coverage": float(sparse_m["covered"].mean()),
                "mean_abs_cell_dev_year_tier": float(cell_m["abs_gap_vs_90"].mean()),
                "mean_width_usd": float(part["width_usd"].mean()),
                "median_width_usd": float(part["width_usd"].median()),
                "fallback_rate": float(part["used_fallback"].mean()),
                "hyperparam": (
                    f"half_life={best_hl}d" if method == "V3"
                    else f"gamma={best_gamma}" if method == "V4"
                    else "none"
                ),
            }
        )
    ladder_df = pd.DataFrame(ladder_rows)

    # Primary & secondary paired county-cluster bootstrap contrasts at Sparse (SPEC §2 & §8)
    sparse_piv = all_dev.loc[all_dev.county_tier.eq("Sparse")].pivot(
        index=["fold", "id", "county_fips"], columns="method", values="covered"
    ).dropna().reset_index()
    contrast_records = []
    primary_diff, p_lo, p_hi, p_p = _bootstrap_two_sided_p(
        (sparse_piv["V4"].astype(float) - sparse_piv["V0"].astype(float)).to_numpy(),
        sparse_piv["county_fips"].to_numpy(),
        n_boot=n_boot,
        seed=seed,
    )
    contrast_records.append(
        {
            "contrast": "V4 - V0",
            "tier": "Sparse",
            "role": "primary_preregistered",
            "n_rows": int(len(sparse_piv)),
            "n_counties": int(sparse_piv["county_fips"].nunique()),
            "difference": primary_diff,
            "ci_low": p_lo,
            "ci_high": p_hi,
            "p_value_raw": p_p,
            "p_value_holm": p_p,
        }
    )
    sec_pvals = []
    sec_rows = []
    for m_comp in ("V1", "V2", "V3"):
        d, clo, chi, pv = _bootstrap_two_sided_p(
            (sparse_piv[m_comp].astype(float) - sparse_piv["V0"].astype(float)).to_numpy(),
            sparse_piv["county_fips"].to_numpy(),
            n_boot=n_boot,
            seed=seed,
        )
        sec_pvals.append(pv)
        sec_rows.append(
            {
                "contrast": f"{m_comp} - V0",
                "tier": "Sparse",
                "role": "secondary_holm_adjusted",
                "n_rows": int(len(sparse_piv)),
                "n_counties": int(sparse_piv["county_fips"].nunique()),
                "difference": d,
                "ci_low": clo,
                "ci_high": chi,
                "p_value_raw": pv,
            }
        )
    for row, adj in zip(sec_rows, _holm_adjust(sec_pvals)):
        row["p_value_holm"] = adj
        contrast_records.append(row)
    contrasts_df = pd.DataFrame(contrast_records)

    # --- Final Pre-Test Conformal Fit on Full Train (2015-2019) + Full Calibration (2021-2022) ---
    full_tr = all_df.loc[all_df.split_4way.eq("train")].copy().reset_index(drop=True)
    full_cal = all_df.loc[all_df.split_4way.eq("calibration")].copy().reset_index(drop=True)
    final_tier_map = _fit_fold_tiers(full_tr)
    cal_tiers_full = _assign_tiers(full_cal, final_tier_map)

    pre_pt_f, m_pt_f = _fit_fold_lgbm(full_tr, features, objective="regression", seed=seed)
    pre_q05_f, m_q05_f = _fit_fold_lgbm(full_tr, features, objective="quantile", alpha_q=0.05, seed=seed)
    pre_q95_f, m_q95_f = _fit_fold_lgbm(full_tr, features, objective="quantile", alpha_q=0.95, seed=seed)

    cal_full_pred_log = m_pt_f.predict(pre_pt_f.transform(full_cal))
    cal_full_q05 = np.minimum(m_q05_f.predict(pre_q05_f.transform(full_cal)), m_q95_f.predict(pre_q95_f.transform(full_cal)))
    cal_full_q95 = np.maximum(m_q05_f.predict(pre_q05_f.transform(full_cal)), m_q95_f.predict(pre_q95_f.transform(full_cal)))

    final_v0_q, final_v1_info = fit_mondrian_cqr(
        np.abs(full_cal["y_log_core_real"].to_numpy(float) - cal_full_pred_log),
        cal_tiers_full,
        alpha=alpha,
        n_min_stratum=n_min,
    )
    final_cqr_scores = cqr_scores(full_cal["y_log_core_real"].to_numpy(float), cal_full_q05, cal_full_q95)
    final_v2_q_pooled, final_v2_info = fit_mondrian_cqr(
        final_cqr_scores, cal_tiers_full, alpha=alpha, n_min_stratum=n_min
    )
    # V3 final weights anchored at end of Calibration (2023-01-01)
    cal_dates_f = pd.to_datetime(full_cal["loss_date"]).to_numpy(dtype="datetime64[D]")
    anchor_test_start = np.datetime64("2023-01-01", "D")
    w_f = np.exp(-(math.log(2.0) / best_hl) * np.maximum(0.0, (anchor_test_start - cal_dates_f).astype(float)))
    final_v3_q_pooled = weighted_conformal_quantile(final_cqr_scores, w_f, alpha=alpha)
    final_v3_info = {}
    for tier in TIERS:
        m_t = cal_tiers_full == tier
        if m_t.sum() < n_min:
            final_v3_info[tier] = {"quantile": final_v3_q_pooled, "n_cal": int(m_t.sum()), "used_fallback": True}
        else:
            final_v3_info[tier] = {
                "quantile": weighted_conformal_quantile(final_cqr_scores[m_t], w_f[m_t], alpha=alpha),
                "n_cal": int(m_t.sum()),
                "used_fallback": False,
            }

    # --- SPEC §11 Sensitivity: Drop Hurricane Ian from Calibration ---
    ian_mask = full_cal["eval_flood_event"].fillna("").astype(str).str.lower().str.contains("ian", regex=False)
    n_ian_dropped = int(ian_mask.sum())
    no_ian_pooled, no_ian_info = fit_mondrian_cqr(
        final_cqr_scores[~ian_mask.to_numpy()],
        cal_tiers_full[~ian_mask.to_numpy()],
        alpha=alpha,
        n_min_stratum=n_min,
    )

    # Save artifacts
    out_dir = root / "output/phase3_conformal_shap"
    for sub in ("models", "predictions", "tables"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    fold_cache[2]["f_v2"].to_parquet(out_dir / "predictions/fold2_dev_2020_cqr_intervals.parquet", index=False)
    fold_cache[3]["f_v2"].to_parquet(out_dir / "predictions/fold3_dev_2021_2022_cqr_intervals.parquet", index=False)
    all_dev.to_parquet(out_dir / "predictions/rolling_origin_dev_all_v0_v4.parquet", index=False)

    v3_grid_df.to_csv(out_dir / "tables/rolling_origin_v3_halflife_grid.csv", index=False)
    v4_grid_df.to_csv(out_dir / "tables/rolling_origin_v4_gamma_grid.csv", index=False)
    cell_df.to_csv(out_dir / "tables/rolling_origin_cell_year_tier.csv", index=False)
    ladder_df.to_csv(out_dir / "tables/rolling_origin_uncertainty_ladder.csv", index=False)
    contrasts_df.to_csv(out_dir / "tables/rolling_origin_rq1_contrasts.csv", index=False)

    final_bundle = {
        "features": features,
        "seed": seed,
        "alpha": alpha,
        "nominal_coverage": nominal,
        "n_min_stratum": n_min,
        "maturity_days": maturity_days,
        "locked_v3_half_life_days": best_hl,
        "locked_v4_gamma": best_gamma,
        "tier_map": final_tier_map,
        "point_preprocessor": pre_pt_f,
        "point_model": m_pt_f,
        "q05_preprocessor": pre_q05_f,
        "q05_model": m_q05_f,
        "q95_preprocessor": pre_q95_f,
        "q95_model": m_q95_f,
        "v0_quantile": final_v0_q,
        "v1_info": final_v1_info,
        "v2_pooled_quantile": final_v2_q_pooled,
        "v2_info": final_v2_info,
        "v3_pooled_quantile": final_v3_q_pooled,
        "v3_info": final_v3_info,
        "cal_cqr_scores": final_cqr_scores,
        "cal_tiers": cal_tiers_full,
    }
    joblib.dump(final_bundle, out_dir / "models/final_conformal_bundle_pretest.joblib")

    meta = {
        "source_parquet": pretest_path.relative_to(root).as_posix(),
        "pretest_sha256": _sha256_file(pretest_path),
        "test_accessed": False,
        "folds": {str(k): v for k, v in ROLLING_FOLDS.items()},
        "locked_v3_half_life_days": best_hl,
        "locked_v4_gamma": best_gamma,
        "aci_gamma_zero_matches_v2_verified": True,
        "final_calibration_rows": int(len(full_cal)),
        "final_v0_quantile": final_v0_q,
        "final_v1_info": final_v1_info,
        "final_v2_info": final_v2_info,
        "final_v3_info": final_v3_info,
        "drop_ian_calibration_sensitivity": {
            "n_ian_dropped": n_ian_dropped,
            "n_cal_remaining": int(len(full_cal) - n_ian_dropped),
            "v2_pooled_no_ian": no_ian_pooled,
            "v2_info_no_ian": no_ian_info,
        },
        "primary_rq1_contrast": contrast_records[0],
    }
    (out_dir / "tables/rolling_origin_metadata.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "ladder": ladder_df,
        "contrasts": contrasts_df,
        "metadata": meta,
        "best_hl": best_hl,
        "best_gamma": best_gamma,
    }


if __name__ == "__main__":
    res = run_rolling_origin()
    print("=== 3-FOLD ROLLING-ORIGIN COMPLETED ===")
    print(f"Locked V3 half_life_days={res['best_hl']}, V4 gamma={res['best_gamma']}")
    print("\n--- Uncertainty Ladder (3-fold Dev) ---")
    print(res["ladder"].to_string(index=False))
    print("\n--- RQ1 Contrasts (Sparse, county-cluster bootstrap) ---")
    print(res["contrasts"].to_string(index=False))
