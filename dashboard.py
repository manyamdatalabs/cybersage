"""
dashboard.py — CyberSage Monitoring Dashboard

Stage 7: Monitoring & Feedback Loops

What this does:
  A visual Streamlit dashboard that reads feedback_log.csv and shows:
    - Real-time product health metrics
    - Query volume trend (7-day chart)
    - Knowledge base source usage
    - Satisfaction rate over time (drift detection)
    - Worst-rated queries (what to fix in Stage 8)
    - Cost tracking

PM note:
  This dashboard answers four PM questions:
    1. Is the product being used?     (usage metrics)
    2. Is it working?                  (quality metrics)
    3. Where is it failing?            (failure analysis)
    4. Is it getting worse over time?  (drift detection)

  Without answers to these questions, Stage 8 (iteration) is guesswork.

Run with:
  streamlit run dashboard.py
"""

import os
import csv
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from collections import Counter

# ─── Page config ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="CyberSage Monitor",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ─── Styling ──────────────────────────────────────────────────────────────────

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=DM+Sans:wght@300;400;500;600&display=swap');

  html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
  .stApp { background-color: #0d1117; color: #e6edf3; }

  [data-testid="stMetric"] {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 16px !important;
  }
  [data-testid="stMetricLabel"]  { color: #8b949e !important; font-size: 13px !important; }
  [data-testid="stMetricValue"]  { color: #e6edf3 !important; font-size: 28px !important; font-family: 'JetBrains Mono', monospace !important; }
  [data-testid="stMetricDelta"]  { font-size: 13px !important; }

  .section-header {
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px;
    color: #58a6ff;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin: 24px 0 8px 0;
  }

  .fail-row {
    background: #1a0a0a;
    border-left: 3px solid #f85149;
    border-radius: 4px;
    padding: 8px 12px;
    margin: 4px 0;
    font-size: 13px;
    font-family: 'JetBrains Mono', monospace;
    color: #e6edf3;
  }
  .insight-box {
    background: #0d1f38;
    border: 1px solid #1f6feb55;
    border-left: 3px solid #58a6ff;
    border-radius: 6px;
    padding: 12px 16px;
    margin: 8px 0;
    font-size: 14px;
    color: #c9d1d9;
  }
  hr { border-color: #30363d !important; }
</style>
""", unsafe_allow_html=True)

# ─── Load data ────────────────────────────────────────────────────────────────

LOG_FILE = "feedback_log.csv"

@st.cache_data(ttl=30)  # refresh every 30 seconds
def load_data(filepath: str) -> pd.DataFrame:
    if not os.path.exists(filepath):
        return pd.DataFrame()
    df = pd.read_csv(filepath)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    df = df.sort_values("timestamp")
    return df

df = load_data(LOG_FILE)

# ─── Header ───────────────────────────────────────────────────────────────────

col_title, col_refresh = st.columns([5, 1])
with col_title:
    st.markdown("## 📊 CyberSage — Monitoring Dashboard")
    st.caption(f"Last refreshed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  Source: `{LOG_FILE}`")
with col_refresh:
    if st.button("🔄 Refresh"):
        st.cache_data.clear()
        st.rerun()

st.divider()

# ─── Empty state ──────────────────────────────────────────────────────────────

if df.empty:
    st.warning("No data found in `feedback_log.csv`.")
    st.markdown("""
**To populate this dashboard:**

```bash
# Option A: Generate simulated data
python simulate_data.py

# Option B: Run the real app and ask questions
streamlit run app.py
```

Then refresh this page.
""")
    st.stop()

# ─── Derived columns ──────────────────────────────────────────────────────────

df["date"]      = df["timestamp"].dt.date
df["hour"]      = df["timestamp"].dt.hour
df["is_up"]     = df["feedback"] == "thumbs_up"
df["is_down"]   = df["feedback"] == "thumbs_down"
df["has_feedback"] = df["feedback"].isin(["thumbs_up", "thumbs_down"])
df["tokens"]    = pd.to_numeric(df["tokens"], errors="coerce").fillna(0).astype(int)

# Date filter
st.markdown('<div class="section-header">Time Range</div>', unsafe_allow_html=True)
date_options = {"Last 7 days": 7, "Last 14 days": 14, "Last 30 days": 30, "All time": 9999}
selected_range = st.select_slider("", options=list(date_options.keys()), value="Last 14 days", label_visibility="collapsed")
days_back = date_options[selected_range]
cutoff = datetime.now() - timedelta(days=days_back)
filtered = df[df["timestamp"] >= cutoff].copy()

if filtered.empty:
    st.warning(f"No data in the selected time range. Try 'All time'.")
    st.stop()

# ─── KPI Row ──────────────────────────────────────────────────────────────────

st.markdown('<div class="section-header">Key Metrics</div>', unsafe_allow_html=True)

total_q    = len(filtered)
sessions   = filtered["session_id"].nunique()
rated      = filtered[filtered["has_feedback"]].shape[0]
ups        = filtered["is_up"].sum()
downs      = filtered["is_down"].sum()
sat_rate   = int(100 * ups / rated) if rated > 0 else 0
avg_tokens = int(filtered["tokens"].mean()) if not filtered["tokens"].empty else 0
total_cost = round(filtered["tokens"].sum() * 0.00000037, 4)

# PRD targets
sat_target   = 70
sat_delta    = f"{sat_rate - sat_target:+d}% vs target" if rated > 0 else "No feedback yet"
sat_colour   = "normal" if sat_rate >= sat_target else "inverse"

col1, col2, col3, col4, col5 = st.columns(5)
with col1: st.metric("Total Queries",    total_q)
with col2: st.metric("Unique Sessions",  sessions)
with col3: st.metric("Satisfaction",     f"{sat_rate}%" if rated else "—", delta=sat_delta if rated else None, delta_color=sat_colour)
with col4: st.metric("Avg Tokens / Q",   avg_tokens)
with col5: st.metric("Est. Total Cost",  f"${total_cost}")

# ─── Charts row ───────────────────────────────────────────────────────────────

st.markdown('<div class="section-header">Trends</div>', unsafe_allow_html=True)
chart_col1, chart_col2 = st.columns([3, 2])

# Query volume by day
with chart_col1:
    st.caption("Query volume by day")
    daily = filtered.groupby("date").size().reset_index(name="queries")
    daily["date"] = pd.to_datetime(daily["date"])

    # Fill missing days with 0
    if len(daily) > 1:
        date_range = pd.date_range(daily["date"].min(), daily["date"].max())
        daily = daily.set_index("date").reindex(date_range, fill_value=0).reset_index()
        daily.columns = ["date", "queries"]

    st.bar_chart(daily.set_index("date")["queries"], color="#1f6feb", height=180)

# Satisfaction over time
with chart_col2:
    st.caption("Daily satisfaction rate (%)")
    fb_daily = filtered[filtered["has_feedback"]].groupby("date").agg(
        ups=("is_up", "sum"),
        total=("has_feedback", "sum")
    ).reset_index()
    fb_daily["sat"] = (100 * fb_daily["ups"] / fb_daily["total"]).round(0)
    fb_daily["date"] = pd.to_datetime(fb_daily["date"])

    if not fb_daily.empty:
        st.line_chart(fb_daily.set_index("date")["sat"], color="#3fb950", height=180)
    else:
        st.info("Need rated feedback to show satisfaction trend.")

# ─── Source usage + Hour distribution ─────────────────────────────────────────

st.markdown('<div class="section-header">Usage Patterns</div>', unsafe_allow_html=True)
src_col, hour_col = st.columns(2)

with src_col:
    st.caption("Knowledge base source usage")
    source_counts = Counter()
    for _, row in filtered.iterrows():
        for src in str(row.get("sources", "")).split("|"):
            src = src.strip()
            if src:
                label = src.replace(".txt", "").replace("_", " ").title()
                source_counts[label] += 1

    if source_counts:
        src_df = pd.DataFrame(source_counts.most_common(), columns=["Source", "Uses"])
        st.bar_chart(src_df.set_index("Source"), color="#58a6ff", height=200)
    else:
        st.info("No source data yet.")

with hour_col:
    st.caption("Queries by hour of day")
    hour_counts = filtered.groupby("hour").size().reset_index(name="queries")
    all_hours   = pd.DataFrame({"hour": range(24)})
    hour_counts = all_hours.merge(hour_counts, on="hour", how="left").fillna(0)
    hour_counts["queries"] = hour_counts["queries"].astype(int)
    st.bar_chart(hour_counts.set_index("hour")["queries"], color="#d29922", height=200)

# ─── PRD metric check ─────────────────────────────────────────────────────────

st.markdown('<div class="section-header">PRD Metric Scorecard</div>', unsafe_allow_html=True)

prd_col1, prd_col2 = st.columns(2)

with prd_col1:
    sat_status = "✅ On target" if sat_rate >= sat_target else f"⚠️ Below target (need {sat_target}%)"
    st.markdown(f"""
<div class="insight-box">
<b>User Satisfaction</b><br>
Current: <b>{sat_rate}%</b> &nbsp;|&nbsp; Target: ≥{sat_target}%<br>
{sat_status}<br>
<small>{ups} 👍 &nbsp; {downs} 👎 &nbsp; from {rated} rated queries</small>
</div>
""", unsafe_allow_html=True)

with prd_col2:
    cost_per_q = round(total_cost / total_q, 5) if total_q > 0 else 0
    st.markdown(f"""
<div class="insight-box">
<b>Cost Efficiency</b><br>
Total: <b>${total_cost}</b> &nbsp;|&nbsp; Per query: <b>${cost_per_q}</b><br>
Avg tokens: {avg_tokens} &nbsp;|&nbsp; Total tokens: {filtered['tokens'].sum():,}<br>
<small>Model: gpt-4o-mini @ ~$0.37/1M tokens (blended)</small>
</div>
""", unsafe_allow_html=True)

# ─── Failure analysis (thumbs-down review) ────────────────────────────────────

st.markdown('<div class="section-header">Failure Analysis — Thumbs-Down Queries</div>', unsafe_allow_html=True)
st.caption("These are your highest-priority items for Stage 8 iteration.")

bad = filtered[filtered["is_down"]].sort_values("timestamp", ascending=False)

if bad.empty:
    st.success("✅ No thumbs-down feedback in this period.")
else:
    st.markdown(f"**{len(bad)} thumbs-down** in selected period:")
    for _, row in bad.iterrows():
        ts    = row["timestamp"].strftime("%Y-%m-%d %H:%M")
        query = str(row.get("query", ""))[:90]
        src   = str(row.get("sources", "")).replace("|", " · ").replace(".txt", "")
        st.markdown(
            f'<div class="fail-row">🕐 {ts} &nbsp;|&nbsp; 📂 {src or "no source"}<br>{query}</div>',
            unsafe_allow_html=True
        )

# ─── Raw log (expandable) ─────────────────────────────────────────────────────

with st.expander("📋 Raw Feedback Log (last 50 entries)", expanded=False):
    display_cols = ["timestamp", "session_id", "query", "sources", "tokens", "feedback"]
    available    = [c for c in display_cols if c in filtered.columns]
    st.dataframe(
        filtered[available].tail(50).sort_values("timestamp", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

st.divider()
st.caption("CyberSage Monitoring Dashboard · Stage 7 · Refreshes every 30s on interaction · Run `python simulate_data.py` to populate with sample data")
