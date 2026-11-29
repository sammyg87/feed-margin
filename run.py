"""Feed Mill Margin Agent

  python3 run.py                    # margin memo for the latest month
  python3 run.py --month 2026-08
  python3 run.py --brief            # public Feed Cost Brief (real data only) + README update
  python3 run.py --scheduled        # what GitHub Actions runs: memo + brief, skips a month already done
  python3 run.py --ask "Which product is most exposed to soybean meal?"
  python3 run.py --offline          # no API key: tables + rule-based summary
"""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path

from margin import brief as B
from margin.engine import FeedMargin
from margin.report import build, offline_memo

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


def agent(fm):
    from margin.agent import MarginAgent
    return MarginAgent(fm)


def write_memo(fm, month, offline):
    if offline:
        memo, bad, mode = offline_memo(fm, month), [], "rule-based (offline)"
    else:
        print(f"Margin memo for {month}...")
        memo, bad = agent(fm).memo(month)
        mode = "AI agent, guardrail-checked"
    md = build(fm, month, memo, bad, mode)
    out = REPORTS / f"margin_{month}.md"
    out.write_text(md)
    return out, md, bad


def write_brief(fm, month, offline):
    if offline:
        text, bad = B.offline_commentary(fm, month), []
    else:
        print(f"Feed Cost Brief for {month}...")
        text, bad = agent(fm).brief(month)  # fresh agent: only real-data numbers are allowed
    md = B.build_brief(fm, month, text, bad)
    out = REPORTS / f"feed_cost_brief_{month}.md"
    out.write_text(md)
    B.update_readme(ROOT / "README.md", md + f"\n[Full margin review for {month} →](reports/margin_{month}.md)\n")
    return out, md, bad


def log_run(month, status, memo_flags, brief_flags):
    path = REPORTS / "run_log.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_at_utc", "month", "status", "memo_guardrail_flags", "brief_guardrail_flags"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), month, status,
                    len(memo_flags), len(brief_flags)])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--month")
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--scheduled", action="store_true")
    ap.add_argument("--ask")
    a = ap.parse_args()

    fm = FeedMargin(a.data)
    month = a.month or fm.months[-1]
    REPORTS.mkdir(exist_ok=True)

    if a.ask:
        text, bad = agent(fm).ask(a.ask)
        print("\n" + text + (f"\n\n⚠️ Guardrail: could not verify {bad}" if bad else ""))
    elif a.scheduled:
        if (REPORTS / f"margin_{month}.md").exists():
            print(f"{month} already reported; nothing new from FRED yet.")
            log_run(month, "skipped (already done)", [], [])
        else:
            _, _, mb = write_memo(fm, month, a.offline)
            _, bmd, bb = write_brief(fm, month, a.offline)
            log_run(month, "ok", mb, bb)
            print(bmd)
            print(f"Done: reports/margin_{month}.md, reports/feed_cost_brief_{month}.md, README updated")
    elif a.brief:
        _, md, _ = write_brief(fm, month, a.offline)
        print(md + "\nSaved brief and updated README.")
    else:
        out, md, _ = write_memo(fm, month, a.offline)
        print(md + f"\nSaved {out.relative_to(ROOT)}")
