"""Merge Naver search-trend data with 관광산업조사 industry-scale data by 시도,
compute a demand-vs-supply gap index, and render three poster-ready charts.

Inputs (DuckDB tables built by fetch_naver_search_trends.py /
build_industry_region_summary.py):
    naver_search_trend_sido(sido_name, period, ratio_scaled)
    industry_region_summary(sido_code, sido_name, n_business_sample,
                             n_business_weighted, n_employment_weighted)

Outputs (output/):
    data_summary.csv                       -- merged region-level table
    chart_gap_ranking.svg / .png           -- 수요-공급 격차 순위 (diverging bar)
    chart_scatter_supply_demand.svg / .png -- 검색관심도 x 산업규모 산점도
    chart_seasonal_trend.svg / .png        -- 상위 목적지 검색어 계절성 추이
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.dates import date2num
from matplotlib.ticker import FuncFormatter

ASCII_MINUS_FMT = FuncFormatter(lambda x, pos: f"{x:g}".replace("−", "-"))

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"
OUT_DIR = REPO_ROOT / "output"
OUT_DIR.mkdir(exist_ok=True)

matplotlib.rcParams["font.family"] = "Apple SD Gothic Neo"
matplotlib.rcParams["axes.unicode_minus"] = False
matplotlib.rcParams["svg.fonttype"] = "none"  # keep text as editable text in SVG

# ---- palette (dataviz skill reference instance, light mode) ----
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
SURFACE = "#fcfcfb"

BLUE = "#2a78d6"     # supply-heavy / 여유
RED = "#e34948"      # demand-heavy / 혼잡위험
CAT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]  # slots 1-5

DIVERGING_CMAP = LinearSegmentedColormap.from_list(
    "gap_diverging", [BLUE, "#c3c2b7", RED], N=256
)


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    trend = con.execute("SELECT * FROM naver_search_trend_sido").fetchdf()
    industry = con.execute("SELECT * FROM industry_region_summary").fetchdf()
    con.close()
    trend["period"] = pd.to_datetime(trend["period"])
    return trend, industry


def build_summary(trend: pd.DataFrame, industry: pd.DataFrame) -> pd.DataFrame:
    last12 = trend[trend["period"] >= trend["period"].max() - pd.DateOffset(months=11)]
    demand = last12.groupby("sido_name")["ratio_scaled"].mean().rename("search_index")

    df = industry.set_index("sido_name").join(demand)
    df["search_pctile"] = df["search_index"].rank(pct=True) * 100
    df["supply_pctile"] = df["n_business_weighted"].rank(pct=True) * 100
    df["gap_score"] = df["search_pctile"] - df["supply_pctile"]
    df = df.sort_values("gap_score", ascending=False).reset_index()
    return df


def declutter_y(fig, ax, points, min_gap_px=30, window_px=90, base_offset_px=11):
    """Greedily push vertically-colliding point labels apart in pixel space.

    points: list of (x_data, y_data, text, color). Returns list of
    (x_data, y_data, label_x_data, label_y_data, text, color, was_moved).
    """
    fig.canvas.draw()
    trans = ax.transData
    inv = trans.inverted()

    items = []
    for x, y, text, color in points:
        xn = date2num(x) if isinstance(x, (pd.Timestamp,)) else x
        px, py = trans.transform((xn, y))
        items.append([px, py + base_offset_px, px, py, text, color, xn])
    items.sort(key=lambda it: it[1])

    placed: list[tuple[float, float]] = []
    for it in items:
        px, py = it[0], it[1]
        for ppx, ppy in placed:
            if abs(ppx - px) < window_px and py - ppy < min_gap_px:
                py = ppy + min_gap_px
        it[1] = py
        placed.append((px, py))

    out = []
    for px, py, orig_px, orig_py, text, color, xn in items:
        lx, ly = inv.transform((px, py))
        moved = abs(py - (orig_py + base_offset_px)) > 1
        ox, oy = inv.transform((orig_px, orig_py))
        out.append((ox, oy, lx, ly, text, color, moved))
    return out


def style_ax(ax):
    for spine in ["top", "right", "left"]:
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.tick_params(colors=INK_MUTED, labelsize=10)
    ax.set_facecolor(SURFACE)


def draw_gap_ranking(fig, ax, df: pd.DataFrame, fs=1.0):
    d = df.sort_values("gap_score")
    colors = [RED if v > 0 else BLUE for v in d["gap_score"]]
    ax.barh(d["sido_name"], d["gap_score"], color=colors, height=0.62, zorder=3)
    ax.axvline(0, color=BASELINE, linewidth=1, zorder=2)
    style_ax(ax)
    ax.tick_params(labelsize=10 * fs)
    ax.set_xlabel("← 공급 여유(공급 우위)      수요-공급 갭 점수(%p)      수요 과잉(혼잡 위험) →", fontsize=10 * fs, color=INK_SECONDARY)
    ax.set_title("지역별 검색 수요 대비 관광산업 공급 갭\n(검색관심도 백분위 - 산업규모 백분위, 최근 12개월)",
                  fontsize=14 * fs, color=INK_PRIMARY, loc="left", pad=14 * fs, fontweight="bold")
    for y, (name, v) in enumerate(zip(d["sido_name"], d["gap_score"])):
        ax.text(v + (2.2 if v >= 0 else -2.2), y, f"{v:+.0f}", va="center",
                ha="left" if v >= 0 else "right", fontsize=9 * fs, color=INK_SECONDARY)
    ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
    ax.set_xlim(d["gap_score"].min() - 12, d["gap_score"].max() + 12)
    ax.xaxis.set_major_formatter(ASCII_MINUS_FMT)


def chart_gap_ranking(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 8), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    draw_gap_ranking(fig, ax, df)
    fig.text(0.02, 0.01, "자료: 네이버 데이터랩 검색어트렌드(최근 12개월 평균, \"{지역}여행\") × 2024년 기준 관광산업조사(관광진흥법 기준, 가중치 적용 사업체 규모)",
              fontsize=8, color=INK_MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT_DIR / "chart_gap_ranking.svg", facecolor=SURFACE)
    fig.savefig(OUT_DIR / "chart_gap_ranking.png", facecolor=SURFACE)
    plt.close(fig)


def draw_scatter(fig, ax, df: pd.DataFrame, fs=1.0):
    sizes = 300 + 1400 * (df["n_employment_weighted"] / df["n_employment_weighted"].max())
    vmax = df["gap_score"].abs().max()
    sc = ax.scatter(df["n_business_weighted"], df["search_index"], s=sizes,
                     c=df["gap_score"], cmap=DIVERGING_CMAP, vmin=-vmax, vmax=vmax,
                     edgecolors="white", linewidths=1.2, zorder=3, alpha=0.92)
    ax.set_xscale("log")
    style_ax(ax)
    ax.tick_params(labelsize=10 * fs)
    ax.set_xlabel("관광산업 공급 규모 (가중 사업체수, 로그축)", fontsize=10 * fs, color=INK_SECONDARY)
    ax.set_ylabel("검색 관심도 지수 (최근 12개월 평균)", fontsize=10 * fs, color=INK_SECONDARY)
    ax.set_title("지역별 검색 관심도 × 관광산업 공급 규모\n(원 크기 = 추정 종사자수)",
                  fontsize=14 * fs, color=INK_PRIMARY, loc="left", pad=14 * fs, fontweight="bold")
    ax.grid(True, color=GRID, linewidth=0.8, zorder=0)

    # This tight low-demand/low-supply cluster overlaps at any label placement;
    # give it one grouped callout instead of per-point labels.
    LOW_CLUSTER = {"세종", "충북", "충남", "전북", "전남", "경남", "경북"}
    labeled = df[~df["sido_name"].isin(LOW_CLUSTER)]
    clustered = df[df["sido_name"].isin(LOW_CLUSTER)]

    points = [(r["n_business_weighted"], r["search_index"], r["sido_name"], INK_PRIMARY)
              for _, r in labeled.iterrows()]
    for ox, oy, lx, ly, text, color, moved in declutter_y(fig, ax, points):
        if moved:
            ax.plot([ox, lx], [oy, ly], color=INK_MUTED, linewidth=0.6, zorder=2)
        ax.text(lx, ly, text, ha="center", va="bottom", fontsize=9 * fs, color=color, zorder=4)

    cx = clustered["n_business_weighted"].median()
    cy = clustered["search_index"].max()
    label = "·".join(clustered.sort_values("n_business_weighted")["sido_name"])
    ax.annotate(
        f"{label}\n(검색·공급 모두 하위권 군집)",
        xy=(cx, cy), xycoords="data",
        xytext=(0, 62), textcoords="offset points",
        ha="center", fontsize=8.5 * fs, color=INK_SECONDARY,
        arrowprops=dict(arrowstyle="-", color=INK_MUTED, linewidth=0.7,
                         shrinkA=0, shrinkB=2),
    )
    cbar = fig.colorbar(sc, ax=ax, pad=0.02, fraction=0.05)
    cbar.set_label("수요-공급 갭 (파랑=공급우위, 빨강=수요과잉)", fontsize=9 * fs, color=INK_SECONDARY)
    cbar.ax.tick_params(labelsize=9 * fs)
    cbar.outline.set_visible(False)
    cbar.ax.yaxis.set_major_formatter(ASCII_MINUS_FMT)


def chart_scatter(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 8), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    draw_scatter(fig, ax, df)
    fig.text(0.02, 0.01, "자료: 네이버 데이터랩 검색어트렌드 × 2024년 기준 관광산업조사(관광진흥법 기준)",
              fontsize=8, color=INK_MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT_DIR / "chart_scatter_supply_demand.svg", facecolor=SURFACE)
    fig.savefig(OUT_DIR / "chart_scatter_supply_demand.png", facecolor=SURFACE)
    plt.close(fig)


def draw_seasonal(fig, ax, trend: pd.DataFrame, top_regions: list[str], fs=1.0):
    end_points = []
    for i, region in enumerate(top_regions):
        s = trend[trend["sido_name"] == region].sort_values("period")
        color = CAT[i % len(CAT)]
        ax.plot(s["period"], s["ratio_scaled"], color=color, linewidth=2.2,
                zorder=3, solid_capstyle="round")
        last = s.iloc[-1]
        end_points.append((last["period"], last["ratio_scaled"], region, color))
    style_ax(ax)
    ax.tick_params(labelsize=10 * fs)
    ax.set_title("상위 목적지 검색어 관심도 계절 추이 (최근 3년, 월별)",
                  fontsize=14 * fs, color=INK_PRIMARY, loc="left", pad=14 * fs, fontweight="bold")
    ax.set_ylabel("검색 관심도 지수", fontsize=10 * fs, color=INK_SECONDARY)
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    ax.set_xlim(right=end_points[0][0] + pd.DateOffset(days=150))
    for ox, oy, lx, ly, text, color, moved in declutter_y(fig, ax, end_points, min_gap_px=32, window_px=200, base_offset_px=0):
        if moved:
            ax.plot([ox, lx], [oy, ly], color=color, linewidth=0.6, zorder=2, alpha=0.5)
        ax.text(lx, ly, f"  {text}", color=color, fontsize=10 * fs, va="center", fontweight="bold")


def chart_seasonal(trend: pd.DataFrame, top_regions: list[str]):
    fig, ax = plt.subplots(figsize=(11, 6.5), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    draw_seasonal(fig, ax, trend, top_regions)
    fig.text(0.02, 0.01, "자료: 네이버 데이터랩 검색어트렌드(\"{지역}여행\", 월간, 3개 회차 API 호출 결과를 서울 앵커로 재정규화)",
              fontsize=8, color=INK_MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT_DIR / "chart_seasonal_trend.svg", facecolor=SURFACE)
    fig.savefig(OUT_DIR / "chart_seasonal_trend.png", facecolor=SURFACE)
    plt.close(fig)


def main():
    trend, industry = load_data()
    df = build_summary(trend, industry)
    df.to_csv(OUT_DIR / "data_summary.csv", index=False, encoding="utf-8-sig")
    print(df[["sido_name", "search_index", "n_business_weighted", "n_employment_weighted",
              "search_pctile", "supply_pctile", "gap_score"]].to_string(index=False))

    chart_gap_ranking(df)
    chart_scatter(df)
    top5 = df.sort_values("search_index", ascending=False)["sido_name"].head(5).tolist()
    chart_seasonal(trend, top5)
    print(f"\nSaved charts to {OUT_DIR}")


if __name__ == "__main__":
    main()
