"""
rag_store.py — CyberSage Knowledge Base

What this does (PM explanation):
  Loads your cybersecurity documents, splits them into chunks,
  and provides a retrieval function that finds the most relevant
  chunks for any given user question.

  This is the "R" in RAG — Retrieval Augmented Generation.
  The chunks retrieved here will be injected into the GPT prompt
  in the next stage.

Technical approach:
  We use TF-IDF (Term Frequency-Inverse Document Frequency) for
  similarity search. It's a classic information retrieval technique —
  not as powerful as vector embeddings, but perfect for learning
  the concept without extra complexity.

  In Phase 2 (portfolio project) we'll swap this for a vector store
  (ChromaDB + OpenAI embeddings). The PM decision stays the same;
  only the retrieval engine changes.
"""

import os
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

# ─── Config ─────────────────────────────────────────────────────────────────

DOCS_DIR = os.path.join(os.path.dirname(__file__), "documents")

# Chunk size in words. Larger = more context per chunk, but less precise retrieval.
# Smaller = more precise retrieval, but may lose context. 200 is a good toy-project default.
CHUNK_SIZE = 200

# How many chunks to retrieve per query. We'll pass top 3 to the LLM.
# More chunks = more context for the model, but more tokens = higher cost.
TOP_K = 3


# ─── Step 1: Load Documents ──────────────────────────────────────────────────

def load_documents(docs_dir: str) -> list[dict]:
    """
    Load all .txt files from the documents directory.
    Returns a list of dicts: { filename, content }
    """
    documents = []
    if not os.path.exists(docs_dir):
        raise FileNotFoundError(f"Documents directory not found: {docs_dir}")

    for filename in sorted(os.listdir(docs_dir)):
        if filename.endswith(".txt"):
            filepath = os.path.join(docs_dir, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            documents.append({"filename": filename, "content": content})
            print(f"  Loaded: {filename} ({len(content.split())} words)")

    return documents


# ─── Step 2: Chunk Documents ─────────────────────────────────────────────────

def chunk_document(doc: dict, chunk_size: int = CHUNK_SIZE) -> list[dict]:
    """
    Split a document into overlapping chunks of ~chunk_size words.

    We use section-aware chunking: we first try to split on the '---'
    separators in our documents (each section is a natural chunk).
    If a section is too long, we further split it by word count.

    PM note: Chunking strategy is a product decision. 
    Splitting on logical sections (like we do here) produces better 
    retrieval than blindly splitting every N words — the chunks are 
    semantically coherent.
    """
    chunks = []

    # Split on '---' separators (our document section dividers)
    sections = re.split(r'\n---+\n', doc["content"])

    for section in sections:
        section = section.strip()
        if not section:
            continue

        words = section.split()

        # If section fits in one chunk, keep it whole
        if len(words) <= chunk_size:
            chunks.append({
                "source": doc["filename"],
                "text": section,
                "word_count": len(words)
            })
        else:
            # Split long sections into overlapping chunks
            # Overlap of 30 words ensures context isn't lost at chunk boundaries
            overlap = 30
            start = 0
            while start < len(words):
                end = min(start + chunk_size, len(words))
                chunk_text = " ".join(words[start:end])
                chunks.append({
                    "source": doc["filename"],
                    "text": chunk_text,
                    "word_count": end - start
                })
                if end == len(words):
                    break
                start += chunk_size - overlap

    return chunks


# ─── Step 3: Build the Index ─────────────────────────────────────────────────

class RAGStore:
    """
    The retrieval engine. Builds a TF-IDF index over all chunks
    and retrieves the most relevant ones for a given query.

    Think of this as a search engine for your knowledge base.
    """

    def __init__(self):
        self.chunks = []
        self.vectorizer = None
        self.tfidf_matrix = None
        self.is_built = False

    def build(self, docs_dir: str = DOCS_DIR):
        """Load documents, chunk them, and build the TF-IDF index."""
        print("\n=== Building CyberSage Knowledge Base ===\n")

        # Load
        print("Loading documents...")
        documents = load_documents(docs_dir)
        print(f"\n  Total documents loaded: {len(documents)}")

        # Chunk
        print("\nChunking documents...")
        for doc in documents:
            doc_chunks = chunk_document(doc)
            self.chunks.extend(doc_chunks)
            print(f"  {doc['filename']}: {len(doc_chunks)} chunks")

        print(f"\n  Total chunks in knowledge base: {len(self.chunks)}")

        # Index
        print("\nBuilding TF-IDF index...")
        corpus = [chunk["text"] for chunk in self.chunks]
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),  # unigrams + bigrams for better matching
            max_df=0.85,         # ignore terms that appear in >85% of chunks
            min_df=1
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(corpus)
        self.is_built = True
        print(f"  Index built: {self.tfidf_matrix.shape[0]} chunks × {self.tfidf_matrix.shape[1]} terms")
        print("\n=== Knowledge Base Ready ===\n")

    def retrieve(self, query: str, top_k: int = TOP_K) -> list[dict]:
        """
        Given a query string, return the top_k most relevant chunks.

        Returns list of dicts: { source, text, score }
        Score is cosine similarity (0.0 to 1.0). Higher = more relevant.
        """
        if not self.is_built:
            raise RuntimeError("RAGStore not built. Call .build() first.")

        # Transform query using the same vectorizer
        query_vec = self.vectorizer.transform([query])

        # Compute cosine similarity between query and all chunks
        similarities = cosine_similarity(query_vec, self.tfidf_matrix).flatten()

        # Get top_k chunk indices sorted by similarity (descending)
        top_indices = np.argsort(similarities)[::-1][:top_k]

        results = []
        for idx in top_indices:
            score = similarities[idx]
            if score > 0.0:  # Only return chunks with some relevance
                results.append({
                    "source": self.chunks[idx]["source"],
                    "text": self.chunks[idx]["text"],
                    "score": round(float(score), 4)
                })

        return results

    def format_context(self, retrieved_chunks: list[dict]) -> str:
        """
        Format retrieved chunks into a context string ready to inject into a prompt.
        This is what gets passed to GPT as the 'grounding context'.
        """
        if not retrieved_chunks:
            return "No relevant context found in knowledge base."

        context_parts = []
        for i, chunk in enumerate(retrieved_chunks, 1):
            source = chunk["source"].replace(".txt", "").replace("_", " ").title()
            context_parts.append(
                f"[Source {i}: {source} | Relevance: {chunk['score']}]\n{chunk['text']}"
            )

        return "\n\n---\n\n".join(context_parts)


# ─── Singleton instance (imported by other modules) ──────────────────────────

rag = RAGStore()


# ─── Quick test when run directly ────────────────────────────────────────────

if __name__ == "__main__":
    rag.build()

    # Test queries
    test_queries = [
        "What is SQL injection?",
        "Tell me about Log4Shell CVE",
        "How does XSS work?",
        "What is broken access control?",
    ]

    print("\n=== Retrieval Test ===\n")
    for query in test_queries:
        print(f"Query: '{query}'")
        results = rag.retrieve(query, top_k=2)
        for r in results:
            preview = r["text"][:120].replace("\n", " ")
            print(f"  Score {r['score']} | {r['source']} | {preview}...")
        print()
