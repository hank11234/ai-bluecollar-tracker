"""Streamlit dashboard for the AI-in-blue-collar tracker.

Run with:  streamlit run dashboard.py

Sidebar filters (category, source type, date range, min quality, search)
drive every panel: source distribution, trending topics, quality breakdown,
a "what's new" timeline, and a searchable/exportable results table.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import List

import altair as alt
import pandas as pd
import streamlit as st

import db

st.set_page_config(page_title="AI × Blue-Collar Work Tracker", layout="wide")

STOPWORDS = set("""
a an the of to in on for and or with from by at as is are be this that it its
your you we our their they how what why when where which who will can could
new use using used video how-to ai robot robots make made get into about
was were been has had have would should there here over only very much many
some such than then out all any but not one just more most also after before
i'm don't it's they're we're you're what's that's here's
submitted link links comment comments shadow self post posts removed deleted
this these those do does did being am if so no yes up down off per via
first like now them says say said part time times year years way ways thing
things lot day days week weeks today going want wants need needs know knows
think thinks see seen look looks looking even still back around something
anything everything someone everyone nothing good bad great big small long
short take takes taken come comes coming getting got give gives given let lets
really actually maybe probably right left next last another every each both
me my mine him her his she he them us 'm 've 're 'll 'd na gonna wanna
am pm guy guys guys' kind sort bit pretty thanks thank please yeah ok okay
because since while though although however therefore thus hence whether
""".split())


@st.cache_data(ttl=60)
def load_items() -> pd.DataFrame:
    conn = db.connect()
    db.init_db(conn)
    df = pd.read_sql_query("SELECT * FROM items", conn)
    conn.close()
    if df.empty:
        return df
    df["published_dt"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
    df["collected_dt"] = pd.to_datetime(df["collected_at"], errors="coerce", utc=True)
    df["tags_list"] = df["tags"].apply(_safe_json_list)
    return df


def _safe_json_list(value) -> List[str]:
    if not value:
        return []
    try:
        out = json.loads(value)
        return out if isinstance(out, list) else []
    except (ValueError, TypeError):
        return []


@st.cache_data(ttl=60)
def fts_matches(query: str) -> List[int]:
    if not query.strip():
        return []
    conn = db.connect()
    db.init_db(conn)
    try:
        ids = db.search_ids(conn, query)
    except Exception:
        # Fall back: treat as a plain prefix query if user typed FTS-illegal chars
        safe = re.sub(r'[^\w\s]', " ", query).strip()
        ids = db.search_ids(conn, safe) if safe else []
    conn.close()
    return ids


def trending_terms(df: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    counter: Counter = Counter()
    for _, row in df.iterrows():
        text = f"{row.get('title') or ''} {row.get('description') or ''}".lower()
        tokens = re.findall(r"[a-z][a-z0-9+\-]{2,}", text)
        for i, tok in enumerate(tokens):
            if tok in STOPWORDS:
                continue
            counter[tok] += 1
            # simple bigrams for slightly richer topics
            if i + 1 < len(tokens):
                nxt = tokens[i + 1]
                if nxt not in STOPWORDS:
                    counter[f"{tok} {nxt}"] += 1
    common = counter.most_common(top_n)
    return pd.DataFrame(common, columns=["term", "count"])


# ----------------------------- Load -----------------------------
df = load_items()

st.title("🛠️ AI × Blue-Collar Work — Intelligence Tracker")

if df.empty:
    st.warning("No data yet. Run `python collect.py` first to populate the database.")
    st.stop()

# --------------------------- Sidebar ----------------------------
st.sidebar.header("Filters")

search_query = st.sidebar.text_input("🔎 Search (full-text)", "")

all_sources = sorted(df["source_type"].dropna().unique().tolist())
sel_sources = st.sidebar.multiselect("Source type", all_sources, default=all_sources)

all_cats = sorted(df["category"].dropna().unique().tolist())
sel_cats = st.sidebar.multiselect("Category", all_cats, default=all_cats)

min_q = st.sidebar.slider("Minimum quality score", 0, 100, 0, 5)

# date range based on published date (fall back to collected)
date_basis = df["published_dt"].fillna(df["collected_dt"])
valid_dates = date_basis.dropna()
if not valid_dates.empty:
    dmin = valid_dates.min().date()
    dmax = valid_dates.max().date()
    date_range = st.sidebar.date_input("Published between", (dmin, dmax),
                                        min_value=dmin, max_value=dmax)
else:
    date_range = None

# --------------------------- Filter -----------------------------
mask = (
    df["source_type"].isin(sel_sources)
    & df["category"].isin(sel_cats)
    & (df["quality_score"] >= min_q)
)

if date_range and isinstance(date_range, (list, tuple)) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0], tz="UTC"), pd.Timestamp(date_range[1], tz="UTC") + pd.Timedelta(days=1)
    basis = df["published_dt"].fillna(df["collected_dt"])
    mask &= basis.between(start, end)

if search_query.strip():
    ids = set(fts_matches(search_query))
    mask &= df["id"].isin(ids)

fdf = df[mask].copy()

st.caption(
    f"Showing **{len(fdf)}** of {len(df)} items"
    + (f" matching “{search_query}”" if search_query.strip() else "")
)

if fdf.empty:
    st.info("No items match the current filters/search.")
    st.stop()

# --------------------------- Panels -----------------------------
c1, c2 = st.columns(2)

with c1:
    st.subheader("Distribution by source")
    src_counts = fdf["source_type"].value_counts().reset_index()
    src_counts.columns = ["source_type", "count"]
    chart = (
        alt.Chart(src_counts)
        .mark_arc(innerRadius=60)
        .encode(theta="count:Q", color="source_type:N",
                tooltip=["source_type", "count"])
    )
    st.altair_chart(chart, use_container_width=True)

with c2:
    st.subheader("Items by category")
    cat_counts = fdf["category"].value_counts().reset_index()
    cat_counts.columns = ["category", "count"]
    chart = (
        alt.Chart(cat_counts)
        .mark_bar()
        .encode(x="count:Q", y=alt.Y("category:N", sort="-x"),
                tooltip=["category", "count"])
    )
    st.altair_chart(chart, use_container_width=True)

c3, c4 = st.columns(2)

with c3:
    st.subheader("Trending topics")
    terms = trending_terms(fdf)
    if terms.empty:
        st.write("Not enough text to extract topics.")
    else:
        chart = (
            alt.Chart(terms)
            .mark_bar()
            .encode(x="count:Q", y=alt.Y("term:N", sort="-x"),
                    tooltip=["term", "count"])
        )
        st.altair_chart(chart, use_container_width=True)

with c4:
    st.subheader("Quality breakdown")
    hist = (
        alt.Chart(fdf)
        .mark_bar()
        .encode(
            x=alt.X("quality_score:Q", bin=alt.Bin(maxbins=20), title="quality score"),
            y=alt.Y("count()", title="items"),
            color="source_type:N",
            tooltip=["count()"],
        )
    )
    st.altair_chart(hist, use_container_width=True)
    avg_by_src = fdf.groupby("source_type")["quality_score"].mean().round(1)
    st.dataframe(avg_by_src.rename("avg quality"), use_container_width=True)

# --------------------------- Timeline ---------------------------
st.subheader("📅 What's new — timeline")
timeline = fdf.dropna(subset=["published_dt"]).copy()
if not timeline.empty:
    timeline["week"] = (
        timeline["published_dt"].dt.tz_localize(None).dt.to_period("W").dt.start_time
    )
    weekly = timeline.groupby(["week", "source_type"]).size().reset_index(name="count")
    chart = (
        alt.Chart(weekly)
        .mark_area(opacity=0.7)
        .encode(x="week:T", y="count:Q", color="source_type:N",
                tooltip=["week:T", "source_type", "count"])
    )
    st.altair_chart(chart, use_container_width=True)
else:
    st.write("No publish dates available for the current selection.")

# ------------------------- Results table ------------------------
st.subheader("Results")
sort_col = st.selectbox("Sort by", ["quality_score", "engagement", "published_dt"], index=0)
view = fdf.sort_values(sort_col, ascending=False)[
    ["title", "source_type", "source_name", "category", "quality_score",
     "engagement", "relevance_score", "published_dt", "url"]
].rename(columns={"published_dt": "published"})

st.dataframe(
    view,
    use_container_width=True,
    hide_index=True,
    column_config={
        "url": st.column_config.LinkColumn("link"),
        "quality_score": st.column_config.NumberColumn(format="%.1f"),
        "engagement": st.column_config.NumberColumn(format="%d"),
        "relevance_score": st.column_config.NumberColumn(format="%.2f"),
    },
)

st.download_button(
    "⬇️ Download filtered results (CSV)",
    data=view.to_csv(index=False).encode("utf-8"),
    file_name="ai_bluecollar_items.csv",
    mime="text/csv",
)
