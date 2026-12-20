from pathlib import Path
import pandas as pd
import yaml

from scripts.pretest_parquet import read_parquet_without_split

ROOT = Path(__file__).resolve().parent.parent
SVI_CFG_PATH = ROOT / "configs" / "svi_release.yaml"
PARQUET_PATH = ROOT / "output" / "data" / "flood_master_clean.parquet"


def test_svi_release_schedule_and_zero_lookahead():
    """Kiểm tra ngày phát hành SVI luôn đứng trước hiệu lực & trước dateOfLoss, và CT 2022 fallback = 0 unmatched."""
    assert SVI_CFG_PATH.exists(), f"Không tìm thấy {SVI_CFG_PATH}"
    with SVI_CFG_PATH.open("r", encoding="utf-8") as f:
        svi_cfg = yaml.safe_load(f)

    release_dates = {}
    for yr, meta in svi_cfg["vintages"].items():
        rel = pd.Timestamp(meta["atsdr_release_date"])
        eff = pd.Timestamp(meta["effective_from"])
        assert rel < eff, f"SVI {yr}: atsdr_release_date ({rel}) phải nhỏ hơn effective_from ({eff})!"
        release_dates[int(yr)] = rel

    df = read_parquet_without_split(
        PARQUET_PATH,
        columns=["loss_date", "state", "svi_vintage", "flag_svi_matched"],
    )
    assert df["svi_vintage"].notna().all(), "Có hồ sơ bị thiếu svi_vintage!"

    loss_dt = pd.to_datetime(df["loss_date"])
    rel_dt = df["svi_vintage"].astype(int).map(release_dates)
    assert rel_dt.notna().all(), "svi_vintage chứa giá trị không khai báo trong configs/svi_release.yaml!"
    assert (rel_dt < loss_dt).all(), "PHÁT HIỆN LOOK-AHEAD SVI: có hồ sơ dùng SVI phát hành sau loss_date!"

    ct_unmatched = df[(df["state"] == "CT") & (~df["flag_svi_matched"])]
    assert len(ct_unmatched) == 0, (
        f"Connecticut vẫn còn {len(ct_unmatched)} hồ sơ chưa khớp SVI sau fallback 2022->2020!"
    )
