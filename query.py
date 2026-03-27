"""
query.py — CyberSage RAG Query Tester

What this does:
  Takes a user question, retrieves the most relevant chunks from
  your knowledge base, and prints what context would be injected
  into the GPT prompt.

  Run this to verify your RAG is working BEFORE connecting to the
  OpenAI API in Stage 4. A good PM tests each component in isolation.

Usage:
  python query.py
  python query.py "What is Log4Shell?"
"""

import sys
from rag_store import rag

def test_retrieval(query: str):
    """Run a single query and print the retrieved context."""
    print(f"\n{'='*60}")
    print(f"QUERY: {query}")
    print(f"{'='*60}")

    chunks = rag.retrieve(query, top_k=3)

    if not chunks:
        print("  No relevant chunks found. Consider expanding your knowledge base.")
        return

    print(f"\nRetrieved {len(chunks)} chunks:\n")
    for i, chunk in enumerate(chunks, 1):
        print(f"  [{i}] Source: {chunk['source']}")
        print(f"       Score:  {chunk['score']}")
        print(f"       Preview: {chunk['text'][:150].replace(chr(10), ' ')}...")
        print()

    print("\n--- FORMATTED CONTEXT (what gets injected into GPT prompt) ---\n")
    context = rag.format_context(chunks)
    print(context[:800] + "..." if len(context) > 800 else context)
    print(f"\n[Total context length: {len(context)} characters / ~{len(context)//4} tokens]")


def main():
    # Build the knowledge base
    rag.build()

    # If a query was passed as command-line argument
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        test_retrieval(query)
        return

    # Otherwise run a set of demo queries
    demo_queries = [
        "What is SQL injection and how does it work?",
        "Explain CVE-2021-44228 Log4Shell",
        "What is XSS cross site scripting?",
        "How does broken access control happen?",
        "What is a buffer overflow attack?",
        "Tell me about the Equifax breach",
    ]

    print("\n=== Running Demo Queries ===")
    print("(Run 'python query.py \"your question here\"' to test your own query)\n")

    for query in demo_queries:
        test_retrieval(query)

    # ── PM Insight: what to look for ──────────────────────────────────────
    print("\n" + "="*60)
    print("PM CHECKPOINT — What to evaluate:")
    print("="*60)
    print("""
1. RELEVANCE:  Are the retrieved chunks actually relevant to the query?
               If not, your chunking strategy may need adjusting.

2. SCORES:     Scores near 0.0 mean weak match. If most scores are low,
               the query terms don't overlap with your documents —
               consider expanding the knowledge base.

3. COVERAGE:   Try a query your docs DON'T cover (e.g. 'What is ransomware?')
               What happens? This is a data gap — note it for Stage 8 iteration.

4. CONTEXT LENGTH: Check the token count at the bottom of each result.
               GPT-4o-mini has a 128K token context window, but each
               API call costs money. Keep context lean and relevant.
""")


if __name__ == "__main__":
    main()
