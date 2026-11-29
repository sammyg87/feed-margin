"""Feed margin agent: Claude decides what to dig into and writes the margin
memo and pricing recommendation; the engine does all math; the guardrail
checks every figure.
"""
from __future__ import annotations

import json
import os

import anthropic

from .engine import FeedMargin
from .guardrail import check, collect_numbers

MODEL = os.environ.get("MARGIN_MODEL", "claude-sonnet-5-5")
MAX_TURNS = 20
_month = {"type": "string", "description": "YYYY-MM; omit for the latest month"}

TOOLS = [
    {"name": "get_commodity_prices", "description": "Corn and soybean meal prices: global $/metric ton and delivered "
     "$/short ton, last 13 months, with % change vs prior month, 3 months ago and prior year.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_margin_summary", "description": "By product for one month: tons, price/ton, ingredient cost/ton split "
     "into corn, soymeal and other, margin over ingredient cost, conversion cost, gross margin/ton and $, plus "
     "prior-month and prior-year comparisons and totals.",
     "input_schema": {"type": "object", "properties": {"month": _month}}},
    {"name": "get_margin_bridge", "description": "Explain the change in total gross margin $ vs the prior month or "
     "prior year, split into volume, mix, price, corn cost, soymeal cost, other ingredients, conversion cost, "
     "plus price/corn/soymeal effects by product. Reconciles exactly.",
     "input_schema": {"type": "object", "properties": {"month": _month, "compare_to": {
         "type": "string", "enum": ["prior_month", "prior_year"]}}, "required": ["compare_to"]}},
    {"name": "get_pricing_need", "description": "Price per ton needed by product to earn a target margin at this "
     "month's ingredient costs, the increase in $ and %, and the monthly margin it would recover. target "
     "'standard' = each product's target margin over ingredient cost; 'prior_year' = last year's gross margin/ton.",
     "input_schema": {"type": "object", "properties": {"month": _month, "target": {
         "type": "string", "enum": ["standard", "prior_year"]}}, "required": ["target"]}},
    {"name": "get_sensitivity", "description": "Monthly gross margin impact by product if delivered corn or soybean "
     "meal rises $10/ton with no price change.",
     "input_schema": {"type": "object", "properties": {"month": _month}}},
    {"name": "get_margin_trend", "description": "Total tons, revenue, gross margin $ and gross margin/ton for the last 13 months.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_next_price_list", "description": "What the pricing policy (3-month average ingredient cost + "
     "target margin) would set on the next quarterly price list, vs the price needed at this month's spot cost, "
     "and the monthly shortfall if the policy is followed as-is.",
     "input_schema": {"type": "object", "properties": {"month": _month}}},
    {"name": "get_feed_cost_index", "description": "REAL data only: corn + soybean meal cost per ton of feed for "
     "typical dairy, beef, layer and swine rations, vs prior month and prior year, plus commodity price changes.",
     "input_schema": {"type": "object", "properties": {"month": _month}}},
    {"name": "get_notes", "description": "Notes from pricing, purchasing and sales (price list timing, coverage, "
     "customer changes) and business assumptions (freight/basis, customer notice period).",
     "input_schema": {"type": "object", "properties": {}}},
]

SYSTEM = """You are a senior financial analyst at a feed manufacturer. Each month you explain gross
margin to the CFO and recommend pricing action. Your readers know the business: be direct.

Rules:
- Every dollar figure and percent you write must come straight from a tool result. Never compute
  numbers yourself (no adding, subtracting or converting). If you need a number, call a tool.
- Explain margin with the bridge: how much came from soybean meal, corn, price, volume, mix.
- Separate what you know from what you assume. The pricing tool assumes costs stay at this
  month's level; say so.
- A pricing recommendation must weigh the business context in the notes (customer notice period,
  recent lost accounts, competitive pressure) and say which products to move first and why.
- Round dollars to whole dollars ($96,235, not $96,235.19) and per-ton figures to cents. Rounding a
  tool number is fine; inventing one is not.
- When you rank products, rank by gross margin per ton (gm_per_ton) and say which direction is better.
- Notes are dated. Notes from before the month you analyze are background, not news: say "earlier"
  rather than presenting them as this month's events.
- Plain words. No filler."""

TASK = """Write the gross margin memo for {month} in markdown:
## Headline
2-3 sentences: gross margin this month vs prior month and prior year, and the main reason.
## What moved margin
The bridge vs prior month, largest effects first, then one line on vs prior year.
## By product
Which products were hit hardest per ton and why (their soybean meal and corn exposure).
## Pricing recommendation
What price increase to take, on which products, when, and the trade-offs. Check what the
standard pricing policy would put on the next price list and whether that is enough.
## Risks and what to watch
2-4 bullets: commodity exposure from sensitivity, customer risk, coverage."""


class MarginAgent:
    def __init__(self, fm: FeedMargin | None = None, model: str = MODEL, verbose: bool = True):
        self.fm = fm or FeedMargin()
        self.client = anthropic.Anthropic()
        self.model, self.verbose = model, verbose
        self.system, self.tools = SYSTEM, TOOLS
        self.allowed: set[float] = set()

    def _run_tool(self, name: str, a: dict):
        fm, m = self.fm, a.get("month")
        if name == "get_commodity_prices":
            return fm.commodity_prices()
        if name == "get_margin_summary":
            return fm.summary(m)
        if name == "get_margin_bridge":
            return fm.bridge(m, a["compare_to"])
        if name == "get_pricing_need":
            return fm.pricing_need(m, a["target"])
        if name == "get_sensitivity":
            return fm.sensitivity(m)
        if name == "get_margin_trend":
            return fm.trend()
        if name == "get_next_price_list":
            return fm.next_price_list(m)
        if name == "get_notes":
            return fm.notes_for(m)
        if name == "get_feed_cost_index":
            return fm.feed_cost_index(m)
        raise ValueError(f"unknown tool {name}")

    def _loop(self, messages: list) -> str:
        for _ in range(MAX_TURNS):
            resp = self.client.messages.create(model=self.model, max_tokens=4000, system=self.system,
                                               tools=self.tools, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                return "".join(b.text for b in resp.content if b.type == "text").strip()
            results = []
            for b in resp.content:
                if b.type != "tool_use":
                    continue
                if self.verbose:
                    print(f"  -> {b.name}({json.dumps(b.input)})")
                try:
                    out = self._run_tool(b.name, b.input)
                    self.allowed |= collect_numbers(out)
                    content, err = json.dumps(out, default=str), False
                except Exception as ex:
                    content, err = f"Error: {ex}", True
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": content, "is_error": err})
            messages.append({"role": "user", "content": results})
        raise RuntimeError("Agent did not finish within the turn limit.")

    def _guarded(self, prompt: str) -> tuple[str, list[str]]:
        messages = [{"role": "user", "content": prompt}]
        text = self._loop(messages)
        bad = check(text, self.allowed)
        if bad:
            if self.verbose:
                print(f"  guardrail: {len(bad)} unverified figure(s) {bad}; asking for a fix")
            messages.append({"role": "user", "content":
                f"These figures don't match any tool result: {bad}. Rewrite the full answer using only numbers "
                "returned by tools (call a tool if you need one). Output only the corrected answer."})
            text = self._loop(messages)
            bad = check(text, self.allowed)
        return text, bad

    def memo(self, month: str) -> tuple[str, list[str]]:
        return self._guarded(TASK.format(month=month))

    def brief(self, month: str) -> tuple[str, list[str]]:
        """Public feed cost brief: real-data tools only, different system prompt."""
        from .brief import BRIEF_SYSTEM, BRIEF_TASK, BRIEF_TOOLS
        saved = (self.system, self.tools)
        self.system, self.tools = BRIEF_SYSTEM, [t for t in TOOLS if t["name"] in BRIEF_TOOLS]
        try:
            return self._guarded(BRIEF_TASK.format(month=month))
        finally:
            self.system, self.tools = saved

    def ask(self, question: str) -> tuple[str, list[str]]:
        return self._guarded(f"Data runs {self.fm.months[0]} to {self.fm.months[-1]}. Answer briefly from the "
                             f"data, citing figures from tools:\n\n{question}")
