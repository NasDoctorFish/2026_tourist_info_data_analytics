"""Load 외래관광객조사 RAWDATA xlsx files (shipped inside yearly zips) into DuckDB.

Each zip bundles the same raw survey twice, as .xlsx and .SAV -- we use the .xlsx
copy so we don't need an SPSS reader. Zip member names are Korean and were written
by Windows zip tools: most years store them as legacy CP437-mangled bytes that need
re-decoding as CP949, while the 2025 zip already flags its entries as UTF-8 (bit 0x800
in flag_bits). We read the xlsx member straight out of the zip into memory --
no files are extracted to disk.

2021/2022 use an older, unrelated questionnaire design (id/Q1/RQ1/...) with no
matching codebook in code_book/; 2023-2025 share the pnid/MVIT/RVIT/... design that
code_book/2025년_외래관광객조사_코드북.xlsx documents. Each year gets its own table
since column layouts differ year to year.

Output tables: raw_foreign_visitor_2021 ... raw_foreign_visitor_2025
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"
ZIP_DIR = REPO_ROOT / "외래관광객조사"


def _decoded_name(info: zipfile.ZipInfo) -> str:
    if info.flag_bits & 0x800:  # UTF-8 flag set (e.g. 2025 zip)
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except UnicodeDecodeError:
        return info.filename


def _find_xlsx_member(zf: zipfile.ZipFile) -> zipfile.ZipInfo:
    for info in zf.infolist():
        if _decoded_name(info).lower().endswith(".xlsx"):
            return info
    raise FileNotFoundError(f"no .xlsx member found in {zf.filename}")


def main() -> None:
    con = duckdb.connect(str(DB_PATH))

    for zip_path in sorted(ZIP_DIR.glob("*.zip")):
        m = re.match(r"(\d{4})", zip_path.name)
        year = int(m.group(1))
        table_name = f"raw_foreign_visitor_{year}"

        print(f"Reading {zip_path.name} ...")
        with zipfile.ZipFile(zip_path) as zf:
            member = _find_xlsx_member(zf)
            with zf.open(member) as fh:
                buf = io.BytesIO(fh.read())

        df = pd.read_excel(buf, sheet_name=0, engine="openpyxl")
        df.insert(0, "source_file", _decoded_name(member))
        df.insert(0, "survey_year", year)

        con.register("_staging_df", df)
        con.execute(f"DROP TABLE IF EXISTS {table_name}")
        con.execute(f"CREATE TABLE {table_name} AS SELECT * FROM _staging_df")
        con.unregister("_staging_df")

        count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        print(f"  -> {table_name}: {count} rows, {len(df.columns)} cols")

    con.close()


if __name__ == "__main__":
    main()
