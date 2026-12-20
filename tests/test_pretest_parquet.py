import pandas as pd

from scripts import pretest_parquet


def test_mixed_test_row_group_is_never_read(monkeypatch):
    read_groups = []

    class FakeTable:
        def __init__(self, rows):
            self.rows = rows

        def to_pandas(self):
            return pd.DataFrame({"split_4way": self.rows})

    class FakeParquet:
        num_row_groups = 4
        schema_arrow = type(
            "Schema",
            (),
            {
                "get_field_index": lambda self, name: {
                    "split_4way": 0,
                    "yearOfLoss": 1,
                }[name],
                "names": ["split_4way", "yearOfLoss"],
            },
        )()

        def __init__(self, path):
            groups = [
                ("train", "train"),
                ("calibration", "validation"),
                ("calibration", "test"),
                ("test", "test"),
            ]
            years = [(2015, 2017), (2019, 2022), (2022, 2024), (2023, 2024)]
            self.metadata = type(
                "Metadata",
                (),
                {
                    "row_group": lambda self, index: type(
                        "RowGroup",
                        (),
                        {
                        "column": lambda self, column: type(
                            "Column",
                            (),
                            {
                                "statistics": type(
                                    "Stats",
                                    (),
                                    {
                                        "min": (
                                            groups[index][0]
                                            if column == 0
                                            else years[index][0]
                                        ),
                                        "max": (
                                            groups[index][1]
                                            if column == 0
                                            else years[index][1]
                                        ),
                                        "null_count": 0,
                                    },
                                )()
                            },
                        )()
                        },
                    )()
                },
            )()

        def read_row_group(self, index, columns=None):
            read_groups.append(index)
            return FakeTable(["train"] if index == 0 else ["validation"])

    monkeypatch.setattr(pretest_parquet.pq, "ParquetFile", FakeParquet)
    rows = pretest_parquet.read_parquet_without_split("unused.parquet")

    assert read_groups == [0, 1]
    assert "test" not in set(rows["split_4way"])
