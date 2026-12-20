"""Read pre-Test Parquet row groups without loading lockbox rows."""

from pathlib import Path
from typing import Sequence

import pandas as pd
import pyarrow.parquet as pq


def read_parquet_without_split(
    path: Path,
    *,
    forbidden_split: str = "test",
    forbidden_year_min: int | None = 2023,
    columns: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Read row groups only when their statistics exclude the forbidden split.

    Mixed, null, or missing split statistics fail closed and are not read.
    """
    parquet = pq.ParquetFile(path)
    split_index = parquet.schema_arrow.get_field_index("split_4way")
    if split_index < 0:
        raise ValueError("Parquet is missing split_4way")

    safe_groups = []
    for index in range(parquet.num_row_groups):
        stats = parquet.metadata.row_group(index).column(split_index).statistics
        if stats is None or stats.null_count:
            continue
        minimum, maximum = str(stats.min), str(stats.max)
        if minimum <= forbidden_split <= maximum:
            year_index = parquet.schema_arrow.get_field_index("yearOfLoss")
            if forbidden_year_min is None or year_index < 0:
                continue
            year_stats = parquet.metadata.row_group(index).column(year_index).statistics
            if (
                year_stats is None
                or year_stats.null_count
                or year_stats.max >= forbidden_year_min
            ):
                continue
        safe_groups.append(index)

    frames = [
        parquet.read_row_group(index, columns=columns).to_pandas()
        for index in safe_groups
    ]
    if frames:
        return pd.concat(frames, ignore_index=True)
    names = list(columns) if columns is not None else parquet.schema_arrow.names
    return pd.DataFrame(columns=names)


def assert_no_forbidden_split_in_footer(
    path: Path,
    *,
    forbidden_split: str = "test",
    forbidden_year_min: int | None = 2023,
) -> int:
    """Fail closed if any Parquet row group could contain the forbidden split."""
    parquet = pq.ParquetFile(path)
    split_index = parquet.schema_arrow.get_field_index("split_4way")
    if split_index < 0:
        raise ValueError(f"{path}: missing split_4way column")
    year_index = parquet.schema_arrow.get_field_index("yearOfLoss")
    for index in range(parquet.num_row_groups):
        stats = parquet.metadata.row_group(index).column(split_index).statistics
        if stats is None or stats.null_count:
            raise ValueError(f"{path}: row group {index} has missing/null split_4way stats")
        minimum, maximum = str(stats.min), str(stats.max)
        if minimum <= forbidden_split <= maximum:
            # Lexicographically 'calibration' < 'test' < 'validation', so a
            # mixed pre-Test row group needs yearOfLoss stats to rule out Test.
            if forbidden_year_min is None or year_index < 0:
                raise ValueError(
                    f"{path}: row group {index} may contain forbidden split '{forbidden_split}' "
                    f"(range [{minimum}, {maximum}])"
                )
            ystats = parquet.metadata.row_group(index).column(year_index).statistics
            if ystats is None or ystats.null_count or ystats.max >= forbidden_year_min:
                raise ValueError(
                    f"{path}: row group {index} may contain forbidden split '{forbidden_split}' "
                    f"or year >= {forbidden_year_min}"
                )
        elif forbidden_year_min is not None and year_index >= 0:
            ystats = parquet.metadata.row_group(index).column(year_index).statistics
            if ystats is None or ystats.null_count or ystats.max >= forbidden_year_min:
                raise ValueError(
                    f"{path}: row group {index} may contain year >= {forbidden_year_min}"
                )
    return int(parquet.metadata.num_rows)


def resolve_pretest_parquet(root: Path, config: dict) -> Path:
    """Resolve the physically Test-free pre-Test parquet path and verify its footer."""
    rel = config.get("paths", {}).get("pretest_parquet", "output/data/flood_master_pretest.parquet")
    path = root / rel
    if not path.is_file():
        raise FileNotFoundError(
            f"Physically isolated pre-Test parquet not found: {path}. "
            "Run `python scripts/phase1_gate1_etl.py --export-splits`."
        )
    assert_no_forbidden_split_in_footer(path)
    return path
