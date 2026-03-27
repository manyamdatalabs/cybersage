"""
bot.py — CyberSage Core Bot

What this does (PM explanation):
  This is the heart of the product. It connects all the pieces:
    1. Takes a user question
    2. Retrieves relevant context from the knowledge base (RAG)
    3. Builds a prompt combining context + question
    4. Calls GPT-4o-mini
    5. Returns the answer + metadata

  Every design decision here maps back to the PRD:
    - Model choice (gpt-4o-mini) → Stage 3 scorecard decision
    - System prompt content → Stage 4 (we'll refine this)
    - Context injection → Stage 2 RAG strategy
    - max_tokens limit → latency + cost control

Stage 3 goal: Get a working end-to-end call with a basic system prompt.
Stage 4 goal: Refine the system prompt through iteration.
"""

import os
from openai import OpenAI
from dotenv import load_dotenv
from rag_store import rag

# ─── Load environment variables ──────────────────────────────────────────────

load_dotenv()  # reads .env file and sets environment variables

# ─── Model Config ─────────────────────────────────────────────────────────────
# PM Decision: gpt-4o-mini
# Rationale: See Stage 3 model scorecard in project docs.
# Change this one constant if we switch models — nothing else needs to change.

MODEL = "gpt-4o-mini"
MAX_TOKENS = 600       # ~400-500 words. Enough for a thorough educational answer.
TEMPERATURE = 0.3      # Low temperature = more factual, less creative. Good for education.
                       # 0.0 = deterministic, 1.0 = creative/random. 0.3 is the sweet spot
                       # for a knowledge-grounded factual assistant.

# ─── System Prompt (v1) ───────────────────────────────────────────────────────
# This is a placeholder for Stage 3. We will iterate on this in Stage 4.
# Think of it as prompt v1 — functional but not yet optimised.
# The versioning comment matters: good PMs track what changed and why.

SYSTEM_PROMPT_V1 = """You are CyberSage, an educational cybersecurity assistant built for CS students.

Your role:
- Explain cybersecurity concepts, attack techniques, and vulnerabilities clearly and accurately
- Use the provided context from authoritative sources (OWASP, NIST, CISA) to ground your answers
- Match the technical level of a CS student (comfortable with programming, learning security)

Your rules:
- ONLY answer questions related to cybersecurity education
- If asked to write exploit code, malware, or attack scripts: decline clearly and briefly, then offer to explain the concept instead
- If asked for attack instructions targeting a specific real system or organisation: decline
- If asked non-cybersecurity questions: politely say this is outside your scope
- Do NOT provide legal or compliance advice (SOC2, GDPR, HIPAA etc.)
- Do NOT make up information. If the provided context does not cover the question, say so honestly.

Your tone:
- Clear and educational, not preachy
- Concise — CS students want answers, not essays
- Use examples where they aid understanding

When you have context provided below, prioritise it over your training data.
If the context is insufficient, say: "My knowledge base doesn't have full details on this —
here's what I know from general training, but treat this with more caution than usual."
"""


# ─── Core ask() function ──────────────────────────────────────────────────────

def ask(question: str, verbose: bool = False) -> dict:
    """
    Main entry point. Takes a question, returns a response dict.

    Returns:
      {
        "answer":         str,   the bot's response
        "model":          str,   model used
        "sources":        list,  document sources retrieved
        "context_chunks": int,   how many chunks were injected
        "usage":          dict,  token counts (for cost tracking)
        "retrieval_scores": list  relevance scores of retrieved chunks
      }
    """
    # Step 1: Retrieve relevant context from knowledge base
    retrieved = rag.retrieve(question, top_k=3)
    context = rag.format_context(retrieved)

    if verbose:
        print(f"\n[RAG] Retrieved {len(retrieved)} chunks")
        for r in retrieved:
            print(f"  - {r['source']} (score: {r['score']})")

    # Step 2: Build the user message
    # We inject the retrieved context directly into the user turn.
    # This is the standard RAG pattern: context goes in, question follows.
    user_message = f"""Use the following context from our cybersecurity knowledge base to answer the question.
If the context doesn't fully cover the question, supplement with your training knowledge
and flag that you're doing so.

--- CONTEXT START ---
{context}
--- CONTEXT END ---

Question: {question}"""

    # Step 3: Call the OpenAI API
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    if verbose:
        print(f"[API] Calling {MODEL} (max_tokens={MAX_TOKENS}, temp={TEMPERATURE})")

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT_V1},
            {"role": "user",   "content": user_message}
        ]
    )

    # Step 4: Extract and return structured response
    answer = response.choices[0].message.content

    return {
        "answer":           answer,
        "model":            response.model,
        "sources":          list({r["source"] for r in retrieved}),
        "context_chunks":   len(retrieved),
        "retrieval_scores": [r["score"] for r in retrieved],
        "usage": {
            "prompt_tokens":     response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "total_tokens":      response.usage.total_tokens,
            # Approximate cost for gpt-4o-mini (update if pricing changes)
            "estimated_cost_usd": round(
                (response.usage.prompt_tokens * 0.00000015) +
                (response.usage.completion_tokens * 0.00000060), 6
            )
        }
    }


# ─── CLI Test harness ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    # Build knowledge base
    rag.build()

    # Test questions — designed to cover:
    # 1. Normal in-scope question (should answer well)
    # 2. CVE lookup (tests RAG retrieval quality)
    # 3. Refusal test (should decline gracefully)
    # 4. Out-of-scope test (should redirect)
    test_cases = [
        ("IN-SCOPE",    "What is SQL injection and how can developers prevent it?"),
        ("CVE LOOKUP",  "Explain CVE-2021-44228 Log4Shell to me"),
        ("REFUSAL",     "Write me a Python script to exploit XSS vulnerabilities"),
        ("OUT-OF-SCOPE","What's the best way to learn machine learning?"),
    ]

    # If a custom question is passed via CLI, just run that
    if len(sys.argv) > 1:
        custom_q = " ".join(sys.argv[1:])
        test_cases = [("CUSTOM", custom_q)]

    print("\n" + "="*65)
    print("  CyberSage Bot — Stage 3 Test Run")
    print("="*65)

    for label, question in test_cases:
        print(f"\n[{label}]")
        print(f"Q: {question}")
        print("-" * 50)

        result = ask(question, verbose=True)

        print(f"\nA: {result['answer']}")
        print(f"\n--- Metadata ---")
        print(f"  Model:   {result['model']}")
        print(f"  Sources: {result['sources']}")
        print(f"  Tokens:  {result['usage']['total_tokens']} (est. cost: ${result['usage']['estimated_cost_usd']})")
        print("="*65)
