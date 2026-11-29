"""Feed Mill Margin Agent

  python3 run.py                    # memo for the latest month
  python3 run.py --month 2026-08
  python3 run.py --ask "Which product is most exposed to soybean meal?"
  python3 run.py --offline          # no API key: tables + rule-based summary
"""
import argparse
from pathlib import Path

from margin.engine import FeedMargin
from margin.report import build, offline_memo

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--month")
ap.add_argument("--data", default="data")
ap.add_argument("--offline", action="store_true")
ap.add_argument("--ask")
args = ap.parse_args()

fm = FeedMargin(args.data)
month = args.month or fm.months[-1]

if args.ask:
    from margin.agent import MarginAgent
    text, bad = MarginAgent(fm).ask(args.ask)
    print("\n" + text + (f"\n\n⚠️ Guardrail: could not verify {bad}" if bad else ""))
    raise SystemExit

if args.offline:
    memo, bad, mode = offline_memo(fm, month), [], "rule-based (offline)"
else:
    from margin.agent import MarginAgent
    print(f"Analyzing {month}...")
    memo, bad = MarginAgent(fm).memo(month)
    mode = "AI agent, guardrail-checked"

md = build(fm, month, memo, bad, mode)
out = Path("reports") / f"margin_{month}.md"
out.parent.mkdir(exist_ok=True)
out.write_text(md)
print(md)
print(f"\nSaved {out}")
