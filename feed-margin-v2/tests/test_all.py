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


def test_next_price_list_policy():
    n = fm.next_price_list()
    r = n["products"][0]
    assert len(n["average_window"]) == 3 and r["policy_price_next_list"] == round(
        r["avg_ingredient_cost_last_3_months"] + fm.products.loc[r["product"]].target_margin_per_ton)


def test_feed_cost_index_uses_real_prices_only():
    fc = fm.feed_cost_index()
    r, p = fc["rations"][0], fm.products.iloc[0]
    px = fm.px.loc[fc["month"]]
    assert abs(r["grain_protein_cost_per_ton"] - (p.corn_pct * px.corn_per_ton + p.soymeal_pct * px.soymeal_per_ton)) < 0.01


def test_notes_are_month_aware():
    assert all(n["date"][:7] <= fm.months[0] for n in fm.notes_for(fm.months[0])["notes"])


def test_readme_block_replaced_not_duplicated():
    import tempfile
    from margin.brief import END, START, update_readme
    f = Path(tempfile.mktemp(suffix=".md"))
    f.write_text(f"# Title\n{START}\nold\n{END}\nrest")
    update_readme(f, "new one")
    update_readme(f, "newer")
    t = f.read_text()
    assert t.count(START) == 1 and "newer" in t and "old" not in t and t.endswith("rest")


def test_brief_agent_only_sees_real_data_tools():
    os.environ.setdefault("ANTHROPIC_API_KEY", "test")
    from margin.agent import MarginAgent
    seen = []
    a = MarginAgent(fm, verbose=False)

    def create(**kw):
        seen.append({t["name"] for t in kw["tools"]})
        return NS(stop_reason="end_turn", content=[NS(type="text", text="Brief.")])
    a.client = NS(messages=NS(create=create))
    a.brief(fm.months[-1])
    assert seen[0] == {"get_feed_cost_index", "get_commodity_prices"}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("pass", name)
