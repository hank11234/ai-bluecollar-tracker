"""Reddit collector — public RSS feeds, no auth required.

Reddit now blocks unauthenticated requests to the `.json` listing endpoints
(HTTP 403 "Blocked") from most non-browser clients, but the RSS feeds at
`/r/<sub>/top/.rss?t=<timeframe>` are still served publicly. RSS does not
carry upvote counts, so Reddit items have engagement=0 and rank on relevance,
recency, and completeness (same as newsletter items).

If you add Reddit app credentials (REDDIT_CLIENT_ID/SECRET in .env), a future
OAuth path could restore upvote/comment metrics — the .env hooks are ready.
"""
from __future__ import annotations

import re
from calendar import timegm
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import feedparser

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: Optional[str]) -> str:
    if not text:
        return ""
    return _TAG_RE.sub("", text).strip()


def _published(entry: Any) -> Optional[str]:
    for key in ("published_parsed", "updated_parsed"):
        tm = entry.get(key)
        if tm:
            return datetime.fromtimestamp(timegm(tm), tz=timezone.utc).isoformat()
    return None


def collect(config: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
    cfg = (config.get("sources") or {}).get("reddit") or {}
    subreddits = cfg.get("subreddits") or []
    timeframe = cfg.get("timeframe", "month")

    items: List[Dict[str, Any]] = []
    for sub in subreddits:
        url = f"https://www.reddit.com/r/{sub}/top/.rss?t={timeframe}"
        print(f"   [reddit] r/{sub} (top/{timeframe})")
        try:
            parsed = feedparser.parse(url)
        except Exception as exc:
            print(f"      ! failed to parse r/{sub}: {exc}")
            continue
        if not parsed.entries:
            status = getattr(parsed, "status", "?")
            print(f"      ! no entries from r/{sub} (status {status})")
            continue
        for entry in parsed.entries[:limit]:
            link = entry.get("link") or ""
            author = entry.get("author") or ""  # form: /u/username
            desc = _strip_html(
                (entry.get("content") or [{}])[0].get("value")
                if entry.get("content") else entry.get("summary")
            )
            items.append({
                "source_type": "reddit",
                "source_name": f"r/{sub}",
                "external_id": entry.get("id") or link,
                "title": entry.get("title") or "",
                "description": desc,
                "url": link,
                "author": author.lstrip("/").replace("u/", "") if author else "",
                "published_at": _published(entry),
                "engagement": 0.0,  # RSS carries no upvote count
                "engagement_raw": {"subreddit": sub, "note": "RSS: no vote data"},
                "raw_json": {
                    "id": entry.get("id"),
                    "title": entry.get("title"),
                    "link": link,
                    "author": author,
                    "published": entry.get("published"),
                },
            })
    print(f"   [reddit] collected {len(items)} posts")
    return items
