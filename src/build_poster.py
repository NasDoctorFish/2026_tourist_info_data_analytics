"""Compose the analysis into a single A0 portrait poster.

Layout follows Mike Morrison's "#betterposter" method (one huge plain-language
takeaway sentence leads the page; a quiet "silent presenter" sidebar carries
data/method notes; one hero chart carries the finding; secondary charts sit in
a smaller "look closer" row for people who linger) — adapted from landscape to
A0 portrait. Rendered as a true-size vector PDF (edit in Illustrator/Figma)
plus a high-res PNG preview.

Run: python src/build_poster.py
"""
from __future__ import annotations

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle

from analyze_and_visualize import (
    BLUE,
    CAT,
    GRID,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    OUT_DIR,
    RED,
    SURFACE,
    build_summary,
    draw_gap_ranking,
    draw_scatter,
    draw_seasonal,
    load_data,
)

MM_TO_IN = 1 / 25.4
A0_W_MM, A0_H_MM = 841, 1189
FIG_W, FIG_H = A0_W_MM * MM_TO_IN, A0_H_MM * MM_TO_IN  # 33.11 x 46.81 in

matplotlib.rcParams["pdf.fonttype"] = 42  # embed as editable text, not curves

L, R = 0.055, 0.945  # shared content margins
CONTENT_W = R - L


def hline(fig, y, x0=L, x1=R, color=GRID, lw=1.0):
    fig.add_artist(plt.Line2D([x0, x1], [y, y], transform=fig.transFigure, color=color, linewidth=lw))


def main():
    trend, industry = load_data()
    df = build_summary(trend, industry)
    top5 = df.sort_values("search_index", ascending=False)["sido_name"].head(5).tolist()

    risk = df[df["gap_score"] > 0].sort_values("gap_score", ascending=False)
    n_risk = len(risk)
    max_gap = df.iloc[0]

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=150)
    fig.patch.set_facecolor(SURFACE)

    # ================= 1. Meta bar =================
    fig.text(L, 0.975, "2026 관광데이터 분석 공모전 · 관광산업조사 × 네이버 데이터랩 검색어트렌드 융합분석",
              fontsize=13, color=INK_MUTED, va="top")
    fig.text(R, 0.975, "지역관광 활성화 — 수요·공급 격차 분석", fontsize=13,
              color=INK_MUTED, ha="right", va="top")
    hline(fig, 0.965, lw=1.0)

    # ================= 2. Billboard takeaway sentence =================
    headline = [
        f"{'·'.join(risk['sido_name'].head(3))} 등 {n_risk}개 지역은",
        f"검색 수요가 관광산업 공급을 최대 {max_gap['gap_score']:.0f}%p 앞질러,",
        "다가오는 성수기에 혼잡이 집중될 것으로 예측된다",
    ]
    for i, line in enumerate(headline):
        fig.text(L, 0.945 - i * 0.052, line, fontsize=50, fontweight="bold",
                  color=INK_PRIMARY, va="top", linespacing=1.15)
    fig.text(L, 0.945 - len(headline) * 0.052 - 0.006,
              "네이버 검색어트렌드(\"{지역}여행\", 최근 12개월)와 2024년 기준 관광산업조사를 백분위로 표준화해 지역별 갭을 계산했다",
              fontsize=15, color=INK_SECONDARY, va="top")
    hline(fig, 0.735, lw=2.2, color=INK_PRIMARY)

    # ================= 3. Body: silent-presenter sidebar + hero chart =================
    body_top, body_bot = 0.715, 0.345
    side_w = 0.20
    side_x = L

    fig.text(side_x, body_top, "어떻게 분석했나", fontsize=19, fontweight="bold",
              color=INK_PRIMARY, va="top")

    blocks = [
        ("데이터", RED, [
            "관광산업조사 2024\n(지역별 사업체·종사자 규모,\n관광진흥법 기준 가중치 적용)",
            "네이버 데이터랩 검색어트렌드\n(\"{지역}여행\", 17개 시도 × 36개월)",
        ]),
        ("방법", BLUE, [
            "검색지수·사업체수를 각각\n백분위 순위로 표준화",
            "갭점수 = 검색백분위\n- 공급백분위",
        ]),
        ("한계", INK_MUTED, [
            "검색어는 실거주자 검색과\n혼재될 수 있음",
            "공급 지표는 2024년\n단일 연도 스냅샷",
        ]),
    ]
    y = body_top - 0.045
    for label, color, items in blocks:
        fig.add_artist(Rectangle((side_x, y - 0.006), 0.028, 0.012, transform=fig.transFigure,
                                   facecolor=color, edgecolor="none"))
        fig.text(side_x + 0.038, y, label, fontsize=15.5, fontweight="bold", color=INK_PRIMARY, va="top")
        y -= 0.028
        for item in items:
            fig.text(side_x + 0.006, y, "· " + item, fontsize=12.5, color=INK_SECONDARY,
                      va="top", linespacing=1.45)
            y -= 0.012 * (item.count("\n") + 1) + 0.017

    fig.add_artist(plt.Line2D([side_x + side_w + 0.012, side_x + side_w + 0.012], [body_top, body_bot + 0.01],
                                transform=fig.transFigure, color=GRID, linewidth=1.2))

    hero_x = side_x + side_w + 0.045
    ax_hero = fig.add_axes([hero_x, body_bot, R - hero_x, body_top - body_bot - 0.01])
    draw_gap_ranking(fig, ax_hero, df, fs=1.75)

    hline(fig, body_bot - 0.018, lw=1.0)

    # ================= 4. "Look closer" secondary row =================
    fig.text(L, body_bot - 0.04, "더 자세히 보기 — 왜 이런 패턴이 나타나는가", fontsize=17,
              fontweight="bold", color=INK_PRIMARY, va="top")

    ammo_top, ammo_bot = body_bot - 0.075, 0.155
    gap_w = 0.03
    half_w = (CONTENT_W - gap_w) / 2
    ax_scatter = fig.add_axes([L, ammo_bot, half_w, ammo_top - ammo_bot])
    draw_scatter(fig, ax_scatter, df, fs=1.15)
    ax_season = fig.add_axes([L + half_w + gap_w, ammo_bot, half_w, ammo_top - ammo_bot])
    draw_seasonal(fig, ax_season, trend, top5, fs=1.15)

    hline(fig, ammo_bot - 0.018, lw=1.0)

    # ================= 5. Compact policy strips =================
    strips = [
        (RED, "혼잡 위험 — 공급 확충 우선", "대전·울산·제주·대구·광주: 검색 수요가 공급을 크게 앞섬, 성수기 전 숙박·이용시설 확충 시급"),
        (BLUE, "저활용 — 목적지 브랜딩 투자", "경북·경기·경남·충남: 공급 인프라는 충분하나 검색 수요를 못 끌어냄, 콘텐츠 투자 효용 최대"),
        (INK_MUTED, "저저 군집 — 광역 연계 개발", "세종·충북 등 7개 지역: 검색·공급 모두 하위권, 개별보다 광역 관광벨트 전략이 유효"),
    ]
    strip_top = ammo_bot - 0.045
    strip_h = 0.026
    col_w = CONTENT_W / 3
    for i, (color, title, body) in enumerate(strips):
        x = L + i * col_w
        fig.add_artist(Rectangle((x, strip_top - strip_h), 0.012, strip_h, transform=fig.transFigure,
                                   facecolor=color, edgecolor="none"))
        fig.text(x + 0.02, strip_top - 0.002, title, fontsize=13.5, fontweight="bold",
                  color=INK_PRIMARY, va="top")
        fig.text(x + 0.02, strip_top - 0.017, body, fontsize=10.5, color=INK_SECONDARY,
                  va="top", linespacing=1.35, wrap=True)

    # ================= 6. Footer =================
    hline(fig, 0.05, lw=1.0)
    fig.text(L, 0.038,
              "자료: 한국문화관광연구원 관광지식정보시스템(Tourgo) 「2024년 기준 관광산업조사 RAWDATA(관광진흥법 기준)」  ·  네이버 데이터랩 검색어트렌드 API(2023.07~2026.06 월간)",
              fontsize=10.5, color=INK_MUTED)
    fig.text(L, 0.023,
              "방법론: 검색백분위 - 공급백분위 = 갭점수 (17개 시도 순위 기준). 서울을 앵커로 API 5개 회차 결과를 재정규화.",
              fontsize=10.5, color=INK_MUTED)

    out_pdf = OUT_DIR / "poster_A0.pdf"
    out_png = OUT_DIR / "poster_A0_preview.png"
    fig.savefig(out_pdf, facecolor=SURFACE)
    fig.savefig(out_png, facecolor=SURFACE, dpi=150)
    plt.close(fig)
    print(f"Saved {out_pdf} ({A0_W_MM}x{A0_H_MM}mm vector) and {out_png}")


if __name__ == "__main__":
    main()
