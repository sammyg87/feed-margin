"""Refresh corn and soybean meal prices from FRED (St. Louis Fed). No API key needed.

Series (IMF global prices, US$ per metric ton, monthly):
  PMAIZMTUSDM  Global price of Corn
  PSMEAUSDM    Global price of Soybean Meal

  python3 scripts/fetch_prices.py                  # Oct 2024 to latest -> data/commodity_prices.csv
  python3 scripts/fetch_prices.py --start 2023-10

The start month is fixed so each refresh only ADDS months: the sample history
built on top of it never changes.

Reliability: FRED can be slow from cloud servers, so each series is tried up to
4 times with a long timeout. If FRED still can't be reached, the existing price
file is kept and the script exits normally: the scheduled run then finds no new
month and skips, instead of failing. Optional: set FRED_API_KEY (free from
fred.stlouisfed.org) to use FRED's official API first.
"""
import argparse
import io
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
API_URL = ("https://api.stlouisfed.org/fred/series/observations?series_id={}&api_key={}"
           "&file_type=json&observation_start=2015-01-01")
SERIES = {"PMAIZMTUSDM": "corn_usd_per_mt", "PSMEAUSDM": "soymeal_usd_per_mt"}
OUT = Path(__file__).resolve().parent.parent / "data" / "commodity_prices.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; feed-margin-agent/1.0)"}
TRIES, TIMEOUT = 4, 90


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode()


def _from_api(series_id: str, key: str) -> pd.Series:
    obs = json.loads(_get(API_URL.format(series_id, key)))["observations"]
    df = pd.DataFrame(obs)
    df = df[pd.to_numeric(df.value, errors="coerce").notna()]
    return pd.Series(df.value.astype(float).values, index=pd.to_datetime(df.date).dt.strftime("%Y-%m"))


def _from_csv(series_id: str) -> pd.Series:
    df = pd.read_csv(io.StringIO(_get(CSV_URL.format(series_id))))
    df.columns = ["date", "value"]
    df = df[pd.to_numeric(df.value, errors="coerce").notna()]
    return pd.Series(df.value.astype(float).values, index=pd.to_datetime(df.date).dt.strftime("%Y-%m"))


def fetch(series_id: str) -> pd.Series:
    key = os.environ.get("FRED_API_KEY")
    last = None
    for attempt in range(1, TRIES + 1):
        for name, fn in ((("api", lambda: _from_api(series_id, key)),) if key else ()) + (("csv", lambda: _from_csv(series_id)),):
            try:
                return fn()
            except Exception as ex:
                last = ex
                print(f"  {series_id} via {name}, try {attempt}/{TRIES}: {type(ex).__name__}: {ex}")
        time.sleep(10 * attempt)
    raise RuntimeError(f"Could not reach FRED for {series_id}: {last}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-10")
    start = ap.parse_args().start
    try:
        data = pd.DataFrame({col: fetch(sid) for sid, col in SERIES.items()}).dropna()
    except RuntimeError as ex:
        print(f"WARNING: {ex}\nKeeping the existing {OUT.name}; this run will report nothing new.")
        sys.exit(0)
    data = data[data.index >= start]
    data.index.name = "month"
    data.to_csv(OUT)
    print(f"Saved {len(data)} months ({data.index[0]} to {data.index[-1]}) to {OUT}")
    print(data.tail(3).round(2).to_string())
