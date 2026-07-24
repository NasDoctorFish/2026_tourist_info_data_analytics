"""Aggregate 관광산업조사_관광진흥법기준 (2024) raw data by 시도 (ARA) into a
region-level industry-scale summary, weighted by the survey weight WT to
approximate the true population of businesses/employment (not just the raw
survey sample counts).

Output table: industry_region_summary(
    sido_code, sido_name,
    n_business_sample,      -- raw sample size (unweighted business count)
    n_business_weighted,    -- WT-weighted estimated business population
    n_employment_weighted,  -- WT-weighted estimated total employment (Q5_9_1)
)
"""
from __future__ import annotations

from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"


def main() -> None:
    con = duckdb.connect(str(DB_PATH))

    con.execute("DROP TABLE IF EXISTS industry_region_summary")
    con.execute(
        """
        CREATE TABLE industry_region_summary AS
        SELECT
            r.ARA AS sido_code,
            c.code_label AS sido_name,
            COUNT(*) AS n_business_sample,
            SUM(r.WT) AS n_business_weighted,
            SUM(r.WT * r.Q5_9_1) AS n_employment_weighted
        FROM raw_industry_promotion_act_2024 r
        JOIN (
            SELECT DISTINCT code, code_label
            FROM codes
            WHERE var_name = 'ARA' AND dataset = '관광산업조사'
        ) c ON CAST(c.code AS INTEGER) = r.ARA
        GROUP BY r.ARA, c.code_label
        ORDER BY r.ARA
        """
    )

    df = con.execute("SELECT * FROM industry_region_summary").fetchdf()
    print(df.to_string(index=False))
    con.close()


if __name__ == "__main__":
    main()
