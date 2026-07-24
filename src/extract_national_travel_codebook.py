"""Parse the 2025년 국민여행조사 codebook PDF (117 pages, several distinct table layouts).

Sections (by PDF page number, per the document's own Table of Contents):
  4-8    시도 및 시군구 코드   -> region_codes_df   (plain text, regex line parse)
  9-13   국가 코드            -> country_codes_df  (plain text, regex line parse)
  14-44  국내여행 코드/원변수   -> variables_df (section="국내여행_원변수")
  45-76  국내여행 코드/분석변수 -> variables_df (section="국내여행_분석변수")
  77-106 해외여행 코드/원변수   -> variables_df (section="해외여행_원변수")
  107-117 해외여행 코드/분석변수 -> variables_df (section="해외여행_분석변수")

The variable-table pages wrap 변수 설명 / 항목 text across multiple visual lines while
변수명 and 변수 유형 sit vertically CENTERED next to their (possibly multi-line) 변수
설명 block. There are no blank-line gaps between records, so we can't split records by
whitespace. Instead: 변수명 tokens are unambiguous per-record anchors (one token, never
wrapped). We take the midpoint between consecutive anchors' vertical position as the
record boundary, and assign every other word to the anchor whose bucket it falls into.
"""
from __future__ import annotations

import re
from pathlib import Path

import pdfplumber
import polars as pl

DATASET = "국민여행조사"

REGION_PAGES = (4, 8)
COUNTRY_PAGES = (9, 13)
VARIABLE_SECTIONS = [
    (14, 44, "국내여행_원변수"),
    (45, 76, "국내여행_분석변수"),
    (77, 106, "해외여행_원변수"),
    (107, 117, "해외여행_분석변수"),
]

REGION_LINE_RE = re.compile(r"^(\d{2})\s+(\S+)\s+(\d{2,3})\s+(.+)$")
COUNTRY_LINE_RE = re.compile(r"^(.*\S)\s+(\d{3})$")
FOOTER_RE = re.compile(r"^\d{1,3}$")


def _extract_region_codes(pdf: pdfplumber.PDF) -> pl.DataFrame:
    rows = []
    for page_no in range(REGION_PAGES[0], REGION_PAGES[1] + 1):
        text = pdf.pages[page_no - 1].extract_text() or ""
        for line in text.split("\n"):
            line = line.strip()
            m = REGION_LINE_RE.match(line)
            if not m:
                continue
            rows.append(
                {
                    "sido_code": m.group(1),
                    "sido_name": m.group(2),
                    "sigungu_code": m.group(3),
                    "sigungu_name": m.group(4).strip(),
                }
            )
    return pl.DataFrame(rows).unique(maintain_order=True)


def _extract_country_codes(pdf: pdfplumber.PDF) -> pl.DataFrame:
    rows = []
    for page_no in range(COUNTRY_PAGES[0], COUNTRY_PAGES[1] + 1):
        text = pdf.pages[page_no - 1].extract_text() or ""
        for line in text.split("\n"):
            line = line.strip()
            if line in ("국가명 국가코드", "2. 국가 코드") or FOOTER_RE.match(line):
                continue
            m = COUNTRY_LINE_RE.match(line)
            if not m:
                continue
            rows.append({"country_name": m.group(1).strip(), "country_code": m.group(2)})
    return pl.DataFrame(rows).unique(maintain_order=True)


# --- variable-table pages -------------------------------------------------
#
# The header labels ("변수명", "변수 설명", ...) are NOT left-aligned to their column's
# true left edge -- they sit further right than the data below them, so using header
# word x0 as a column boundary misclassifies data words. The PDF does draw real
# vertical grid lines for these tables, so we use page.vertical_edges as the true
# column boundaries and only use the header words to label which band is which role.


def _detect_columns(page) -> tuple[list[tuple[float, float]], dict[int, str]] | None:
    edges = sorted(set(round(e["x0"], 1) for e in page.vertical_edges))
    if len(edges) < 3:
        return None
    bands = list(zip(edges[:-1], edges[1:]))

    words = page.extract_words()
    header_hits = [w for w in words if w["text"] == "변수명"]
    if not header_hits:
        return None
    header_top = header_hits[0]["top"]
    header_words = sorted(
        (w for w in words if abs(w["top"] - header_top) < 2), key=lambda w: w["x0"]
    )

    def band_index(x0: float) -> int:
        for i, (s, e) in enumerate(bands):
            if s - 1 <= x0 < e + 1:
                return i
        return 0 if x0 < bands[0][0] else len(bands) - 1

    role_by_band: dict[int, str] = {}
    i = 0
    while i < len(header_words):
        w = header_words[i]
        text = w["text"]
        nxt = header_words[i + 1]["text"] if i + 1 < len(header_words) else ""
        bi = band_index(w["x0"])
        if text == "변수명":
            role_by_band[bi] = "var_name"
            i += 1
        elif text == "변수" and nxt == "설명":
            role_by_band[bi] = "desc"
            i += 2
        elif text == "항목":
            role_by_band[bi] = "item"
            i += 1
        elif text == "변수" and nxt == "유형":
            role_by_band[bi] = "var_type"
            i += 2
        elif text == "통계표":
            role_by_band[bi] = "stat_no"
            i += 2  # skip "번호"
        else:
            i += 1
    return bands, role_by_band


def _assign_column(x0: float, bands: list[tuple[float, float]], role_by_band: dict[int, str]) -> str:
    for i, (s, e) in enumerate(bands):
        if s - 1 <= x0 < e + 1:
            return role_by_band.get(i, "unknown")
    idx = 0 if x0 < bands[0][0] else len(bands) - 1
    return role_by_band.get(idx, "unknown")


def _group_lines(words: list[dict]) -> list[tuple[float, str]]:
    """Group words with near-identical 'top' into single lines, sorted by x0."""
    by_top: dict[float, list[dict]] = {}
    for w in words:
        key = round(w["top"] / 2.0) * 2.0  # bucket to ~2pt tolerance
        by_top.setdefault(key, []).append(w)
    lines = []
    for top, ws in by_top.items():
        ws.sort(key=lambda w: w["x0"])
        lines.append((top, " ".join(w["text"] for w in ws)))
    lines.sort(key=lambda t: t[0])
    return lines


def _parse_variable_page(page, page_no: int, section: str) -> list[dict]:
    detected = _detect_columns(page)
    if not detected:
        return []
    bands, role_by_band = detected
    words = page.extract_words()
    header_top = next(w["top"] for w in words if w["text"] == "변수명")

    body_words = [w for w in words if w["top"] > header_top + 3]
    by_col: dict[str, list[dict]] = {}
    for w in body_words:
        role = _assign_column(w["x0"], bands, role_by_band)
        by_col.setdefault(role, []).append(w)

    # var_name anchors: exclude stray page-footer numbers (pure digits)
    anchors = sorted(
        (w for w in by_col.get("var_name", []) if not FOOTER_RE.match(w["text"])),
        key=lambda w: w["top"],
    )
    if not anchors:
        return []

    anchor_tops = [w["top"] for w in anchors]
    bounds = []
    for i in range(len(anchor_tops)):
        lo = -1.0 if i == 0 else (anchor_tops[i - 1] + anchor_tops[i]) / 2
        hi = 1e9 if i == len(anchor_tops) - 1 else (anchor_tops[i] + anchor_tops[i + 1]) / 2
        bounds.append((lo, hi))

    def bucket_index(top: float) -> int:
        for i, (lo, hi) in enumerate(bounds):
            if lo <= top < hi:
                return i
        return len(bounds) - 1

    records = [
        {
            "dataset": DATASET,
            "section": section,
            "var_name": a["text"],
            "desc_parts": [],
            "item_parts": [],
            "var_type": None,
            "stat_no": None,
            "page_no": page_no,
        }
        for a in anchors
    ]

    var_type_words = [w for w in by_col.get("var_type", []) if not FOOTER_RE.match(w["text"])]
    stat_no_words = [w for w in by_col.get("stat_no", []) if not FOOTER_RE.match(w["text"])]

    for top, text in _group_lines(by_col.get("desc", [])):
        records[bucket_index(top)]["desc_parts"].append(text)
    for top, text in _group_lines(by_col.get("item", [])):
        records[bucket_index(top)]["item_parts"].append(text)
    for top, text in _group_lines(var_type_words):
        idx = min(range(len(anchor_tops)), key=lambda i: abs(anchor_tops[i] - top))
        records[idx]["var_type"] = text
    for top, text in _group_lines(stat_no_words):
        idx = min(range(len(anchor_tops)), key=lambda i: abs(anchor_tops[i] - top))
        records[idx]["stat_no"] = text

    out = []
    for r in records:
        out.append(
            {
                "dataset": r["dataset"],
                "section": r["section"],
                "var_name": r["var_name"],
                "var_desc": " ".join(r["desc_parts"]).strip(),
                "item_note": " ".join(r["item_parts"]).strip(),
                "var_type": r["var_type"] or "",
                "stat_no": r["stat_no"] or "",
                "page_no": r["page_no"],
            }
        )
    return out


def extract(pdf_path: str | Path) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    pdf_path = Path(pdf_path)
    with pdfplumber.open(pdf_path) as pdf:
        region_df = _extract_region_codes(pdf)
        country_df = _extract_country_codes(pdf)

        var_rows = []
        for start, end, section in VARIABLE_SECTIONS:
            for page_no in range(start, end + 1):
                var_rows.extend(_parse_variable_page(pdf.pages[page_no - 1], page_no, section))

    variables_df = pl.DataFrame(var_rows).with_columns(pl.lit(pdf_path.name).alias("source_file"))
    region_df = region_df.with_columns(pl.lit(pdf_path.name).alias("source_file"))
    country_df = country_df.with_columns(pl.lit(pdf_path.name).alias("source_file"))
    return variables_df, region_df, country_df


if __name__ == "__main__":
    variables_df, region_df, country_df = extract("code_book/2025년_국민여행조사_코드북..pdf")
    print(region_df)
    print("regions:", region_df.height)
    print(country_df)
    print("countries:", country_df.height)
    print(variables_df)
    print("variables:", variables_df.height)
    print(variables_df.group_by("section").len())
