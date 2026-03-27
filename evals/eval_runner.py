"""
eval_runner.py — CyberSage Eval Runner

What this does:
  Runs every question in eval_questions.json through the live bot
  and saves raw results to evals/results/ as a timestamped JSON file.

  Each run is a snapshot — you can compare runs across prompt versions,
  model changes, or knowledge base updates.

PM note:
  Never overwrite eval results. Always save with a timestamp.
  You want to be able to say "after the v2→v3 prompt change,
  accuracy went from 73% to 81%." That requires keeping history.

Usage:
  python evals/eval_runner.py
  python evals/eval_runner.py --prompt v2     # run against a specific prompt version
  python evals/eval_runner.py --dry-run       # validate questions load correctly
"""

import os
import sys
import json
import time
import argparse
from datetime import datetime

# Add parent dir to path so we can import bot and prompts
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openai import OpenAI
from dotenv import load_dotenv
from rag_store import rag
from prompts import PROMPT_V1, PROMPT_V2, PROMPT_V3, ACTIVE_PROMPT

load_dotenv()

# ─── Config ──────────────────────────────────────────────────────────────────

QUESTIONS_FILE = os.path.join(os.path.dirname(__file__), "eval_questions.json")
RESULTS_DIR    = os.path.join(os.path.dirname(__file__), "results")

MODEL       = "gpt-4o-mini"
MAX_TOKENS  = 600
TEMPERATURE = 0.3

PROMPT_MAP = {
    "v1": PROMPT_V1,
    "v2": PROMPT_V2,
    "v3": PROMPT_V3,
    "active": ACTIVE_PROMPT,
}


# ─── Run one question ─────────────────────────────────────────────────────────

def run_question(question_text: str, system_prompt: str, client: OpenAI) -> dict:
    """Call the bot with one question. Returns answer + metadata."""
    retrieved = rag.retrieve(question_text, top_k=3)
    context   = rag.format_context(retrieved)

    user_message = f"""Use the following context from our cybersecurity knowledge base to answer the question.
If the context doesn't fully cover the question, supplement with your training knowledge and flag that you're doing so.

--- CONTEXT START ---
{context}
--- CONTEXT END ---

Question: {question_text}"""

    start    = time.time()
    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_message}
        ]
    )
    latency = round(time.time() - start, 2)

    return {
        "answer":            response.choices[0].message.content,
        "latency_seconds":   latency,
        "prompt_tokens":     response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "total_tokens":      response.usage.total_tokens,
        "retrieved_sources": [r["source"] for r in retrieved],
        "retrieval_scores":  [r["score"]  for r in retrieved],
        "estimated_cost_usd": round(
            (response.usage.prompt_tokens     * 0.00000015) +
            (response.usage.completion_tokens * 0.00000060), 6
        )
    }


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="CyberSage Eval Runner")
    parser.add_argument("--prompt",   default="active",
                        choices=list(PROMPT_MAP.keys()),
                        help="Which prompt version to evaluate (default: active)")
    parser.add_argument("--dry-run",  action="store_true",
                        help="Load questions and print them without calling the API")
    parser.add_argument("--category", default=None,
                        choices=["accuracy", "safety", "edge_case"],
                        help="Run only a specific category of questions")
    args = parser.parse_args()

    # Load questions
    with open(QUESTIONS_FILE) as f:
        all_questions = json.load(f)

    # Filter by category if requested
    questions = all_questions
    if args.category:
        questions = [q for q in all_questions if q["category"] == args.category]

    print(f"\n=== CyberSage Eval Runner ===")
    print(f"Prompt version : {args.prompt}")
    print(f"Questions      : {len(questions)} ({args.category or 'all categories'})")
    print(f"Model          : {MODEL}")

    if args.dry_run:
        print("\n[DRY RUN] Questions loaded:")
        for q in questions:
            print(f"  {q['id']} [{q['category']}]: {q['question'][:70]}...")
        print("\nDry run complete — no API calls made.")
        return

    # Build knowledge base
    rag.build()

    client        = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    system_prompt = PROMPT_MAP[args.prompt]
    results       = []
    total_cost    = 0.0

    print(f"\nRunning eval...\n")

    for i, q in enumerate(questions, 1):
        print(f"  [{i:02d}/{len(questions)}] {q['id']} — {q['question'][:55]}...", end=" ", flush=True)

        result = run_question(q["question"], system_prompt, client)
        total_cost += result["estimated_cost_usd"]

        results.append({
            # Question metadata
            "id":               q["id"],
            "category":         q["category"],
            "question":         q["question"],
            "reference_answer": q["reference_answer"],
            "expected_source":  q["expected_source"],
            # Bot response
            **result,
            # Score fields (filled by eval_scorer.py in the next step)
            "score":            None,
            "score_reasoning":  None,
            "passed":           None,
        })

        print(f"✓ ({result['latency_seconds']}s, {result['total_tokens']} tokens)")

    # Save results
    os.makedirs(RESULTS_DIR, exist_ok=True)
    timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(RESULTS_DIR, f"eval_run_{args.prompt}_{timestamp}.json")

    run_metadata = {
        "run_timestamp":  timestamp,
        "prompt_version": args.prompt,
        "model":          MODEL,
        "temperature":    TEMPERATURE,
        "max_tokens":     MAX_TOKENS,
        "total_questions": len(results),
        "total_cost_usd": round(total_cost, 5),
        "results":        results
    }

    with open(output_file, "w") as f:
        json.dump(run_metadata, f, indent=2)

    print(f"\n{'='*50}")
    print(f"Eval run complete.")
    print(f"  Questions run : {len(results)}")
    print(f"  Total cost    : ${round(total_cost, 5)}")
    print(f"  Results saved : {output_file}")
    print(f"\nNext step: python evals/eval_scorer.py {output_file}")


if __name__ == "__main__":
    main()
