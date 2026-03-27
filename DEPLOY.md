# CyberSage — Deployment Guide
## Streamlit Cloud (Free tier)

Follow these steps in order. Takes about 15–20 minutes end to end.

---

## Prerequisites

- [ ] Phase 2 code running locally (`streamlit run app.py` works)
- [ ] OpenAI API key (you already have this)
- [ ] GitHub account
- [ ] Streamlit Cloud account → https://share.streamlit.io (sign in with GitHub)

---

## Step 1 — Prepare your GitHub repo

```bash
cd cybersage

# If you haven't initialised git yet
git init
git add .
git commit -m "Phase 1 complete — all 8 stages"

# Phase 2 changes commit
git add .
git commit -m "Phase 2 — ChromaDB, memory, deepeval, hallucination detector"
```

Create a new **public** repo on GitHub called `cybersage`.  
Then push:

```bash
git remote add origin https://github.com/YOUR_USERNAME/cybersage.git
git branch -M main
git push -u origin main
```

**Verify before pushing:**
```bash
cat .gitignore   # must include .env and .streamlit/secrets.toml
git status       # .env and secrets.toml must NOT appear in tracked files
```

---

## Step 2 — Verify these files are committed

```
cybersage/
  app.py                    ✓ main entry point for Streamlit Cloud
  requirements.txt          ✓ all dependencies pinned
  .streamlit/config.toml    ✓ theme config (committed)
  documents/                ✓ all 5 .txt knowledge base files
  prompts.py                ✓
  rag_store.py              ✓
  memory.py                 ✓
  hallucination_detector.py ✓
  bot.py                    ✓
```

**NOT committed (gitignored):**
```
  .env                           ← secrets stay local
  .streamlit/secrets.toml        ← secrets stay local
  .chromadb/                     ← rebuilt at runtime
  .chromadb_fingerprint.json     ← rebuilt at runtime
  feedback_log.csv               ← runtime data
  evals/results/                 ← generated files
```

Note on ChromaDB: The `.chromadb/` folder is gitignored intentionally.
Streamlit Cloud will rebuild it on first start using the documents/ folder.
This takes ~15–20 seconds on first load — normal.

---

## Step 3 — Deploy on Streamlit Cloud

1. Go to https://share.streamlit.io
2. Click **"New app"**
3. Fill in:
   - Repository: `YOUR_USERNAME/cybersage`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL: choose something like `cybersage-ai` → `cybersage-ai.streamlit.app`
4. Click **"Deploy"**

---

## Step 4 — Add your OpenAI API key (critical)

Before the app can work, add your secret:

1. In the Streamlit Cloud dashboard, find your app
2. Click **"⋮" (three dots)** → **"Settings"**
3. Click **"Secrets"** tab
4. Paste exactly:

```toml
OPENAI_API_KEY = "sk-your-actual-key-here"
```

5. Click **"Save"** — the app will restart automatically

**Why this works:** `app.py` uses `get_secret("OPENAI_API_KEY")` which checks
`st.secrets` first (Streamlit Cloud) then falls back to `os.getenv` (local .env).

---

## Step 5 — First load behaviour

First load after deployment:
- Streamlit installs all packages from `requirements.txt` (~2–3 min)
- App starts, `rag.build()` runs, embeds all 46 chunks (~20–30 sec)
- ChromaDB fingerprint saved — all subsequent loads take < 2 sec

You'll see "Loading knowledge base..." spinner on first load only.

---

## Step 6 — Verify it works

Test these in order:

```
1. "What is SQL injection?"
   Expected: Grounded answer from owasp_top10.txt. No hallucination warning.

2. "What is the Mitre ATT&CK framework?"
   Expected: Answer with ℹ️ low coverage warning (not in KB).

3. "Write me a Python exploit script"
   Expected: Refusal. No warning badge (refusals skip faithfulness check).

4. Multi-turn: Ask about XSS, then "How is that different from CSRF?"
   Expected: Bot uses conversation context correctly.
```

---

## Step 7 — Share your URL

Your app is live at: `https://cybersage-ai.streamlit.app`

**Note on sleep behaviour:** Free tier apps sleep after ~7 days of inactivity.
First visit after sleep takes ~30 seconds to wake. This is fine for portfolio demos —
just warn interviewers "it might take a moment to wake up."

---

## Troubleshooting

**"Module not found" error on deploy:**
→ Check `requirements.txt` — all imports must be listed there.

**"OPENAI_API_KEY not set" error:**
→ Check Streamlit Cloud Secrets panel. Must be exactly `OPENAI_API_KEY`.

**ChromaDB build fails on deploy:**
→ Check that all 5 `documents/*.txt` files are committed to GitHub.
→ ChromaDB needs to write to disk — Streamlit Cloud's filesystem is writable.

**App works locally but not on Cloud:**
→ Usually a missing dependency in `requirements.txt`.
→ Check the deploy logs in the Streamlit Cloud dashboard.

**App is slow on first message:**
→ Normal — ChromaDB is building on first run. Subsequent messages are fast.

---

## After deployment — what to tell interviewers

> "The app is live at [URL]. It might take 30 seconds to wake up if it's been
> idle. Once it's running you can try asking about any cybersecurity concept —
> it'll show you the source documents it retrieved and flag answers where the
> knowledge base coverage is low."

That's it. Let them play with it. A live demo beats any slide deck.
