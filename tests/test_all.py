"""Run: python3 tests/test_all.py"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from margin.engine import MT_TO_SHORT_TON, FeedMargin
from margin.guardrail import check

fm = FeedMargin()


def test_bridges_reconcile_every_month():
    for m in fm.months[1:]:
        for comp in ("prior_month", "prior_year"):
            try:
                b = fm.bridge(m, comp)
            except ValueError:
                continue
            assert abs(sum(b["effects"].values()) - b["total_change"]) < 0.5


def test_unit_conversion_and_basis():
    px = fm.px.iloc[-1]
    assert abs(px.corn_per_ton - (px.corn_usd_per_mt * MT_TO_SHORT_TON + 45)) < 0.01


def test_ingredient_cost_is_ration_weighted():
    r = fm.detail.iloc[0]
    want = r.corn_pct * r.corn_per_ton + r.soymeal_pct * r.soymeal_per_ton + r.other_pct * r.other_cost_per_ton
    assert abs(r.ingredient_cost_per_ton - want) < 0.01
    assert abs(r.corn_pct + r.soymeal_pct + r.other_pct - 1) < 1e-9


def test_pricing_need_hits_target():
    p = fm.pricing_need(target="standard")["products"][0]
    s = next(x for x in fm.summary()["products"] if x["product"] == p["product"])
    assert abs(p["price_needed"] - s["ingredient_cost_per_ton"] - p["target_per_ton"]) < 0.01


def test_sensitivity_matches_ration():
    s = fm.sensitivity()
    r = fm.detail[fm.detail.month == fm.months[-1]]
    assert abs(s["total_soymeal"] + (r.tons * r.soymeal_pct * 10).sum()) < 0.5


def test_soymeal_spike_story():
    """With the real Sep 2026 prices, soybean meal is the biggest hit vs August."""
    if "2026-09" in fm.months:
        e = fm.bridge("2026-09", "prior_month")["effects"]
        assert min(e, key=e.get) == "soymeal_cost"


def test_guardrail():
    b = fm.bridge(compare_to="prior_month")
    allowed = {abs(v) for v in b["effects"].values()}
    v = b["effects"]["soymeal_cost"]
    assert check(f"Soybean meal cost us ${abs(v):,.0f}.", allowed) == []
    assert check("Soybean meal cost us $1,234,567.", allowed) == ["$1,234,567"]


def test_agent_loop_with_fake_model():
    os.environ.setdefault("ANTHROPIC_API_KEY", "test")
    from margin.agent import MarginAgent
    call = NS(type="tool_use", id="t1", name="get_margin_bridge", input={"compare_to": "prior_month"})
    v = abs(fm.bridge(compare_to="prior_month")["effects"]["soymeal_cost"])
    script = [NS(stop_reason="tool_use", content=[call]),
              NS(stop_reason="end_turn", content=[NS(type="text", text=f"Soymeal hit ${v:,.0f}.")])]
    a = MarginAgent(fm, verbose=False)
    a.client = NS(messages=NS(create=lambda **kw: script.pop(0)))
    text, bad = a.ask("what happened?")
    assert bad == [] and not script


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("pass", name)
