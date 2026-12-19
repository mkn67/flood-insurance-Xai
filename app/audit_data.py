"""Validated, read-only access to the S4.3 demo bundle."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa

from scripts.phase4_demo_export import FILES, MAX_BYTES, RANKING_STRATEGIES, SCHEMAS, _validate, assert_parquet_split, auto_accept, sha256

STRATEGIES = ("Random", "Predicted-Loss", "CQR USD-width", "Dual-confidence", "Oracle-Error", "Oracle-Serious")
RISK_METRICS = {"WAPE": "wape_ratio", "Serious Error Rate": "ser_ratio",
                "Serious Share Error": "serious_share_error_ratio"}
SOURCE_KEYS = {"model_ladder": "model_metrics", "uncertainty_ladder": "uncertainty_metrics",
               "risk_coverage": "risk_coverage", "conformal_coverage": "conformal_coverage", "claim_audit": "claim_audit"}


class DemoDataError(ValueError):
    pass


def bundle_fingerprint(folder: Path) -> tuple[str, ...]:
    """Hash every published file so Streamlit cache refreshes after a replacement."""
    paths = [folder / "metadata.json", *(folder / f"{name}.parquet" for name in FILES)]
    return tuple(sha256(path) if path.is_file() else "missing" for path in paths)


def load_demo(folder: Path) -> tuple[dict, dict[str, pd.DataFrame]]:
    """Fail closed before displaying any research data from an invalid bundle."""
    try:
        metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        if metadata.get("mode") not in ("partial", "formal") or metadata.get("test_accessed") is not False:
            raise DemoDataError("Invalid mode or Test provenance")
        if not isinstance(metadata.get("sources"), dict) or not isinstance(metadata.get("rows"), dict):
            raise DemoDataError("Missing source or row provenance")
        if not isinstance(metadata.get("output_sha256"), dict):
            raise DemoDataError("Missing output file hashes")
        tables = {}
        total = 0
        # Validate every file and split from metadata before reading any rows.
        for name in FILES:
            path = folder / f"{name}.parquet"
            if not path.is_file() or sha256(path) != metadata["output_sha256"].get(name):
                raise DemoDataError(f"{name}: missing or modified file")
            total += path.stat().st_size
            if path.stat().st_size != metadata.get("bytes", {}).get(name):
                raise DemoDataError(f"{name}: size mismatch")
            assert_parquet_split(path, {"validation", "calibration"}, allow_null=name in ("model_ladder", "uncertainty_ladder"))
        for name in FILES:
            path = folder / f"{name}.parquet"
            frame = pd.read_parquet(path)
            if set(frame.columns) != set(SCHEMAS[name]):
                raise DemoDataError(f"{name}: schema mismatch")
            frame = _validate(name, frame)
            if len(frame) != metadata["rows"].get(name):
                raise DemoDataError(f"{name}: row count mismatch")
            data_rows = frame.loc[frame.status.ne("unavailable")] if name in ("model_ladder", "uncertainty_ladder") else frame
            if len(data_rows) and SOURCE_KEYS[name] not in metadata["sources"]:
                raise DemoDataError(f"{name}: missing source provenance")
            if len(data_rows):
                source = metadata["sources"][SOURCE_KEYS[name]]
                if not isinstance(source, dict) or not all(source.get(key) for key in ("path", "sha256", "split", "evaluation_role")):
                    raise DemoDataError(f"{name}: incomplete source provenance")
                if name == "claim_audit" and source.get("ranking_strategy") not in RANKING_STRATEGIES:
                    raise DemoDataError("claim_audit: ranking strategy provenance missing")
                if "split" in data_rows and not data_rows.split.eq(source["split"]).all():
                    raise DemoDataError(f"{name}: source split mismatch")
                if "evaluation_role" in data_rows and not data_rows.evaluation_role.eq(source["evaluation_role"]).all():
                    raise DemoDataError(f"{name}: source evaluation role mismatch")
            tables[name] = frame
        if total != metadata.get("total_parquet_bytes") or total >= MAX_BYTES:
            raise DemoDataError("Bundle size exceeds contract")
        if metadata["mode"] == "formal":
            required = ("gate3_approved", "rq1_rolling_origin_complete", "v2_cqr_approved", "rq2_resolved", "s4_2_approved")
            if not all(metadata.get("release", {}).get(key) is True for key in required):
                raise DemoDataError("Formal release flags incomplete")
        return metadata, tables
    except (OSError, KeyError, TypeError, ValueError, pa.ArrowException) as exc:
        raise DemoDataError(str(exc)) from exc


def risk_rows(frame: pd.DataFrame, rate: float, strategy: str, *, dual_allowed: bool) -> pd.DataFrame:
    if strategy not in STRATEGIES or (strategy == "Dual-confidence" and not dual_allowed):
        return frame.iloc[0:0].copy()
    return frame.loc[frame.strategy.eq(strategy) & np.isclose(frame.automation_rate, rate, rtol=0, atol=1e-10)].copy()


def available_risk(frame: pd.DataFrame, *, dual_allowed: bool) -> pd.DataFrame:
    if frame.empty:
        return frame
    allowed = STRATEGIES if dual_allowed else tuple(x for x in STRATEGIES if x != "Dual-confidence")
    return frame.loc[frame.strategy.isin(allowed)].copy()


def routing_counts(claims: pd.DataFrame, rate: float) -> dict | None:
    if not 0.60 <= rate <= 0.85:
        raise ValueError("Automation rate must be 60–85%")
    if claims.empty:
        return None
    n_values = claims.n_ranked_full.dropna().unique()
    if len(n_values) != 1 or int(n_values[0]) < len(claims):
        raise DemoDataError("Invalid full-population rank count")
    n = int(n_values[0])
    accepted = math.floor(rate * n)
    return {"target_rate": rate, "actual_rate": accepted / n, "auto_accept": accepted,
            "escalate": n - accepted, "sampled_rows": len(claims)}


def claim_decision(row: pd.Series, rate: float) -> str:
    return "Auto-accept" if bool(auto_accept(pd.DataFrame([row]), rate).iloc[0]) else "Escalate"
