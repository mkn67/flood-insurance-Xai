"""Phase 4 Pre-Test runner: S4.2 Risk-Coverage, SVI Fairness Audit & S4.3 Demo Export.

Strictly Pre-Test (Validation 2020 + Calibration 2021-2022 from causal rolling-origin
V2 Mondrian CQR). Zero Test lockbox access.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from scripts.phase4_demo_export import (
    AUTOMATION_GRID as DEMO_GRID,
    MODEL_NAMES,
    METHOD_NAMES,
    export_demo,
)
from scripts.phase4_risk_coverage import (
    AUTOMATION_GRID,
    STRATEGIES,
    county_bootstrap_primary_contrast,
    evaluate_risk_coverage,
    summarize_partial_aurc,
)
from scripts.pretest_parquet import resolve_pretest_parquet


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def compute_svi_fairness_audit(
    frame: pd.DataFrame,
    *,
    serious_threshold: float,
    target_automation: float = 0.80,
) -> pd.DataFrame:
    """Audit coverage, automation rate, and SER across SVI quartiles (SPEC.md §11)."""
    work = frame.loc[frame["svi_rpl_themes"].notna()].copy().reset_index(drop=True)
    work["svi_quartile"] = pd.qcut(
        work["svi_rpl_themes"].rank(method="first"),
        q=4,
        labels=["Q1_Lowest", "Q2_LowMid", "Q3_HighMid", "Q4_Highest"],
    ).astype(str)
    # Rank by uncapped CQR USD width (same reliability rule as S4.1/S4.2)
    n_keep = int(np.floor(target_automation * len(work)))
    order = np.lexsort((work["id"].astype(str).to_numpy(), work["width_usd_uncapped"].to_numpy(float)))
    auto_mask = np.zeros(len(work), dtype=bool)
    auto_mask[order[:n_keep]] = True
    work["auto_accepted"] = auto_mask

    rows = []
    for q_label, part in work.groupby("svi_quartile", sort=True):
        y = part["core_net_loss_real_2020"].to_numpy(float)
        pred = part["pred_usd_2020"].to_numpy(float)
        ser_mask = y >= serious_threshold
        auto_ser = ser_mask & part["auto_accepted"].to_numpy(bool)
        rows.append(
            {
                "svi_quartile": q_label,
                "n_claims": int(len(part)),
                "conformal_coverage": float(part["covered"].mean()),
                "automation_rate": float(part["auto_accepted"].mean()),
                "n_serious": int(ser_mask.sum()),
                "serious_error_rate": (
                    float(np.mean(np.abs(y[ser_mask] - pred[ser_mask]) / y[ser_mask] > 0.50))
                    if ser_mask.any()
                    else float("nan")
                ),
                "serious_share_error_auto": (
                    float(np.abs(y[auto_ser] - pred[auto_ser]).sum() / np.abs(y[ser_mask] - pred[ser_mask]).sum())
                    if ser_mask.any() and np.abs(y[ser_mask] - pred[ser_mask]).sum() > 0
                    else float("nan")
                ),
            }
        )
    return pd.DataFrame(rows)


def run_s4_pretest_and_export(project_root: Path | None = None) -> dict[str, Any]:
    root = (project_root or Path(__file__).resolve().parents[1]).resolve()
    cfg = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    pretest_path = resolve_pretest_parquet(root, cfg)
    q90 = float(json.loads((root / "output/phase2_models/tables/s2_1_fit_constants.json").read_text(encoding="utf-8"))["q90_train"]["value"])
    rq2_decision = json.loads((root / "output/phase3_conformal_shap/tables/s3_4_rq2_decision.json").read_text(encoding="utf-8"))
    rq2_positive = bool(rq2_decision["rq2_positive"])
    shap_weight = float(rq2_decision["locked_w_for_s4_1"])
    seed = int(cfg["project"]["seed"])

    # Load causal Fold 2 Dev (2020) and Fold 3 Dev (2021-2022) V2 Mondrian CQR intervals
    f2 = pd.read_parquet(root / "output/phase3_conformal_shap/predictions/fold2_dev_2020_cqr_intervals.parquet")
    f3 = pd.read_parquet(root / "output/phase3_conformal_shap/predictions/fold3_dev_2021_2022_cqr_intervals.parquet")
    svi_cols = pd.read_parquet(
        pretest_path,
        columns=["id", "svi_rpl_themes", "split_4way"],
        filters=[("split_4way", "in", ["validation", "calibration"])],
    )
    f2 = f2.merge(svi_cols[["id", "svi_rpl_themes"]], on="id", how="left", validate="one_to_one")
    f2["split_4way"] = "validation"
    f3 = f3.merge(svi_cols[["id", "svi_rpl_themes"]], on="id", how="left", validate="one_to_one")
    f3["split_4way"] = "calibration"

    if rq2_positive:
        shap_df = pd.read_parquet(
            root / "output/phase3_conformal_shap/predictions/s3_3_shap_validation_by_claim.parquet",
            columns=["id", "shap_model_local_cosine_instability"],
        )
        f2 = f2.merge(shap_df, on="id", validate="one_to_one")

    # 1. Rank-top-k Risk-Coverage on Validation (Fold 2 Dev 2020) & lock fixed_tau at 80%
    rc_val, _ = evaluate_risk_coverage(
        f2,
        serious_threshold_usd_2020=q90,
        split="validation",
        seed=seed,
        rq2_positive=rq2_positive,
        shap_weight=shap_weight,
    )
    paurc_val = summarize_partial_aurc(rc_val)
    boot_val = county_bootstrap_primary_contrast(
        f2,
        serious_threshold_usd_2020=q90,
        split="validation",
        n_boot=500,
        seed=seed,
        automation=0.80,
    )

    # Lock raw width tau at 80% automation on Validation (Fold 2 Dev 2020)
    tau_width_80 = float(np.quantile(f2["width_usd_uncapped"].to_numpy(float), 0.80))
    tau_pred_80 = float(np.quantile(f2["pred_usd_2020"].to_numpy(float), 0.80))
    locked_tau = {"CQR USD-width": tau_width_80, "Predicted-Loss": tau_pred_80}

    # 2. Rank-top-k + fixed-tau check on Calibration (Fold 3 Dev 2021-2022)
    rc_cal, fixed_cal = evaluate_risk_coverage(
        f3,
        serious_threshold_usd_2020=q90,
        split="calibration",
        seed=seed,
        rq2_positive=False,
        shap_weight=0.0,
        fixed_tau=locked_tau,
    )
    paurc_cal = summarize_partial_aurc(rc_cal)
    boot_cal = county_bootstrap_primary_contrast(
        f3,
        serious_threshold_usd_2020=q90,
        split="calibration",
        n_boot=500,
        seed=seed,
        automation=0.80,
    )

    # 3. SVI Fairness Audit (SPEC.md §11)
    svi_val = compute_svi_fairness_audit(f2, serious_threshold=q90, target_automation=0.80)
    svi_val["split"] = "validation"
    svi_cal = compute_svi_fairness_audit(f3, serious_threshold=q90, target_automation=0.80)
    svi_cal["split"] = "calibration"
    svi_audit = pd.concat([svi_val, svi_cal], ignore_index=True)

    # Save S4.2 tables
    s4_tables = root / "output/phase4_selective/tables"
    s4_tables.mkdir(parents=True, exist_ok=True)
    rc_val.to_csv(s4_tables / "s4_2_risk_coverage_validation_2020.csv", index=False)
    rc_cal.to_csv(s4_tables / "s4_2_risk_coverage_calibration_2021_2022.csv", index=False)
    fixed_cal.to_csv(s4_tables / "s4_2_fixed_tau_calibration_2021_2022.csv", index=False)
    pd.concat([paurc_val, paurc_cal], ignore_index=True).to_csv(s4_tables / "s4_2_paurc_pretest.csv", index=False)
    pd.concat([boot_val, boot_cal], ignore_index=True).to_csv(s4_tables / "s4_2_primary_contrast_bootstrap_pretest.csv", index=False)
    svi_audit.to_csv(s4_tables / "s4_2_svi_fairness_audit_pretest.csv", index=False)
    locked_cfg = {
        "source_pretest_parquet": pretest_path.relative_to(root).as_posix(),
        "pretest_sha256": _sha256_file(pretest_path),
        "test_accessed": False,
        "q90_train_usd_2020": q90,
        "rq2_positive": rq2_positive,
        "shap_weight": shap_weight,
        "locked_fixed_tau_80pct": locked_tau,
        "primary_rq3_metric": "serious_share_error_ratio",
        "primary_rq3_contrast": "CQR USD-width vs Predicted-Loss at 80% automation",
    }
    (s4_tables / "s4_2_locked_config_pretest.json").write_text(
        json.dumps(locked_cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # 4. Build S4.3 demo_ready Parquet inputs & registry (Pre-Test diagnostic mode)
    staging = root / "output/phase4_selective/demo_sources_pretest"
    staging.mkdir(parents=True, exist_ok=True)

    # 4a. model_ladder (M0-M3 on Validation 2020)
    s24 = pd.read_csv(root / "output/phase2_models/tables/s2_4_validation_metrics.csv")
    s24_ov = s24.loc[s24.scope.eq("overall") & s24.group.eq("All") & s24.model.isin(["M0", "M1", "M2"])]
    m3_meta = json.loads((root / "output/phase2_models/models/m3_and_sensitivities_config.json").read_text(encoding="utf-8"))["m3"]["validation_metrics"]
    ml_rows = []
    for _, r in s24_ov.iterrows():
        m = str(r["model"])
        ml_rows.append({
            "model": m, "name": MODEL_NAMES[m], "status": "diagnostic", "evaluation_role": "diagnostic",
            "split": "validation", "n": int(r["n"]), "wape_ratio": float(r["wape_ratio"]),
            "serious_mae_usd_2020": float(r["serious_mae_usd_2020"]), "ser_ratio": float(r["ser_ratio"]),
            "serious_share_error_ratio": np.nan, "reason": "Validation 2020 S2.4 (pre-Test diagnostic)",
        })
    ml_rows.append({
        "model": "M3", "name": MODEL_NAMES["M3"], "status": "diagnostic", "evaluation_role": "diagnostic",
        "split": "validation", "n": int(m3_meta["n"]), "wape_ratio": float(m3_meta["wape_ratio"]),
        "serious_mae_usd_2020": float(m3_meta["serious_mae_usd_2020"]), "ser_ratio": float(m3_meta["ser_ratio"]),
        "serious_share_error_ratio": np.nan, "reason": "Validation 2020 M3 OLS+LGBM residual (Jensen-safe)",
    })
    ml_path = staging / "model_ladder_val.parquet"
    pd.DataFrame(ml_rows).to_parquet(ml_path, index=False)

    # 4b. uncertainty_ladder (V0-V4 from Fold 3 Dev / Calibration 2021-2022)
    ro_all = pd.read_parquet(root / "output/phase3_conformal_shap/predictions/rolling_origin_dev_all_v0_v4.parquet")
    ro_cal = ro_all.loc[ro_all.fold.eq(3)].copy()
    ul_rows = []
    for m_code in ("V0", "V1", "V2", "V3", "V4"):
        sub = ro_cal.loc[ro_cal.method.eq(m_code)]
        ul_rows.append({
            "method": m_code, "name": METHOD_NAMES[m_code], "status": "diagnostic", "evaluation_role": "diagnostic",
            "split": "calibration", "n": int(len(sub)), "coverage_ratio": float(sub["covered"].mean()),
            "mean_width_usd_2020": float(sub["width_usd"].mean()),
            "reason": "Rolling-origin Fold 3 Dev (2021-2022, causal pre-Test)",
        })
    ul_path = staging / "uncertainty_ladder_cal.parquet"
    pd.DataFrame(ul_rows).to_parquet(ul_path, index=False)

    # 4c. risk_coverage (Validation 2020 causal V2 CQR)
    rc_demo = rc_val[[
        "strategy", "split", "target_automation_rate", "wape_ratio",
        "ser_ratio", "serious_share_error_ratio", "serious_escalation_recall"
    ]].rename(columns={"target_automation_rate": "automation_rate"}).copy()
    rc_demo["evaluation_role"] = "diagnostic"
    rc_path = staging / "risk_coverage_val.parquet"
    rc_demo = rc_demo[[
        "strategy", "split", "evaluation_role", "automation_rate",
        "wape_ratio", "ser_ratio", "serious_share_error_ratio", "serious_escalation_recall"
    ]]
    rc_demo.to_parquet(rc_path, index=False)

    # 4d. conformal_coverage (Fold 3 Dev 2021-2022 by tier + ALL)
    cc_rows = []
    for m_code in ("V0", "V1", "V2", "V3", "V4"):
        sub_m = ro_cal.loc[ro_cal.method.eq(m_code)]
        for tier in ("ALL", "Dense", "Moderate", "Sparse"):
            sub_t = sub_m if tier == "ALL" else sub_m.loc[sub_m.county_tier.eq(tier)]
            cc_rows.append({
                "method": m_code, "split": "calibration", "evaluation_role": "diagnostic",
                "county_tier": tier, "n": int(len(sub_t)), "coverage_ratio": float(sub_t["covered"].mean()),
                "mean_width_usd_2020": float(sub_t["width_usd"].mean()),
                "median_width_usd_2020": float(sub_t["width_usd"].median()),
                "ci_lower_ratio": np.nan, "ci_upper_ratio": np.nan,
            })
    cc_path = staging / "conformal_coverage_cal.parquet"
    pd.DataFrame(cc_rows).to_parquet(cc_path, index=False)

    # 4e. claim_audit (full ranked Validation 2020 causal V2 CQR; exporter samples safely)
    f2_rank = f2[["id", "county_tier", "pred_usd_2020", "lower_usd", "upper_usd", "width_usd_uncapped"]].copy()
    f2_rank = f2_rank.rename(columns={
        "pred_usd_2020": "y_pred_usd_2020",
        "lower_usd": "lower_usd_2020",
        "upper_usd": "upper_usd_2020",
    })
    f2_rank["split"] = "validation"
    f2_rank["evaluation_role"] = "diagnostic"
    f2_rank = f2_rank.sort_values(["width_usd_uncapped", "id"], kind="stable").reset_index(drop=True)
    n_full = int(len(f2_rank))
    f2_rank["reliability_rank_full"] = np.arange(1, n_full + 1, dtype=np.int64)
    f2_rank["n_ranked_full"] = n_full
    f2_rank["rank_percentile_full"] = f2_rank["reliability_rank_full"] / float(n_full)
    ca_path = staging / "claim_audit_val.parquet"
    f2_rank[[
        "id", "split", "county_tier", "y_pred_usd_2020", "lower_usd_2020", "upper_usd_2020",
        "width_usd_uncapped", "reliability_rank_full", "n_ranked_full", "rank_percentile_full", "evaluation_role"
    ]].to_parquet(ca_path, index=False)

    # Write registry and export demo_ready (sampling 2000 claims keeps bundle well under 10 MB)
    registry = {
        "sources": {
            "model_metrics": {"path": ml_path.relative_to(root).as_posix(), "sha256": _sha256_file(ml_path), "split": "validation", "evaluation_role": "diagnostic"},
            "uncertainty_metrics": {"path": ul_path.relative_to(root).as_posix(), "sha256": _sha256_file(ul_path), "split": "calibration", "evaluation_role": "diagnostic"},
            "risk_coverage": {"path": rc_path.relative_to(root).as_posix(), "sha256": _sha256_file(rc_path), "split": "validation", "evaluation_role": "diagnostic"},
            "conformal_coverage": {"path": cc_path.relative_to(root).as_posix(), "sha256": _sha256_file(cc_path), "split": "calibration", "evaluation_role": "diagnostic"},
            "claim_audit": {"path": ca_path.relative_to(root).as_posix(), "sha256": _sha256_file(ca_path), "split": "validation", "evaluation_role": "diagnostic", "ranking_strategy": "CQR USD-width", "n_ranked_full": n_full},
        }
    }
    reg_path = staging / "pretest_registry.json"
    reg_path.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Remove old .previous backup if present so atomic replace succeeds
    prev = root / "output/phase4_selective/demo_ready.previous"
    if prev.exists():
        import shutil
        shutil.rmtree(prev)
    demo_meta = export_demo(
        project_root=root,
        mode="partial",
        registry_path=reg_path,
        replace=True,
        sample_limit=2000,
    )
    return {
        "paurc_val": paurc_val,
        "paurc_cal": paurc_cal,
        "boot_val": boot_val,
        "boot_cal": boot_cal,
        "fixed_cal": fixed_cal,
        "svi_audit": svi_audit,
        "demo_total_bytes": demo_meta["total_parquet_bytes"],
        "demo_rows": demo_meta["rows"],
    }


if __name__ == "__main__":
    res = run_s4_pretest_and_export()
    print("=== S4.2 PRE-TEST & S4.3 DEMO EXPORT COMPLETED ===")
    print("\n--- pAURC Validation (2020) ---")
    print(res["paurc_val"].to_string(index=False))
    print("\n--- pAURC Calibration (2021-2022) ---")
    print(res["paurc_cal"].to_string(index=False))
    print("\n--- Primary Contrast Bootstrap 80% (Validation) ---")
    print(res["boot_val"].to_string(index=False))
    print("\n--- Primary Contrast Bootstrap 80% (Calibration) ---")
    print(res["boot_cal"].to_string(index=False))
    print("\n--- Fixed-Tau Observed Automation (Calibration) ---")
    print(res["fixed_cal"].to_string(index=False))
    print("\n--- SVI Fairness Audit (Pre-Test) ---")
    print(res["svi_audit"].to_string(index=False))
    print(f"\nDemo bundle exported: {res['demo_total_bytes']} bytes, rows={res['demo_rows']}")
