"""
app.py — CyberSage Streamlit UI

Stage 6: Deployment & Serving

PM decisions embedded in this file:
  - Streaming on: perceived latency drops from ~5s to <1s (huge UX win, one-line cost)
  - Feedback buttons per message: foundation for Stage 7 monitoring
  - Source display in sidebar: builds user trust (shows grounding, not hallucination)
  - Query logging to CSV: every interaction captured for analysis
  - Error handling: graceful failure messages, never raw stack traces to users
  - Session state: conversation history preserved within a session

Run with:
  streamlit run app.py
"""

import os
import csv
import time
import uuid
import streamlit as st
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

# Local imports
from rag_store import rag
from prompts import ACTIVE_PROMPT
from memory import ConversationMemory
from hallucination_detector import detector

load_dotenv()

# ─── Secrets handling (local .env + Streamlit Cloud) ─────────────────────────
# Streamlit Cloud injects secrets as st.secrets at runtime.
# Locally we use .env via load_dotenv() above.
# This helper checks both so the same code works in both environments.

def get_secret(key: str) -> str:
    try:
        return st.secrets[key]
    except Exception:
        return os.getenv(key, "")

# ─── Page config (must be first Streamlit call) ───────────────────────────────

st.set_page_config(
    page_title="CyberSage",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ───────────────────────────────────────────────────────────────

st.markdown("""
<style>
  /* Import fonts */
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=DM+Sans:wght@300;400;500;600&display=swap');

  /* Global */
  html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
  }

  /* Dark terminal aesthetic */
  .stApp {
    background-color: #0d1117;
    color: #e6edf3;
  }

  /* Sidebar */
  [data-testid="stSidebar"] {
    background-color: #161b22;
    border-right: 1px solid #30363d;
  }

  /* Chat messages */
  [data-testid="stChatMessage"] {
    background-color: #161b22 !important;
    border: 1px solid #30363d !important;
    border-radius: 8px !important;
    margin-bottom: 8px !important;
  }

  /* Input box */
  [data-testid="stChatInput"] textarea {
    background-color: #161b22 !important;
    border: 1px solid #30363d !important;
    color: #e6edf3 !important;
    font-family: 'DM Sans', sans-serif !important;
  }

  /* Accent colours */
  .source-badge {
    display: inline-block;
    background: #1f6feb22;
    border: 1px solid #1f6feb55;
    color: #58a6ff;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-family: 'JetBrains Mono', monospace;
    margin: 2px 2px;
  }

  .metric-card {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 12px 16px;
    margin: 4px 0;
  }

  .score-good  { color: #3fb950; }
  .score-mid   { color: #d29922; }
  .score-bad   { color: #f85149; }

  /* Header */
  .cyber-header {
    font-family: 'JetBrains Mono', monospace;
    font-size: 22px;
    font-weight: 600;
    color: #58a6ff;
    letter-spacing: -0.5px;
  }
  .cyber-sub {
    font-size: 13px;
    color: #8b949e;
    margin-top: -4px;
  }

  /* Feedback buttons */
  .stButton > button {
    background: transparent !important;
    border: 1px solid #30363d !important;
    color: #8b949e !important;
    border-radius: 6px !important;
    font-size: 13px !important;
    padding: 2px 10px !important;
    transition: all 0.15s !important;
  }
  .stButton > button:hover {
    border-color: #58a6ff !important;
    color: #58a6ff !important;
  }

  /* Divider */
  hr { border-color: #30363d !important; }

  /* Monospace for token counts */
  .mono { font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #8b949e; }
</style>
""", unsafe_allow_html=True)

# ─── Constants ────────────────────────────────────────────────────────────────

MODEL          = "gpt-4o-mini"
MAX_TOKENS     = 600
TEMPERATURE    = 0.3
LOG_FILE       = "feedback_log.csv"
SESSION_ID     = str(uuid.uuid4())[:8]   # unique per browser session

# Topics the bot should handle — shown in sidebar as examples
EXAMPLE_QUESTIONS = [
    "What is SQL injection?",
    "Explain CVE-2021-44228 (Log4Shell)",
    "How does XSS work?",
    "What's the difference between auth and authz?",
    "What is a buffer overflow?",
    "Explain the Equifax breach",
    "What is CSRF?",
    "How does HTTPS actually work?",
]

# ─── Initialise session state ─────────────────────────────────────────────────

if "messages"       not in st.session_state: st.session_state.messages       = []
if "total_tokens"   not in st.session_state: st.session_state.total_tokens   = 0
if "total_queries"  not in st.session_state: st.session_state.total_queries  = 0
if "thumbs_up"      not in st.session_state: st.session_state.thumbs_up      = 0
if "thumbs_down"    not in st.session_state: st.session_state.thumbs_down    = 0
if "rag_ready"      not in st.session_state: st.session_state.rag_ready      = False
if "memory"        not in st.session_state: st.session_state.memory        = ConversationMemory()
if "last_sources"   not in st.session_state: st.session_state.last_sources   = []
if "last_scores"    not in st.session_state: st.session_state.last_scores    = []

# ─── Init RAG (once per session) ─────────────────────────────────────────────

if not st.session_state.rag_ready:
    with st.spinner("Loading knowledge base..."):
        rag.build()
        st.session_state.rag_ready = True

client = OpenAI(api_key=get_secret("OPENAI_API_KEY"))

# ─── Feedback logging ─────────────────────────────────────────────────────────

def log_interaction(query, response, sources, tokens, feedback=None):
    """Append one row to the feedback CSV. Foundation for Stage 7 monitoring."""
    file_exists = os.path.isfile(LOG_FILE)
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "timestamp", "session_id", "query", "response_preview",
            "sources", "tokens", "feedback"
        ])
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "timestamp":       datetime.now().isoformat(),
            "session_id":      SESSION_ID,
            "query":           query,
            "response_preview": response[:200].replace("\n", " "),
            "sources":         "|".join(sources),
            "tokens":          tokens,
            "feedback":        feedback or "",
        })

# ─── Core streaming ask function ──────────────────────────────────────────────

def stream_answer(question: str):
    """
    Generator that yields text chunks as GPT streams them.
    Also returns metadata via st.session_state after completion.

    PM note: streaming is a UX decision, not an engineering one.
    The cost and accuracy are identical. The perceived speed is not.
    """
    # Retrieve context
    retrieved = rag.retrieve(question, top_k=3)
    context   = rag.format_context(retrieved)

    # Track sources for sidebar display
    st.session_state.last_sources = list({r["source"] for r in retrieved})
    st.session_state.last_scores  = [r["score"] for r in retrieved]

    user_message = f"""Use the following context from our cybersecurity knowledge base to answer the question.
If the context doesn't fully cover the question, supplement with your training knowledge and flag that you're doing so.

--- CONTEXT START ---
{context}
--- CONTEXT END ---

Question: {question}"""

    # Build messages using ConversationMemory (Phase 2 upgrade)
    st.session_state.memory.maybe_summarise()
    messages = st.session_state.memory.build_messages(
        ACTIVE_PROMPT, context, question
    )

    # Stream the response
    stream = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        stream=True,
        messages=messages,
    )

    full_text    = ""
    total_tokens = 0

    for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        full_text += delta
        yield delta

        # Capture usage from final chunk
        if chunk.usage:
            total_tokens = chunk.usage.total_tokens

    # Store metadata after streaming completes
    st.session_state._last_answer       = full_text
    st.session_state._last_tokens       = total_tokens
    st.session_state._last_sources_list = st.session_state.last_sources
    st.session_state.total_tokens      += total_tokens
    st.session_state.total_queries     += 1


# ─── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown('<div class="cyber-header">🛡️ CyberSage</div>', unsafe_allow_html=True)
    st.markdown('<div class="cyber-sub">Cybersecurity learning assistant for CS students</div>', unsafe_allow_html=True)

    st.divider()

    # Session stats
    st.markdown("**Session Stats**")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Queries",    st.session_state.total_queries)
        st.metric("👍 Helpful", st.session_state.thumbs_up)
    with col2:
        st.metric("Tokens",     st.session_state.total_tokens)
        st.metric("👎 Not helpful", st.session_state.thumbs_down)

    # Satisfaction rate
    total_feedback = st.session_state.thumbs_up + st.session_state.thumbs_down
    if total_feedback > 0:
        rate = int(100 * st.session_state.thumbs_up / total_feedback)
        colour = "score-good" if rate >= 70 else ("score-mid" if rate >= 50 else "score-bad")
        st.markdown(f'<div class="metric-card">Satisfaction: <span class="{colour}"><b>{rate}%</b></span></div>', unsafe_allow_html=True)

    st.divider()

    # Sources used in last answer
    if st.session_state.last_sources:
        st.markdown("**Sources (last answer)**")
        for src in st.session_state.last_sources:
            label = src.replace(".txt", "").replace("_", " ").title()
            st.markdown(f'<span class="source-badge">{label}</span>', unsafe_allow_html=True)
        st.markdown("")

    st.divider()

    # Example questions
    st.markdown("**Try asking:**")
    for q in EXAMPLE_QUESTIONS:
        if st.button(q, key=f"ex_{q[:20]}", use_container_width=True):
            st.session_state._prefill = q

    st.divider()

    # Scope reminder
    st.markdown("""
**Scope**
✅ Security concepts & CVEs
✅ Attack techniques (educational)
✅ Defensive best practices

❌ Exploit code or malware
❌ Specific attack instructions
❌ Legal / compliance advice
""")

    st.divider()

    # Memory status
    mem = st.session_state.memory
    st.markdown("**Conversation Memory**")
    summary_status = "yes" if mem.has_summary else "no"
    st.markdown(f'<div class="mono">turns: {mem.turn_count} | summary: {summary_status}</div>', unsafe_allow_html=True)
    if mem.has_summary:
        with st.expander("Memory summary", expanded=False):
            st.caption(mem.summary)
    if st.button("🔄 New conversation", use_container_width=True):
        st.session_state.memory.reset()
        st.session_state.messages = []
        st.rerun()

    st.markdown('<div class="mono">Model: gpt-4o-mini | v2.0</div>', unsafe_allow_html=True)


# ─── Main chat area ───────────────────────────────────────────────────────────

st.markdown("## Ask a cybersecurity question")
st.markdown('<div class="cyber-sub">Grounded in OWASP, NIST NVD, and CISA sources. Scoped to CS students learning security.</div>', unsafe_allow_html=True)
st.markdown("")

# Render conversation history
for i, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"], avatar="🛡️" if msg["role"] == "assistant" else "👤"):
        st.markdown(msg["content"])

        # Feedback buttons on assistant messages
        if msg["role"] == "assistant":
            col1, col2, col3 = st.columns([1, 1, 8])
            with col1:
                if st.button("👍", key=f"up_{i}"):
                    st.session_state.thumbs_up += 1
                    log_interaction(
                        st.session_state.messages[i-1]["content"] if i > 0 else "",
                        msg["content"], msg.get("sources", []),
                        msg.get("tokens", 0), feedback="thumbs_up"
                    )
            with col2:
                if st.button("👎", key=f"down_{i}"):
                    st.session_state.thumbs_down += 1
                    log_interaction(
                        st.session_state.messages[i-1]["content"] if i > 0 else "",
                        msg["content"], msg.get("sources", []),
                        msg.get("tokens", 0), feedback="thumbs_down"
                    )

# Handle prefill from sidebar button clicks
prefill = st.session_state.pop("_prefill", None)

# Chat input
user_input = st.chat_input("Ask a cybersecurity question...") or prefill

if user_input:
    # Show user message immediately
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_input)
    st.session_state.messages.append({"role": "user", "content": user_input})

    # Stream assistant response
    with st.chat_message("assistant", avatar="🛡️"):
        try:
            response_text = st.write_stream(stream_answer(user_input))

            # After streaming completes, show metadata
            tokens  = st.session_state.get("_last_tokens", 0)
            sources = st.session_state.get("_last_sources_list", [])
            cost    = round((tokens * 0.00000037), 5)  # blended gpt-4o-mini rate

            st.markdown(
                f'<div class="mono">tokens: {tokens} | est. cost: ${cost} | '
                f'sources: {len(sources)}</div>',
                unsafe_allow_html=True
            )

            # Run hallucination detector (async — after streaming)
            retrieved_chunks = rag.retrieve(user_input, top_k=3)
            is_refusal = detector.is_refusal(response_text)
            detection  = detector.check(
                question          = user_input,
                answer            = response_text,
                retrieved         = retrieved_chunks,
                skip_faithfulness = is_refusal,
            )
            if detection["flagged"]:
                st.warning(detection["warning_message"])
                st.session_state.last_flag = detection["flag_type"]
            else:
                st.session_state.last_flag = None

            # Feedback buttons for this new message
            col1, col2, col3 = st.columns([1, 1, 8])
            msg_index = len(st.session_state.messages)
            with col1:
                if st.button("👍", key=f"up_new"):
                    st.session_state.thumbs_up += 1
                    log_interaction(user_input, response_text, sources, tokens, "thumbs_up")
            with col2:
                if st.button("👎", key=f"down_new"):
                    st.session_state.thumbs_down += 1
                    log_interaction(user_input, response_text, sources, tokens, "thumbs_down")

            # Log every query (feedback=None until button pressed)
            log_interaction(user_input, response_text, sources, tokens)

            # Update memory with this exchange
            st.session_state.memory.add('user', user_input)
            st.session_state.memory.add('assistant', response_text)

            # Save to display history
            st.session_state.messages.append({
                "role":    "assistant",
                "content": response_text,
                "sources": sources,
                "tokens":  tokens,
            })

        except Exception as e:
            error_msg = str(e)
            if "api_key" in error_msg.lower() or "authentication" in error_msg.lower():
                st.error("⚠️ OpenAI API key not found. Add your key to the `.env` file.")
            elif "rate_limit" in error_msg.lower():
                st.error("⚠️ Rate limit hit. Wait a moment and try again.")
            else:
                st.error(f"⚠️ Something went wrong. Please try again.")
                st.caption(f"Details: {error_msg[:100]}")
