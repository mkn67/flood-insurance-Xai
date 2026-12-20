import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from scripts import pretest_calibration_handoff as handoff_module


def _write_handoff(artifact: Path, handoff_path: Path, rows=2):
    handoff_path.write_text(
        json.dumps(
            {
                "artifact_path": str(artifact.resolve()),
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest().upper(),
                "row_count": rows,
                "review_status": "approved",
                "reviewer_name": "Independent Data Reviewer",
                "reviewed_at": "2026-12-20T00:00:00Z",
                "review_evidence": "review-ticket-123",
                "source_description": "Physically separated upstream Calibration export",
                "source_filter_applied_before_test_read": True,
                "mixed_row_group_used": False,
            }
        ),
        encoding="utf-8",
    )


def _calibration_rows(ids):
    loss = [100.0 + i for i in range(len(ids))]
    return pd.DataFrame(
        {
            "id": ids,
            "split_4way": ["calibration"] * len(ids),
            "yearOfLoss": [2022] * len(ids),
            "loss_date": pd.to_datetime(["2022-06-01"] * len(ids)),
            "county_fips": ["01001"] * len(ids),
            "eval_flood_event": ["none"] * len(ids),
            "total_limit_real_2020": [500.0] * len(ids),
            "x": [float(i) for i in range(len(ids))],
            "y_log_core_real": np.log1p(loss),
            "core_net_loss_real_2020": loss,
        }
    )


def test_valid_reviewed_physical_calibration_artifact_is_accepted(tmp_path):
    artifact = tmp_path / "calibration_2022.parquet"
    handoff = tmp_path / "handoff.json"
    _calibration_rows(["cal-1", "cal-2"]).to_parquet(artifact, index=False)
    _write_handoff(artifact, handoff)

    rows = handoff_module.validate_calibration_handoff(
        artifact,
        handoff,
        {"cal-1", "cal-2"},
        list(_calibration_rows(["x"]).columns),
        expected_rows=2,
    )

    assert len(rows) == 2
    assert set(rows.split_4way) == {"calibration"}
    assert set(rows.yearOfLoss) == {2022}


def test_mixed_calibration_test_artifact_is_rejected_before_row_read(tmp_path, monkeypatch):
    artifact = tmp_path / "mixed.parquet"
    handoff = tmp_path / "handoff.json"
    rows = _calibration_rows(["cal-1", "test-1"])
    rows.loc[1, "split_4way"] = "test"
    rows.loc[1, "yearOfLoss"] = 2023
    rows.to_parquet(artifact, index=False, row_group_size=2)
    _write_handoff(artifact, handoff)
    called = False

    def fail_if_rows_read(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Unsafe mixed artifact row data was read")

    monkeypatch.setattr(handoff_module.pd, "read_parquet", fail_if_rows_read)
    with pytest.raises(ValueError, match="not provably Calibration 2022"):
        handoff_module.validate_calibration_handoff(
            artifact,
            handoff,
            {"cal-1", "test-1"},
            list(rows.columns),
            expected_rows=2,
        )
    assert called is False


def test_wrong_hash_is_rejected_after_footer_preflight(tmp_path):
    artifact = tmp_path / "calibration.parquet"
    handoff = tmp_path / "handoff.json"
    _calibration_rows(["cal-1", "cal-2"]).to_parquet(artifact, index=False)
    _write_handoff(artifact, handoff)
    data = json.loads(handoff.read_text(encoding="utf-8"))
    data["sha256"] = "0" * 64
    handoff.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        handoff_module.validate_calibration_handoff(
            artifact,
            handoff,
            {"cal-1", "cal-2"},
            list(_calibration_rows(["x"]).columns),
            expected_rows=2,
        )


def test_build_pretest_dataset_is_deterministic_and_never_overwrites(tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "features": {"openfema_features": ["x"], "svi_features": [], "noaa_features": []},
                "targets": {"primary_log": "y_log_core_real", "primary_usd": "core_net_loss_real_2020"},
                "temporal_split": {
                    "train": {"expected_rows": 1},
                    "validation": {"expected_rows": 1},
                    "calibration": {"expected_rows": 2},
                },
            }
        ),
        encoding="utf-8",
    )
    safe = pd.concat(
        [
            _calibration_rows(["train-1"]).assign(split_4way="train", yearOfLoss=2015),
            _calibration_rows(["val-1"]).assign(split_4way="validation", yearOfLoss=2020),
        ],
        ignore_index=True,
    )
    master = tmp_path / "safe_master.parquet"
    split_index = tmp_path / "split_index.parquet"
    safe.to_parquet(master, index=False)
    pd.concat(
        [safe[["id", "split_4way", "yearOfLoss"]], pd.DataFrame(
            {"id": ["cal-1", "cal-2"], "split_4way": ["calibration"] * 2, "yearOfLoss": [2022] * 2}
        )],
        ignore_index=True,
    ).to_parquet(split_index, index=False)
    artifact = tmp_path / "calibration_2022.parquet"
    _calibration_rows(["cal-1", "cal-2"]).to_parquet(artifact, index=False)
    handoff = tmp_path / "handoff.json"
    _write_handoff(artifact, handoff)
    output = tmp_path / "pretest.parquet"

    provenance = handoff_module.build_pretest_dataset(
        master_path=master,
        split_index_path=split_index,
        config_path=config_path,
        artifact_path=artifact,
        handoff_path=handoff,
        output_path=output,
        expected_missing_rows=2,
    )

    result = pd.read_parquet(output)
    assert len(result) == 4
    assert set(result.split_4way) == {"train", "validation", "calibration"}
    assert provenance["test_rows_included"] is False
    with pytest.raises(FileExistsError, match="refusing overwrite"):
        handoff_module.build_pretest_dataset(
            master_path=master,
            split_index_path=split_index,
            config_path=config_path,
            artifact_path=artifact,
            handoff_path=handoff,
            output_path=output,
            expected_missing_rows=2,
        )
