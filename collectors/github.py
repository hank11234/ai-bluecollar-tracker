"""GitHub collector — public Search API, no key required.

There is no official "trending" endpoint, so we approximate it: keyword
search sorted by stars, filtered to repos pushed within a recent window
(config: sources.github.pushed_within_days). An optional GITHUB_TOKEN raises
the rate limit from 60 to 5000 requests/hour.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from .base import get_json, make_session, normalize

SEARCH_URL = "https://api.github.com/search/repositories"


def collect(config: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
    cfg = (config.get("sources") or {}).get("github") or {}
    queries = cfg.get("queries") or []
    pushed_days = int(cfg.get("pushed_within_days", 365))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=pushed_days)).strftime("%Y-%m-%d")

    session = make_session()
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    items: List[Dict[str, Any]] = []
    for query in queries:
        q = f"{query} pushed:>{cutoff}"
        print(f"   [github] searching: {query!r}")
        data = get_json(
            session, SEARCH_URL,
            params={"q": q, "sort": "stars", "order": "desc", "per_page": limit},
            headers=headers,
        )
        if not data or "items" not in data:
            continue
        for repo in data["items"]:
            stars = repo.get("stargazers_count", 0) or 0
            items.append(normalize(
                source_type="github",
                source_name=query,
                external_id=str(repo.get("id")),
                title=repo.get("full_name") or repo.get("name") or "",
                description=repo.get("description") or "",
                url=repo.get("html_url") or "",
                author=(repo.get("owner") or {}).get("login") or "",
                published_at=repo.get("pushed_at") or repo.get("created_at"),
                engagement=stars,
                engagement_raw={
                    "stars": stars,
                    "forks": repo.get("forks_count", 0),
                    "open_issues": repo.get("open_issues_count", 0),
                    "language": repo.get("language"),
                    "topics": repo.get("topics", []),
                },
                raw_json=repo,
            ))
    print(f"   [github] collected {len(items)} repos")
    return items
