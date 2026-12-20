"""Validate and assemble a physically Test-free Calibration 2022 handoff."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import yaml

if __package__:
    from .pretest_parquet import read_parquet_without_split
else:
    from pretest_parquet import read_parquet_without_split


EXPECTED_MISSING_ROWS = 8_798
REVIEW_FIELDS = (
    "review_status",
    "reviewer_name",
    "reviewed_at",
    "review_evidence",
    "source_description",
    "source_filter_applied_before_test_read",
    "mixed_row_group_used",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def required_pretest_columns(config: dict[str, Any]) -> list[str]:
    feature_groups = config["features"]
    features = (
        feature_groups["openfema_features"]
        + feature_groups["svi_features"]
        + feature_groups["noaa_features"]
    )
    required = [
        "id",
        "split_4way",
        "yearOfLoss",
        "loss_date",
        "county_fips",
        "eval_flood_event",
        "total_limit_real_2020",
        config["targets"]["primary_log"],
        config["targets"]["primary_usd"],
        *config["targets"].get("auxiliary", []),
        *features,
    ]
    return list(dict.fromkeys(required))


def _expected_missing_ids(
    master_path: Path,
    split_index_path: Path,
    expected_rows: int,
) -> set[Any]:
    safe_master = read_parquet_without_split(
        master_path, columns=["id", "split_4way", "yearOfLoss"]
    )
    split_index = read_parquet_without_split(
        split_index_path, columns=["id", "split_4way", "yearOfLoss"]
    )
    if safe_master.id.isna().any() or not safe_master.id.is_unique:
        raise ValueError("Safe master IDs must be non-null and unique")
    if split_index.id.isna().any() or not split_index.id.is_unique:
        raise ValueError("Non-Test split-index IDs must be non-null and unique")
    if "test" in set(split_index.split_4way.dropna()):
        raise ValueError("Split index unexpectedly contains Test rows")
    absent = split_index.loc[~split_index.id.isin(set(safe_master.id))]
    if len(absent) != expected_rows:
        raise ValueError(
            f"Expected {expected_rows} missing safe IDs, found {len(absent)}"
        )
    if set(absent.split_4way) != {"calibration"} or set(absent.yearOfLoss) != {2022}:
        raise ValueError("Missing safe IDs are not exactly Calibration 2022")
    return set(absent.id)


def _validate_footer(
    artifact_path: Path,
    *,
    required_columns: list[str],
    expected_rows: int,
) -> None:
    parquet = pq.ParquetFile(artifact_path)
    if parquet.metadata.num_rows != expected_rows:
        raise ValueError(
            f"Artifact row count mismatch: expected {expected_rows}, "
            f"found {parquet.metadata.num_rows}"
        )
    missing = set(required_columns) - set(parquet.schema_arrow.names)
    if missing:
        raise ValueError(f"Calibration handoff missing columns: {sorted(missing)}")

    split_index = parquet.schema_arrow.get_field_index("split_4way")
    year_index = parquet.schema_arrow.get_field_index("yearOfLoss")
    for index in range(parquet.num_row_groups):
        group = parquet.metadata.row_group(index)
        split_stats = group.column(split_index).statistics
        year_stats = group.column(year_index).statistics
        if (
            split_stats is None
            or year_stats is None
            or split_stats.null_count != 0
            or year_stats.null_count != 0
            or str(split_stats.min) != "calibration"
            or str(split_stats.max) != "calibration"
            or int(year_stats.min) != 2022
            or int(year_stats.max) != 2022
        ):
            raise ValueError(
                f"Row group {index} is not provably Calibration 2022; refusing row read"
            )


def validate_calibration_handoff(
    artifact_path: Path,
    handoff_path: Path,
    expected_ids: set[Any],
    required_columns: list[str],
    *,
    expected_rows: int = EXPECTED_MISSING_ROWS,
) -> pd.DataFrame:
    """Check provenance declarations and footer before reading artifact rows.

    Human review of the handoff evidence is still mandatory; this function
    verifies declared values and physical Parquet row-group boundaries only.
    """
    artifact_path = artifact_path.resolve()
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    if Path(handoff.get("artifact_path", "")).resolve() != artifact_path:
        raise ValueError("Handoff artifact path does not match requested file")
    if handoff.get("row_count") != expected_rows:
        raise ValueError("Handoff row_count does not match expected missing rows")
    if any(key not in handoff or handoff[key] is None for key in REVIEW_FIELDS):
        raise ValueError("Handoff lacks required source/reviewer evidence fields")
    if handoff["review_status"] != "approved":
        raise ValueError("Calibration handoff has not been independently approved")
    if handoff["source_filter_applied_before_test_read"] is not True:
        raise ValueError("Source was not attested as filtered before Test access")
    if handoff["mixed_row_group_used"] is not False:
        raise ValueError("Handoff used the mixed Calibration/Test row group")

    _validate_footer(
        artifact_path,
        required_columns=required_columns,
        expected_rows=expected_rows,
    )
    declared_hash = handoff.get("sha256")
    if not isinstance(declared_hash, str) or declared_hash.upper() != _sha256(artifact_path):
        raise ValueError("Calibration handoff SHA-256 mismatch")
    artifact = pd.read_parquet(artifact_path, columns=required_columns)
    if artifact.id.isna().any() or not artifact.id.is_unique:
        raise ValueError("Calibration handoff IDs must be non-null and unique")
    if set(artifact.id) != expected_ids:
        raise ValueError("Calibration handoff IDs do not match the safe missing-ID set")
    if set(artifact.split_4way) != {"calibration"} or set(artifact.yearOfLoss) != {2022}:
        raise ValueError("Calibration handoff contains rows outside Calibration 2022")
    if artifact.loss_date.isna().any() or artifact.county_fips.isna().any():
        raise ValueError("Calibration handoff has missing loss dates or county keys")
    if not pd.to_datetime(artifact.loss_date, errors="coerce").dt.year.eq(2022).all():
        raise ValueError("Calibration handoff loss dates must be in 2022")

    y_log = pd.to_numeric(artifact["y_log_core_real"], errors="coerce").to_numpy(float)
    y_usd = pd.to_numeric(artifact["core_net_loss_real_2020"], errors="coerce").to_numpy(float)
    if not np.isfinite(y_log).all() or not np.isfinite(y_usd).all() or (y_usd <= 0).any():
        raise ValueError("Calibration targets must be finite with positive USD losses")
    if not np.allclose(y_log, np.log1p(y_usd), rtol=1e-8, atol=1e-8):
        raise ValueError("Calibration log and USD targets disagree")
    policy_limit = pd.to_numeric(
        artifact["total_limit_real_2020"], errors="coerce"
    ).to_numpy(float)
    if not np.isfinite(policy_limit).all() or (policy_limit < 0).any():
        raise ValueError("Policy limits must be finite and nonnegative")
    return artifact


def build_pretest_dataset(
    *,
    master_path: Path,
    split_index_path: Path,
    config_path: Path,
    artifact_path: Path,
    handoff_path: Path,
    output_path: Path,
    expected_missing_rows: int = EXPECTED_MISSING_ROWS,
) -> dict[str, Any]:
    """Assemble a new non-Test dataset after handoff review; never overwrite."""
    output_path = output_path.resolve()
    provenance_path = output_path.with_suffix(output_path.suffix + ".provenance.json")
    temp_path = output_path.with_name(output_path.name + ".tmp")
    provenance_temp_path = provenance_path.with_name(provenance_path.name + ".tmp")
    if output_path.exists() or provenance_path.exists() or temp_path.exists():
        raise FileExistsError("Pre-Test output or provenance already exists; refusing overwrite")
    if provenance_temp_path.exists():
        raise FileExistsError("Temporary provenance exists; refusing overwrite")
    if not output_path.parent.is_dir():
        raise FileNotFoundError(f"Output directory must already exist: {output_path.parent}")

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    columns = required_pretest_columns(config)
    missing_ids = _expected_missing_ids(
        master_path, split_index_path, expected_missing_rows
    )
    calibration = validate_calibration_handoff(
        artifact_path,
        handoff_path,
        missing_ids,
        columns,
        expected_rows=expected_missing_rows,
    )
    safe_master = read_parquet_without_split(master_path, columns=columns)
    if set(safe_master.split_4way.dropna()) - {"train", "validation", "calibration"}:
        raise ValueError("Safe master rows include an unexpected split")
    if set(safe_master.id) & set(calibration.id):
        raise ValueError("Calibration handoff overlaps safe master IDs")

    pretest = pd.concat(
        [safe_master[columns], calibration[columns]], ignore_index=True
    ).sort_values("id", kind="stable").reset_index(drop=True)
    split_counts = pretest.split_4way.value_counts().to_dict()
    expected = {
        split: int(config["temporal_split"][split]["expected_rows"])
        for split in ("train", "validation", "calibration")
    }
    if split_counts != expected:
        raise ValueError(f"Pre-Test split counts mismatch: expected {expected}, got {split_counts}")
    if pretest.id.isna().any() or not pretest.id.is_unique:
        raise ValueError("Pre-Test dataset IDs must be non-null and unique")

    pretest.to_parquet(temp_path, index=False, compression="zstd")
    output_hash = _sha256(temp_path)
    os.replace(temp_path, output_path)
    provenance = {
        "artifact": str(output_path),
        "sha256": output_hash,
        "row_count": len(pretest),
        "split_counts": split_counts,
        "source_calibration_artifact": str(artifact_path.resolve()),
        "source_calibration_sha256": _sha256(artifact_path.resolve()),
        "reviewer": handoff["reviewer_name"],
        "review_evidence": handoff["review_evidence"],
        "split_index": str(split_index_path.resolve()),
        "split_index_sha256": _sha256(split_index_path.resolve()),
        "safe_master_rows_used": len(safe_master),
        "test_rows_included": False,
        "master_source_read_policy": "footer-guarded pre-Test row groups only",
    }
    provenance_temp_path.write_text(
        json.dumps(provenance, indent=2, sort_keys=True), encoding="utf-8"
    )
    os.replace(provenance_temp_path, provenance_path)
    return provenance


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Validate a reviewed Calibration 2022 handoff and build a new Pre-Test dataset"
    )
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--handoff", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "output/data/flood_master_pretest_v1.parquet",
    )
    args = parser.parse_args()
    result = build_pretest_dataset(
        master_path=root / "output/data/flood_master_clean.parquet",
        split_index_path=root / "output/phase2_models/tables/split_index.parquet",
        config_path=root / "configs/config.yaml",
        artifact_path=args.artifact,
        handoff_path=args.handoff,
        output_path=args.output,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
