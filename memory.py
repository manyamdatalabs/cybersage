"""
memory.py — CyberSage Conversation Memory

Phase 2.2: Replaces the raw 6-turn sliding window in app.py

How it works:
  Keeps a running list of conversation turns.
  Once the conversation exceeds SUMMARISE_AFTER turns, older turns
  get compressed into a single summary using GPT.
  The summary + recent raw turns are injected into every prompt.

PM rationale:
  A student asking "go back to what you said about XSS" at turn 15
  should get a useful answer. The 6-turn window made that impossible.
  Summarising memory fixes it without blowing up the token budget.

Token budget (approximate per API call):
  System prompt   ~600 tokens
  Memory summary  ~150 tokens  (when active)
  Recent turns    ~800 tokens  (4 turns raw)
  RAG context     ~800 tokens
  User question    ~50 tokens
  ─────────────────────────────
  Total input    ~2,400 tokens  → ~$0.0005/call on gpt-4o-mini
"""

import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

SUMMARISE_AFTER = 6
KEEP_RECENT     = 4
SUMMARY_TOKENS  = 200

SUMMARISE_PROMPT = """You are summarising a cybersecurity tutoring conversation for context preservation.

Write a compact summary (under 120 words) covering:
- Topics discussed so far
- Specific concepts, CVEs, or attacks that were explained
- Any follow-up questions the student asked
- Anything the student expressed interest in exploring further

Write in third person, past tense. Be specific about technical topics.
Example: "The student asked about XSS and SQL injection. XSS types were explained (reflected, stored, DOM-based).
The student asked how CSRF differs from XSS. Interest was expressed in defensive techniques."
"""


class ConversationMemory:
    """
    Manages conversation history with automatic summarisation.

    Usage:
        memory = ConversationMemory()
        memory.add("user", "What is XSS?")
        memory.add("assistant", "XSS is...")
        messages = memory.build_messages(system_prompt, rag_context, user_query)
    """

    def __init__(self):
        self.turns:   list[dict] = []
        self.summary: str        = ""
        self.client               = None

    def _get_client(self) -> OpenAI:
        if not self.client:
            self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        return self.client

    def add(self, role: str, content: str):
        self.turns.append({"role": role, "content": content})

    def _summarise(self):
        turns_to_summarise = self.turns[:-KEEP_RECENT]
        self.turns         = self.turns[-KEEP_RECENT:]

        convo_text = "\n".join(
            f"{t['role'].upper()}: {t['content'][:300]}"
            for t in turns_to_summarise
        )
        if self.summary:
            convo_text = f"[Previous summary: {self.summary}]\n\n{convo_text}"

        client   = self._get_client()
        response = client.chat.completions.create(
            model       = "gpt-4o-mini",
            max_tokens  = SUMMARY_TOKENS,
            temperature = 0.1,
            messages    = [
                {"role": "system", "content": SUMMARISE_PROMPT},
                {"role": "user",   "content": f"Summarise this conversation:\n\n{convo_text}"},
            ]
        )
        self.summary = response.choices[0].message.content.strip()

    def maybe_summarise(self):
        if len(self.turns) > SUMMARISE_AFTER:
            self._summarise()

    def build_messages(
        self,
        system_prompt: str,
        rag_context:   str,
        user_query:    str,
    ) -> list[dict]:
        """
        Build the full messages list for the OpenAI API.

        Structure:
          [system prompt]
          [memory summary — injected as system context if exists]
          [recent raw turns — last KEEP_RECENT]
          [new user message with RAG context]
        """
        messages = [{"role": "system", "content": system_prompt}]

        if self.summary:
            messages.append({
                "role": "system",
                "content": (
                    "[Conversation context — use this to answer follow-up questions]\n"
                    f"{self.summary}"
                )
            })

        for turn in self.turns[-KEEP_RECENT:]:
            messages.append(turn)

        user_message = (
            "Use the following context from our cybersecurity knowledge base to answer the question.\n"
            "If the context doesn't fully cover the question, supplement with your training knowledge "
            "and flag that you're doing so.\n\n"
            f"--- CONTEXT START ---\n{rag_context}\n--- CONTEXT END ---\n\n"
            f"Question: {user_query}"
        )
        messages.append({"role": "user", "content": user_message})
        return messages

    @property
    def turn_count(self) -> int:
        return len(self.turns)

    @property
    def has_summary(self) -> bool:
        return bool(self.summary)

    def reset(self):
        self.turns   = []
        self.summary = ""

    def debug_info(self) -> dict:
        return {
            "turns_in_memory": len(self.turns),
            "has_summary":     self.has_summary,
            "summary_preview": self.summary[:80] + "..." if self.summary else None,
            "summarise_after": SUMMARISE_AFTER,
            "keep_recent":     KEEP_RECENT,
        }
