"""
rag_store.py — CyberSage RAG Engine v2
Phase 2 upgrade: ChromaDB + OpenAI embeddings

What changed from v1 (and why):
  v1 used TF-IDF — keyword frequency matching. Fast to build, no API calls,
  but blind to semantics. "How do attackers move sideways?" scores weakly
  against "lateral movement" because the words don't overlap.

  v2 uses OpenAI text-embedding-3-small to convert text into 1536-dimensional
  vectors that encode meaning, not just words. Semantically similar text
  lands near each other in vector space — even when the vocabulary differs.

  ChromaDB stores and queries those vectors. It persists to disk, so the
  knowledge base is built once and reused across sessions without re-embedding.

PM rationale:
  The switch from TF-IDF to embeddings primarily benefits users who DON'T
  yet know the exact technical terminology — which is most of our user base
  (CS students learning security for the first time). This directly serves
  the persona we defined in Stage 1.

Cost:
  text-embedding-3-small: $0.02 per 1M tokens.
  Embedding all 46 chunks (~15,000 tokens total) costs ~$0.0003.
  One-time cost at build time. Query embeddings: ~$0.000001 each. Negligible.

Interface contract:
  Identical to v1 — same .build(), .retrieve(), .format_context() signatures.
  All other modules (bot.py, app.py, evals) import without changes.
"""

import os
import hashlib
import json
import re

import chromadb
from chromadb.utils import embedding_functions
from dotenv import load_dotenv

load_dotenv()

# ─── Config ──────────────────────────────────────────────────────────────────

DOCS_DIR        = os.path.join(os.path.dirname(__file__), "documents")
CHROMA_DIR      = os.path.join(os.path.dirname(__file__), ".chromadb")
COLLECTION_NAME = "cybersage_kb"
EMBED_MODEL     = "text-embedding-3-small"
CHUNK_SIZE      = 200
TOP_K           = 3


# ─── Chunking ────────────────────────────────────────────────────────────────

def load_documents(docs_dir: str) -> list[dict]:
    documents = []
    if not os.path.exists(docs_dir):
        raise FileNotFoundError(f"Documents directory not found: {docs_dir}")
    for filename in sorted(os.listdir(docs_dir)):
        if filename.endswith(".txt"):
            filepath = os.path.join(docs_dir, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            documents.append({"filename": filename, "content": content})
    return documents


def chunk_document(doc: dict, chunk_size: int = CHUNK_SIZE) -> list[dict]:
    chunks = []
    sections = re.split(r'\n---+\n', doc["content"])
    for section in sections:
        section = section.strip()
        if not section:
            continue
        words = section.split()
        if len(words) <= chunk_size:
            chunks.append({"source": doc["filename"], "text": section})
        else:
            overlap = 30
            start   = 0
            while start < len(words):
                end        = min(start + chunk_size, len(words))
                chunk_text = " ".join(words[start:end])
                chunks.append({"source": doc["filename"], "text": chunk_text})
                if end == len(words):
                    break
                start += chunk_size - overlap
    return chunks


# ─── Fingerprint ─────────────────────────────────────────────────────────────

def _kb_fingerprint(docs_dir: str) -> str:
    entries = []
    if not os.path.exists(docs_dir):
        return ""
    for filename in sorted(os.listdir(docs_dir)):
        if filename.endswith(".txt"):
            fp    = os.path.join(docs_dir, filename)
            mtime = os.path.getmtime(fp)
            entries.append(f"{filename}:{mtime}")
    return hashlib.md5("|".join(entries).encode()).hexdigest()


FINGERPRINT_FILE = os.path.join(os.path.dirname(__file__), ".chromadb_fingerprint.json")

def _load_fingerprint() -> str:
    if os.path.exists(FINGERPRINT_FILE):
        with open(FINGERPRINT_FILE) as f:
            return json.load(f).get("fingerprint", "")
    return ""

def _save_fingerprint(fp: str):
    with open(FINGERPRINT_FILE, "w") as f:
        json.dump({"fingerprint": fp}, f)


# ─── RAGStore v2 ──────────────────────────────────────────────────────────────

class RAGStore:

    def __init__(self):
        self.collection = None
        self.is_built   = False

    def build(self, docs_dir: str = DOCS_DIR, force: bool = False):
        print("\n=== Building CyberSage Knowledge Base (v2 — ChromaDB) ===\n")

        client   = chromadb.PersistentClient(path=CHROMA_DIR)
        embed_fn = embedding_functions.OpenAIEmbeddingFunction(
            api_key    = os.getenv("OPENAI_API_KEY"),
            model_name = EMBED_MODEL,
        )

        current_fp  = _kb_fingerprint(docs_dir)
        saved_fp    = _load_fingerprint()
        needs_build = force or (current_fp != saved_fp)

        if not needs_build:
            try:
                self.collection = client.get_collection(
                    name               = COLLECTION_NAME,
                    embedding_function = embed_fn,
                )
                count = self.collection.count()
                if count > 0:
                    print(f"  Knowledge base up to date — {count} chunks loaded from cache.")
                    print(f"  (No re-embedding needed. Use force=True to rebuild.)\n")
                    self.is_built = True
                    return
            except Exception:
                pass

        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass

        self.collection = client.create_collection(
            name               = COLLECTION_NAME,
            embedding_function = embed_fn,
            metadata           = {"hnsw:space": "cosine"},
        )

        print("Loading documents...")
        documents  = load_documents(docs_dir)
        all_chunks = []
        for doc in documents:
            chunks = chunk_document(doc)
            all_chunks.extend(chunks)
            print(f"  {doc['filename']}: {len(chunks)} chunks")

        print(f"\n  Total chunks  : {len(all_chunks)}")
        print(f"  Embed model   : {EMBED_MODEL}")
        est_cost = round(len(all_chunks) * 200 * 0.00000002, 5)
        print(f"  Est. cost     : ${est_cost}")
        print("\nEmbedding and storing...")

        batch_size = 50
        for i in range(0, len(all_chunks), batch_size):
            batch = all_chunks[i:i + batch_size]
            self.collection.add(
                ids       = [f"chunk_{i+j}" for j, _ in enumerate(batch)],
                documents = [c["text"]      for c in batch],
                metadatas = [{"source": c["source"]} for c in batch],
            )

        _save_fingerprint(current_fp)
        self.is_built = True
        print(f"  Done — {len(all_chunks)} chunks embedded and stored.")
        print(f"\n=== Knowledge Base Ready ===\n")

    def retrieve(self, query: str, top_k: int = TOP_K) -> list[dict]:
        if not self.is_built:
            raise RuntimeError("RAGStore not built. Call .build() first.")

        results   = self.collection.query(
            query_texts = [query],
            n_results   = top_k,
            include     = ["documents", "metadatas", "distances"],
        )

        chunks    = []
        docs      = results["documents"][0]
        metadatas = results["metadatas"][0]
        distances = results["distances"][0]

        for doc, meta, dist in zip(docs, metadatas, distances):
            similarity = round(1 - (dist / 2), 4)
            chunks.append({
                "source": meta.get("source", "unknown"),
                "text":   doc,
                "score":  similarity,
            })

        return chunks

    def format_context(self, retrieved_chunks: list[dict]) -> str:
        if not retrieved_chunks:
            return "No relevant context found in knowledge base."
        parts = []
        for i, chunk in enumerate(retrieved_chunks, 1):
            source = chunk["source"].replace(".txt", "").replace("_", " ").title()
            parts.append(
                f"[Source {i}: {source} | Relevance: {chunk['score']}]\n{chunk['text']}"
            )
        return "\n\n---\n\n".join(parts)


# ─── Singleton ────────────────────────────────────────────────────────────────

rag = RAGStore()


# ─── Quick test ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    rag.build()

    test_queries = [
        ("Semantic — jargon-free",   "how do attackers move sideways through a network?"),
        ("Semantic — plain english",  "what happens when a website doesn't check if you're allowed to see something?"),
        ("Semantic — synonym",        "credential theft from memory"),
        ("Direct — in-vocab",         "What is SQL injection?"),
        ("Direct — CVE",              "Log4Shell remote code execution"),
    ]

    print("\n=== Semantic Retrieval Test ===\n")
    for label, query in test_queries:
        results = rag.retrieve(query, top_k=1)
        if results:
            r       = results[0]
            preview = r["text"][:100].replace("\n", " ")
            print(f"[{label}]")
            print(f"  Query:   {query}")
            print(f"  Score:   {r['score']}  |  Source: {r['source']}")
            print(f"  Preview: {preview}...")
            print()
