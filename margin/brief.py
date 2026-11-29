"""Public Feed Cost Brief: REAL data only (FRED corn & soybean meal through typical
rations). Written for growers, dairies, feedlots and anyone in ag. The fictional
mill's sales and margins are never used here.
"""
from __future__ import annotations

import re
from pathlib import Path

from .engine import FeedMargin

START, END = "<!-- FEED-COST-BRIEF:START -->", "<!-- FEED-COST-BRIEF:END -->"

BRIEF_SYSTEM = """You write a short monthly feed cost brief for people in agriculture (dairies, feedlots,
poultry and hog producers, growers) on LinkedIn and GitHub. Plain, practical, neutral.

Rules:
- Every dollar figure and percent must come straight from a tool result. Round dollars to cents
  per ton. Never compute numbers yourself.
- Say what moved (corn, soybean meal), how much it changed feed cost per ton for each ration
  type, and which operations feel it most and why (their soybean meal or corn share).
- No buying, selling, hedging or trading advice, and no price predictions. You may say what to watch.
- The rations are illustrative; say "a typical dairy ration", not "dairy feed costs".
- 120-170 words. No headings; 1 short paragraph plus 2-3 bullets."""

BRIEF_TASK = "Write the feed cost brief for {month}. Use get_feed_cost_index and get_commodity_prices."
BRIEF_TOOLS = ("get_feed_cost_index", "get_commodity_prices")


def money(x: float) -> str:
    return f"-${abs(x):,.2f}" if x < 0 else f"+${x:,.2f}"


def index_table(fm: FeedMargin, month: str) -> str:
    fc = fm.feed_cost_index(month)
    rows = [f"| Typical ration | Corn / soy meal | Grain + protein cost per ton | vs {fc['prior_month']} | vs {fc['prior_year']} |",
            "|---|---|---:|---:|---:|"]
    for r in fc["rations"]:
        rows.append(f"| {r['ration']} | {r['corn_pct']}% / {r['soymeal_pct']}% | ${r['grain_protein_cost_per_ton']:,.2f} | "
                    f"{money(r.get('change_vs_prior_month', 0))} ({r.get('change_vs_prior_month_pct', 0):+.1f}%) | "
                    f"{money(r.get('change_vs_prior_year', 0))} ({r.get('change_vs_prior_year_pct', 0):+.1f}%) |")
    p = fc["prices"]
    c, s = p["corn_per_ton_change"], p["soymeal_per_ton_change"]
    rows += ["", f"Delivered corn **${c['latest']:,.2f}/ton** ({c['vs_prior_month_pct']:+.1f}% m/m, "
             f"{c['vs_prior_year_pct']:+.1f}% y/y) · soybean meal **${s['latest']:,.2f}/ton** "
             f"({s['vs_prior_month_pct']:+.1f}% m/m, {s['vs_prior_year_pct']:+.1f}% y/y)"]
    return "\n".join(rows)


def build_brief(fm: FeedMargin, month: str, commentary: str, unverified: list[str]) -> str:
    warn = (f"\n> ⚠️ Guardrail: could not verify {', '.join(unverified)}.\n" if unverified else "")
    return (f"### 🌽 Feed Cost Brief: {month}\n{warn}\n{commentary}\n\n{index_table(fm, month)}\n\n"
            "<sub>Corn & soybean meal: FRED (IMF global prices, PMAIZMTUSDM / PSMEAUSDM), converted to $/short ton "
            "plus an assumed freight/basis to California. Rations are illustrative inclusion rates, not nutrition "
            "advice. Not trading advice.</sub>\n")


def offline_commentary(fm: FeedMargin, month: str) -> str:
    fc = fm.feed_cost_index(month)
    top = max(fc["rations"], key=lambda r: r.get("change_vs_prior_month", 0))
    return (f"Grain and protein cost per ton moved most for a typical {top['ration'].lower()} ration "
            f"({money(top.get('change_vs_prior_month', 0))}/ton vs {fc['prior_month']}).")


def update_readme(readme: Path, brief_md: str) -> bool:
    """Replace the block between the markers. Returns True if the file changed."""
    text = readme.read_text()
    block = f"{START}\n{brief_md}\n{END}"
    new = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S) \
        if START in text else block + "\n\n" + text
    if new != text:
        readme.write_text(new)
        return True
    return False
