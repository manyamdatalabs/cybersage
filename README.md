# CyberSage — AI Cybersecurity FAQ Bot

An educational AI assistant for CS students learning cybersecurity. Built as a
complete AI product lifecycle learning project across **Phase 1** (toy project,
all 8 stages) and **Phase 2** (production-grade upgrades).

**Live demo:** [cybersage-ai.streamlit.app](https://cybersage-ai.streamlit.app)

---

## What it does

CyberSage answers cybersecurity questions for students who are new to the field — explaining concepts like XSS, SQL injection, CVEs, OWASP Top 10, and defensive tools in plain language grounded in authoritative sources.

It refuses to generate exploit code, answer out-of-scope questions, or follow jailbreak attempts. It flags answers where its knowledge base coverage is low.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Streamlit UI  (app.py)                                         │
│  Streaming · Feedback buttons · Session memory · HAL warnings  │
└──────────────────────┬──────────────────────────────────────────┘
                       │
          ┌────────────┴─────────────┐
          ▼                          ▼
┌─────────────────┐      ┌────────────────────────┐
│  Bot (bot.py)   │◄─────│  Memory (memory.py)    │
│  RAG → GPT call │      │  Summary + 4 raw turns │
└────────┬────────┘      └────────────────────────┘
         │
    ┌────┴──────────────────────────────┐
    ▼                                   ▼
┌───────────────┐   ┌────────────┐   ┌─────────────────────┐
│  RAG store    │   │  Prompts   │   │  HAL detector       │
│  ChromaDB     │   │  v1/v2/v3  │   │  Coverage +         │
│  Embeddings   │   │  changelog │   │  Faithfulness check │
└───────┬───────┘   └────────────┘   └─────────────────────┘
        │
┌───────▼──────────────────────────────────────────────────┐
│  Knowledge base  (documents/)  —  5 docs, 46 chunks      │
│  OWASP Top 10 · CVEs · Security concepts ·               │
│  Network attacks · Defensive tools                       │
└──────────────────────────────────────────────────────────┘

──────────── Observability ─────────────
deepeval suite · Monitoring dashboard · Iteration log
```

---

## Key product decisions

Each decision has a PM rationale, not just an engineering one.

### Model: gpt-4o-mini at temperature 0.3
gpt-4o-mini is 17x cheaper than GPT-4o for no meaningful quality difference on educational explanations grounded by RAG. Temperature 0.3 optimises for factual consistency — right for this use case.

### Retrieval: ChromaDB + text-embedding-3-small (Phase 2 upgrade from TF-IDF)
TF-IDF matches keywords. A student who doesn't yet know the jargon asks "how do attackers move sideways?" — TF-IDF scores that weakly against "lateral movement." Semantic embeddings close that gap. This upgrade directly serves the persona: CS students still learning the vocabulary. Cost: ~$0.0003 one-time to embed 46 chunks.

### Memory: Two-tier summarisation (Phase 2 upgrade from 6-turn window)
A sliding window loses context once conversations exceed 6 turns. Students explore topics across many questions — "go back to what you said about XSS" should work at turn 15. Summarisation compresses older turns (~150 tokens) while keeping recent turns verbatim. Token overhead: ~40% per call. Worth it.

### Hallucination detection: Two-layer proactive check
Layer 1 — Coverage: if max retrieval score < 0.45, the knowledge base has poor coverage. Flag before the user sees the answer. Layer 2 — Faithfulness: LLM judge checks whether the answer contains claims not supported by the retrieved context. Cost: ~$0.0002 per response. Shifts trust responsibility from user to product.

### Evals: deepeval with faithfulness, answer relevancy, contextual relevancy
Three metrics cover the full RAG pipeline. Tests run with pytest so they can integrate into CI/CD — a prompt change that drops faithfulness below 0.7 fails the build before it ships.

### Prompts: Three versioned prompts with changelog
v1: role + rules + tone. v2: structured output format + source citation + improved refusals. v3: two few-shot examples + uncertainty calibration + audience-awareness. Showing beats telling — few-shot examples anchor refusal naturalness better than instructions alone.

---

## Project structure

```
cybersage/
├── app.py                      Streamlit UI — streaming, memory, feedback
├── bot.py                      Core orchestrator — RAG + memory + GPT
├── rag_store.py                ChromaDB vector store + embedding logic
├── rag_store_v1.py             Phase 1 TF-IDF version (reference)
├── memory.py                   Two-tier conversation memory
├── prompts.py                  Versioned system prompts + changelog
├── hallucination_detector.py   Proactive coverage + faithfulness checks
├── monitor.py                  CLI health dashboard
├── dashboard.py                Streamlit monitoring dashboard
├── iteration_log.py            Structured change log + eval comparison
├── CHANGELOG.md                Every product decision, signal → outcome
├── DEPLOY.md                   Streamlit Cloud deployment guide
│
├── documents/                  5 knowledge base docs, 46 chunks total
│   ├── owasp_top10.txt
│   ├── common_cves.txt
│   ├── security_concepts.txt
│   ├── network_attacks.txt
│   └── defensive_tools.txt
│
└── evals/
    ├── deepeval_tests.py       16 tests across 3 deepeval metrics
    ├── eval_questions.json     27 Phase 1 test cases
    └── eval_runner.py / eval_scorer.py / eval_report.py
```

---

## Quickstart

```bash
git clone https://github.com/manyamdatalabs/applied-ai-security.git
cd applied-ai-security/xperiment/cybersage
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt

cp .env.example .env
# Edit .env: OPENAI_API_KEY=your-key-here

python rag_store.py          # build knowledge base (~$0.0003, one-time)
streamlit run app.py         # launch the app

pytest evals/deepeval_tests.py -v    # run evals (~$0.05)
python simulate_data.py && streamlit run dashboard.py  # monitoring
```

---

## The AI product lifecycle — all 8 stages

| Stage | What was built | Key decision |
|---|---|---|
| 1 — Problem definition | PRD, persona, scope, metrics | Persona is Sam, CS student — not a security pro |
| 2 — Data strategy | 5-doc KB, RAG with ChromaDB | Section-aware chunking, not word-count splits |
| 3 — Model selection | Scorecard → gpt-4o-mini | 17x cheaper, gap negligible when RAG provides grounding |
| 4 — Prompt engineering | 3 versioned prompts, few-shot | v3: showing beats telling for refusal naturalness |
| 5 — Evals | deepeval, 3 metrics, pytest-ready | Metrics cover full pipeline: retrieval + generation |
| 6 — Deployment | Streamlit UI, streaming, feedback log | Streaming is a UX decision — same cost, 5x perceived speed |
| 7 — Monitoring | CLI + visual dashboard | 4 layers: usage, quality, safety, drift |
| 8 — Iteration | KB 3 → 5 docs, CHANGELOG | Signal-driven: evals identified specific knowledge gaps |

---

## Tech stack

| Component | Choice | Why |
|---|---|---|
| LLM | gpt-4o-mini | Best cost/capability ratio for RAG-grounded educational task |
| Vector DB | ChromaDB | Persistent, local, zero infrastructure |
| Embeddings | text-embedding-3-small | $0.02/1M tokens, excellent semantic quality |
| UI | Streamlit | Fastest path to interactive Python UI |
| Evals | deepeval + pytest | Industry-standard, CI/CD-ready |
| Package manager | uv | Fast, reliable pip replacement |

---

## What I learned

**Retrieval quality gates answer quality.** Before semantic embeddings, jargon-naive queries returned weakly-grounded answers. The embedding upgrade was the highest-impact change — and the motivation was entirely user-centric.

**Evals are a PM tool, not just an engineering tool.** deepeval told us *where* things were broken — retrieval layer vs generation layer vs prompt layer — enabling targeted changes instead of guessing.

**Proactive hallucination detection changes the trust model.** Reactive detection puts the burden on the user. Proactive detection is a product responsibility. Two layers, ~$0.0002 overhead, right tradeoff.

**The CHANGELOG is the most underrated artifact.** Every decision has a signal, a hypothesis, and an outcome. That discipline makes iteration reproducible instead of intuition-driven.

---

## Author

Vamsi Manyam — PM with 5 years of cybersecurity product experience, learning AI product development end-to-end.

[LinkedIn](https://linkedin.com/in/vamsimanyam)
