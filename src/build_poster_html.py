"""Build an illustrated, vivid-poster-style A0 HTML poster (gradient hero,
huge headline type, skyline motif) with hand-authored SVG charts driven by
the real gap/scatter/seasonal data -- an alternative to the matplotlib
"Better Poster" version, matching a reference event-poster aesthetic the
user supplied.

Outputs:
    output/poster_designed.html   -- the source (also published as an Artifact)
    output/poster_designed.pdf    -- true A0-size print via headless Chrome
    output/poster_designed_preview.png -- rasterized preview (via PyMuPDF)

Run: python src/build_poster_html.py
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_and_visualize import build_summary, load_data  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "output"
OUT_DIR.mkdir(exist_ok=True)

# ---------------- palette ----------------
SKY_TOP = "#5AB4EE"
SKY_MID = "#2E7FD1"
SKY_BOTTOM = "#0B3C6E"
CORAL = "#FF6B4A"
CORAL_DEEP = "#E14A34"
VIOLET = "#7C5CE0"
TEAL = "#0F8E82"
GOLD = "#F0A93A"
PAPER = "#FFF8EF"
INK = "#0B2A4A"
INK_SOFT = "#375273"


def scale_linear(d0, d1, r0, r1):
    def f(v):
        t = 0 if d1 == d0 else (v - d0) / (d1 - d0)
        return r0 + t * (r1 - r0)
    return f


def scale_log(d0, d1, r0, r1):
    ld0, ld1 = math.log10(d0), math.log10(d1)
    def f(v):
        t = (math.log10(v) - ld0) / (ld1 - ld0)
        return r0 + t * (r1 - r0)
    return f


# ================= Gap ranking (hero chart) =================
def svg_gap_chart(df: pd.DataFrame) -> str:
    d = df.sort_values("gap_score", ascending=False).reset_index(drop=True)
    n = len(d)
    W, H = 1220, 1000
    top_pad, bot_pad = 30, 90
    row_h = (H - top_pad - bot_pad) / n
    name_x = 140
    boundary_left = 245
    cx = 665
    max_abs = d["gap_score"].abs().max()
    left_room, right_room = cx - boundary_left, W - 50 - cx
    scale = min(left_room, right_room) / max_abs

    bars, names, vals = [], [], []
    for i, r in d.iterrows():
        y = top_pad + i * row_h
        bar_h = row_h * 0.58
        val = r["gap_score"]
        w = abs(val) * scale
        color = CORAL if val > 0 else (TEAL if val < 0 else "#B9C3CE")
        x_bar = cx if val >= 0 else cx - w
        label_x = x_bar + w + 10 if val >= 0 else x_bar - 10
        anchor = "start" if val >= 0 else "end"
        names.append(f'<text x="{name_x}" y="{y+bar_h/2+6}" text-anchor="end" class="gap-name">{r["sido_name"]}</text>')
        bars.append(f'<rect x="{x_bar:.1f}" y="{y:.1f}" width="{max(w,1):.1f}" height="{bar_h:.1f}" rx="5" fill="{color}"/>')
        vals.append(f'<text x="{label_x:.1f}" y="{y+bar_h/2+6}" text-anchor="{anchor}" class="gap-val" fill="{INK_SOFT}">{val:+.0f}</text>')
    rows = bars + names + vals

    axis_y = H - bot_pad + 58
    ticks = []
    for t in range(-60, 61, 20):
        tx = cx + t * scale
        ticks.append(f'<line x1="{tx:.1f}" y1="{top_pad}" x2="{tx:.1f}" y2="{H-bot_pad}" stroke="#E7D9C4" stroke-width="1.5"/>')
        ticks.append(f'<text x="{tx:.1f}" y="{H-bot_pad+26}" text-anchor="middle" class="axis-tick">{t}</text>')

    return f'''<svg viewBox="0 0 {W} {H}" class="chart-gap" xmlns="http://www.w3.org/2000/svg">
      {''.join(ticks)}
      <line x1="{cx}" y1="{top_pad}" x2="{cx}" y2="{H-bot_pad}" stroke="{INK}" stroke-width="2.5"/>
      {''.join(rows)}
      <text x="{cx - left_room}" y="{axis_y}" class="axis-caption" text-anchor="start" fill="{TEAL}">← 공급 여유 (공급 우위)</text>
      <text x="{cx + right_room}" y="{axis_y}" class="axis-caption" text-anchor="end" fill="{CORAL_DEEP}">수요 과잉 (혼잡 위험) →</text>
    </svg>'''


# ================= Scatter (supply x demand) =================
def svg_scatter_chart(df: pd.DataFrame) -> str:
    W, H = 900, 760
    pad_l, pad_r, pad_t, pad_b = 96, 40, 42, 70
    x0, x1 = pad_l, W - pad_r
    y0, y1 = H - pad_b, pad_t
    sx = scale_log(df["n_business_weighted"].min() * 0.85, df["n_business_weighted"].max() * 1.15, x0, x1)
    sy = scale_linear(0, df["search_index"].max() * 1.12, y0, y1)
    max_abs = df["gap_score"].abs().max()

    def color_for(v):
        t = max(-1, min(1, v / max_abs))
        if t >= 0:
            return blend(("#B9C3CE"), CORAL, t)
        return blend("#B9C3CE", TEAL, -t)

    LOW = {"세종", "충북", "충남", "전북", "전남", "경남", "경북"}
    pts, labels = [], []
    for _, r in df.iterrows():
        cx_, cy_ = sx(r["n_business_weighted"]), sy(r["search_index"])
        rad = 10 + 34 * (r["n_employment_weighted"] / df["n_employment_weighted"].max()) ** 0.5
        pts.append(f'<circle cx="{cx_:.1f}" cy="{cy_:.1f}" r="{rad:.1f}" fill="{color_for(r["gap_score"])}" fill-opacity="0.92" stroke="{PAPER}" stroke-width="2.5"/>')
        if r["sido_name"] not in LOW:
            labels.append(f'<text x="{cx_:.1f}" y="{cy_-rad-10:.1f}" text-anchor="middle" class="scatter-label">{r["sido_name"]}</text>')

    cl = df[df["sido_name"].isin(LOW)]
    centroid_x = sx(cl["n_business_weighted"].median())
    centroid_y = sy(cl["search_index"].max())
    ccx, ccy = centroid_x + 90, sy(24)
    labels.append(f'<line x1="{centroid_x:.1f}" y1="{centroid_y-6:.1f}" x2="{ccx:.1f}" y2="{ccy+16:.1f}" stroke="{INK_SOFT}" stroke-width="1.2"/>')
    labels.append(f'<text x="{ccx:.1f}" y="{ccy:.1f}" text-anchor="middle" class="scatter-cluster">세종·충북·충남·전북·전남·경남·경북</text>')
    labels.append(f'<text x="{ccx:.1f}" y="{ccy+25:.1f}" text-anchor="middle" class="scatter-cluster-sub">(검색·공급 모두 하위권 군집)</text>')

    grid = []
    for gy in range(0, 81, 20):
        yy = sy(gy)
        grid.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="#EFE2CC" stroke-width="1.5"/>')
        grid.append(f'<text x="{x0-14}" y="{yy+5:.1f}" text-anchor="end" class="axis-tick">{gy}</text>')

    return f'''<svg viewBox="0 0 {W} {H}" class="chart-scatter" xmlns="http://www.w3.org/2000/svg">
      {''.join(grid)}
      <line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{INK}" stroke-width="2"/>
      {''.join(pts)}
      {''.join(labels)}
      <text x="{(x0+x1)/2:.1f}" y="{H-16}" text-anchor="middle" class="axis-caption-sm">관광산업 공급 규모 (가중 사업체수, 로그축) →</text>
    </svg>'''


def blend(c0, c1, t):
    c0 = c0.lstrip("#"); c1 = c1.lstrip("#")
    r0, g0, b0 = int(c0[0:2], 16), int(c0[2:4], 16), int(c0[4:6], 16)
    r1, g1, b1 = int(c1[0:2], 16), int(c1[2:4], 16), int(c1[4:6], 16)
    r = round(r0 + (r1 - r0) * t); g = round(g0 + (g1 - g0) * t); b = round(b0 + (b1 - b0) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


# ================= Seasonal trend =================
def svg_seasonal_chart(trend: pd.DataFrame, top_regions: list[str]) -> str:
    W, H = 1220, 620
    pad_l, pad_r, pad_t, pad_b = 68, 145, 34, 74
    x0, x1 = pad_l, W - pad_r
    y0, y1 = H - pad_b, pad_t
    months = sorted(trend["period"].unique())
    sx = scale_linear(0, len(months) - 1, x0, x1)
    ymax = trend[trend["sido_name"].isin(top_regions)]["ratio_scaled"].max() * 1.08
    sy = scale_linear(0, ymax, y0, y1)
    colors = [CORAL, VIOLET, TEAL, GOLD, SKY_BOTTOM]

    grid = []
    for gy in range(0, int(ymax) + 1, 20):
        yy = sy(gy)
        grid.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="#EFE2CC" stroke-width="1.5"/>')
        grid.append(f'<text x="{x0-12}" y="{yy+5:.1f}" text-anchor="end" class="axis-tick">{gy}</text>')

    lines, labels = [], []
    month_index = {m: i for i, m in enumerate(months)}
    for i, region in enumerate(top_regions):
        s = trend[trend["sido_name"] == region].sort_values("period")
        pts = " ".join(f"{sx(month_index[m]):.1f},{sy(v):.1f}" for m, v in zip(s["period"], s["ratio_scaled"]))
        lines.append(f'<polyline points="{pts}" fill="none" stroke="{colors[i % 5]}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>')
        last = s.iloc[-1]
        labels.append([sy(last["ratio_scaled"]), region, colors[i % 5]])

    labels.sort(key=lambda t: t[0])
    placed = []
    for item in labels:
        y = item[0]
        for py in placed:
            if y - py < 31:
                y = py + 26
        placed.append(y)
        item[0] = y
    labels = [f'<text x="{x1+12}" y="{y+6:.1f}" class="season-label" fill="{color}">{region}</text>'
              for y, region, color in labels]

    year_ticks = []
    for i, m in enumerate(months):
        if m.month == 1:
            year_ticks.append(f'<text x="{sx(i):.1f}" y="{H-pad_b+26}" text-anchor="middle" class="axis-tick">{m.year}</text>')

    return f'''<svg viewBox="0 0 {W} {H}" class="chart-season" xmlns="http://www.w3.org/2000/svg">
      {''.join(grid)}
      <line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{INK}" stroke-width="2"/>
      {''.join(lines)}
      {''.join(labels)}
      {''.join(year_ticks)}
    </svg>'''


# ================= Skyline decoration =================
def svg_skyline() -> str:
    import random
    random.seed(7)
    W, H = 1600, 220
    bars = []
    x = 0
    while x < W:
        w = random.randint(46, 92)
        h = random.randint(60, 190)
        bars.append(f'<rect x="{x}" y="{H-h}" width="{w-4}" height="{h}" fill="#0A2E52"/>')
        if random.random() < 0.22:
            for wy in range(H - h + 14, H - 10, 22):
                bars.append(f'<rect x="{x+8}" y="{wy}" width="8" height="12" fill="#173F66"/>')
                bars.append(f'<rect x="{x+w-24}" y="{wy}" width="8" height="12" fill="#173F66"/>')
        x += w
    # a simple tower (N Seoul Tower-esque) + a palace-roof silhouette as focal landmarks
    tower_x = W * 0.28
    palace_x = W * 0.62
    landmarks = f'''
      <rect x="{tower_x-6}" y="{H-190}" width="12" height="190" fill="#0A2E52"/>
      <circle cx="{tower_x}" cy="{H-200}" r="16" fill="#0A2E52"/>
      <rect x="{tower_x-22}" y="{H-150}" width="44" height="10" fill="#0A2E52"/>
      <polygon points="{palace_x-70},{H-70} {palace_x-70},{H-95} {palace_x},{H-130} {palace_x+70},{H-95} {palace_x+70},{H-70}" fill="#0A2E52"/>
      <rect x="{palace_x-55}" y="{H-70}" width="110" height="70" fill="#0A2E52"/>
    '''
    return f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" class="skyline" xmlns="http://www.w3.org/2000/svg">{"".join(bars)}{landmarks}</svg>'


HERO_ICON = f'''
<svg viewBox="0 0 420 420" class="hero-icon" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="pinGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{SKY_TOP}"/>
      <stop offset="55%" stop-color="{VIOLET}"/>
      <stop offset="100%" stop-color="{CORAL}"/>
    </linearGradient>
  </defs>
  <path d="M210 20c-82 0-148 66-148 148 0 111 148 232 148 232s148-121 148-232c0-82-66-148-148-148z" fill="url(#pinGrad)"/>
  <circle cx="210" cy="168" r="70" fill="{PAPER}"/>
  <rect x="180" y="178" width="16" height="38" rx="3" fill="{TEAL}"/>
  <rect x="203" y="160" width="16" height="56" rx="3" fill="{CORAL_DEEP}"/>
  <rect x="226" y="144" width="16" height="72" rx="3" fill="{VIOLET}"/>
</svg>
'''


def main():
    trend, industry = load_data()
    df = build_summary(trend, industry)
    top5 = df.sort_values("search_index", ascending=False)["sido_name"].head(5).tolist()
    risk = df[df["gap_score"] > 0].sort_values("gap_score", ascending=False)
    max_gap = df.iloc[0]
    top_search = df.sort_values("search_index", ascending=False).iloc[0]

    gap_svg = svg_gap_chart(df)
    scatter_svg = svg_scatter_chart(df)
    season_svg = svg_seasonal_chart(trend, top5)
    skyline_svg = svg_skyline()

    html = HTML_TEMPLATE.format(
        headline_1=f"{'·'.join(risk['sido_name'].head(3))} 등 {len(risk)}개 지역",
        headline_2=f"검색은 몰리는데,",
        headline_3="인프라는 그대로다",
        subtitle=f"최근 12개월 검색 관심도가 관광산업 공급을 최대 {max_gap['gap_score']:.0f}%p 앞지르며, 다가오는 성수기의 혼잡을 예고한다",
        hero_icon=HERO_ICON,
        top_region=top_search["sido_name"],
        top_index=f"{top_search['search_index']:.0f}",
        max_region=max_gap["sido_name"],
        max_gap=f"{max_gap['gap_score']:+.0f}",
        min_region=df.iloc[-1]["sido_name"],
        min_gap=f"{df.iloc[-1]['gap_score']:+.0f}",
        gap_svg=gap_svg,
        scatter_svg=scatter_svg,
        season_svg=season_svg,
        skyline_svg=skyline_svg,
    )

    html_path = OUT_DIR / "poster_designed.html"
    html_path.write_text(html, encoding="utf-8")
    print(f"Wrote {html_path}")

    pdf_path = OUT_DIR / "poster_designed.pdf"
    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    subprocess.run([
        chrome, "--headless=new", "--disable-gpu",
        f"--print-to-pdf={pdf_path}", "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        f"file://{html_path}",
    ], check=True, capture_output=True)
    print(f"Wrote {pdf_path}")

    import fitz  # PyMuPDF
    doc = fitz.open(pdf_path)
    page = doc[0]
    zoom = 150 / 72  # ~150dpi
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    png_path = OUT_DIR / "poster_designed_preview.png"
    pix.save(png_path)
    print(f"Wrote {png_path} ({pix.width}x{pix.height})")


HTML_TEMPLATE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>검색은 몰리는데, 인프라는 그대로다</title>
<style>
  @page {{ size: 841mm 1189mm; margin: 0; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  :root {{
    --sky-top: {SKY_TOP}; --sky-mid: {SKY_MID}; --sky-bottom: {SKY_BOTTOM};
    --coral: {CORAL}; --coral-deep: {CORAL_DEEP}; --violet: {VIOLET};
    --teal: {TEAL}; --gold: {GOLD}; --paper: {PAPER}; --ink: {INK}; --ink-soft: {INK_SOFT};
  }}
  html, body {{ width: 841mm; height: 1189mm; background: var(--sky-bottom); }}
  body {{
    font-family: "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", -apple-system, sans-serif;
    color: var(--ink);
    overflow: hidden;
    word-break: keep-all;
    overflow-wrap: normal;
  }}
  .poster {{ width: 841mm; height: 1189mm; position: relative; display: flex; flex-direction: column; }}

  .hero {{
    position: relative;
    height: 405mm;
    background: linear-gradient(160deg, var(--sky-top) 0%, var(--sky-mid) 48%, var(--sky-bottom) 100%);
    padding: 26mm 40mm 0 40mm;
    overflow: hidden;
    flex-shrink: 0;
  }}
  .eyebrow-row {{ display: flex; justify-content: space-between; align-items: center; }}
  .eyebrow {{
    display: inline-block; background: rgba(11,42,74,0.28); color: #fff;
    font-size: 12mm; font-weight: 600; letter-spacing: 0.5mm;
    padding: 4mm 10mm; border-radius: 100mm;
  }}
  .eyebrow-en {{ color: rgba(255,255,255,0.75); font-size: 10mm; letter-spacing: 1mm; text-transform: uppercase; font-weight: 600; }}

  .headline {{ margin-top: 20mm; color: #fff; }}
  .headline .line {{
    font-size: 46mm; font-weight: 800; line-height: 1.06; letter-spacing: -1mm;
    text-wrap: balance;
  }}
  .headline .accent {{ color: var(--coral); }}
  .subtitle {{
    margin-top: 12mm; max-width: 620mm; font-size: 15mm; font-weight: 500;
    color: rgba(255,255,255,0.92); line-height: 1.5; text-wrap: balance;
  }}

  .scope-row {{ display: flex; gap: 8mm; margin-top: 22mm; flex-wrap: wrap; max-width: 620mm; }}
  .scope-chip {{
    display: flex; align-items: baseline; gap: 4mm;
    background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.28);
    border-radius: 4mm; padding: 7mm 11mm;
  }}
  .scope-chip .n {{ font-size: 16mm; font-weight: 800; color: #fff; font-variant-numeric: tabular-nums; }}
  .scope-chip .t {{ font-size: 9.5mm; color: rgba(255,255,255,0.82); font-weight: 500; }}

  .hero-icon {{ position: absolute; right: -20mm; bottom: -10mm; width: 260mm; height: 260mm; filter: drop-shadow(0 8mm 14mm rgba(0,0,0,0.25)); }}

  .stat-row {{ position: absolute; left: 40mm; bottom: 26mm; display: flex; gap: 14mm; }}
  .stat {{ color: #fff; }}
  .stat .num {{ font-size: 26mm; font-weight: 800; font-variant-numeric: tabular-nums; }}
  .stat .lab {{ font-size: 9.5mm; color: rgba(255,255,255,0.8); font-weight: 500; margin-top: 1mm; }}
  .stat .num.coral {{ color: var(--coral); }}

  .content {{
    flex: 1; background: var(--paper); position: relative; z-index: 2;
    margin-top: -18mm; border-radius: 14mm 14mm 0 0;
    padding: 18mm 40mm 0 40mm; display: flex; flex-direction: column; gap: 8mm;
  }}
  .section-title {{ font-size: 17mm; font-weight: 800; color: var(--ink); }}
  .section-sub {{ font-size: 10.5mm; color: var(--ink-soft); margin-top: 1mm; font-weight: 500; }}

  .chart-gap {{ width: 100%; height: 295mm; }}
  text.gap-name {{ font-size: 18px; font-weight: 700; fill: var(--ink); }}
  text.gap-val {{ font-size: 16px; font-weight: 700; }}
  text.axis-tick {{ font-size: 14px; fill: var(--ink-soft); }}
  text.axis-caption {{ font-size: 18px; font-weight: 700; }}
  text.axis-caption-sm {{ font-size: 15px; fill: var(--ink-soft); font-weight: 600; }}

  .look-closer {{ display: grid; grid-template-columns: 1.05fr 1.35fr; gap: 12mm; margin-top: 4mm; }}
  .chart-card {{ background: #fff; border: 1.5px solid #EFE2CC; border-radius: 6mm; padding: 8mm; }}
  .chart-card h3 {{ font-size: 12mm; font-weight: 800; color: var(--ink); margin-bottom: 2mm; }}
  .chart-scatter {{ width: 100%; height: 180mm; }}
  .chart-season {{ width: 100%; height: 150mm; }}
  text.scatter-label {{ font-size: 18px; font-weight: 700; fill: var(--ink); }}
  text.scatter-cluster {{ font-size: 14px; font-weight: 700; fill: var(--ink-soft); }}
  text.scatter-cluster-sub {{ font-size: 13px; fill: var(--ink-soft); }}
  text.season-label {{ font-size: 19px; font-weight: 800; }}

  .strips {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10mm; margin-top: 2mm; }}
  .strip {{ border-left: 3mm solid var(--c); padding-left: 6mm; }}
  .strip h4 {{ font-size: 12.5mm; font-weight: 800; color: var(--ink); }}
  .strip p {{ font-size: 9.5mm; color: var(--ink-soft); margin-top: 2mm; line-height: 1.4; font-weight: 500; }}

  .footer {{
    margin-top: auto; padding: 8mm 40mm 6mm 40mm; display: flex; justify-content: space-between;
    align-items: flex-end; font-size: 9mm; color: rgba(255,255,255,0.85);
  }}
  .footer .brand {{ font-weight: 800; font-size: 13mm; color: #fff; }}
  .skyline-wrap {{ position: relative; background: var(--sky-bottom); }}
  .skyline {{ width: 100%; height: 90mm; display: block; }}
  .footer-bar {{ background: var(--sky-bottom); padding: 8mm 40mm 12mm 40mm; display: flex; justify-content: space-between; color: rgba(255,255,255,0.82); font-size: 9mm; }}
</style>
</head>
<body>
<div class="poster">

  <section class="hero">
    <div class="eyebrow-row">
      <span class="eyebrow">2026 관광데이터 분석 공모전</span>
      <span class="eyebrow-en">Tourism Data Analysis</span>
    </div>
    <div class="headline">
      <div class="line">{headline_2}</div>
      <div class="line accent">{headline_3}</div>
    </div>
    <p class="subtitle">{subtitle}</p>
    <div class="scope-row">
      <div class="scope-chip"><span class="n">17</span><span class="t">개 시도<br>전수 분석</span></div>
      <div class="scope-chip"><span class="n">36</span><span class="t">개월<br>검색 트렌드</span></div>
      <div class="scope-chip"><span class="n">2</span><span class="t">종 데이터<br>교차 분석</span></div>
    </div>
    {hero_icon}
    <div class="stat-row">
      <div class="stat"><div class="num coral">{top_region}</div><div class="lab">검색 관심도 전국 1위 (지수 {top_index})</div></div>
      <div class="stat"><div class="num coral">{max_region} {max_gap}</div><div class="lab">수요-공급 갭 최대</div></div>
      <div class="stat"><div class="num">{min_region} {min_gap}</div><div class="lab">수요-공급 갭 최소</div></div>
    </div>
  </section>

  <section class="content">
    <div>
      <div class="section-title">지역별 검색 수요 대비 관광산업 공급 갭</div>
      <div class="section-sub">검색관심도 백분위 - 산업규모 백분위 · 네이버 데이터랩 검색어트렌드(최근 12개월) × 2024년 기준 관광산업조사</div>
    </div>
    {gap_svg}

    <div class="look-closer">
      <div class="chart-card">
        <h3>상위 목적지 계절 추이 (3년)</h3>
        {season_svg}
      </div>
      <div class="chart-card">
        <h3>검색 관심도 × 산업 공급 규모</h3>
        {scatter_svg}
      </div>
    </div>

    <div class="strips">
      <div class="strip" style="--c: var(--coral)">
        <h4>혼잡 위험 — 공급 확충 우선</h4>
        <p>대전·울산·제주·대구·광주. 성수기 전 숙박·이용시설 확충이 시급하다.</p>
      </div>
      <div class="strip" style="--c: var(--teal)">
        <h4>저활용 — 목적지 브랜딩 투자</h4>
        <p>경북·경기·경남·충남. 공급은 충분하나 검색 수요를 못 끌어내고 있다.</p>
      </div>
      <div class="strip" style="--c: var(--ink-soft)">
        <h4>저저 군집 — 광역 연계 개발</h4>
        <p>세종·충북 등 7개 지역. 개별보다 광역 관광벨트 전략이 유효하다.</p>
      </div>
    </div>
  </section>

  <div class="skyline-wrap">
    {skyline_svg}
  </div>
  <div class="footer-bar">
    <span class="brand">Tourgo × Naver DataLab</span>
    <span>자료: 한국문화관광연구원 관광지식정보시스템(Tourgo) 관광산업조사 · 네이버 데이터랩 검색어트렌드 (2023.07~2026.06)</span>
  </div>

</div>
</body>
</html>
""".replace("{SKY_TOP}", SKY_TOP).replace("{SKY_MID}", SKY_MID).replace("{SKY_BOTTOM}", SKY_BOTTOM) \
   .replace("{CORAL}", CORAL).replace("{CORAL_DEEP}", CORAL_DEEP).replace("{VIOLET}", VIOLET) \
   .replace("{TEAL}", TEAL).replace("{GOLD}", GOLD).replace("{PAPER}", PAPER).replace("{INK}", INK).replace("{INK_SOFT}", INK_SOFT)


if __name__ == "__main__":
    main()
