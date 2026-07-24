"""Fetch 3-year monthly Naver DataLab search-trend indices for the "{시도}여행"
keyword pattern across all 17 시도, and load them into DuckDB.

Naver DataLab's search-trend ratio is normalized to a max of 100 *within a single
API request* only. Since a request allows at most 5 keyword groups, the 17 시도
must be split across multiple requests, whose ratios are NOT directly comparable
to each other out of the box. To reconcile them onto one common scale, 서울 is
included as an "anchor" keyword group in every request; each batch's ratios are
then rescaled by a constant factor so that the anchor's mean ratio in that batch
matches the anchor's mean ratio in the reference batch (the first one, where 서울
is the actual target).

Output table: naver_search_trend_sido(sido_name, period, ratio_scaled)
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "db" / "column_info.duckdb"
ENV_PATH = REPO_ROOT / ".env"

API_URL = "https://openapi.naver.com/v1/datalab/search"

REGION_KEYWORDS = {
    "서울": ["서울여행", "서울 여행"],
    "부산": ["부산여행", "부산 여행"],
    "대구": ["대구여행", "대구 여행"],
    "인천": ["인천여행", "인천 여행"],
    "광주": ["광주여행", "광주 여행"],
    "대전": ["대전여행", "대전 여행"],
    "울산": ["울산여행", "울산 여행"],
    "세종": ["세종여행", "세종 여행"],
    "경기": ["경기여행", "경기도여행", "경기 여행"],
    "강원": ["강원여행", "강원도여행", "강원 여행"],
    "충북": ["충북여행", "충청북도여행", "충북 여행"],
    "충남": ["충남여행", "충청남도여행", "충남 여행"],
    "전북": ["전북여행", "전라북도여행", "전북 여행"],
    "전남": ["전남여행", "전라남도여행", "전남 여행"],
    "경북": ["경북여행", "경상북도여행", "경북 여행"],
    "경남": ["경남여행", "경상남도여행", "경남 여행"],
    "제주": ["제주여행", "제주도여행", "제주 여행"],
}

ANCHOR = "서울"


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def call_datalab(client_id: str, client_secret: str, start: str, end: str, groups: list[dict]) -> dict:
    body = {
        "startDate": start,
        "endDate": end,
        "timeUnit": "month",
        "keywordGroups": groups,
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "X-Naver-Client-Id": client_id,
            "X-Naver-Client-Secret": client_secret,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def last_full_month_end(today: date) -> date:
    first_of_this_month = today.replace(day=1)
    return first_of_this_month - pd.Timedelta(days=1)


def main() -> None:
    env = load_env()
    client_id, client_secret = env["NAVER_ID"], env["NAVER_SECRET"]

    end = last_full_month_end(date.today())
    # 36 full months ending at `end`'s month
    start_ts = (pd.Timestamp(end).replace(day=1) - pd.DateOffset(months=35))
    start = start_ts.date()
    start_str, end_str = start.isoformat(), end.isoformat()
    print(f"Date range: {start_str} .. {end_str}")

    regions = list(REGION_KEYWORDS.keys())
    others = [r for r in regions if r != ANCHOR]
    batch_size = 4
    batches = [others[i : i + batch_size] for i in range(0, len(others), batch_size)]

    all_frames: list[pd.DataFrame] = []
    ref_anchor_series: pd.Series | None = None

    for bi, batch in enumerate(batches):
        names = [ANCHOR] + batch
        groups = [{"groupName": n, "keywords": REGION_KEYWORDS[n]} for n in names]
        print(f"Batch {bi + 1}/{len(batches)}: {names}")
        result = call_datalab(client_id, client_secret, start_str, end_str, groups)

        batch_df = {}
        for series in result["results"]:
            df = pd.DataFrame(series["data"])
            df["period"] = pd.to_datetime(df["period"])
            batch_df[series["title"]] = df.set_index("period")["ratio"]

        anchor_series = batch_df[ANCHOR]
        if ref_anchor_series is None:
            ref_anchor_series = anchor_series
            scale = 1.0
        else:
            common = ref_anchor_series.index.intersection(anchor_series.index)
            scale = ref_anchor_series.loc[common].mean() / anchor_series.loc[common].mean()

        for name in names:
            if name == ANCHOR and bi > 0:
                continue  # only keep anchor's own row from the reference (first) batch
            s = (batch_df[name] * scale).rename("ratio_scaled").reset_index()
            s["sido_name"] = name
            all_frames.append(s)

        time.sleep(0.2)

    out = pd.concat(all_frames, ignore_index=True)[["sido_name", "period", "ratio_scaled"]]
    out = out.sort_values(["sido_name", "period"]).reset_index(drop=True)

    con = duckdb.connect(str(DB_PATH))
    con.register("_staging", out)
    con.execute("DROP TABLE IF EXISTS naver_search_trend_sido")
    con.execute("CREATE TABLE naver_search_trend_sido AS SELECT * FROM _staging")
    con.unregister("_staging")
    con.close()

    print(f"\nSaved {len(out)} rows -> naver_search_trend_sido")
    print(out.groupby("sido_name")["ratio_scaled"].mean().sort_values(ascending=False))


if __name__ == "__main__":
    main()
