"""Parse the 관광산업조사 codebook PDF (single flat table: 변수명/변수내용/변수값).

The PDF documents 9 separate business-type sub-surveys back to back (matching the
per-업종 raw data files in 관광산업조사/), each restarting with its own common ID/WT/...
variables. Without a section tag, identical var_names like "ID" collide across
unrelated sub-surveys, so we tag every row with the sub-survey it belongs to using
each section's known start page (from the PDF's own "N)업종명" headings).

Output: two Polars DataFrames.
  variables_df: dataset, section, var_name, var_desc, source_file, page_no
  codes_df:     dataset, var_name, code, code_label, source_file
"""
from __future__ import annotations

from pathlib import Path
import re

import pdfplumber
import polars as pl

DATASET = "관광산업조사"

CODE_ITEM_RE = re.compile(r"^\s*(\d+)\s*[:：]\s*(.+?)\s*$")

# (first page of section, section label) -- sourced from the PDF's own "N)업종명" headings
SECTION_STARTS = [
    (2, "관광산업조사_공통"),
    (5, "관광진흥법_종합"),
    (12, "관광진흥법_여행업"),
    (15, "관광진흥법_관광숙박업"),
    (19, "관광진흥법_관광객이용시설업"),
    (23, "관광진흥법_국제회의업"),
    (27, "관광진흥법_카지노업"),
    (31, "관광진흥법_테마파크업"),
    (34, "관광진흥법_관광편의시설업"),
]


def _section_for_page(page_no: int) -> str:
    section = SECTION_STARTS[0][1]
    for start_page, label in SECTION_STARTS:
        if page_no >= start_page:
            section = label
    return section


def _clean(text: str) -> str:
    return text.replace("\x00", " ").replace("\n", " ").strip()


def _split_codes(raw_value: str) -> list[tuple[str, str]]:
    """Split a '변수값' cell like '1:면세업, 2:외국인전용...' into (code, label) pairs."""
    raw_value = _clean(raw_value)
    pieces = [p.strip() for p in raw_value.split(",") if p.strip()]
    codes = []
    for piece in pieces:
        m = CODE_ITEM_RE.match(piece)
        if m:
            codes.append((m.group(1), m.group(2)))
    return codes


def extract(pdf_path: str | Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    pdf_path = Path(pdf_path)
    var_rows = []
    code_rows = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                if not table:
                    continue
                header = [(_clean(h) if h else "") for h in table[0]]
                if header[:3] != ["변수명", "변수내용", "변수값"]:
                    continue
                for row in table[1:]:
                    if not row or not row[0]:
                        continue
                    var_name = _clean(row[0])
                    var_desc = _clean(row[1] or "")
                    raw_value = row[2] or ""

                    var_rows.append(
                        {
                            "dataset": DATASET,
                            "section": _section_for_page(page_no),
                            "var_name": var_name,
                            "var_desc": var_desc,
                            "raw_value": _clean(raw_value),
                            "source_file": pdf_path.name,
                            "page_no": page_no,
                        }
                    )

                    for code, label in _split_codes(raw_value):
                        code_rows.append(
                            {
                                "dataset": DATASET,
                                "var_name": var_name,
                                "code": code,
                                "code_label": label,
                                "source_file": pdf_path.name,
                            }
                        )

    variables_df = pl.DataFrame(var_rows)
    codes_df = pl.DataFrame(code_rows)
    return variables_df, codes_df


if __name__ == "__main__":
    variables_df, codes_df = extract("code_book/2024년 기준 관광산업조사코드북.pdf")
    print(variables_df)
    print(codes_df)
    print("variables:", variables_df.height, "codes:", codes_df.height)
