"""Shared collector helpers: an HTTP session and item normalization.

Each source module exposes `collect(config, limit) -> List[dict]` returning
normalized item dicts. Scoring (category/quality) is applied centrally in
collect.py, so collectors only need to produce the raw normalized fields.
"""
from __future__ import annotations

import time
from typing import Any, Dict, Optional

import requests

USER_AGENT = (
    "ai-bluecollar-tracker/0.1 (research tool; contact: local user) "
    "python-requests"
)


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return s


def get_json(
    session: requests.Session,
    url: str,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    retries: int = 2,
    timeout: int = 20,
) -> Optional[Any]:
    """GET with light retry/backoff. Returns parsed JSON or None on failure."""
    for attempt in range(retries + 1):
        try:
            resp = session.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code == 429:  # rate limited — back off
                wait = int(resp.headers.get("Retry-After", 5))
                time.sleep(min(wait, 30))
                continue
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries:
                print(f"      ! request failed for {url}: {exc}")
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def normalize(
    source_type: str,
    source_name: str,
    external_id: str,
    title: str,
    description: str,
    url: str,
    author: str,
    published_at: Optional[str],
    engagement: float,
    engagement_raw: Dict[str, Any],
    raw_json: Any,
) -> Dict[str, Any]:
    """Build a normalized item dict with the canonical field set."""
    return {
        "source_type": source_type,
        "source_name": source_name,
        "external_id": str(external_id),
        "title": (title or "").strip(),
        "description": (description or "").strip(),
        "url": url or "",
        "author": (author or "").strip(),
        "published_at": published_at,
        "engagement": float(engagement or 0),
        "engagement_raw": engagement_raw or {},
        "raw_json": raw_json,
    }
