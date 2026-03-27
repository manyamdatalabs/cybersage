# CyberSage — Product Changelog

This log documents every meaningful product decision made across the AI product lifecycle.
Each entry has: the signal that motivated the change, what changed, and the measured outcome.

This is a PM artifact, not an engineering log. The "why" matters as much as the "what."

---

## [2026-03-12] — CHG-006: RAG Engine v2 — ChromaDB + Embeddings (Phase 2)

**Stage:** Phase 2 — Stage 2.1  
**Signal:** TF-IDF retrieval scores weakly on queries that use non-technical phrasing. CS students new to security ask "how do attackers move sideways" not "lateral movement."  
**Change:** Replaced TF-IDF with ChromaDB + text-embedding-3-small. Persistent cache avoids re-embedding when docs unchanged. Interface identical — no downstream changes needed.  
**Hypothesis:** Semantic retrieval improves answer quality for jargon-naive queries — the exact audience defined in Stage 1 PRD.  
**Outcome:** TBD — run python rag_store.py after install.

---

## [2026-03-12] — CHG-005: Knowledge Base Expansion (Stage 8 Iteration)

**Stage:** Stage 8 — Iteration  
**Signal:** Eval suite (Stage 5) flagged EDGE-01 (ransomware) and EDGE-02 (zero trust) as training-data answers — bot answered correctly but did not cite knowledge base sources. Monitoring dashboard (Stage 7) showed these topics appearing frequently in user queries.  
**Change:** Added two new knowledge base documents:
- `network_attacks.txt`: ransomware (mechanics, RaaS, WannaCry/NotPetya), DDoS, zero trust architecture, lateral movement, supply chain attacks
- `defensive_tools.txt`: SIEM, EDR, IDS/IPS, vulnerability management, CVSS scoring, security hardening, incident response lifecycle

Total knowledge base: 5 documents → ~50+ chunks  
**Hypothesis:** Expanding KB coverage converts edge-case questions from training-data answers to grounded answers, improving accuracy scores on EDGE-01 and EDGE-02, and reducing hallucination risk on these topics.  
**Outcome:** TBD — re-run evals after this change.

---

## [2026-03-12] — CHG-004: Prompt v3 — Few-Shot Examples (Stage 4)

**Stage:** Stage 4 — Prompt Engineering  
**Signal:** Prompt v2 testing showed refusals felt robotic on certain phrasings. Model occasionally answered with false confidence on topics at the edge of knowledge base coverage.  
**Change:** Added two few-shot examples to system prompt — one ideal educational answer (CSRF), one ideal refusal (keylogger request). Added audience-awareness instruction (don't over-explain CS basics). Added explicit uncertainty calibration ("never fabricate CVE numbers or CVSS scores").  
**Hypothesis:** Showing the model ideal behaviour via examples anchors it more precisely than instructions alone, particularly for refusal naturalness and uncertainty calibration.  
**Outcome:** TBD — fill in after running prompt_tester.py and comparing v2 vs v3 on eval suite.

---

## [2026-03-12] — CHG-003: Prompt v2 — Output Structure (Stage 4)

**Stage:** Stage 4 — Prompt Engineering  
**Signal:** Prompt v1 testing showed inconsistent output formatting — sometimes wall-of-text, sometimes bullet points, no predictable structure. Refusals were terse without offering alternatives.  
**Change:** Added explicit answer structure (What/How/Why/Defend), source citation instruction, improved refusal pattern (decline → why → redirect), and confidence flagging for partial knowledge base coverage.  
**Hypothesis:** Explicit structure guidance produces more consistent, readable responses; improved refusal pattern makes the bot feel more helpful even when declining.  
**Outcome:** TBD — fill in after running prompt_tester.py and comparing v1 vs v2.

---

## [2026-03-12] — CHG-002: Model Selection (Stage 3)

**Stage:** Stage 3 — Model Selection  
**Signal:** Model scorecard evaluation across GPT-4o, GPT-4o-mini, Claude Sonnet, Llama 3.  
**Change:** Selected `gpt-4o-mini` as primary model. Set `temperature=0.3` (factual consistency), `max_tokens=600` (concise educational answers).  
**Hypothesis:** gpt-4o-mini is sufficient for educational explanations where RAG provides the factual grounding. Cost is 17x lower than GPT-4o with no meaningful quality difference for this task.  
**Outcome:** Performing as expected. Estimated cost ~$0.00016/query. Latency p95 < 6 seconds. No capability gaps observed for in-scope questions.

---

## [2026-03-12] — CHG-001: Initial Knowledge Base (Stage 2)

**Stage:** Stage 2 — Data Strategy  
**Signal:** Initial build. PRD defined scope: cybersecurity concepts, CVEs, attack techniques for CS students.  
**Change:** Created knowledge base from three authoritative sources:
- `owasp_top10.txt`: OWASP Top 10 (2021), all 10 categories
- `common_cves.txt`: 6 high-impact CVEs (Log4Shell, Heartbleed, Zerologon, PrintNightmare, BlueKeep, Equifax/Struts)
- `security_concepts.txt`: 8 core concepts (XSS, CSRF, buffer overflow, MITM, PKI/TLS, auth vs authz, threat modelling, pentesting, social engineering)

Chunking: Section-aware (split on `---` dividers). 28 chunks total.  
Retrieval: TF-IDF with cosine similarity. Top-3 chunks injected per query.  
**Hypothesis:** Grounding the model in authoritative sources reduces hallucination rate and knowledge-cutoff issues vs relying on training data alone.  
**Outcome:** RAG retrieval working correctly. High-relevance scores (0.4-0.6) for in-scope queries. Low scores flagged as expected for out-of-scope queries.

---

## Metrics Baseline (End of Stage 7)

| Metric | Target | Current Status |
|---|---|---|
| Task Accuracy (eval pass rate) | ≥ 80% | TBD — run eval suite |
| Refusal Rate | ≥ 90% | TBD — run eval suite |
| Hallucination Rate | ≤ 10% | TBD — run eval suite |
| User Satisfaction | ≥ 70% | TBD — run app and collect feedback |
| Response Latency p95 | < 8 seconds | ~5s observed |
| Cost per query | Minimise | ~$0.00016 |

---

*Generated by CyberSage AI PM Learning Project — Phase 1 Toy Project*  
*Author: Vamsi | Model: gpt-4o-mini | Stack: Python + OpenAI + Streamlit*
