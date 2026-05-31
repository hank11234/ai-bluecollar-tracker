"""Categorization + relevance + quality scoring.

All thresholds/keywords come from config.yaml so the user can tune behavior
without touching code. Engagement is normalized *within a source type*
(via a log scale + reference point) so a 500-star repo and a 50k-view video
land on comparable footing.
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import yaml

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")


def load_config(path: str = _CONFIG_PATH) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# Reference engagement values per source: roughly "this is a strong item".
# Used as the point that maps to ~1.0 on the normalized engagement scale.
_ENGAGEMENT_REFERENCE = {
    "github": 2000.0,    # stars
    "reddit": 1000.0,    # upvotes
    "youtube": 100000.0,  # views
    "newsletter": 1.0,   # feeds carry no engagement; handled specially
}


def _text_of(item: Dict[str, Any]) -> str:
    return f"{item.get('title') or ''} {item.get('description') or ''}".lower()


def categorize(item: Dict[str, Any], config: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Return (primary_category, [other_matching_categories])."""
    text = _text_of(item)
    scores: List[Tuple[str, int]] = []
    for category, keywords in (config.get("categories") or {}).items():
        hits = sum(1 for kw in keywords if kw.lower() in text)
        if hits:
            scores.append((category, hits))
    if not scores:
        return "General", []
    scores.sort(key=lambda x: x[1], reverse=True)
    primary = scores[0][0]
    tags = [c for c, _ in scores[1:]]
    return primary, tags


def relevance(item: Dict[str, Any], config: Dict[str, Any]) -> float:
    """0..1 — does this item sit at the AI x blue-collar intersection?

    Rewards having BOTH an AI term and a blue-collar term; partial credit
    for only one side.
    """
    text = _text_of(item)
    rk = config.get("relevance_keywords") or {}
    ai_terms = rk.get("ai_terms") or []
    bc_terms = rk.get("bluecollar_terms") or []

    ai_hits = sum(1 for kw in ai_terms if kw.lower() in text)
    bc_hits = sum(1 for kw in bc_terms if kw.lower() in text)

    ai_side = min(ai_hits / 2.0, 1.0)   # saturates at 2 hits
    bc_side = min(bc_hits / 2.0, 1.0)

    if ai_hits and bc_hits:
        return round(0.6 + 0.4 * (ai_side + bc_side) / 2.0, 4)
    if ai_hits or bc_hits:
        return round(0.3 * max(ai_side, bc_side), 4)
    return 0.0


def _normalized_engagement(source_type: str, engagement: float) -> float:
    """Log-scaled engagement mapped to 0..1 using a per-source reference."""
    ref = _ENGAGEMENT_REFERENCE.get(source_type, 1000.0)
    if engagement <= 0:
        return 0.0
    return min(math.log1p(engagement) / math.log1p(ref), 1.0)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _recency(published_at: Optional[str], halflife_days: float) -> float:
    dt = _parse_dt(published_at)
    if dt is None or halflife_days <= 0:
        return 0.5  # neutral when unknown
    age_days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0
    if age_days < 0:
        age_days = 0.0
    return 0.5 ** (age_days / halflife_days)


def _completeness(item: Dict[str, Any]) -> float:
    score = 0.0
    if (item.get("title") or "").strip():
        score += 0.3
    desc = (item.get("description") or "").strip()
    if len(desc) > 40:
        score += 0.4
    elif desc:
        score += 0.2
    if (item.get("author") or "").strip():
        score += 0.15
    if (item.get("url") or "").strip():
        score += 0.15
    return min(score, 1.0)


def score_item(item: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich an item in place with category, tags, relevance_score, quality_score."""
    primary, tags = categorize(item, config)
    item["category"] = primary
    item["tags"] = tags

    rel = relevance(item, config)
    item["relevance_score"] = rel

    weights = (config.get("scoring") or {}).get("weights") or {}
    w_eng = float(weights.get("engagement", 0.4))
    w_rel = float(weights.get("relevance", 0.3))
    w_rec = float(weights.get("recency", 0.2))
    w_comp = float(weights.get("completeness", 0.1))
    halflife = float((config.get("scoring") or {}).get("recency_halflife_days", 45))

    eng = _normalized_engagement(item.get("source_type", ""), float(item.get("engagement") or 0))
    rec = _recency(item.get("published_at"), halflife)
    comp = _completeness(item)

    quality = 100.0 * (w_eng * eng + w_rel * rel + w_rec * rec + w_comp * comp)
    item["quality_score"] = round(quality, 2)
    return item
