"""
bot.py — CyberSage Core Bot (Phase 2)

Changes from Phase 1:
  - Uses ConversationMemory instead of raw message list
  - build_messages() now constructs the full prompt with memory + RAG
  - ask() accepts an optional memory object for stateful conversations
  - Standalone ask() (no memory) still works for evals and one-off calls
"""

import os
from openai import OpenAI
from dotenv import load_dotenv
from rag_store import rag
from prompts import ACTIVE_PROMPT
from memory import ConversationMemory

load_dotenv()

MODEL       = "gpt-4o-mini"
MAX_TOKENS  = 600
TEMPERATURE = 0.3


def ask(
    question: str,
    memory:   ConversationMemory = None,
    verbose:  bool               = False,
) -> dict:
    """
    Ask the bot a question.

    Args:
        question: The user's question
        memory:   Optional ConversationMemory for stateful conversations.
                  If None, a fresh single-turn context is used (good for evals).
        verbose:  Print debug info

    Returns dict with answer, sources, usage metadata.
    """
    # Step 1: Retrieve context
    retrieved = rag.retrieve(question, top_k=3)
    context   = rag.format_context(retrieved)

    if verbose:
        print(f"\n[RAG] {len(retrieved)} chunks retrieved")
        for r in retrieved:
            print(f"  {r['source']} (score: {r['score']})")

    # Step 2: Build messages
    if memory is not None:
        # Stateful: use memory to build full message history
        memory.maybe_summarise()
        messages = memory.build_messages(ACTIVE_PROMPT, context, question)
    else:
        # Stateless: single-turn (used by evals, bot.py standalone test)
        user_message = (
            "Use the following context from our cybersecurity knowledge base to answer the question.\n"
            "If the context doesn't fully cover the question, supplement with training knowledge "
            "and flag that you're doing so.\n\n"
            f"--- CONTEXT START ---\n{context}\n--- CONTEXT END ---\n\n"
            f"Question: {question}"
        )
        messages = [
            {"role": "system", "content": ACTIVE_PROMPT},
            {"role": "user",   "content": user_message},
        ]

    # Step 3: Call API
    client   = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.chat.completions.create(
        model       = MODEL,
        max_tokens  = MAX_TOKENS,
        temperature = TEMPERATURE,
        messages    = messages,
    )
    answer = response.choices[0].message.content

    # Step 4: Update memory with this exchange
    if memory is not None:
        memory.add("user",      question)
        memory.add("assistant", answer)

    return {
        "answer":            answer,
        "model":             response.model,
        "sources":           list({r["source"] for r in retrieved}),
        "context_chunks":    len(retrieved),
        "retrieval_scores":  [r["score"] for r in retrieved],
        "usage": {
            "prompt_tokens":      response.usage.prompt_tokens,
            "completion_tokens":  response.usage.completion_tokens,
            "total_tokens":       response.usage.total_tokens,
            "estimated_cost_usd": round(
                (response.usage.prompt_tokens     * 0.00000015) +
                (response.usage.completion_tokens * 0.00000060), 6
            )
        }
    }


if __name__ == "__main__":
    import sys
    rag.build()

    # Multi-turn memory test
    memory = ConversationMemory()

    test_turns = [
        "What is XSS?",
        "How is it different from CSRF?",
        "Which one is harder to defend against?",
        "Go back to XSS — what are the three types?",   # tests memory recall
    ]

    if len(sys.argv) > 1:
        test_turns = [" ".join(sys.argv[1:])]

    print("\n" + "="*60)
    print("  CyberSage Bot — Phase 2 Multi-turn Memory Test")
    print("="*60)

    for question in test_turns:
        print(f"\nQ: {question}")
        print("-" * 50)
        result = ask(question, memory=memory, verbose=False)
        print(f"A: {result['answer'][:400]}...")
        print(f"\n[memory: {memory.turn_count} turns | summary: {memory.has_summary} | tokens: {result['usage']['total_tokens']}]")

    print(f"\n── Memory debug ──")
    info = memory.debug_info()
    for k, v in info.items():
        print(f"  {k}: {v}")
