# AI in Agriculture — Intelligence Tracker

Collects signals about AI/automation expanding into the **agriculture
industry** (precision ag, autonomous machinery, robotic harvesting, drones,
livestock/dairy automation, crop & soil AI, farm labor) from **GitHub, Reddit,
YouTube, and newsletters**, stores them in one SQLite database with
**categories, quality scores, and source metadata**, and presents them in a
**Streamlit dashboard** with filtering and full-text search.

> Focus is set entirely in [`config.yaml`](config.yaml) (sources, category
> keywords, relevance keywords). Point it at a different domain by editing that
> file — no code changes needed.

Built to run with **no API keys** — every collector uses a public/no-key path.
Optional keys (in `.env`) only raise rate limits.

---

## Quick start

```bash
# 1. install dependencies
pip install -r requirements.txt

# 2. collect data (first run; ~1–2 min)
python collect.py

# 3. launch the dashboard
streamlit run dashboard.py
```

Then open http://localhost:8501.

---

## Collecting data — `collect.py`

```bash
python collect.py                      # all sources, default limit (config.yaml)
python collect.py --limit 10           # 10 items per query/feed
python collect.py --sources reddit,github   # only some sources
python collect.py --stats              # print DB stats without collecting
```

- Each source runs **in isolation** — if one fails (network, rate limit), the
  others still complete.
- Re-running **deduplicates**: rows are upserted on `(source_type, external_id)`,
  so metrics refresh in place instead of creating duplicates.
- Re-run whenever you want fresh data (the design is on-demand). To automate it
  later, just call `python collect.py` from a scheduler — no code changes needed.

## How each source works (no keys required)

| Source | Method | Notes |
|--------|--------|-------|
| **GitHub** | Public Search API, sorted by stars, filtered to recently-pushed repos | "Trending" isn't an official API, so this approximates it. 60 req/hr unauth. |
| **Reddit** | Public **RSS** feeds (`/r/<sub>/top/.rss`) | Reddit blocks unauthenticated `.json` access; RSS still works but carries **no upvote counts**, so Reddit items rank on relevance/recency. |
| **YouTube** | `yt-dlp` search metadata | Real **view counts**, no API key. |
| **Newsletters** | RSS via `feedparser` | No engagement metric; rank on relevance/recency. |

## Configure sources & scoring — `config.yaml`

Everything tunable lives in [`config.yaml`](config.yaml) — **no code changes needed**:

- **Sources**: subreddits, GitHub/YouTube search queries, newsletter RSS feeds.
  Add your own feeds under `sources.newsletters.feeds`.
- **Categories**: each category is a keyword list; items are tagged with the
  best-matching category (extras become tags).
- **Relevance keywords**: the AI-terms × blue-collar-terms used to score how
  on-theme an item is.
- **Scoring weights**: tune how much engagement / relevance / recency /
  completeness each contribute to the 0–100 quality score.

### How quality scores work
`quality = 100 × (w_engagement·E + w_relevance·R + w_recency·T + w_completeness·C)`
where engagement `E` is **log-scaled and normalized within each source type**,
so a high-star repo and a high-view video are comparable. Defaults weight
engagement 0.40 / relevance 0.30 / recency 0.20 / completeness 0.10.

## Dashboard — `streamlit run dashboard.py`

- **Sidebar filters**: full-text search, source type, category, minimum quality,
  date range — all panels react live.
- **Panels**: distribution by source, items by category, trending topics
  (term/bigram frequency), quality breakdown (histogram + avg by source), and a
  "what's new" weekly timeline.
- **Results table**: sortable, clickable source links, **CSV export**.

## Optional API keys — `.env`

Copy `.env.example` to `.env` and fill in any you have. All are optional:

- `GITHUB_TOKEN` — raises GitHub limit from 60 → 5000 req/hr.
- `YOUTUBE_API_KEY` — enables the official YouTube Data API path.
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` — for a future OAuth path that
  would restore upvote/comment metrics.

## Project layout

```
config.yaml         # sources, categories, scoring weights  <- edit this
collect.py          # CLI: collect + score + store
dashboard.py        # Streamlit dashboard
db.py               # SQLite schema, FTS5 search, upsert/dedupe
scoring.py          # categorize + relevance + quality scoring
collectors/         # one module per source (github, reddit, youtube, newsletters)
tracker.db          # created on first run
```

## Notes / limitations

- No-key endpoints are rate-limited and best-effort; collectors retry and skip
  gracefully on failure.
- GitHub "trending" is approximated (no official API).
- Reddit RSS and newsletter items have no engagement metric by design.
- The trending-topics stopword list lives at the top of `dashboard.py` if you
  want to filter additional noise words.
```
