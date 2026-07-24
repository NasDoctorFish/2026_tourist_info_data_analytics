"""Build the unified column-information DuckDB database from all three codebooks.

Run:
    python src/build_column_db.py

Produces db/column_info.duckdb with:
  variables      -- one row per variable/column across all three datasets
  codes          -- one row per code value (관광산업조사 + 외래관광객조사 only;
                     국민여행조사's code lists are embedded as free text in
                     variables.item_note since that codebook has no separate code table)
  region_codes   -- 시도/시군구 코드 (국민여행조사 codebook only)
  country_codes  -- 국가 코드 (국민여행조사 codebook only)
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import polars as pl

from extract_foreign_visitor_codebook import extract as extract_foreign_visitor
from extract_industry_codebook import extract as extract_industry
from extract_national_travel_codebook import extract as extract_national_travel

REPO_ROOT = Path(__file__).resolve().parent.parent
CODE_BOOK_DIR = REPO_ROOT / "code_book"
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"


def main() -> None:
    print("Parsing 관광산업조사 codebook...")
    industry_vars, industry_codes = extract_industry(
        CODE_BOOK_DIR / "2024년 기준 관광산업조사코드북.pdf"
    )

    print("Parsing 외래관광객조사 codebook...")
    foreign_vars, foreign_codes = extract_foreign_visitor(
        CODE_BOOK_DIR / "2025년_외래관광객조사_코드북.xlsx"
    )

    print("Parsing 국민여행조사 codebook (this takes a bit, ~113 pages of word-level parsing)...")
    travel_vars, region_codes, country_codes = extract_national_travel(
        CODE_BOOK_DIR / "2025년_국민여행조사_코드북..pdf"
    )

    variables = pl.concat(
        [
            industry_vars.rename({"raw_value": "raw_value"}),
            foreign_vars,
            travel_vars.rename({"var_type": "var_type", "item_note": "item_note"}),
        ],
        how="diagonal_relaxed",
    ).select(
        [
            "dataset",
            pl.col("section") if "section" in travel_vars.columns else pl.lit(None).alias("section"),
            "var_name",
            "var_desc",
            "data_type",
            "is_public",
            "var_type",
            "item_note",
            "stat_no",
            "raw_value",
            "page_no",
            "source_file",
        ]
    )

    codes = pl.concat([industry_codes, foreign_codes], how="diagonal_relaxed")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE TABLE variables AS SELECT * FROM variables")
    con.execute("CREATE TABLE codes AS SELECT * FROM codes")
    con.execute("CREATE TABLE region_codes AS SELECT * FROM region_codes")
    con.execute("CREATE TABLE country_codes AS SELECT * FROM country_codes")

    con.execute("CREATE INDEX idx_variables_dataset ON variables(dataset)")
    con.execute("CREATE INDEX idx_variables_varname ON variables(var_name)")
    con.execute("CREATE INDEX idx_codes_varname ON codes(var_name)")

    print("\n=== column_info.duckdb summary ===")
    for table in ["variables", "codes", "region_codes", "country_codes"]:
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:14s} {count:6d} rows")

    print("\nvariables by dataset:")
    print(con.execute("SELECT dataset, COUNT(*) FROM variables GROUP BY dataset").fetchdf())

    con.close()
    print(f"\nSaved to {DB_PATH}")


if __name__ == "__main__":
    main()
