# Feed Mill Margin Agent

<!-- FEED-COST-BRIEF:START -->
### 🌽 Feed Cost Brief: 2026-09

Soybean meal drove September's jump. Delivered soybean meal rose to $477.95 per short ton, up 29.7% from August and 44.6% from a year ago. Corn rose less, to $259.93 per ton, up 5.8% on the month and 16.6% on the year. The corn-plus-soybean-meal cost in a ton of feed rose for every illustrative ration:

- **A typical dairy ration:** $236.46 per ton, up $33.73 (16.6%) from August.
- **A typical swine grower ration:** $291.46, up $35.89 (14.0%). **A typical layer ration:** $275.45, up $35.85 (15.0%).
- **A typical beef finisher ration:** $233.18, up $19.38 (9.1%).

Rations with about 24-25% soybean meal (dairy, layer, swine) felt the most, because soybean meal rose the most. A typical beef finisher ration is 75% corn and only 8% soybean meal, so it was cushioned. Watch whether soybean meal holds near these levels in October. These figures cover corn and soybean meal only, with assumed freight and basis to California.

| Typical ration | Corn / soy meal | Grain + protein cost per ton | vs 2026-08 | vs 2025-09 |
|---|---|---:|---:|---:|
| Dairy lactating | 45% / 25% | $236.46 | +$33.73 (+16.6%) | +$53.51 (+29.2%) |
| Beef finisher | 75% / 8% | $233.18 | +$19.38 (+9.1%) | +$39.54 (+20.4%) |
| Poultry layer | 60% / 25% | $275.45 | +$35.85 (+15.0%) | +$59.06 (+27.3%) |
| Swine grower | 68% / 24% | $291.46 | +$35.89 (+14.0%) | +$60.54 (+26.2%) |

Delivered corn **$259.93/ton** (+5.8% m/m, +16.6% y/y) · soybean meal **$477.95/ton** (+29.7% m/m, +44.6% y/y)

<sub>Corn & soybean meal: FRED (IMF global prices, PMAIZMTUSDM / PSMEAUSDM), converted to $/short ton plus an assumed freight/basis to California. Rations are illustrative inclusion rates, not nutrition advice. Not trading advice.</sub>

[Full margin review for 2026-09 →](reports/margin_2026-09.md)

<!-- FEED-COST-BRIEF:END -->

An AI agent that explains a feed manufacturer's monthly gross margin and recommends pricing action. It uses **real corn and soybean meal prices** from FRED, run through a fictional mill's rations and sales.

**The AI analyzes and recommends. Code does every calculation. A guardrail checks every number.**

## The business problem

A feed mill's profit is mostly the spread between what it sells feed for and what the ingredients cost. Corn and soybean meal move every day, but customers buy off a price list that changes only periodically. When ingredient costs spike mid-quarter, margin gets squeezed until the next price change. Finance has to explain how much of the squeeze came from each ingredient, which products were hit hardest, and how much price to take back, without losing customers.

That actually happened in the real 2026 data: **soybean meal rose about 30% from August to September**, and about 57% over three months.

## What the agent does

- **Ration-based costing**: ingredient cost per ton = corn % × delivered corn + soybean meal % × delivered soybean meal + other ingredients. Delivered prices convert FRED's $/metric ton to $/short ton and add freight and basis to the Central Valley.
- **Margin bridge** (reconciles to the cent): the gross margin change vs the prior month and prior year, split into **volume, mix, price, corn, soybean meal, other ingredients and milling cost**, plus price, corn and soybean meal effects by product.
- **Pricing need**: the price per ton each product needs to restore its target margin at current costs, and the monthly margin it would recover.
- **Next price list check**: what the standard policy (3-month average cost + target margin) would put on the next quarterly list, and how far short of today's costs it falls.
- **Sensitivity**: the monthly margin hit per $10/ton move in corn or soybean meal, by product.
- **Business context**: notes from pricing, purchasing and sales (price list timing, a lost dairy account, about 2 weeks of soybean meal coverage, a 30-day customer notice period). The agent has to weigh these in its recommendation.
- **CFO memo**: headline, what moved margin, product-level detail, pricing recommendation with trade-offs, and risks.
- **Guardrail**: every `$` and `%` the AI writes must match a tool result. One retry, then a visible warning.

The tables in the report (bridge, products, pricing, commodity prices) are built by code. The AI doesn't write them.

## Run it

```bash
python3 -m pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key

python3 run.py                         # memo for the latest month
python3 run.py --month 2026-08
python3 run.py --ask "Which product is most exposed to soybean meal?"
python3 run.py --brief                 # public Feed Cost Brief + README update
python3 run.py --offline               # no API key: tables + rule-based summary
python3 tests/test_all.py
```

**Refresh with the latest real prices** (FRED, no key needed):
```bash
python3 scripts/fetch_prices.py        # updates data/commodity_prices.csv
python3 scripts/make_sample_data.py    # rebuilds the sample sales on the new prices
```

## Runs automatically every month

A GitHub Actions workflow (`.github/workflows/monthly.yml`) runs on the 18th of each month, after FRED posts the prior month's prices:

1. Pulls the latest corn and soybean meal prices from FRED.
2. Rebuilds the sample mill data. Past months never change; each run adds the new month.
3. Runs the tests.
4. Writes the **margin memo** (`reports/margin_YYYY-MM.md`) and the **public Feed Cost Brief** (`reports/feed_cost_brief_YYYY-MM.md`), and updates the brief at the top of this README.
5. Commits the new reports and logs the run in `reports/run_log.csv`, including guardrail flags.
6. Optionally sends a phone alert through ntfy.

If FRED hasn't posted a new month yet, the run does nothing. Run it by hand anytime: **Actions → Monthly feed margin report → Run workflow**.

**Setup:** in the repo, go to **Settings → Secrets and variables → Actions** and add `ANTHROPIC_API_KEY`. To get phone alerts, also add `NTFY_TOPIC`.

### The Feed Cost Brief (real data only)

The public brief uses **only real data**: FRED corn and soybean meal prices run through typical dairy, beef, layer and swine rations to show what the grain and protein in a ton of feed costs, and how much it changed. The fictional mill's sales and margins never appear in it. It runs as a separate agent with real-data tools only, so the guardrail can't let a sample-data number slip in.

## Data

| File | Real or sample | What it is |
|---|---|---|
| `commodity_prices.csv` | **Real**: FRED `PMAIZMTUSDM`, `PSMEAUSDM` (IMF global prices, $/metric ton) | Corn and soybean meal, monthly |
| `products.csv` | Sample | 4 rations (dairy, beef, layer, swine): ingredient %, target margin, base volume |
| `sales.csv` | Sample | Monthly tons, price list, other-ingredient and milling cost by product |
| `assumptions.csv` | Sample | Freight/basis to deliver corn and soybean meal; customer notice period |
| `notes.csv` | Sample | Pricing policy, purchasing and sales notes (dated; older notes are treated as background) |

Valley Feed Co. is fictional. Prices follow a common practice: a quarterly price list set from the prior 3 months' ingredient cost plus a target margin.

## Project layout

```
margin/engine.py     costing, bridge, pricing need, sensitivity
margin/agent.py      Claude agent + tools
margin/guardrail.py  checks every figure in the memo
margin/report.py     tables + offline summary
scripts/             FRED refresh, sample data
run.py               command line
```
