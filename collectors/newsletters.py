"""Newsletter / blog collector — RSS via feedparser, no key required.

Reads each configured feed and normalizes recent entries. Feeds carry no
engagement metric, so `engagement` is 0; these items rank on relevance,
recency, and completeness instead.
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


def _entry_published(entry: Any) -> Optional[str]:
    for key in ("published_parsed", "updated_parsed"):
        tm = entry.get(key)
        if tm:
            return datetime.fromtimestamp(timegm(tm), tz=timezone.utc).isoformat()
    return None


def collect(config: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
    cfg = (config.get("sources") or {}).get("newsletters") or {}
    feeds = cfg.get("feeds") or []

    items: List[Dict[str, Any]] = []
    for feed in feeds:
        name = feed.get("name") or feed.get("url")
        url = feed.get("url")
        if not url:
            continue
        print(f"   [newsletter] {name}")
        try:
            parsed = feedparser.parse(url)
        except Exception as exc:
            print(f"      ! failed to parse {url}: {exc}")
            continue
        if parsed.bozo and not parsed.entries:
            print(f"      ! no entries from {url} ({getattr(parsed, 'bozo_exception', '')})")
            continue
        for entry in parsed.entries[:limit]:
            summary = _strip_html(entry.get("summary") or entry.get("description"))
            link = entry.get("link") or ""
            items.append({
                "source_type": "newsletter",
                "source_name": name,
                "external_id": entry.get("id") or link or entry.get("title", ""),
                "title": entry.get("title") or "",
                "description": summary,
                "url": link,
                "author": entry.get("author") or name,
                "published_at": _entry_published(entry),
                "engagement": 0.0,
                "engagement_raw": {"feed": name},
                "raw_json": {
                    "title": entry.get("title"),
                    "link": link,
                    "author": entry.get("author"),
                    "published": entry.get("published"),
                },
            })
    print(f"   [newsletter] collected {len(items)} articles")
    return items
