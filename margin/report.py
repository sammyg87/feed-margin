"""Report tables, all built by code."""
from __future__ import annotations

from datetime import date

from .engine import FeedMargin

LABELS = {"volume": "Volume", "mix": "Product mix", "price": "Selling price", "corn_cost": "Corn cost",
          "soymeal_cost": "Soybean meal cost", "other_ingredients": "Other ingredients",
          "conversion_cost": "Milling (conversion) cost"}


def money(x) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def per_ton(x) -> str:
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def bridge_table(fm: FeedMargin, month: str) -> str:
    pm, py = fm.bridge(month, "prior_month"), fm.bridge(month, "prior_year")
    rows = [f"| | vs {pm['base_month']} | vs {py['base_month']} |", "|---|---:|---:|",
            f"| Gross margin then | {money(pm['gross_margin_base'])} | {money(py['gross_margin_base'])} |"]
    for k, label in LABELS.items():
        rows.append(f"| {label} | {money(pm['effects'][k])} | {money(py['effects'][k])} |")
    rows.append(f"| **Gross margin {month}** | **{money(pm['gross_margin_now'])}** | **{money(py['gross_margin_now'])}** |")
    return "\n".join(rows)


def product_table(fm: FeedMargin, month: str) -> str:
    s = fm.summary(month)
    rows = ["| Product | Tons | Price/ton | Ingredients/ton | Margin over ingredients | Gross margin/ton | "
            "GM/ton prior month | GM/ton prior year |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for p in s["products"]:
        rows.append(f"| {p['product']} | {p['tons']:,.0f} | {per_ton(p['price_per_ton'])} | "
                    f"{per_ton(p['ingredient_cost_per_ton'])} | {per_ton(p['moic_per_ton'])} | "
                    f"{per_ton(p['gm_per_ton'])} | {per_ton(p.get('gm_per_ton_prior_month', 0))} | "
                    f"{per_ton(p.get('gm_per_ton_prior_year', 0))} |")
    t = s["total"]
    rows.append(f"| **Total** | **{t['tons']:,.0f}** | | | | **{per_ton(t['gm_per_ton'])}** | "
                f"{per_ton(s['total_prior_month']['gm_per_ton'])} | {per_ton(s['total_prior_year']['gm_per_ton'])} |")
    return "\n".join(rows)


def pricing_table(fm: FeedMargin, month: str) -> str:
    p = fm.pricing_need(month, "standard")
    rows = ["| Product | Current price | Price to hit target | Increase | Margin recovered / month |",
            "|---|---:|---:|---:|---:|"]
    for r in p["products"]:
        rows.append(f"| {r['product']} | {per_ton(r['current_price'])} | {per_ton(r['price_needed'])} | "
                    f"{per_ton(r['increase_per_ton'])} ({r['increase_pct']:+.1f}%) | "
                    f"{money(r['monthly_margin_recovered_at_current_tons'])} |")
    return "\n".join(rows) + "\n\n_Assumes ingredient costs stay at this month's level._"


def commodity_table(fm: FeedMargin) -> str:
    c = fm.commodity_prices()
    rows = ["| Month | Corn $/mt (FRED) | Soybean meal $/mt (FRED) | Corn delivered $/ton | Soymeal delivered $/ton |",
            "|---|---:|---:|---:|---:|"]
    for r in c["months"]:
        rows.append(f"| {r['month']} | {r['corn_usd_per_mt']:,.2f} | {r['soymeal_usd_per_mt']:,.2f} | "
                    f"{r['corn_per_ton']:,.2f} | {r['soymeal_per_ton']:,.2f} |")
    return "\n".join(rows)


def offline_memo(fm: FeedMargin, month: str) -> str:
    b = fm.bridge(month, "prior_month")
    top = sorted(b["effects"].items(), key=lambda kv: -abs(kv[1]))[:3]
    return ("## Headline\n\n"
            f"Gross margin {money(b['gross_margin_now'])} in {month} vs {money(b['gross_margin_base'])} in "
            f"{b['base_month']} ({money(b['total_change'])}). Biggest drivers: "
            + ", ".join(f"{LABELS[k].lower()} {money(v)}" for k, v in top) + ".\n\n"
            "_Rule-based summary. Run without --offline for the agent's analysis and pricing recommendation._")


def build(fm: FeedMargin, month: str, memo: str, unverified: list[str], mode: str) -> str:
    warn = ""
    if unverified:
        warn = ("\n> ⚠️ **Guardrail:** these figures could not be traced to the data: "
                f"{', '.join(unverified)}. Check them before sending.\n")
    return (f"# Gross Margin Review: {month}\n"
            f"_Valley Feed Co. (fictional) · corn & soybean meal prices: FRED (real) · sales and costs: sample data · "
            f"generated {date.today():%b %d, %Y} · memo: {mode}_\n{warn}\n{memo}\n\n---\n"
            f"## Margin bridge (computed by code)\n\n{bridge_table(fm, month)}\n\n"
            f"## By product\n\n{product_table(fm, month)}\n\n"
            f"## Price needed to restore target margin\n\n{pricing_table(fm, month)}\n\n"
            f"## Commodity prices\n\n{commodity_table(fm)}\n")
