"""Refresh corn and soybean meal prices from FRED (St. Louis Fed). No API key needed.

Series (IMF global prices, US$ per metric ton, monthly):
  PMAIZMTUSDM  Global price of Corn
  PSMEAUSDM    Global price of Soybean Meal

  python3 scripts/fetch_prices.py            # last 24 months -> data/commodity_prices.csv
  python3 scripts/fetch_prices.py --months 36
Then rebuild the sample sales:  python3 scripts/make_sample_data.py
"""
import argparse
import io
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
SERIES = {"PMAIZMTUSDM": "corn_usd_per_mt", "PSMEAUSDM": "soymeal_usd_per_mt"}
OUT = Path(__file__).resolve().parent.parent / "data" / "commodity_prices.csv"


def fetch(series_id: str) -> pd.Series:
    req = urllib.request.Request(URL.format(series_id), headers={"User-Agent": "feed-margin-agent"})
    with urllib.request.urlopen(req, timeout=30) as r:
        df = pd.read_csv(io.StringIO(r.read().decode()))
    df.columns = ["date", "value"]
    df = df[pd.to_numeric(df.value, errors="coerce").notna()]
    return pd.Series(df.value.astype(float).values, index=pd.to_datetime(df.date).dt.strftime("%Y-%m"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=24)
    n = ap.parse_args().months
    data = pd.DataFrame({col: fetch(sid) for sid, col in SERIES.items()}).dropna().tail(n)
    data.index.name = "month"
    data.to_csv(OUT)
    print(f"Saved {len(data)} months ({data.index[0]} to {data.index[-1]}) to {OUT}")
    print(data.tail(3).round(2).to_string())
