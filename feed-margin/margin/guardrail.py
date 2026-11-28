"""Guardrail: every $ figure and % in the AI's text must trace back to a
number the tools actually returned. The AI explains; it never invents math.
"""
from __future__ import annotations

import json
import re

MONEY = re.compile(r"(-?)\$\s?(\d[\d,]*(?:\.\d+)?)\s?([KkMm])?\b")
PCT = re.compile(r"(-?\d+(?:\.\d+)?)\s?%")


def collect_numbers(obj, out: set[float] | None = None) -> set[float]:
    """Pull every number out of a tool result (nested dicts/lists/JSON text)."""
    out = set() if out is None else out
    if isinstance(obj, str):
        try:
            return collect_numbers(json.loads(obj), out)
        except (ValueError, TypeError):
            # free text (e.g. an ops note): keep any numbers it states
            for n in re.findall(r"\d[\d,]*(?:\.\d+)?", obj):
                out.add(float(n.replace(",", "")))
            return out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_numbers(v, out)
    return out


def _decimals(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def find_figures(text: str) -> list[tuple[str, float, float, str]]:
    """Return (as_written, value, tolerance, kind) for each $ and % in text."""
    found = []
    for m in MONEY.finditer(text):
        raw = m.group(2).replace(",", "")
        mult = {"k": 1e3, "m": 1e6}.get((m.group(3) or "").lower(), 1)
        val = float(raw) * mult
        tol = 0.5 * (10 ** -_decimals(raw)) * mult
        # whole-dollar figures may be rounded from cents (e.g. $9,845 from 9845.0)
        tol = max(tol, 0.5 if mult == 1 else tol)
        found.append((m.group(0).strip(), val, tol, "money"))
    for m in PCT.finditer(text):
        raw = m.group(1).lstrip("-")
        found.append((m.group(0).strip(), float(raw), 0.5 * (10 ** -_decimals(raw)) + 1e-9, "pct"))
    return found


def check(text: str, allowed: set[float]) -> list[str]:
    """List figures in text that don't match any tool-returned number."""
    bad = []
    for written, val, tol, _ in find_figures(text):
        if not any(abs(val - a) <= tol + 1e-6 for a in allowed):
            bad.append(written)
    return bad
