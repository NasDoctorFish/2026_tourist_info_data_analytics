"""Parse the 외래관광객조사 codebook XLSX.

Sheet '항목정의서': 연번, 변수명, 연번(dup), 변수설명, 데이터형태, 데이터 공개
Sheet '코드':       연번, 변수명, 변수설명, 코드, 코드값 설명  (merged-cell style: blanks
                    mean "same as row above" and must be forward-filled)

Output: two Polars DataFrames.
  variables_df: dataset, var_name, var_desc, data_type, is_public, source_file
  codes_df:     dataset, var_name, code, code_label, source_file
"""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import polars as pl

DATASET = "외래관광객조사"


def _s(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def extract(xlsx_path: str | Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    xlsx_path = Path(xlsx_path)
    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)

    var_rows = []
    ws = wb["항목정의서"]
    rows = ws.iter_rows(values_only=True)
    next(rows)  # header: 연번, 변수명, 연번, 변수설명, 데이터형태, 데이터 공개
    for row in rows:
        if not row or row[1] is None:
            continue
        var_rows.append(
            {
                "dataset": DATASET,
                "var_name": _s(row[1]),
                "var_desc": _s(row[3]),
                "data_type": _s(row[4]),
                "is_public": _s(row[5]),
                "source_file": xlsx_path.name,
            }
        )

    code_rows = []
    ws = wb["코드"]
    rows = ws.iter_rows(values_only=True)
    next(rows)  # header: 연번, 변수명, 변수설명, 코드, 코드값 설명
    cur_var_name = ""
    for row in rows:
        if not row:
            continue
        if row[1] is not None:
            cur_var_name = _s(row[1])
        if row[3] is None or not cur_var_name:
            continue
        code_rows.append(
            {
                "dataset": DATASET,
                "var_name": cur_var_name,
                "code": _s(row[3]),
                "code_label": _s(row[4]),
                "source_file": xlsx_path.name,
            }
        )

    wb.close()
    variables_df = pl.DataFrame(var_rows)
    codes_df = pl.DataFrame(code_rows)
    return variables_df, codes_df


if __name__ == "__main__":
    variables_df, codes_df = extract("code_book/2025년_외래관광객조사_코드북.xlsx")
    print(variables_df)
    print(codes_df)
    print("variables:", variables_df.height, "codes:", codes_df.height)
