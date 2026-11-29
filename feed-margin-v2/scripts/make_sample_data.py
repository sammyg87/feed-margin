"""Build the MADE-UP feed mill sample data on top of REAL commodity prices.

Real:      data/commodity_prices.csv  (FRED corn & soybean meal, refresh with fetch_prices.py)
Made up:   a fictional Central Valley feed mill, "Valley Feed Co.": rations,
           volumes, selling prices, plant costs and sales notes.

Selling prices follow a common feed-industry practice: a price list set each
quarter (Jan/Apr/Jul/Oct) from the prior 3 months' ingredient cost plus a
target margin. When ingredient costs jump mid-quarter, margins get squeezed
until the next price list.

Run:  python3 scripts/make_sample_data.py
"""
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from margin.engine import delivered_prices  # noqa: E402

DATA = ROOT / "data"
random.seed(7)

# product, corn %, soybean meal %, other %, other-ingredient $/ton, conversion $/ton, target margin over ingredient cost $/ton, base tons/month
PRODUCTS = [
    ("Dairy lactating", 0.45, 0.25, 0.30, 260, 32, 78, 18000),
    ("Beef finisher",   0.75, 0.08, 0.17, 230, 28, 70, 6000),
    ("Poultry layer",   0.60, 0.25, 0.15, 420, 36, 95, 4500),
    ("Swine grower",    0.68, 0.24, 0.08, 380, 34, 88, 2500),
]
ASSUMPTIONS = [
    ("corn_basis_per_ton", 45.0, "Freight & basis to deliver corn to the Central Valley, $/short ton over the global price"),
    ("soymeal_basis_per_ton", 35.0, "Freight & basis to deliver soybean meal, $/short ton over the global price"),
    ("price_notice_days", 30, "Days of notice customers need before a price change"),
]
BEEF_SEASON = {1: 1.08, 2: 1.05, 3: 1.0, 4: 0.95, 5: 0.92, 6: 0.9, 7: 0.9, 8: 0.94, 9: 1.0, 10: 1.06, 11: 1.1, 12: 1.1}
NOTES = [
    ("2024-10-01", "Pricing", "Policy: each quarter's price list (Jan 1, Apr 1, Jul 1, Oct 1) = average ingredient cost of the prior 3 months + each product's target margin. Prices stay fixed for the quarter."),
    ("2026-07-01", "Pricing", "Q3 price list set from April-June average ingredient costs. Next price list effective Oct 1, from July-September average costs."),
    ("2026-08-20", "Purchasing", "Soybean meal offers up sharply; we are buying hand-to-mouth, about 2 weeks of coverage."),
    ("2026-09-10", "Sales", "Lost the Rancho Del Rio dairy account (about 1,500 tons/month) to a competitor quoting lower prices."),
    ("2026-09-25", "Sales", "Beef feedlots entering fall placements; volume picks up through winter."),
]


def main():
    DATA.mkdir(exist_ok=True)
    prod = pd.DataFrame(PRODUCTS, columns=["product", "corn_pct", "soymeal_pct", "other_pct", "base_other_cost_per_ton",
                                           "base_conversion_cost_per_ton", "target_margin_per_ton", "base_tons"])
    prod.to_csv(DATA / "products.csv", index=False)
    pd.DataFrame(ASSUMPTIONS, columns=["assumption", "value", "description"]).to_csv(DATA / "assumptions.csv", index=False)
    pd.DataFrame(NOTES, columns=["date", "source", "note"]).to_csv(DATA / "notes.csv", index=False)

    px = delivered_prices(DATA)
    months = list(px.index)
    rows = []
    for i, m in enumerate(months):
        yr_frac = i / 12
        mo = int(m[5:])
        quarter_start = mo in (1, 4, 7, 10)
        for p in prod.itertuples():
            infl = (1.03) ** yr_frac
            other = round(p.base_other_cost_per_ton * infl, 2)
            conv = round(p.base_conversion_cost_per_ton * infl, 2)

            def ingr(mm):
                return (p.corn_pct * px.loc[mm, "corn_per_ton"] + p.soymeal_pct * px.loc[mm, "soymeal_per_ton"]
                        + p.other_pct * other)

            if i == 0 or quarter_start:
                basis = months[max(0, i - 3):i] or [m]
                price = round(sum(ingr(x) for x in basis) / len(basis) + p.target_margin_per_ton)
            else:
                price = next(r["price_per_ton"] for r in reversed(rows) if r["product"] == p.product)
            season = BEEF_SEASON[mo] if p.product == "Beef finisher" else 1.0
            tons = p.base_tons * (1.03 ** yr_frac) * season * random.uniform(0.97, 1.03)
            if p.product == "Dairy lactating" and m >= "2026-09":
                tons -= 1500  # lost account (stays lost)
            rows.append({"month": m, "product": p.product, "tons": round(tons), "price_per_ton": price,
                         "other_cost_per_ton": other, "conversion_cost_per_ton": conv})
    pd.DataFrame(rows).to_csv(DATA / "sales.csv", index=False)
    print(f"{len(months)} months ({months[0]} to {months[-1]}) x {len(prod)} products -> data/sales.csv")


if __name__ == "__main__":
    main()
