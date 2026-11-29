"""Feed mill margin engine. All math lives here.

Per short ton of feed:
  ingredient cost = corn% x delivered corn + soymeal% x delivered soymeal + other% x other ingredients
  margin over ingredient cost (MOIC) = price - ingredient cost
  gross margin = MOIC - conversion (milling) cost
Delivered price = FRED global $/metric ton x 0.907185 (-> $/short ton) + freight/basis.

Margin bridge (this month vs a base month), exact to the cent:
  volume   = (total tons now - total tons base) x base avg gross margin/ton
  mix      = sum_i (tons_i now - total now x base share_i) x base gross margin/ton_i
  price    = sum_i tons_i now x (price now - price base)
  corn     = -sum_i tons_i now x (corn cost/ton now - base)      (same for soymeal, other, conversion)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
MT_TO_SHORT_TON = 0.907185
COST_PARTS = ["corn", "soymeal", "other", "conversion"]


def delivered_prices(data_dir: Path | str = DATA) -> pd.DataFrame:
    d = Path(data_dir)
    px = pd.read_csv(d / "commodity_prices.csv").set_index("month")
    a = pd.read_csv(d / "assumptions.csv").set_index("assumption").value
    px["corn_per_ton"] = (px.corn_usd_per_mt * MT_TO_SHORT_TON + a["corn_basis_per_ton"]).round(2)
    px["soymeal_per_ton"] = (px.soymeal_usd_per_mt * MT_TO_SHORT_TON + a["soymeal_basis_per_ton"]).round(2)
    return px


class FeedMargin:
    def __init__(self, data_dir: Path | str = DATA):
        d = Path(data_dir)
        self.px = delivered_prices(d)
        self.products = pd.read_csv(d / "products.csv").set_index("product")
        self.notes = pd.read_csv(d / "notes.csv") if (d / "notes.csv").exists() else pd.DataFrame()
        self.assumptions = pd.read_csv(d / "assumptions.csv")
        s = pd.read_csv(d / "sales.csv").join(self.products, on="product").join(self.px, on="month")
        s["corn_cost_per_ton"] = (s.corn_pct * s.corn_per_ton).round(4)
        s["soymeal_cost_per_ton"] = (s.soymeal_pct * s.soymeal_per_ton).round(4)
        s["other_ingr_per_ton"] = (s.other_pct * s.other_cost_per_ton).round(4)
        s["ingredient_cost_per_ton"] = s.corn_cost_per_ton + s.soymeal_cost_per_ton + s.other_ingr_per_ton
        s["moic_per_ton"] = s.price_per_ton - s.ingredient_cost_per_ton
        s["gm_per_ton"] = s.moic_per_ton - s.conversion_cost_per_ton
        s["revenue"] = s.tons * s.price_per_ton
        s["gross_margin"] = s.tons * s.gm_per_ton
        self.detail = s
        self.months = sorted(s.month.unique())

    # ---------- helpers ----------
    def _month(self, month: str | None) -> str:
        m = month or self.months[-1]
        if m not in self.months:
            raise ValueError(f"Unknown month {m!r}. Available: {self.months[0]} to {self.months[-1]}")
        return m

    def _base(self, month: str, compare_to: str) -> str:
        i = self.months.index(month)
        j = i - 1 if compare_to == "prior_month" else i - 12
        if compare_to not in ("prior_month", "prior_year"):
            raise ValueError("compare_to must be 'prior_month' or 'prior_year'")
        if j < 0:
            raise ValueError(f"No {compare_to} data for {month}")
        return self.months[j]

    def _rows(self, month):
        return self.detail[self.detail.month == month].set_index("product")

    # ---------- tools ----------
    def commodity_prices(self, last: int = 13) -> dict:
        px = self.px.tail(last)
        latest = self.px.index[-1]
        out = {"note": "FRED/IMF global prices in $/metric ton; delivered = $/short ton incl. freight & basis.",
               "months": px[["corn_usd_per_mt", "soymeal_usd_per_mt", "corn_per_ton", "soymeal_per_ton"]]
               .round(2).reset_index().to_dict("records")}
        for col in ("corn_per_ton", "soymeal_per_ton"):
            s = self.px[col]
            out[f"{col}_change"] = {
                "latest_month": latest, "latest": round(s.iloc[-1], 2),
                "vs_prior_month_pct": round((s.iloc[-1] / s.iloc[-2] - 1) * 100, 1),
                "vs_3_months_ago_pct": round((s.iloc[-1] / s.iloc[-4] - 1) * 100, 1),
                "vs_prior_year_pct": round((s.iloc[-1] / s.iloc[-13] - 1) * 100, 1) if len(s) > 12 else None}
        return out

    def summary(self, month: str | None = None) -> dict:
        m = self._month(month)
        cols = ["tons", "price_per_ton", "corn_cost_per_ton", "soymeal_cost_per_ton", "other_ingr_per_ton",
                "ingredient_cost_per_ton", "moic_per_ton", "conversion_cost_per_ton", "gm_per_ton",
                "revenue", "gross_margin"]
        cur = self._rows(m)[cols]
        out = {"month": m, "products": []}
        for comp in ("prior_month", "prior_year"):
            try:
                out[f"{comp}_month"] = self._base(m, comp)
            except ValueError:
                out[f"{comp}_month"] = None
        for p, r in cur.iterrows():
            rec = {"product": p, **{k: round(float(v), 2) for k, v in r.items()}}
            for comp in ("prior_month", "prior_year"):
                b = out[f"{comp}_month"]
                if b:
                    br = self._rows(b).loc[p]
                    rec[f"gm_per_ton_{comp}"] = round(float(br.gm_per_ton), 2)
                    rec[f"gross_margin_{comp}"] = round(float(br.gross_margin), 2)
                    rec[f"tons_{comp}"] = round(float(br.tons), 2)
            out["products"].append(rec)
        tot = lambda df: {"tons": round(float(df.tons.sum()), 2), "revenue": round(float(df.revenue.sum()), 2),
                          "gross_margin": round(float(df.gross_margin.sum()), 2),
                          "gm_per_ton": round(float(df.gross_margin.sum() / df.tons.sum()), 2),
                          "gm_pct_of_revenue": round(float(df.gross_margin.sum() / df.revenue.sum() * 100), 1)}
        out["total"] = tot(cur)
        for comp in ("prior_month", "prior_year"):
            b = out[f"{comp}_month"]
            if b:
                out[f"total_{comp}"] = tot(self._rows(b))
        return out

    def bridge(self, month: str | None = None, compare_to: str = "prior_month") -> dict:
        m = self._month(month)
        b = self._base(m, compare_to)
        c, z = self._rows(m), self._rows(b)
        T1, T0 = c.tons.sum(), z.tons.sum()
        gm0 = z.gm_per_ton
        avg0 = z.gross_margin.sum() / T0
        share0 = z.tons / T0
        parts = {
            "volume": (T1 - T0) * avg0,
            "mix": float(((c.tons - T1 * share0) * gm0).sum()),
            "price": float((c.tons * (c.price_per_ton - z.price_per_ton)).sum()),
            "corn_cost": float(-(c.tons * (c.corn_cost_per_ton - z.corn_cost_per_ton)).sum()),
            "soymeal_cost": float(-(c.tons * (c.soymeal_cost_per_ton - z.soymeal_cost_per_ton)).sum()),
            "other_ingredients": float(-(c.tons * (c.other_ingr_per_ton - z.other_ingr_per_ton)).sum()),
            "conversion_cost": float(-(c.tons * (c.conversion_cost_per_ton - z.conversion_cost_per_ton)).sum()),
        }
        total = float(c.gross_margin.sum() - z.gross_margin.sum())
        assert abs(sum(parts.values()) - total) < 0.05, "bridge does not reconcile"
        by_product = []
        for p in c.index:
            by_product.append({
                "product": p,
                "price_effect": round(float(c.tons[p] * (c.price_per_ton[p] - z.price_per_ton[p])), 2),
                "corn_effect": round(float(-c.tons[p] * (c.corn_cost_per_ton[p] - z.corn_cost_per_ton[p])), 2),
                "soymeal_effect": round(float(-c.tons[p] * (c.soymeal_cost_per_ton[p] - z.soymeal_cost_per_ton[p])), 2),
                "gross_margin_change": round(float(c.gross_margin[p] - z.gross_margin[p]), 2),
            })
        return {"month": m, "base_month": b, "compare_to": compare_to,
                "gross_margin_base": round(float(z.gross_margin.sum()), 2),
                "gross_margin_now": round(float(c.gross_margin.sum()), 2),
                "total_change": round(total, 2),
                "effects": {k: round(v, 2) for k, v in parts.items()},
                "by_product": by_product}

    def pricing_need(self, month: str | None = None, target: str = "standard") -> dict:
        """Price per ton needed at this month's costs to earn the target margin.
        target: 'standard' (each product's target margin over ingredient cost) or
                'prior_year' (same gross margin/ton as 12 months earlier)."""
        m = self._month(month)
        c = self._rows(m)
        prior = self._rows(self._base(m, "prior_year")) if target == "prior_year" else None
        out = []
        for p, r in c.iterrows():
            if target == "standard":
                need = r.ingredient_cost_per_ton + r.target_margin_per_ton
                tgt = r.target_margin_per_ton
                basis = "target margin over ingredient cost"
            elif target == "prior_year":
                need = r.ingredient_cost_per_ton + r.conversion_cost_per_ton + prior.gm_per_ton[p]
                tgt = prior.gm_per_ton[p]
                basis = "prior-year gross margin per ton"
            else:
                raise ValueError("target must be 'standard' or 'prior_year'")
            inc = need - r.price_per_ton
            out.append({"product": p, "current_price": round(float(r.price_per_ton), 2),
                        "price_needed": round(float(need), 2), "increase_per_ton": round(float(inc), 2),
                        "increase_pct": round(float(inc / r.price_per_ton * 100), 1),
                        "target_per_ton": round(float(tgt), 2), "target_basis": basis,
                        "monthly_margin_recovered_at_current_tons": round(float(inc * r.tons), 2)})
        total = sum(x["monthly_margin_recovered_at_current_tons"] for x in out)
        return {"month": m, "target": target, "products": out,
                "total_monthly_margin_recovered": round(total, 2),
                "assumes": "ingredient costs stay at this month's level"}

    def sensitivity(self, month: str | None = None, move_per_ton: float = 10.0) -> dict:
        m = self._month(month)
        c = self._rows(m)
        out = []
        for p, r in c.iterrows():
            out.append({"product": p, "tons": round(float(r.tons), 2),
                        "corn_monthly_impact": round(float(-r.tons * r.corn_pct * move_per_ton), 2),
                        "soymeal_monthly_impact": round(float(-r.tons * r.soymeal_pct * move_per_ton), 2)})
        return {"month": m, "move_per_ton": move_per_ton,
                "meaning": f"monthly gross margin change if the delivered price rises ${move_per_ton:g}/ton (no price change)",
                "products": out,
                "total_corn": round(sum(x["corn_monthly_impact"] for x in out), 2),
                "total_soymeal": round(sum(x["soymeal_monthly_impact"] for x in out), 2)}

    def next_price_list(self, month: str | None = None) -> dict:
        """What the pricing policy (prior-3-month average cost + target margin) would set on the next
        quarterly price list, vs the price needed at this month's (spot) costs."""
        m = self._month(month)
        y, mo = int(m[:4]), int(m[5:])
        nq = next(q for q in (1, 4, 7, 10, 13) if q > mo)
        list_month = f"{y + (nq == 13)}-{(1 if nq == 13 else nq):02d}"
        i = self.months.index(m)
        window = self.months[max(0, i - 2):i + 1]
        out = []
        for p, r in self._rows(m).iterrows():
            hist = self.detail[(self.detail["product"] == p) & self.detail.month.isin(window)]
            avg_cost = float(hist.ingredient_cost_per_ton.mean())
            policy = round(avg_cost + r.target_margin_per_ton)
            spot_need = float(r.ingredient_cost_per_ton + r.target_margin_per_ton)
            out.append({"product": p, "current_price": round(float(r.price_per_ton), 2),
                        "avg_ingredient_cost_last_3_months": round(avg_cost, 2),
                        "spot_ingredient_cost": round(float(r.ingredient_cost_per_ton), 2),
                        "policy_price_next_list": policy, "price_needed_at_spot_cost": round(spot_need, 2),
                        "policy_shortfall_per_ton": round(spot_need - policy, 2),
                        "policy_shortfall_monthly_at_current_tons": round((spot_need - policy) * float(r.tons), 2)})
        return {"analysis_month": m, "next_list_effective": list_month, "average_window": window,
                "policy": "next list = average ingredient cost of the last 3 months + target margin",
                "products": out,
                "total_policy_shortfall_monthly": round(sum(x["policy_shortfall_monthly_at_current_tons"] for x in out), 2)}

    def notes_for(self, month: str | None = None) -> dict:
        m = self._month(month)
        n = self.notes[self.notes.date.str[:7] <= m].copy()
        n["timing"] = ["this month" if d[:7] == m else "earlier (background)" for d in n.date]
        return {"analysis_month": m, "notes": n.to_dict("records"),
                "assumptions": self.assumptions.to_dict("records")}

    def feed_cost_index(self, month: str | None = None) -> dict:
        """REAL-DATA view for the public brief: corn + soybean meal cost per ton of feed for
        typical rations, from FRED prices. Excludes the sample mill's other costs."""
        m = self._month(month)
        i = list(self.px.index).index(m)
        def cost(p, mm):
            r = self.products.loc[p]
            return float(r.corn_pct * self.px.loc[mm, "corn_per_ton"] + r.soymeal_pct * self.px.loc[mm, "soymeal_per_ton"])
        pm = self.px.index[i - 1] if i >= 1 else None
        py = self.px.index[i - 12] if i >= 12 else None
        rows = []
        for p, r in self.products.iterrows():
            now = cost(p, m)
            rec = {"ration": p, "corn_pct": round(float(r.corn_pct) * 100), "soymeal_pct": round(float(r.soymeal_pct) * 100),
                   "grain_protein_cost_per_ton": round(now, 2)}
            for lab, mm in (("prior_month", pm), ("prior_year", py)):
                if mm:
                    b = cost(p, mm)
                    rec[f"change_vs_{lab}"] = round(now - b, 2)
                    rec[f"change_vs_{lab}_pct"] = round((now / b - 1) * 100, 1)
            rows.append(rec)
        return {"month": m, "prior_month": pm, "prior_year": py,
                "what_it_is": "Cost of the corn and soybean meal in one ton of feed, for typical rations "
                              "(illustrative inclusion rates), at FRED global prices converted to $/short ton "
                              "plus an assumed freight/basis to California.",
                "rations": rows, "prices": self.commodity_prices()}

    def trend(self, months: int = 13) -> list[dict]:
        g = self.detail.groupby("month").agg(tons=("tons", "sum"), revenue=("revenue", "sum"),
                                             gross_margin=("gross_margin", "sum"))
        g["gm_per_ton"] = g.gross_margin / g.tons
        return g.tail(months).round(2).reset_index().to_dict("records")
