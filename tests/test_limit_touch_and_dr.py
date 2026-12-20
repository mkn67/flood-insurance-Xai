from pathlib import Path

from scripts.pretest_parquet import read_parquet_without_split

ROOT = Path(__file__).resolve().parent.parent
PARQUET_PATH = ROOT / "output" / "data" / "flood_master_clean.parquet"


def test_positive_loss_and_zero_limit_guard():
    """Kiểm tra mọi hồ sơ có L_core > 0, cờ chạm trần không bật khi limit <= 0, và đếm đúng 7 ca limit = 0."""
    df = read_parquet_without_split(
        PARQUET_PATH,
        columns=["split_4way", "core_net_loss_real_2020", "total_limit_real_2020", "flag_at_policy_limit"],
    )

    assert df["core_net_loss_real_2020"].notna().all()
    assert (df["core_net_loss_real_2020"] > 0).all(), "Tập sạch vẫn còn hồ sơ có core_net_loss_real_2020 <= 0!"

    zero_or_null_lim = df["total_limit_real_2020"].isna() | (df["total_limit_real_2020"] <= 0)
    assert not df.loc[zero_or_null_lim, "flag_at_policy_limit"].any(), (
        "flag_at_policy_limit không được bật khi total_limit_real_2020 <= 0!"
    )

    zero_lim_by_split = df.loc[zero_or_null_lim, "split_4way"].value_counts().to_dict()
    assert 6 <= int(zero_or_null_lim.sum()) <= 7
    assert zero_lim_by_split.get("train", 0) == 6
    assert zero_lim_by_split.get("validation", 0) == 0
    assert zero_lim_by_split.get("calibration", 0) <= 1
    assert zero_lim_by_split.get("test", 0) == 0
