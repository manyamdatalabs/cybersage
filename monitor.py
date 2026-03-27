"""
monitor.py — CyberSage CLI Monitor

What this does:
  Reads feedback_log.csv and prints a terminal health dashboard.
  Run this any time you want a quick check on product health.

  No dependencies beyond Python stdlib + what's already installed.
  Designed to be fast — under 1 second to run.

PM note:
  This is your "is the product healthy?" check.
  Run it after prompt changes, model updates, or when a user reports
  something weird. It answers: where are the thumbs-downs clustering?

Usage:
  python monitor.py
  python monitor.py --days 7          # last 7 days only
  python monitor.py --log custom.csv  # custom log file path
"""

import os
import csv
import sys
import argparse
from datetime import datetime, timedelta
from collections import Counter, defaultdict


# ─── Config ──────────────────────────────────────────────────────────────────

LOG_FILE = "feedback_log.csv"


# ─── Load log ─────────────────────────────────────────────────────────────────

def load_log(filepath: str, days: int = None) -> list[dict]:
    if not os.path.exists(filepath):
        print(f"No log file found at: {filepath}")
        print("Run the app (streamlit run app.py) and ask some questions first.")
        print("Or run: python monitor.py --simulate  to generate sample data.")
        sys.exit(0)

    rows = []
    cutoff = datetime.now() - timedelta(days=days) if days else None

    with open(filepath, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if cutoff:
                try:
                    ts = datetime.fromisoformat(row["timestamp"])
                    if ts < cutoff:
                        continue
                except (ValueError, KeyError):
                    pass
            rows.append(row)

    return rows


# ─── Analysis functions ───────────────────────────────────────────────────────

def compute_metrics(rows: list[dict]) -> dict:
    total        = len(rows)
    with_feedback= [r for r in rows if r.get("feedback") in ("thumbs_up", "thumbs_down")]
    thumbs_up    = sum(1 for r in rows if r.get("feedback") == "thumbs_up")
    thumbs_down  = sum(1 for r in rows if r.get("feedback") == "thumbs_down")
    satisfaction = round(100 * thumbs_up / len(with_feedback)) if with_feedback else None

    # Token stats
    tokens = []
    for r in rows:
        try:
            tokens.append(int(r.get("tokens", 0)))
        except (ValueError, TypeError):
            pass
    avg_tokens = round(sum(tokens) / len(tokens)) if tokens else 0
    total_cost = round(sum(tokens) * 0.00000037, 4)

    # Source usage
    source_counts = Counter()
    for r in rows:
        for src in r.get("sources", "").split("|"):
            if src.strip():
                source_counts[src.strip()] += 1

    # Sessions
    sessions = set(r.get("session_id", "") for r in rows)

    # Queries by day
    by_day = defaultdict(int)
    for r in rows:
        try:
            day = datetime.fromisoformat(r["timestamp"]).strftime("%Y-%m-%d")
            by_day[day] += 1
        except (ValueError, KeyError):
            pass

    # Thumbs-down queries (for review)
    bad_queries = [
        r for r in rows if r.get("feedback") == "thumbs_down"
    ]

    return {
        "total_queries":  total,
        "sessions":       len(sessions),
        "thumbs_up":      thumbs_up,
        "thumbs_down":    thumbs_down,
        "with_feedback":  len(with_feedback),
        "satisfaction":   satisfaction,
        "avg_tokens":     avg_tokens,
        "total_cost":     total_cost,
        "source_counts":  source_counts,
        "by_day":         dict(sorted(by_day.items())),
        "bad_queries":    bad_queries,
    }


# ─── Display helpers ──────────────────────────────────────────────────────────

def bar(value: float, max_val: float, width: int = 25, fill: str = "█") -> str:
    if max_val == 0:
        return "░" * width
    filled = int((value / max_val) * width)
    return fill * filled + "░" * (width - filled)

def status_icon(value, good_threshold, warn_threshold=None) -> str:
    if value is None:
        return "  ?"
    if warn_threshold and value < warn_threshold:
        return "✗"
    if value >= good_threshold:
        return "✓"
    return "~"


# ─── Print dashboard ──────────────────────────────────────────────────────────

def print_dashboard(metrics: dict, period_label: str):
    WIDTH = 62

    print(f"\n{'═' * WIDTH}")
    print(f"  CyberSage Monitor  {period_label}")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'═' * WIDTH}")

    # ── Overview ──────────────────────────────────────────────────────────────
    m = metrics
    print(f"\n  OVERVIEW")
    print(f"  {'─' * 40}")
    print(f"  Total queries   : {m['total_queries']}")
    print(f"  Unique sessions : {m['sessions']}")
    print(f"  Total cost      : ${m['total_cost']} (est.)")
    print(f"  Avg tokens/q    : {m['avg_tokens']}")

    # ── Quality ───────────────────────────────────────────────────────────────
    print(f"\n  QUALITY  (PRD targets: satisfaction ≥70%)")
    print(f"  {'─' * 40}")

    sat = m["satisfaction"]
    sat_display = f"{sat}%" if sat is not None else "No feedback yet"
    sat_bar     = bar(sat or 0, 100) if sat is not None else "─" * 25
    sat_icon    = status_icon(sat, 70, 50) if sat is not None else "?"

    print(f"  Satisfaction    : {sat_display:>6}  {sat_bar}  {sat_icon}")
    print(f"  Thumbs up       : {m['thumbs_up']}")
    print(f"  Thumbs down     : {m['thumbs_down']}")
    print(f"  Feedback rate   : {round(100 * m['with_feedback'] / m['total_queries'])}%  ({m['with_feedback']}/{m['total_queries']} rated)" if m["total_queries"] > 0 else "  Feedback rate   : N/A")

    # ── Source usage ──────────────────────────────────────────────────────────
    print(f"\n  KNOWLEDGE BASE USAGE")
    print(f"  {'─' * 40}")
    if m["source_counts"]:
        max_count = max(m["source_counts"].values())
        for src, count in m["source_counts"].most_common():
            label = src.replace(".txt", "").replace("_", " ")[:22]
            print(f"  {label:<24} {bar(count, max_count, width=15)}  {count}")
    else:
        print("  No source data yet.")

    # ── Query volume by day ───────────────────────────────────────────────────
    print(f"\n  QUERY VOLUME BY DAY")
    print(f"  {'─' * 40}")
    if m["by_day"]:
        max_day = max(m["by_day"].values())
        for day, count in list(m["by_day"].items())[-7:]:  # last 7 days
            print(f"  {day}  {bar(count, max_day, width=20)}  {count}")
    else:
        print("  No daily data yet.")

    # ── Thumbs-down review ────────────────────────────────────────────────────
    print(f"\n  THUMBS-DOWN QUERIES  (review these for prompt improvements)")
    print(f"  {'─' * 40}")
    if m["bad_queries"]:
        for r in m["bad_queries"][:5]:
            q = r.get("query", "")[:58]
            ts = r.get("timestamp", "")[:16]
            print(f"  [{ts}] {q}")
    else:
        print("  None — no thumbs-down feedback recorded.")

    print(f"\n{'═' * WIDTH}\n")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="CyberSage CLI Monitor")
    parser.add_argument("--days",     type=int,  default=None,  help="Filter to last N days")
    parser.add_argument("--log",      type=str,  default=LOG_FILE, help="Path to feedback log CSV")
    args = parser.parse_args()

    period_label = f"(last {args.days} days)" if args.days else "(all time)"
    rows         = load_log(args.log, days=args.days)

    if not rows:
        print(f"No data found in {args.log} for the specified period.")
        return

    metrics = compute_metrics(rows)
    print_dashboard(metrics, period_label)


if __name__ == "__main__":
    main()
