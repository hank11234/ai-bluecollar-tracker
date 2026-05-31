"""YouTube collector — yt-dlp metadata extraction, no API key required.

Uses the `ytsearchN:<query>` extractor to fetch the top N results per query
with view counts, upload date, channel, and URL. If YOUTUBE_API_KEY is set we
could switch to the official Data API, but the yt-dlp path needs no key and is
the default.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .base import normalize

try:
    from yt_dlp import YoutubeDL
    _HAS_YTDLP = True
except ImportError:  # pragma: no cover
    _HAS_YTDLP = False


def _parse_upload_date(value: Optional[str]) -> Optional[str]:
    # yt-dlp gives YYYYMMDD
    if not value or len(str(value)) != 8:
        return None
    try:
        dt = datetime.strptime(str(value), "%Y%m%d").replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return None


def collect(config: Dict[str, Any], limit: int) -> List[Dict[str, Any]]:
    if not _HAS_YTDLP:
        print("   [youtube] yt-dlp not installed — skipping "
              "(pip install yt-dlp)")
        return []

    cfg = (config.get("sources") or {}).get("youtube") or {}
    queries = cfg.get("queries") or []

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": True,   # fast: metadata only, no per-video page fetch
        "default_search": "ytsearch",
        "noprogress": True,
    }

    items: List[Dict[str, Any]] = []
    with YoutubeDL(ydl_opts) as ydl:
        for query in queries:
            print(f"   [youtube] searching: {query!r}")
            try:
                info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
            except Exception as exc:  # yt-dlp raises a variety of errors
                print(f"      ! yt-dlp failed for {query!r}: {exc}")
                continue
            for entry in (info or {}).get("entries", []) or []:
                if not entry:
                    continue
                views = entry.get("view_count") or 0
                vid = entry.get("id") or ""
                url = entry.get("url") or (
                    f"https://www.youtube.com/watch?v={vid}" if vid else ""
                )
                items.append(normalize(
                    source_type="youtube",
                    source_name=query,
                    external_id=vid,
                    title=entry.get("title") or "",
                    description=entry.get("description") or "",
                    url=url,
                    author=entry.get("uploader") or entry.get("channel") or "",
                    published_at=_parse_upload_date(entry.get("upload_date")),
                    engagement=views,
                    engagement_raw={
                        "views": views,
                        "duration_s": entry.get("duration"),
                        "channel": entry.get("channel"),
                        "channel_url": entry.get("channel_url"),
                    },
                    raw_json={k: entry.get(k) for k in (
                        "id", "title", "uploader", "channel",
                        "view_count", "duration", "upload_date",
                    )},
                ))
    print(f"   [youtube] collected {len(items)} videos")
    return items
