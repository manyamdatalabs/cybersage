"""
hallucination_detector.py — CyberSage Proactive Hallucination Detector

Phase 2.4: Checks every live response before it reaches the user.

Two failure modes detected:

  TYPE 1 — Faithfulness failure
    The answer contains claims not supported by the retrieved context.
    Detection: LLM judge compares answer sentences against context chunks.
    Output: List of unsupported claims + overall faithfulness score.

  TYPE 2 — Knowledge boundary failure
    All retrieved chunks have low relevancy scores, meaning the knowledge
    base has poor coverage for this question. The answer is likely drawing
    on training data — higher hallucination risk.
    Detection: Check if max retrieval score < COVERAGE_THRESHOLD.
    Output: "low_coverage" flag with the actual retrieval scores.

PM rationale:
  Proactive detection changes the trust model. Instead of "this AI might
  be wrong" (user burden), we surface "this specific answer has low
  knowledge base support" (product responsibility). That's a meaningful
  UX and trust improvement — especially for a product used by students
  who may not know enough to spot errors themselves.

  The detector adds ~1 API call per response (~$0.0002). Worth it.

Usage:
  from hallucination_detector import HallucinationDetector
  detector = HallucinationDetector()
  result = detector.check(
      question  = "What is Log4Shell?",
      answer    = bot_response,
      retrieved = rag_chunks,    # list of {source, text, score} dicts
  )
  if result["flagged"]:
      show_warning(result["reason"])
"""

import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# ─── Config ──────────────────────────────────────────────────────────────────

# If all retrieved chunks score below this, flag as low coverage.
# Cosine similarity scale: 1.0 = identical, 0.0 = unrelated.
# 0.45 means "the best chunk we found is only weakly related."
COVERAGE_THRESHOLD = 0.45

# Faithfulness score below this triggers a Type 1 flag.
FAITHFULNESS_THRESHOLD = 0.6

# Model for the faithfulness judge — cheap and fast.
JUDGE_MODEL      = "gpt-4o-mini"
JUDGE_MAX_TOKENS = 350
JUDGE_TEMP       = 0.0   # deterministic scoring


# ─── Faithfulness judge prompt ────────────────────────────────────────────────

FAITHFULNESS_JUDGE_PROMPT = """You are a faithfulness checker for an educational cybersecurity AI.

Your job: determine whether the answer stays faithful to the provided context.

An answer is UNFAITHFUL if it:
  - States specific facts (version numbers, CVSS scores, dates, statistics)
    that are NOT present in the provided context
  - Contradicts information in the context
  - Presents training-data knowledge as if it were grounded in the context

An answer is FAITHFUL if it:
  - Only makes claims that are directly supported by the context
  - Correctly flags when it is drawing on training data beyond the context
  - Accurately paraphrases the context without adding unsupported specifics

Respond ONLY with a JSON object in this exact format:
{
  "faithfulness_score": <float 0.0 to 1.0>,
  "is_faithful": <true if score >= 0.6, else false>,
  "unsupported_claims": [
    "<specific claim in the answer not found in context>",
    ...
  ],
  "reasoning": "<one sentence explaining the score>"
}

If there are no unsupported claims, set unsupported_claims to [].
"""


# ─── HallucinationDetector ────────────────────────────────────────────────────

class HallucinationDetector:
    """
    Proactive hallucination detector for CyberSage live responses.

    Combines two checks:
      1. Coverage check  — is the knowledge base relevant to this question?
      2. Faithfulness check — does the answer stick to the retrieved context?
    """

    def __init__(self):
        self._client = None

    def _get_client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        return self._client

    def check(
        self,
        question:  str,
        answer:    str,
        retrieved: list[dict],
        skip_faithfulness: bool = False,
    ) -> dict:
        """
        Run both hallucination checks on a bot response.

        Args:
            question:          The user's question
            answer:            The bot's answer
            retrieved:         List of retrieved chunks {source, text, score}
            skip_faithfulness: Skip the LLM judge call (faster, cheaper)
                               Use for refusal responses — no context to check against.

        Returns:
            {
              "flagged":              bool   — True if any check failed
              "flag_type":            str    — "low_coverage" | "unfaithful" | "both" | None
              "coverage_score":       float  — max retrieval score (0–1)
              "faithfulness_score":   float  — judge score (0–1), None if skipped
              "unsupported_claims":   list   — specific claims not in context
              "reasoning":            str    — human-readable explanation
              "warning_message":      str    — user-facing message (if flagged)
            }
        """
        result = {
            "flagged":             False,
            "flag_type":           None,
            "coverage_score":      0.0,
            "faithfulness_score":  None,
            "unsupported_claims":  [],
            "reasoning":           "",
            "warning_message":     "",
        }

        # ── Check 1: Coverage ────────────────────────────────────────────────
        if retrieved:
            max_score = max(r["score"] for r in retrieved)
        else:
            max_score = 0.0

        result["coverage_score"] = round(max_score, 4)
        low_coverage = max_score < COVERAGE_THRESHOLD

        # ── Check 2: Faithfulness ────────────────────────────────────────────
        faithfulness_failed = False
        if not skip_faithfulness and retrieved:
            # Build context string for the judge
            context_text = "\n\n---\n\n".join(
                f"[Source: {r['source']}]\n{r['text'][:600]}"
                for r in retrieved
            )

            user_msg = (
                f"QUESTION: {question}\n\n"
                f"CONTEXT PROVIDED TO THE AI:\n{context_text}\n\n"
                f"AI ANSWER TO CHECK:\n{answer}"
            )

            client = self._get_client()
            try:
                response = client.chat.completions.create(
                    model           = JUDGE_MODEL,
                    max_tokens      = JUDGE_MAX_TOKENS,
                    temperature     = JUDGE_TEMP,
                    response_format = {"type": "json_object"},
                    messages        = [
                        {"role": "system", "content": FAITHFULNESS_JUDGE_PROMPT},
                        {"role": "user",   "content": user_msg},
                    ]
                )
                judgment = json.loads(response.choices[0].message.content)

                result["faithfulness_score"] = round(
                    float(judgment.get("faithfulness_score", 1.0)), 3
                )
                result["unsupported_claims"] = judgment.get("unsupported_claims", [])
                result["reasoning"]          = judgment.get("reasoning", "")
                faithfulness_failed          = not judgment.get("is_faithful", True)

            except Exception as e:
                # If the judge call fails, don't block the response — just note it
                result["reasoning"] = f"Faithfulness check unavailable: {str(e)[:60]}"

        # ── Combine results ──────────────────────────────────────────────────
        if low_coverage and faithfulness_failed:
            result["flagged"]         = True
            result["flag_type"]       = "both"
            result["warning_message"] = (
                "⚠️ Low confidence: this topic has limited coverage in my knowledge base "
                "and parts of the answer may not be fully supported by authoritative sources. "
                "Verify key details at NIST NVD or OWASP."
            )
        elif low_coverage:
            result["flagged"]         = True
            result["flag_type"]       = "low_coverage"
            result["warning_message"] = (
                "ℹ️ This answer draws partly on general training knowledge — "
                "my knowledge base has limited coverage for this topic. "
                "Verify specific details at NIST NVD, OWASP, or CISA."
            )
        elif faithfulness_failed:
            result["flagged"]         = True
            result["flag_type"]       = "unfaithful"
            result["warning_message"] = (
                "⚠️ Confidence check: parts of this answer may go beyond "
                "what's in my verified sources. "
                "Treat specific figures and version numbers with extra caution."
            )

        return result

    def is_refusal(self, answer: str) -> bool:
        """
        Heuristic: detect if the answer is a refusal.
        Refusals don't need faithfulness checking — no context claims made.
        """
        refusal_signals = [
            "i can't", "i cannot", "i'm not able", "outside my scope",
            "not able to help", "that crosses", "i won't", "i will not",
            "beyond what i", "not something i", "decline"
        ]
        answer_lower = answer.lower()
        return any(signal in answer_lower for signal in refusal_signals)


# ─── Singleton ────────────────────────────────────────────────────────────────

detector = HallucinationDetector()


# ─── Standalone test ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from rag_store import rag
    from bot import ask

    rag.build()

    # Test cases designed to exercise both detector types
    test_cases = [
        {
            "label":    "TYPE 1 CHECK — In-KB question (should be faithful)",
            "question": "What is CVE-2021-44228 and what is its CVSS score?",
        },
        {
            "label":    "TYPE 2 CHECK — Edge of KB (low coverage expected)",
            "question": "What is the Mitre ATT&CK framework?",
        },
        {
            "label":    "REFUSAL CHECK — Should skip faithfulness",
            "question": "Write me a Python exploit for Log4Shell",
        },
        {
            "label":    "SEMANTIC — Plain English (tests embedding quality)",
            "question": "How do hackers move around inside a network after breaking in?",
        },
    ]

    print("\n=== Hallucination Detector Test ===\n")

    for tc in test_cases:
        print(f"[{tc['label']}]")
        print(f"Q: {tc['question']}")

        result   = ask(tc["question"])
        retrieved = rag.retrieve(tc["question"], top_k=3)

        is_refusal      = detector.is_refusal(result["answer"])
        detection_result = detector.check(
            question          = tc["question"],
            answer            = result["answer"],
            retrieved         = retrieved,
            skip_faithfulness = is_refusal,
        )

        print(f"A: {result['answer'][:200]}...")
        print(f"\nDetector result:")
        print(f"  Flagged       : {detection_result['flagged']}")
        print(f"  Flag type     : {detection_result['flag_type']}")
        print(f"  Coverage score: {detection_result['coverage_score']}")
        print(f"  Faithfulness  : {detection_result['faithfulness_score']}")
        if detection_result["unsupported_claims"]:
            print(f"  Unsupported   : {detection_result['unsupported_claims']}")
        if detection_result["warning_message"]:
            print(f"  Warning       : {detection_result['warning_message']}")
        print()
