from pathlib import Path
import pandas as pd
import yaml

from scripts.pretest_parquet import read_parquet_without_split

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "configs" / "config.yaml"
PARQUET_PATH = ROOT / "output" / "data" / "flood_master_clean.parquet"


def test_split_integrity_and_unique_ids():
    """Kiểm tra tính toàn vẹn ID duy nhất, không NULL split_4way, đúng tập năm & số dòng từng split."""
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    df = read_parquet_without_split(
        PARQUET_PATH, columns=["id", "yearOfLoss", "split_4way"]
    )

    assert df["id"].notna().all(), "Cột id có giá trị NULL!"
    assert df["id"].is_unique, "Cột id bị trùng lặp!"
    assert df["split_4way"].notna().all(), "Cột split_4way có giá trị NULL!"
    assert "test" not in set(df["split_4way"])

    split_counts = df["split_4way"].value_counts().to_dict()
    for split_name in ["train", "validation", "calibration"]:
        spec = cfg["temporal_split"][split_name]
        expected_rows = spec["expected_rows"]
        expected_years = set(spec["years"])

        actual_rows = split_counts.get(split_name, 0)
        if split_name in {"train", "validation"}:
            assert actual_rows == expected_rows, f"{split_name}: expected {expected_rows}, got {actual_rows}"
        else:
            assert actual_rows <= expected_rows, f"{split_name}: got more rows than configured"

        actual_years = set(df.loc[df["split_4way"] == split_name, "yearOfLoss"].unique().tolist())
        if split_name in {"train", "validation"}:
            assert actual_years == expected_years, f"{split_name} years: expected {expected_years}, got {actual_years}"
        else:
            assert actual_years.issubset(expected_years)
