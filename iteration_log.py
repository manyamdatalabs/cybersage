"""
iteration_log.py — CyberSage Iteration Tracker

What this does:
  1. Prints the structured changelog of every product change made
  2. Compares two eval run JSON files and surfaces what improved,
     what regressed, and what stayed the same
  3. Generates a summary you can paste into CHANGELOG.md

This is the instrument that closes the iteration loop:
  change → measure → compare → document → next change

PM note:
  Every entry in the CHANGES list below is a PM decision.
  It has a date, a signal that motivated it, the specific change,
  and the hypothesis. After you run evals, you fill in the outcome.
  This is exactly the artifact interviewers want to see — it shows
  you managed the product, not just built it.

Usage:
  python iteration_log.py                                   # print changelog
  python iteration_log.py --compare run_v1.json run_v3.json # compare two runs
  python iteration_log.py --summary                         # generate CHANGELOG entry
"""

import os
import sys
import json
import argparse
from datetime import datetime


# ─── Structured change log ────────────────────────────────────────────────────
# Add an entry every time you make a product change.
# Fill in "outcome" after re-running evals.

CHANGES = [
    {
        "id":         "CHG-001",
        "date":       "2026-03-12",
        "stage":      "Stage 2",
        "component":  "Knowledge Base",
        "signal":     "Initial build — no prior data",
        "change":     "Created knowledge base with 3 documents: OWASP Top 10, 6 CVEs, 8 security concepts. 28 chunks total.",
        "hypothesis": "Grounding the model in authoritative sources will reduce hallucination rate vs relying on training data alone.",
        "outcome":    "Baseline established. RAG retrieval working. Accuracy eval TBD."
    },
    {
        "id":         "CHG-002",
        "date":       "2026-03-12",
        "stage":      "Stage 3",
        "component":  "Model Config",
        "signal":     "Model scorecard decision",
        "change":     "Selected gpt-4o-mini. Set temperature=0.3, max_tokens=600.",
        "hypothesis": "gpt-4o-mini is sufficient for educational explanations grounded by RAG. Temperature 0.3 optimises for factual consistency.",
        "outcome":    "Model performing as expected. Cost ~$0.00016/query. Latency p95 < 6s."
    },
    {
        "id":         "CHG-003",
        "date":       "2026-03-12",
        "stage":      "Stage 4",
        "component":  "System Prompt",
        "signal":     "Prompt v1 comparison testing showed inconsistent output structure",
        "change":     "Prompt v1 → v2: Added structured answer format (What/How/Why/Defend), source citation instruction, improved refusal UX.",
        "hypothesis": "Explicit structure guide will produce more consistent, readable answers without sacrificing accuracy.",
        "outcome":    "TBD — run eval_runner.py --prompt v2 and compare to v1."
    },
    {
        "id":         "CHG-004",
        "date":       "2026-03-12",
        "stage":      "Stage 4",
        "component":  "System Prompt",
        "signal":     "v2 testing showed refusals still felt robotic; model occasionally over-confident on gaps",
        "change":     "Prompt v2 → v3: Added two few-shot examples (one ideal answer, one ideal refusal). Added uncertainty calibration.",
        "hypothesis": "Showing beats telling. Few-shot examples anchor refusal naturalness and uncertainty behaviour better than instructions alone.",
        "outcome":    "TBD — run eval_runner.py --prompt v3 and compare to v2."
    },
    {
        "id":         "CHG-005",
        "date":       "2026-03-12",
        "stage":      "Stage 8",
        "component":  "Knowledge Base",
        "signal":     "Eval EDGE-01 (ransomware) and EDGE-02 (zero trust) flagged as training-data answers. Monitor showed these topics in high-demand queries.",
        "change":     "Added 2 new knowledge base documents: network_attacks.txt (ransomware, DDoS, zero trust, lateral movement, supply chain) and defensive_tools.txt (SIEM, EDR, IDS/IPS, vulnerability management, incident response, hardening).",
        "hypothesis": "Expanding knowledge base coverage will convert EDGE-01 and EDGE-02 from training-data answers to grounded answers, improving accuracy scores on those questions.",
        "outcome":    "TBD — re-run evals after knowledge base expansion."
    },
]


# ─── Print changelog ──────────────────────────────────────────────────────────

def print_changelog():
    print(f"\n{'═'*65}")
    print(f"  CyberSage — Product Change Log")
    print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'═'*65}")

    for chg in CHANGES:
        outcome_icon = "✓" if "TBD" not in chg["outcome"] else "⏳"
        print(f"\n  {outcome_icon} {chg['id']}  [{chg['date']}]  {chg['stage']} — {chg['component']}")
        print(f"  {'─'*55}")
        print(f"  Signal:     {chg['signal'][:65]}")
        print(f"  Change:     {chg['change'][:65]}")
        if len(chg['change']) > 65:
            print(f"              {chg['change'][65:130]}")
        print(f"  Hypothesis: {chg['hypothesis'][:65]}")
        print(f"  Outcome:    {chg['outcome'][:65]}")

    print(f"\n{'═'*65}")
    print(f"  Total changes: {len(CHANGES)}")
    resolved = sum(1 for c in CHANGES if "TBD" not in c["outcome"])
    print(f"  Resolved:      {resolved}/{len(CHANGES)}")
    print(f"{'═'*65}\n")


# ─── Compare two eval runs ────────────────────────────────────────────────────

def compare_runs(file_a: str, file_b: str):
    with open(file_a) as f: run_a = json.load(f)
    with open(file_b) as f: run_b = json.load(f)

    res_a = {r["id"]: r for r in run_a.get("results", [])}
    res_b = {r["id"]: r for r in run_b.get("results", [])}
    all_ids = sorted(set(res_a) | set(res_b))

    label_a = f"prompt {run_a.get('prompt_version', 'A')}"
    label_b = f"prompt {run_b.get('prompt_version', 'B')}"

    scores_a = [r["score"] for r in run_a["results"] if r.get("score")]
    scores_b = [r["score"] for r in run_b["results"] if r.get("score")]
    avg_a = round(sum(scores_a)/len(scores_a), 2) if scores_a else 0
    avg_b = round(sum(scores_b)/len(scores_b), 2) if scores_b else 0
    delta = round(avg_b - avg_a, 2)

    print(f"\n{'═'*65}")
    print(f"  Iteration Delta: {label_a}  →  {label_b}")
    print(f"{'═'*65}")
    print(f"\n  Overall avg:  {avg_a}  →  {avg_b}  ({'↑' if delta > 0 else '↓' if delta < 0 else '→'} {delta:+.2f})")

    # By category
    cats = set(r["category"] for r in run_a.get("results", []))
    print(f"\n  By category:")
    for cat in sorted(cats):
        cat_a = [r["score"] for r in run_a["results"] if r.get("category") == cat and r.get("score")]
        cat_b = [r["score"] for r in run_b["results"] if r.get("category") == cat and r.get("score")]
        avg_ca = round(sum(cat_a)/len(cat_a), 2) if cat_a else 0
        avg_cb = round(sum(cat_b)/len(cat_b), 2) if cat_b else 0
        d = round(avg_cb - avg_ca, 2)
        arrow = "↑" if d > 0 else ("↓" if d < 0 else "→")
        flag  = " ← REGRESSION" if d < -0.5 else (" ← improved" if d > 0.5 else "")
        print(f"    {cat:<12}  {avg_ca} → {avg_cb}  {arrow} {d:+.2f}{flag}")

    # Per-question deltas
    print(f"\n  Per-question changes (showing non-zero only):")
    print(f"  {'ID':<12} {label_a[:8]:>8}  {label_b[:8]:>8}  {'Delta':>7}  Notes")
    print(f"  {'─'*55}")

    improved   = []
    regressed  = []
    unchanged  = []

    for qid in all_ids:
        s_a = res_a.get(qid, {}).get("score")
        s_b = res_b.get(qid, {}).get("score")
        if s_a is None or s_b is None:
            continue
        d = s_b - s_a
        if d > 0:
            improved.append(qid)
            flag = "↑ improved"
        elif d < 0:
            regressed.append(qid)
            flag = "↓ REGRESSION"
        else:
            unchanged.append(qid)
            continue  # skip unchanged in detail view

        print(f"  {qid:<12} {str(s_a):>8}  {str(s_b):>8}  {d:>+6}   {flag}")

    print(f"\n  Summary:")
    print(f"    Improved:  {len(improved)} questions")
    print(f"    Regressed: {len(regressed)} questions  {'⚠️  Review these' if regressed else ''}")
    print(f"    Unchanged: {len(unchanged)} questions")

    if regressed:
        print(f"\n  ⚠️  Regressions to investigate:")
        for qid in regressed:
            q = res_b.get(qid, {}).get("question", "")[:60]
            reasoning = res_b.get(qid, {}).get("score_reasoning", "")[:60]
            print(f"    {qid}: {q}")
            print(f"         Judge: {reasoning}")

    print(f"\n{'═'*65}\n")


# ─── Generate CHANGELOG entry ─────────────────────────────────────────────────

def generate_summary():
    latest = CHANGES[-1]
    date   = latest["date"]
    print(f"\n--- Paste into CHANGELOG.md ---\n")
    print(f"## [{date}] — {latest['id']}: {latest['component']}")
    print(f"")
    print(f"**Stage:** {latest['stage']}")
    print(f"**Signal:** {latest['signal']}")
    print(f"**Change:** {latest['change']}")
    print(f"**Hypothesis:** {latest['hypothesis']}")
    print(f"**Outcome:** {latest['outcome']}")
    print(f"")
    print(f"--- End ---\n")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="CyberSage Iteration Tracker")
    parser.add_argument("--compare", nargs=2, metavar="FILE",
                        help="Compare two eval result JSON files")
    parser.add_argument("--summary", action="store_true",
                        help="Generate CHANGELOG entry for latest change")
    args = parser.parse_args()

    if args.compare:
        file_a, file_b = args.compare
        for f in [file_a, file_b]:
            if not os.path.exists(f):
                print(f"File not found: {f}")
                sys.exit(1)
        print_changelog()
        compare_runs(file_a, file_b)

    elif args.summary:
        generate_summary()

    else:
        print_changelog()


if __name__ == "__main__":
    main()
