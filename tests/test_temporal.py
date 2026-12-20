from pathlib import Path
import pandas as pd

from scripts.pretest_parquet import read_parquet_without_split

ROOT = Path(__file__).resolve().parent.parent
PARQUET_PATH = ROOT / "output" / "data" / "flood_master_clean.parquet"
ETL_SCRIPT_PATH = ROOT / "scripts" / "phase1_gate1_etl.py"


def test_temporal_bounds_and_strict_split_order():
    """Kiểm tra biên thời gian, ngưỡng trưởng thành >= 180 ngày và thứ tự không chồng lấn giữa 4 tập."""
    df = read_parquet_without_split(
        PARQUET_PATH,
        columns=["loss_date", "age_days_at_snap", "split_4way"],
    )
    df["loss_date"] = pd.to_datetime(df["loss_date"])

    assert df["loss_date"].min() >= pd.Timestamp("2015-01-01")
    assert df["loss_date"].max() <= pd.Timestamp("2024-12-05")
    assert (df["age_days_at_snap"] >= 180).all(), "Có hồ sơ chưa đủ ngưỡng trưởng thành >= 180 ngày!"

    bounds = df.groupby("split_4way")["loss_date"].agg(["min", "max"])
    assert bounds.loc["train", "max"] < bounds.loc["validation", "min"]
    assert bounds.loc["validation", "max"] < bounds.loc["calibration", "min"]


def test_noaa_five_year_lag_strictly_prior():
    """Kiểm tra cả 2 bảng NOAA (hạt CZ_TYPE='C' & bang CZ_TYPE='Z') chỉ gom cửa sổ [year-5, year-1]."""
    etl_text = ETL_SCRIPT_PATH.read_text(encoding="utf-8")
    lag_pattern = "BETWEEN (g.target_year - 5) AND (g.target_year - 1)"
    assert etl_text.count(lag_pattern) >= 2, (
        "Cả t_noaa_5yr_lag và t_noaa_state_5yr_lag phải lọc đúng cửa sổ trước yearOfLoss!"
    )
