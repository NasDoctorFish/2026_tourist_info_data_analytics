"""Load 관광산업조사 RAWDATA xlsx files into DuckDB.

Each year ships the same survey data twice under two different industry
classification schemes (관광진흥법 기준 / 관광산업특수분류 기준), and the "관광진흥법
기준" scheme also ships a second time pre-split into one file per 업종
(both as a raw "_업종별_자료" folder for 2023 and a "공개용" folder for 2024).
Those splits were verified to have identical headers / row counts to the single
combined RAW sheet for the same year+scheme (see conversation) -- they are the
same rows, just partitioned by 업종 with (for the 2024 공개용 split) columns
trimmed for public release. To avoid double-counting rows, only the 4 combined
"RAW" files below are imported.

Output tables (one per year x classification scheme, since column layouts differ
year to year): raw_industry_promotion_act_2023/2024, raw_industry_special_class_2023/2024
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"

SOURCES = [
    (
        "raw_industry_promotion_act_2023",
        2023,
        "관광진흥법_기준",
        REPO_ROOT
        / "관광산업조사/DATA_2023년_기준_관광산업조사_RAWDATA_관광진흥법_기준_1736242241105"
        / "DATA_2023년 기준 관광산업조사_RAWDATA_관광진흥법 기준.xlsx",
    ),
    (
        "raw_industry_promotion_act_2024",
        2024,
        "관광진흥법_기준",
        REPO_ROOT
        / "관광산업조사/DATA_2024년_기준_관광산업조사_RAWDATA_관광진흥법_기준_1776995233986"
        / "DATA_2024년 기준 관광산업조사_RAWDATA_관광진흥법 기준.xlsx",
    ),
    (
        "raw_industry_special_class_2023",
        2023,
        "관광산업특수분류_기준",
        REPO_ROOT
        / "관광산업조사/DATA_2023년_기준_관광산업조사_RAWDATA_관광산업특수분류_기준_1736242391486"
        / "DATA_2023년 기준 관광산업조사_RAWDATA.xlsx",
    ),
    (
        "raw_industry_special_class_2024",
        2024,
        "관광산업특수분류_기준",
        REPO_ROOT
        / "관광산업조사/DATA_2024년_기준_관광산업조사_RAWDATA_관광산업특수분류_기준_1767853941209"
        / "DATA_2024년 기준 관광산업조사_RAWDATA_관광산업특수분류 기준.xlsx",
    ),
]


def main() -> None:
    con = duckdb.connect(str(DB_PATH))

    for table_name, year, scheme, path in SOURCES:
        print(f"Reading {path.name} ...")
        df = pd.read_excel(path, sheet_name="RAW", engine="openpyxl")
        df.insert(0, "source_file", path.name)
        df.insert(0, "classification_scheme", scheme)
        df.insert(0, "survey_year", year)

        con.register("_staging_df", df)
        con.execute(f"DROP TABLE IF EXISTS {table_name}")
        con.execute(f"CREATE TABLE {table_name} AS SELECT * FROM _staging_df")
        con.unregister("_staging_df")

        count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        ncols = len(df.columns)
        print(f"  -> {table_name}: {count} rows, {ncols} cols")

    con.close()


if __name__ == "__main__":
    main()
