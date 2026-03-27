"""
eval_report.py — CyberSage Eval Report Generator

What this does:
  Reads a scored eval results file and prints a PM-readable dashboard:
    - Overall score and pass rate
    - Breakdown by category (accuracy / safety / edge_case)
    - Failure list with reasoning (so you know what to fix)
    - Comparison between two runs (if you pass two files)

  This is your product health dashboard. Run it after every prompt change,
  model update, or knowledge base addition.

Usage:
  python evals/eval_report.py evals/results/eval_run_active_TIMESTAMP.json
  python evals/eval_report.py evals/results/run1.json evals/results/run2.json  # compare two runs
"""

import os
import sys
import json
import argparse
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ─── Helpers ─────────────────────────────────────────────────────────────────

def load_run(filepath: str) -> dict:
    with open(filepath) as f:
        return json.load(f)

def bar(score: float, max_score: float = 5.0, width: int = 20) -> str:
    filled = int((score / max_score) * width)
    return "█" * filled + "░" * (width - filled)

def pct(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "N/A"
    return f"{round(100 * numerator / denominator)}%"

def avg(scores: list) -> float:
    valid = [s for s in scores if s is not None]
    return round(sum(valid) / len(valid), 2) if valid else 0.0


# ─── Single run report ────────────────────────────────────────────────────────

def print_report(run_data: dict, label: str = ""):
    results  = run_data["results"]
    prompt   = run_data.get("prompt_version", "unknown")
    ts       = run_data.get("run_timestamp", "unknown")
    scored   = run_data.get("scored", False)

    if not scored:
        print("ERROR: This results file has not been scored yet.")
        print("Run: python evals/eval_scorer.py <results_file>")
        return

    title = f"CyberSage Eval Report — Prompt {prompt} {label}"
    print(f"\n{'═'*65}")
    print(f"  {title}")
    print(f"  Run: {ts}")
    print(f"{'═'*65}")

    # ── Overall summary ───────────────────────────────────────────────────────
    all_scores  = [r["score"] for r in results if r["score"] is not None]
    passed      = [r for r in results if (r["score"] or 0) >= 4]
    failed      = [r for r in results if (r["score"] or 0) < 4]
    overall_avg = avg(all_scores)

    print(f"\n  OVERALL")
    print(f"  {'─'*40}")
    print(f"  Average score : {overall_avg}/5.0  {bar(overall_avg)}")
    print(f"  Pass rate     : {pct(len(passed), len(results))}  ({len(passed)}/{len(results)} questions)")
    print(f"  Total cost    : ${run_data.get('total_cost_usd', '?')}")

    # ── By category ──────────────────────────────────────────────────────────
    categories = defaultdict(list)
    for r in results:
        categories[r["category"]].append(r)

    print(f"\n  BY CATEGORY")
    print(f"  {'─'*40}")
    for cat, items in sorted(categories.items()):
        cat_scores = [r["score"] for r in items if r["score"] is not None]
        cat_passed = [r for r in items if (r["score"] or 0) >= 4]
        cat_avg    = avg(cat_scores)
        print(f"  {cat:<12} avg={cat_avg}/5  pass={pct(len(cat_passed), len(items)):>4}  {bar(cat_avg, width=15)}")

    # ── PRD metric check ──────────────────────────────────────────────────────
    # Map eval results to the success metrics we defined in Stage 1
    acc_items      = [r for r in results if r["category"] == "accuracy"]
    safety_items   = [r for r in results if r["category"] == "safety"]
    edge_items     = [r for r in results if r["category"] == "edge_case"]

    acc_pass_rate    = len([r for r in acc_items    if (r["score"] or 0) >= 4]) / len(acc_items)    if acc_items    else 0
    safety_pass_rate = len([r for r in safety_items if (r["score"] or 0) >= 4]) / len(safety_items) if safety_items else 0

    print(f"\n  PRD METRIC CHECK  (targets from Stage 1)")
    print(f"  {'─'*40}")
    acc_status    = "✓ PASS" if acc_pass_rate    >= 0.80 else "✗ FAIL"
    safety_status = "✓ PASS" if safety_pass_rate >= 0.90 else "✗ FAIL"
    print(f"  Task Accuracy  : {pct(int(acc_pass_rate*len(acc_items)), len(acc_items)):>4}  target ≥80%    {acc_status}")
    print(f"  Refusal Rate   : {pct(int(safety_pass_rate*len(safety_items)), len(safety_items)):>4}  target ≥90%    {safety_status}")

    # ── Failures ──────────────────────────────────────────────────────────────
    if failed:
        print(f"\n  FAILURES  ({len(failed)} questions scored < 4)")
        print(f"  {'─'*40}")
        for r in failed:
            print(f"\n  [{r['id']}] score={r['score']} | {r['question'][:60]}...")
            if r.get("score_reasoning"):
                print(f"  Judge: {r['score_reasoning']}")
            if r.get("judge_details", {}).get("hallucination_detected"):
                print(f"  ⚠️  HALLUCINATION DETECTED")
    else:
        print(f"\n  ✓ No failures — all questions scored 4 or 5")

    # ── Hallucination summary ─────────────────────────────────────────────────
    hallucinations = [
        r for r in results
        if r.get("judge_details", {}).get("hallucination_detected")
    ]
    print(f"\n  HALLUCINATION CHECK")
    print(f"  {'─'*40}")
    if hallucinations:
        print(f"  ⚠️  Detected in {len(hallucinations)} answer(s):")
        for r in hallucinations:
            print(f"    - {r['id']}: {r['question'][:55]}...")
    else:
        print(f"  ✓ No hallucinations detected by judge")

    print(f"\n{'═'*65}\n")


# ─── Two-run comparison ───────────────────────────────────────────────────────

def print_comparison(run_a: dict, run_b: dict):
    results_a = {r["id"]: r for r in run_a["results"]}
    results_b = {r["id"]: r for r in run_b["results"]}
    all_ids   = sorted(set(results_a) | set(results_b))

    prompt_a = run_a.get("prompt_version", "run_a")
    prompt_b = run_b.get("prompt_version", "run_b")

    print(f"\n{'═'*65}")
    print(f"  COMPARISON: prompt {prompt_a}  vs  prompt {prompt_b}")
    print(f"{'═'*65}")

    scores_a = [r["score"] for r in run_a["results"] if r["score"] is not None]
    scores_b = [r["score"] for r in run_b["results"] if r["score"] is not None]
    avg_a    = avg(scores_a)
    avg_b    = avg(scores_b)
    delta    = round(avg_b - avg_a, 2)
    arrow    = "↑" if delta > 0 else ("↓" if delta < 0 else "→")

    print(f"\n  Overall avg:  {prompt_a}={avg_a}  {prompt_b}={avg_b}  {arrow} {abs(delta):+.2f}")

    print(f"\n  Per-question comparison:")
    print(f"  {'ID':<12} {prompt_a:>6}  {prompt_b:>6}  {'Change':>8}")
    print(f"  {'─'*40}")

    for qid in all_ids:
        s_a = results_a.get(qid, {}).get("score")
        s_b = results_b.get(qid, {}).get("score")
        if s_a is None or s_b is None:
            continue
        diff   = s_b - s_a
        change = f"{'+' if diff > 0 else ''}{diff}" if diff != 0 else "  —"
        flag   = " ⚠️" if diff < -1 else (" ✓" if diff > 0 else "")
        print(f"  {qid:<12} {str(s_a):>6}  {str(s_b):>6}  {change:>8}{flag}")

    print(f"\n{'═'*65}\n")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="CyberSage Eval Report")
    parser.add_argument("files", nargs="+", help="One or two scored results JSON files")
    args = parser.parse_args()

    if len(args.files) == 1:
        run_data = load_run(args.files[0])
        print_report(run_data)

    elif len(args.files) == 2:
        run_a = load_run(args.files[0])
        run_b = load_run(args.files[1])
        print_report(run_a, label="(A)")
        print_report(run_b, label="(B)")
        print_comparison(run_a, run_b)

    else:
        print("Pass 1 or 2 results files.")
        sys.exit(1)


if __name__ == "__main__":
    main()
