import re
from pathlib import Path
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "configs" / "config.yaml"
ETL_SCRIPT_PATH = ROOT / "scripts" / "phase1_gate1_etl.py"
PARQUET_PATH = ROOT / "output" / "data" / "flood_master_clean.parquet"


@pytest.fixture(scope="module")
def cfg():
    assert CONFIG_PATH.exists(), f"Không tìm thấy {CONFIG_PATH}"
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@pytest.fixture(scope="module")
def allowed_features(cfg):
    feats = cfg["features"]
    return (
        feats["openfema_features"]
        + feats["svi_features"]
        + feats["noaa_features"]
    )


@pytest.fixture(scope="module")
def forbidden_set(cfg):
    fb = cfg["forbidden_columns"]
    return set(
        fb["post_event_raw"]
        + fb["current_snapshot"]
        + fb["eval_and_targets"]
    )


def test_config_no_overlap_with_forbidden(cfg, allowed_features, forbidden_set):
    """1. Kiểm tra danh sách cột train X không trùng bất kỳ cột cấm hay target nào."""
    assert len(allowed_features) == len(set(allowed_features)), "Danh sách features bị trùng tên cột!"
    leaked = set(allowed_features) & forbidden_set
    assert not leaked, f"PHÁT HIỆN RÒ RỈ: Các cột cấm nằm trong features X: {leaked}"

    meta_set = set(cfg["metadata_and_ids"])
    overlap_meta = set(allowed_features) & meta_set
    assert not overlap_meta, f"Các cột metadata/ID không được đưa vào features X: {overlap_meta}"


def test_config_matches_etl_script(cfg):
    """2. Kiểm tra chéo config.yaml khớp 100% với hằng số trong scripts/phase1_gate1_etl.py."""
    etl_text = ETL_SCRIPT_PATH.read_text(encoding="utf-8")

    # Kiểm tra cutoff_date và maturity_days
    assert cfg["project"]["cutoff_date"] in etl_text, "cutoff_date trong config không khớp ETL script!"
    assert str(cfg["project"]["maturity_days"]) in etl_text, "maturity_days trong config không khớp ETL script!"

    # Kiểm tra bảng CPI-U khớp từng năm
    for year, val in cfg["cpi_u"]["annual_index"].items():
        pattern = rf"{year}\s*:\s*{val:.3f}"
        assert re.search(pattern, etl_text), f"CPI-U năm {year} ({val}) không khớp với ETL script!"


@pytest.mark.skipif(not PARQUET_PATH.exists(), reason="Chưa có file output/data/flood_master_clean.parquet trên máy")
def test_parquet_schema_and_splits(cfg, allowed_features, forbidden_set):
    """3. Kiểm tra file flood_master_clean.parquet khớp 100% với config.yaml."""
    df = pd.read_parquet(PARQUET_PATH)
    cols = set(df.columns)

    # Toàn bộ cột train X phải tồn tại trong Parquet
    missing_x = set(allowed_features) - cols
    assert not missing_x, f"Parquet thiếu các cột features trong config: {missing_x}"

    # Toàn bộ cột trong Parquet phải nằm trong danh sách khai báo (X + metadata + target)
    declared_cols = (
        set(allowed_features)
        | set(cfg["metadata_and_ids"])
        | {cfg["targets"]["primary_log"], cfg["targets"]["primary_usd"]}
        | set(cfg["targets"]["auxiliary"])
    )
    undeclared = cols - declared_cols
    assert not undeclared, f"Parquet chứa cột lạ chưa khai báo trong config: {undeclared}"

    # Kiểm tra cột cấm hậu sự cố thô không lọt vào Parquet
    raw_post_leaked = cols & set(cfg["forbidden_columns"]["post_event_raw"])
    assert not raw_post_leaked, f"Parquet chứa cột hậu sự cố bị cấm: {raw_post_leaked}"

    # Kiểm tra số dòng từng tập train/validation/calibration/test
    split_counts = df["split_4way"].value_counts().to_dict()
    for split_name in ["train", "validation", "calibration", "test"]:
        expected = cfg["temporal_split"][split_name]["expected_rows"]
        actual = split_counts.get(split_name, 0)
        assert actual == expected, f"Tập {split_name}: kỳ vọng {expected} dòng, thực tế {actual} dòng!"