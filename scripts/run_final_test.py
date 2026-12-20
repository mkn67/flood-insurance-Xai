"""SPEC.md §12 single controlled Final Test Lockbox evaluation script.

Prerequisites (verified fail-closed before reading any Test row):
  1. All frozen pre-Test artifact SHA-256 hashes match PRE_REGISTRATION_FINAL_TEST.md.
  2. Output directory `output/phase4_selective/final_test` does not already exist
     (one-shot lockbox rule — never overwrite).
  3. Zero fitting, tuning, or hyperparameter changes occur inside this script.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import joblib
import numpy as np
import pandas as pd
import yaml
from scipy.linalg import qr

from scripts.phase2_m3_and_sensitivity import M0_CATEGORICAL, M0_NUMERIC
from scripts.phase2_models import _sql_literal, resolve_project_root, s2_3_to_usd
from scripts.phase2_validation_audit import serious_error_counts
from scripts.phase3_conformal_adaptive import county_cluster_difference_bootstrap
from scripts.phase3_cqr import TIERS, apply_cqr_bounds_and_cap
from scripts.phase3_rolling_origin import _assign_tiers, _holm_adjust, run_cqr_aci_delayed
from scripts.phase4_risk_coverage import (
    AUTOMATION_GRID,
    _risk_at_k,
    _rank_risk,
)
from scripts.phase4_run_pretest import compute_svi_fairness_audit


EXPECTED_HASHES = {
    "output/data/flood_master_pretest.parquet": "A857A5B47BC21BEF70E09E849CEB0239AA2545386C3A4E80358C6B60BF2E43C5",
    "output/data/flood_test_lockbox.parquet": "1C3FA104D76065BD149BF2E534B83E1CFCC622D76980A694AD5EDF352AC4142F",
    "output/phase2_models/tables/s2_1_fit_constants.json": "B3414F0B59BB21C06C783BCD17277EC1F52A31F539A67FAF58591BE4EC024CCC",
    "output/phase2_models/tables/m0_coefficients.csv": "13C7D16FC3A60202220113D24E4F85CD0299E8941A9EB55A668F14C373443EB4",
    "output/phase2_models/models/m1_bundle.joblib": "CCAB0427E2AF37F829BE9BA0E41D9524C680C66AF725310B3FF8D63977EC193E",
    "output/phase2_models/models/m2_bundle.joblib": "0D53B278140A5D50B140FDFE2BCD8D604ACB973BF48022076250A899DCAE3D2F",
    "output/phase2_models/models/m3_bundle.joblib": "9A628AD5094CD67E2C36F6AB2DCEEF082C20EBF441BE11937369B39A9A4014D8",
    "output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib": "E365B1ABD12A9AF4716C85E4A2D7017EDE8E5BEFA0B12691D83027F3151A8260",
    "output/phase3_conformal_shap/tables/rolling_origin_metadata.json": "9AC1B48776395C324550C557D8A1C594F5C317C8642E2E6F767C9A75B418A514",
    "output/phase3_conformal_shap/tables/s3_4_rq2_decision.json": "01DC09F7C14EC7151FAB64E08FD86E4DCA6E1B27312EF8BF539B59C5A2C2A934",
    "output/phase4_selective/tables/s4_2_locked_config_pretest.json": "215EA9C862C3A2CB76746EC2F2B1B0BCAFFB0D563B211F28A19C595BCCDD3A60",
}

ACTIVE_STRATEGIES = ("Random", "Predicted-Loss", "CQR USD-width", "Oracle-Error", "Oracle-Serious")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _verify_frozen_hashes(root: Path) -> None:
    for rel, expected in EXPECTED_HASHES.items():
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError(f"Pre-registration artifact missing: {path}")
        actual = _sha256_file(path)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {expected}, got {actual}")


def _transform_frozen(pre: Any, df: pd.DataFrame) -> pd.DataFrame:
    """Apply a frozen S23Preprocessor without modifying or spoofing split labels."""
    out = pd.DataFrame(index=df.index)
    for name in pre.features:
        if name in pre.numeric:
            out[name] = (
                pd.to_numeric(df[name], errors="coerce")
                .replace([np.inf, -np.inf], np.nan)
                .astype(float)
            )
        else:
            values = df[name].astype("string").str.strip().replace("", pd.NA)
            values = values.where(values.isin(pre.categories[name]), pd.NA)
            out[name] = pd.Categorical(values, categories=pre.categories[name])
    return out


def _fit_train_glm_design_transform(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    numeric: tuple[str, ...],
    categorical: tuple[str, ...],
    expected_terms: list[str],
) -> pd.DataFrame:
    """Reconstruct exact Train-only GLM/OLS design transform and apply to Test."""
    design_tr: dict[str, Any] = {"const": np.ones(len(train_df))}
    design_te: dict[str, Any] = {"const": np.ones(len(test_df))}

    for name in (*numeric, *categorical):
        if name in numeric:
            tr_vals = pd.to_numeric(train_df[name], errors="coerce").astype(float).replace([np.inf, -np.inf], np.nan)
            te_vals = pd.to_numeric(test_df[name], errors="coerce").astype(float).replace([np.inf, -np.inf], np.nan)
        else:
            tr_vals = train_df[name].astype("string").str.strip().replace("", pd.NA)
            te_vals = test_df[name].astype("string").str.strip().replace("", pd.NA)

        observed = tr_vals.dropna()
        if observed.empty:
            continue
        if tr_vals.isna().any():
            design_tr[f"is_missing_{name}"] = tr_vals.isna().astype(float)
            design_te[f"is_missing_{name}"] = te_vals.isna().astype(float)

        if name in numeric:
            med = observed.median()
            tr_fill = tr_vals.fillna(med)
            te_fill = te_vals.fillna(med)
            scale = tr_fill.std(ddof=0)
            if scale > 0:
                mean = tr_fill.mean()
                design_tr[name] = (tr_fill - mean) / scale
                design_te[name] = (te_fill - mean) / scale
        else:
            counts = observed.value_counts()
            levels = counts.index[:12].tolist()
            ref = levels[0]
            tr_fill = tr_vals.fillna(ref)
            te_fill = te_vals.fillna(ref)
            for lvl in levels[1:]:
                design_tr[f"{name}={lvl}"] = tr_fill.eq(lvl).astype(float)
                design_te[f"{name}={lvl}"] = te_fill.eq(lvl).astype(float)
            if len(counts) > len(levels):
                design_tr[f"{name} (other)"] = (~tr_fill.isin(levels)).astype(float)
                design_te[f"{name} (other)"] = (~te_fill.isin(levels)).astype(float)

    x_tr = pd.DataFrame(design_tr, index=train_df.index)
    x_te = pd.DataFrame(design_te, index=test_df.index)
    slopes = x_tr.columns.drop("const")
    if len(slopes):
        z = x_tr[slopes].to_numpy(copy=True)
        z -= z.mean(axis=0)
        r, pivot = qr(z, mode="r", pivoting=True)
        diag = np.abs(np.diag(r))
        tol = np.finfo(float).eps * max(z.shape) * diag[0]
        indep = sorted(pivot[: np.count_nonzero(diag > tol)])
        kept = ["const", *slopes[indep]]
        x_te = x_te[kept]
    if list(x_te.columns) != expected_terms:
        raise ValueError("Reconstructed M0/M3 design matrix terms do not match frozen coefficients!")
    return x_te


def _score_model(y_usd: np.ndarray, pred_usd: np.ndarray, q90: float) -> dict[str, float]:
    err = np.abs(y_usd - pred_usd)
    ser_mask = y_usd >= q90
    n_err, n_ser, ser = serious_error_counts(pd.Series(y_usd), pd.Series(pred_usd), pd.Series(ser_mask))
    return {
        "n": int(len(y_usd)),
        "wape_ratio": float(err.sum() / y_usd.sum()) if y_usd.sum() > 0 else float("nan"),
        "mae_usd_2020": float(err.mean()),
        "n_serious": int(n_ser),
        "n_serious_errors": int(n_err),
        "serious_mae_usd_2020": float(err[ser_mask].mean()) if ser_mask.any() else float("nan"),
        "ser_ratio": float(ser),
    }


def _bootstrap_two_sided_p(diff: np.ndarray, counties: np.ndarray, n_boot: int = 500, seed: int = 42) -> tuple[float, float, float, float]:
    df_tmp = pd.DataFrame({"county_fips": counties, "difference": diff})
    res = county_cluster_difference_bootstrap(df_tmp, "difference", n_boot=n_boot, seed=seed)
    grouped = df_tmp.groupby("county_fips", sort=True)["difference"].agg(["sum", "count"])
    sums, counts = grouped["sum"].to_numpy(float), grouped["count"].to_numpy(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(sums), size=(n_boot, len(sums)))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    se = float(np.std(boot, ddof=1))
    p = float(math.erfc(abs(res["difference"]) / se / math.sqrt(2.0))) if se > 0 and np.isfinite(se) else (1.0 if res["difference"] == 0 else 0.0)
    return res["difference"], res["ci_low"], res["ci_high"], p


def _eval_rq3_frame(frame: pd.DataFrame, q90: float, *, seed: int = 42, fixed_tau: dict[str, float] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    work = frame.reset_index(drop=True)
    y = work["core_net_loss_real_2020"].to_numpy(float)
    pred = work["pred_usd_2020"].to_numpy(float)
    width = work["width_usd_uncapped"].to_numpy(float)
    ids = work["id"].astype(str).to_numpy()

    ordered_ids = np.argsort(ids, kind="stable")
    rand_vals = np.empty(len(work), dtype=float)
    rand_vals[ordered_ids] = np.random.default_rng(seed).random(len(work))
    err = np.abs(y - pred)
    ranked = {
        "Random": rand_vals,
        "Predicted-Loss": _rank_risk(pred),
        "CQR USD-width": _rank_risk(width),
        "Oracle-Error": _rank_risk(err),
        "Oracle-Serious": (y >= q90).astype(float),
    }
    raw = {"Predicted-Loss": pred, "CQR USD-width": width}

    rows = []
    for st in ACTIVE_STRATEGIES:
        for rate in AUTOMATION_GRID:
            n_keep = int(np.floor(float(rate) * len(work)))
            rows.append({
                "strategy": st,
                "target_automation_rate": float(rate),
                **_risk_at_k(work, ranked[st], n_keep, q90),
            })
    rc_df = pd.DataFrame(rows)

    paurc_rows = []
    for st, grp in rc_df.groupby("strategy", sort=True):
        grp = grp.sort_values("target_automation_rate")
        x = grp["target_automation_rate"].to_numpy(float)
        paurc_rows.append({
            "strategy": st,
            "pAURC_WAPE": float(np.trapezoid(grp.wape_ratio, x) / 0.25),
            "pAURC_SER": float(np.trapezoid(grp.ser_ratio, x) / 0.25),
            "pAURC_SeriousShareError": float(np.trapezoid(grp.serious_share_error_ratio, x) / 0.25),
        })
    paurc_df = pd.DataFrame(paurc_rows)

    fixed_rows = []
    if fixed_tau:
        for st, tau in fixed_tau.items():
            n_keep = int(np.sum(raw[st] <= tau))
            fixed_rows.append({
                "strategy": st,
                "locked_tau_val2020": float(tau),
                **_risk_at_k(work, raw[st], n_keep, q90),
            })
    fixed_df = pd.DataFrame(fixed_rows)
    return rc_df, paurc_df, fixed_df


def _county_boot_rq3(frame: pd.DataFrame, q90: float, *, n_boot: int = 500, seed: int = 42, automation: float = 0.80) -> dict[str, Any]:
    work = frame.reset_index(drop=True)
    w_rank = _rank_risk(work["width_usd_uncapped"].to_numpy(float))
    p_rank = _rank_risk(work["pred_usd_2020"].to_numpy(float))
    county_rows = [part.index.to_numpy() for _, part in work.groupby("county_fips", sort=True)]
    rng = np.random.default_rng(seed)
    deltas = []
    for _ in range(n_boot):
        sel = rng.integers(0, len(county_rows), size=len(county_rows))
        idx = np.concatenate([county_rows[i] for i in sel])
        samp = work.iloc[idx].reset_index(drop=True)
        n_keep = int(np.floor(automation * len(samp)))
        cqr = _risk_at_k(samp, w_rank[idx], n_keep, q90)
        prd = _risk_at_k(samp, p_rank[idx], n_keep, q90)
        deltas.append({
            "sse_diff": cqr["serious_share_error_ratio"] - prd["serious_share_error_ratio"],
            "wape_diff": cqr["wape_ratio"] - prd["wape_ratio"],
            "ser_diff": cqr["ser_ratio"] - prd["ser_ratio"],
        })
    df_d = pd.DataFrame(deltas)
    # Point estimate on full sample
    n_keep_full = int(np.floor(automation * len(work)))
    cqr_f = _risk_at_k(work, w_rank, n_keep_full, q90)
    prd_f = _risk_at_k(work, p_rank, n_keep_full, q90)
    return {
        "n_counties": int(len(county_rows)),
        "n_boot": n_boot,
        "automation_rate": automation,
        "cqr_sse_80": cqr_f["serious_share_error_ratio"],
        "pred_sse_80": prd_f["serious_share_error_ratio"],
        "sse_diff_point": cqr_f["serious_share_error_ratio"] - prd_f["serious_share_error_ratio"],
        "sse_diff_ci_low": float(np.nanpercentile(df_d["sse_diff"], 2.5)),
        "sse_diff_ci_high": float(np.nanpercentile(df_d["sse_diff"], 97.5)),
        "wape_diff_point": cqr_f["wape_ratio"] - prd_f["wape_ratio"],
        "wape_diff_ci_low": float(np.nanpercentile(df_d["wape_diff"], 2.5)),
        "wape_diff_ci_high": float(np.nanpercentile(df_d["wape_diff"], 97.5)),
        "ser_diff_point": cqr_f["ser_ratio"] - prd_f["ser_ratio"],
        "ser_diff_ci_low": float(np.nanpercentile(df_d["ser_diff"], 2.5)),
        "ser_diff_ci_high": float(np.nanpercentile(df_d["ser_diff"], 97.5)),
    }


def run_final_test(project_root: Path | None = None) -> dict[str, Any]:
    root = resolve_project_root(project_root)
    out_dir = root / "output/phase4_selective/final_test"
    if out_dir.exists():
        raise FileExistsError(
            f"Final Test output already exists at {out_dir}. "
            "Lockbox can only be opened once per SPEC.md §12!"
        )

    # 1. Verify all pre-registered hashes BEFORE opening Test Lockbox!
    _verify_frozen_hashes(root)

    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    constants = json.loads((root / "output/phase2_models/tables/s2_1_fit_constants.json").read_text(encoding="utf-8"))
    locked_s4 = json.loads((root / "output/phase4_selective/tables/s4_2_locked_config_pretest.json").read_text(encoding="utf-8"))
    q90 = float(constants["q90_train"]["value"])
    seed = int(config["project"]["seed"])
    nominal = float(config["project"]["nominal_coverage"])
    alpha = 1.0 - nominal

    m0_coef = pd.read_csv(root / "output/phase2_models/tables/m0_coefficients.csv")
    m1_bundle = joblib.load(root / "output/phase2_models/models/m1_bundle.joblib")
    m2_bundle = joblib.load(root / "output/phase2_models/models/m2_bundle.joblib")
    m3_bundle = joblib.load(root / "output/phase2_models/models/m3_bundle.joblib")
    fc_bundle = joblib.load(root / "output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib")

    # 2. Load Train GLM columns strictly from Pre-Test parquet to reconstruct frozen M0/M3 design transform
    pretest_path = root / "output/data/flood_master_pretest.parquet"
    glm_cols = list(dict.fromkeys([*M0_NUMERIC, *M0_CATEGORICAL]))
    glm_sql = ", ".join('"' + c + '"' for c in glm_cols)
    with duckdb.connect() as con:
        train_glm = con.execute(
            f"SELECT {glm_sql} FROM read_parquet({_sql_literal(pretest_path.as_posix())}) "
            "WHERE split_4way = 'train' ORDER BY loss_date, id"
        ).fetchdf()

    # 3. OPEN FINAL TEST LOCKBOX EXACTLY ONCE
    lockbox_path = root / "output/data/flood_test_lockbox.parquet"
    test_df = pd.read_parquet(lockbox_path).sort_values(["loss_date", "id"]).reset_index(drop=True)
    if set(test_df["split_4way"]) != {"test"} or len(test_df) != 100_194:
        raise ValueError(f"Unexpected lockbox contents: len={len(test_df)}, splits={set(test_df['split_4way'])}")

    y_usd = test_df["core_net_loss_real_2020"].to_numpy(float)
    limits = test_df["total_limit_real_2020"].to_numpy(float)
    tiers = _assign_tiers(test_df, fc_bundle["tier_map"])
    test_df["county_tier"] = tiers

    # --- A. Model Ladder (M0-M3) on Test ---
    m0_gamma_coef = m0_coef.loc[m0_coef.model.eq("M0_gamma")]
    m0_terms = m0_gamma_coef["term"].tolist()
    x_te_glm = _fit_train_glm_design_transform(train_glm, test_df, M0_NUMERIC, M0_CATEGORICAL, m0_terms)
    pred_m0 = np.exp(x_te_glm.to_numpy(float) @ m0_gamma_coef["coefficient"].to_numpy(float))

    x_te_m1 = _transform_frozen(m1_bundle["preprocessor"], test_df)
    pred_m1 = s2_3_to_usd(m1_bundle["model"].predict(x_te_m1, num_iteration=m1_bundle["best_iteration"]), m1_bundle["smearing_factor"])

    x_te_m2 = _transform_frozen(m2_bundle["preprocessor"], test_df)
    pred_m2_log = m2_bundle["model"].predict(x_te_m2, num_iteration=m2_bundle["best_iteration"])
    pred_m2 = s2_3_to_usd(pred_m2_log, m2_bundle["smearing_factor"])

    ols_params = np.array([m3_bundle["ols_params"][t] for t in m0_terms], dtype=float)
    m3_init = x_te_glm.to_numpy(float) @ ols_params
    x_te_m3 = _transform_frozen(m3_bundle["preprocessor"], test_df)
    pred_m3 = s2_3_to_usd(m3_init + m3_bundle["model"].predict(x_te_m3, num_iteration=m3_bundle["best_iteration"]), m3_bundle["smearing_factor"])

    model_rows = []
    for name, pred in (("M0", pred_m0), ("M1", pred_m1), ("M2", pred_m2), ("M3", pred_m3)):
        model_rows.append({"model": name, "scope": "overall", "group": "All", **_score_model(y_usd, pred, q90)})
        for yr, part_idx in test_df.groupby("yearOfLoss").groups.items():
            idx = np.asarray(list(part_idx))
            model_rows.append({"model": name, "scope": "yearOfLoss", "group": str(int(yr)), **_score_model(y_usd[idx], pred[idx], q90)})
        for t in TIERS:
            m_t = tiers == t
            model_rows.append({"model": name, "scope": "county_tier", "group": t, **_score_model(y_usd[m_t], pred[m_t], q90)})
    model_ladder_df = pd.DataFrame(model_rows)

    # --- B. Uncertainty Ladder (V0-V4) on Test ---
    x_te_pt = _transform_frozen(fc_bundle["point_preprocessor"], test_df)
    pt_log = fc_bundle["point_model"].predict(x_te_pt)
    x_te_q05 = _transform_frozen(fc_bundle["q05_preprocessor"], test_df)
    x_te_q95 = _transform_frozen(fc_bundle["q95_preprocessor"], test_df)
    raw_q05 = fc_bundle["q05_model"].predict(x_te_q05)
    raw_q95 = fc_bundle["q95_model"].predict(x_te_q95)
    q05 = np.minimum(raw_q05, raw_q95)
    q95 = np.maximum(raw_q05, raw_q95)

    lo0, hi0, wu0 = apply_cqr_bounds_and_cap(pt_log, pt_log, fc_bundle["v0_quantile"], limits)
    q1 = np.array([fc_bundle["v1_info"][t]["quantile"] for t in tiers], dtype=float)
    fb1 = np.array([fc_bundle["v1_info"][t]["used_fallback"] for t in tiers], dtype=bool)
    lo1, hi1, wu1 = apply_cqr_bounds_and_cap(pt_log, pt_log, q1, limits)

    q2 = np.array([fc_bundle["v2_info"][t]["quantile"] for t in tiers], dtype=float)
    fb2 = np.array([fc_bundle["v2_info"][t]["used_fallback"] for t in tiers], dtype=bool)
    lo2, hi2, wu2 = apply_cqr_bounds_and_cap(q05, q95, q2, limits)

    q3 = np.array([fc_bundle["v3_info"][t]["quantile"] for t in tiers], dtype=float)
    fb3 = np.array([fc_bundle["v3_info"][t]["used_fallback"] for t in tiers], dtype=bool)
    lo3, hi3, wu3 = apply_cqr_bounds_and_cap(q05, q95, q3, limits)

    lo4, hi4, wu4, cov4, _ = run_cqr_aci_delayed(
        cal_scores=fc_bundle["cal_cqr_scores"],
        cal_tiers=fc_bundle["cal_tiers"],
        dev_df=test_df,
        dev_q05=q05,
        dev_q95=q95,
        dev_tiers=tiers,
        alpha=alpha,
        n_min_stratum=int(fc_bundle["n_min_stratum"]),
        maturity_days=int(fc_bundle["maturity_days"]),
        gamma=float(fc_bundle["locked_v4_gamma"]),
    )

    unc_frames = []
    for code, lo, hi, wu, fb in (
        ("V0", lo0, hi0, wu0, np.zeros(len(test_df), dtype=bool)),
        ("V1", lo1, hi1, wu1, fb1),
        ("V2", lo2, hi2, wu2, fb2),
        ("V3", lo3, hi3, wu3, fb3),
        ("V4", lo4, hi4, wu4, fb2),
    ):
        cov = (y_usd >= lo) & (y_usd <= hi)
        unc_frames.append(pd.DataFrame({
            "id": test_df["id"].to_numpy(),
            "yearOfLoss": test_df["yearOfLoss"].to_numpy(),
            "county_fips": test_df["county_fips"].to_numpy(),
            "county_tier": tiers,
            "eval_flood_event": test_df["eval_flood_event"].to_numpy(),
            "method": code,
            "lower_usd": lo,
            "upper_usd": hi,
            "width_usd": hi - lo,
            "width_usd_uncapped": wu,
            "covered": cov,
            "used_fallback": fb,
        }))
    unc_all = pd.concat(unc_frames, ignore_index=True)

    cell_rows = []
    for (m, yr, t), part in unc_all.groupby(["method", "yearOfLoss", "county_tier"], sort=True):
        cell_rows.append({
            "method": m, "yearOfLoss": int(yr), "county_tier": t, "n": int(len(part)),
            "coverage": float(part["covered"].mean()),
            "gap_vs_90": float(part["covered"].mean() - nominal),
            "abs_gap_vs_90": float(abs(part["covered"].mean() - nominal)),
            "mean_width_usd": float(part["width_usd"].mean()),
            "median_width_usd": float(part["width_usd"].median()),
            "fallback_rate": float(part["used_fallback"].mean()),
        })
    cell_df = pd.DataFrame(cell_rows)

    ladder_rows = []
    for m, part in unc_all.groupby("method", sort=True):
        cm = cell_df.loc[cell_df.method.eq(m)]
        sp = part.loc[part.county_tier.eq("Sparse")]
        ladder_rows.append({
            "method": m, "n": int(len(part)),
            "overall_coverage": float(part["covered"].mean()),
            "sparse_coverage": float(sp["covered"].mean()),
            "mean_abs_cell_dev_year_tier": float(cm["abs_gap_vs_90"].mean()),
            "mean_width_usd": float(part["width_usd"].mean()),
            "median_width_usd": float(part["width_usd"].median()),
            "fallback_rate": float(part["used_fallback"].mean()),
        })
    unc_ladder_df = pd.DataFrame(ladder_rows)

    # RQ1 primary & Holm secondary contrasts at Sparse
    sp_piv = unc_all.loc[unc_all.county_tier.eq("Sparse")].pivot(
        index=["id", "county_fips"], columns="method", values="covered"
    ).dropna().reset_index()
    contrasts = []
    d, lo, hi, pv = _bootstrap_two_sided_p(
        (sp_piv["V4"].astype(float) - sp_piv["V0"].astype(float)).to_numpy(),
        sp_piv["county_fips"].to_numpy(), seed=seed,
    )
    contrasts.append({
        "contrast": "V4 - V0", "tier": "Sparse", "role": "primary_preregistered",
        "n_rows": int(len(sp_piv)), "n_counties": int(sp_piv["county_fips"].nunique()),
        "difference": d, "ci_low": lo, "ci_high": hi, "p_value_raw": pv, "p_value_holm": pv,
    })
    sec_rows, sec_ps = [], []
    for mc in ("V1", "V2", "V3"):
        d, lo, hi, pv = _bootstrap_two_sided_p(
            (sp_piv[mc].astype(float) - sp_piv["V0"].astype(float)).to_numpy(),
            sp_piv["county_fips"].to_numpy(), seed=seed,
        )
        sec_ps.append(pv)
        sec_rows.append({
            "contrast": f"{mc} - V0", "tier": "Sparse", "role": "secondary_holm_adjusted",
            "n_rows": int(len(sp_piv)), "n_counties": int(sp_piv["county_fips"].nunique()),
            "difference": d, "ci_low": lo, "ci_high": hi, "p_value_raw": pv,
        })
    for row, adj in zip(sec_rows, _holm_adjust(sec_ps)):
        row["p_value_holm"] = adj
        contrasts.append(row)
    rq1_contrasts_df = pd.DataFrame(contrasts)

    # --- C. RQ3 Selective Triage on Test (using V2 Mondrian CQR uncapped width) ---
    rq3_base = pd.DataFrame({
        "id": test_df["id"].to_numpy(),
        "county_fips": test_df["county_fips"].to_numpy(),
        "county_tier": tiers,
        "yearOfLoss": test_df["yearOfLoss"].to_numpy(),
        "eval_flood_event": test_df["eval_flood_event"].to_numpy(),
        "svi_rpl_themes": test_df["svi_rpl_themes"].to_numpy(),
        "core_net_loss_real_2020": y_usd,
        "pred_usd_2020": pred_m2,
        "lower_usd": lo2,
        "upper_usd": hi2,
        "width_usd_uncapped": wu2,
        "covered": (y_usd >= lo2) & (y_usd <= hi2),
    })
    locked_tau = locked_s4["locked_fixed_tau_80pct"]
    rc_df, paurc_df, fixed_df = _eval_rq3_frame(rq3_base, q90, seed=seed, fixed_tau=locked_tau)
    rq3_boot = _county_boot_rq3(rq3_base, q90, n_boot=500, seed=seed, automation=0.80)

    # --- D. SVI Quartile Fairness Audit on Test (SPEC.md §11) ---
    svi_test_df = compute_svi_fairness_audit(rq3_base, serious_threshold=q90, target_automation=0.80)

    # --- E. Leave-One-Event-Out Descriptive Stress Tests (Helene / Milton, SPEC.md §8 & §11) ---
    ev_lower = test_df["eval_flood_event"].fillna("").astype(str).str.lower()
    is_helene = ev_lower.str.contains("helene", regex=False)
    is_milton = ev_lower.str.contains("milton", regex=False)
    loeo_rows = []
    for label, mask in (
        ("full_test", np.ones(len(test_df), dtype=bool)),
        ("drop_helene", ~is_helene.to_numpy()),
        ("drop_milton", ~is_milton.to_numpy()),
        ("drop_helene_and_milton", (~(is_helene | is_milton)).to_numpy()),
    ):
        sub = rq3_base.loc[mask].reset_index(drop=True)
        w_r = _rank_risk(sub["width_usd_uncapped"].to_numpy(float))
        p_r = _rank_risk(sub["pred_usd_2020"].to_numpy(float))
        nk = int(np.floor(0.80 * len(sub)))
        mc = _risk_at_k(sub, w_r, nk, q90)
        mp = _risk_at_k(sub, p_r, nk, q90)
        m_v4 = unc_all.loc[unc_all.method.eq("V4")].reset_index(drop=True).loc[mask]
        loeo_rows.append({
            "scenario": label,
            "n_claims": int(len(sub)),
            "v2_cqr_coverage": float(sub["covered"].mean()),
            "v4_aci_coverage": float(m_v4["covered"].mean()),
            "cqr_sse_80": mc["serious_share_error_ratio"],
            "pred_sse_80": mp["serious_share_error_ratio"],
            "sse_diff_cqr_minus_pred": mc["serious_share_error_ratio"] - mp["serious_share_error_ratio"],
            "cqr_wape_80": mc["wape_ratio"],
            "pred_wape_80": mp["wape_ratio"],
        })
    loeo_df = pd.DataFrame(loeo_rows)

    # --- F. CPI & Policy-Limit Touch Diagnostics (SPEC.md §9) ---
    lim_rows = []
    for grp_name, mask in (
        ("year_2023", test_df["yearOfLoss"].eq(2023).to_numpy()),
        ("year_2024", test_df["yearOfLoss"].eq(2024).to_numpy()),
        ("event_helene", is_helene.to_numpy()),
        ("event_milton", is_milton.to_numpy()),
        ("tier_sparse", tiers == "Sparse"),
    ):
        pos = mask & (limits > 0)
        n_pos = int(pos.sum())
        touch_99 = float(np.mean(y_usd[pos] / limits[pos] >= 0.99)) if n_pos else float("nan")
        med_ratio = float(np.median(y_usd[pos] / limits[pos])) if n_pos else float("nan")
        lim_rows.append({
            "slice": grp_name, "n_claims": int(mask.sum()), "n_pos_limit": n_pos,
            "pct_at_limit_99": 100.0 * touch_99, "median_limit_ratio": med_ratio,
        })
    lim_df = pd.DataFrame(lim_rows)

    # Save ALL outputs atomically to output/phase4_selective/final_test/
    out_dir.mkdir(parents=True, exist_ok=True)
    model_ladder_df.to_csv(out_dir / "final_test_model_ladder_m0_m3.csv", index=False)
    unc_ladder_df.to_csv(out_dir / "final_test_uncertainty_ladder_v0_v4.csv", index=False)
    cell_df.to_csv(out_dir / "final_test_cell_year_tier_coverage.csv", index=False)
    rq1_contrasts_df.to_csv(out_dir / "final_test_rq1_contrasts.csv", index=False)
    rc_df.to_csv(out_dir / "final_test_rq3_risk_coverage.csv", index=False)
    paurc_df.to_csv(out_dir / "final_test_rq3_paurc.csv", index=False)
    fixed_df.to_csv(out_dir / "final_test_rq3_fixed_tau.csv", index=False)
    svi_test_df.to_csv(out_dir / "final_test_svi_fairness_audit.csv", index=False)
    loeo_df.to_csv(out_dir / "final_test_loeo_helene_milton.csv", index=False)
    lim_df.to_csv(out_dir / "final_test_limit_touch_diagnostics.csv", index=False)

    git_tag = subprocess.run(["git", "describe", "--tags", "--always"], cwd=root, capture_output=True, text=True).stdout.strip()
    lock_record = {
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_tag": git_tag,
        "n_test_rows": int(len(test_df)),
        "lockbox_sha256": EXPECTED_HASHES["output/data/flood_test_lockbox.parquet"],
        "verified_artifact_hashes": EXPECTED_HASHES,
        "locked_v3_half_life_days": float(fc_bundle["locked_v3_half_life_days"]),
        "locked_v4_gamma": float(fc_bundle["locked_v4_gamma"]),
        "locked_rq2_retain_shap": False,
        "locked_rq2_w": 0.0,
        "q90_train_usd_2020": q90,
        "primary_rq1_contrast": contrasts[0],
        "primary_rq3_contrast_80": rq3_boot,
        "locked_fixed_tau": locked_tau,
        "helene_count": int(is_helene.sum()),
        "milton_count": int(is_milton.sum()),
        "one_shot_lockbox_completed": True,
    }
    (out_dir / "final_test_lock_record.json").write_text(
        json.dumps(lock_record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "models": model_ladder_df.loc[model_ladder_df.scope.eq("overall")],
        "uncertainty": unc_ladder_df,
        "rq1_contrasts": rq1_contrasts_df,
        "rq3_paurc": paurc_df,
        "rq3_boot": rq3_boot,
        "rq3_fixed": fixed_df,
        "svi_audit": svi_test_df,
        "loeo": loeo_df,
        "limits": lim_df,
        "git_tag": git_tag,
    }


if __name__ == "__main__":
    r = run_final_test()
    print(f"=== FINAL TEST LOCKBOX EVALUATION COMPLETED (tag={r['git_tag']}) ===")
    print("\n--- Model Ladder (Test 2023-2024, Overall) ---")
    print(r["models"].to_string(index=False))
    print("\n--- Uncertainty Ladder V0-V4 (Test 2023-2024) ---")
    print(r["uncertainty"].to_string(index=False))
    print("\n--- RQ1 Contrasts (Sparse, county-cluster bootstrap) ---")
    print(r["rq1_contrasts"].to_string(index=False))
    print("\n--- RQ3 Primary Contrast at 80% (CQR USD-width - Predicted-Loss) ---")
    print(json.dumps(r["rq3_boot"], indent=2))
    print("\n--- RQ3 pAURC (60-85% Grid) ---")
    print(r["rq3_paurc"].to_string(index=False))
    print("\n--- RQ3 Fixed-Tau Observed Automation ---")
    print(r["rq3_fixed"].to_string(index=False))
    print("\n--- SVI Fairness Audit (Test 2023-2024) ---")
    print(r["svi_audit"].to_string(index=False))
    print("\n--- Leave-One-Event-Out Stress Tests (Descriptive) ---")
    print(r["loeo"].to_string(index=False))
    print("\n--- Policy-Limit Touch Diagnostics ---")
    print(r["limits"].to_string(index=False))
