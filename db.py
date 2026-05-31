"""SQLite storage for the tracker.

One unified `items` table holds rows from every source, plus an FTS5
virtual table (`items_fts`) kept in sync by triggers to power search.

Dedupe key is (source_type, external_id): re-running a collector UPSERTs,
so engagement metrics refresh in place rather than creating duplicates.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type     TEXT NOT NULL,
    source_name     TEXT,
    external_id     TEXT NOT NULL,
    title           TEXT,
    description     TEXT,
    url             TEXT,
    author          TEXT,
    published_at    TEXT,
    collected_at    TEXT,
    engagement      REAL DEFAULT 0,
    engagement_raw  TEXT,
    category        TEXT,
    tags            TEXT,
    relevance_score REAL DEFAULT 0,
    quality_score   REAL DEFAULT 0,
    raw_json        TEXT,
    UNIQUE(source_type, external_id)
);

CREATE INDEX IF NOT EXISTS idx_items_source   ON items(source_type);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_pub      ON items(published_at);

-- Full-text search over the human-readable columns.
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    title, description, author, source_name,
    content='items', content_rowid='id'
);

-- Keep the FTS index in sync with the base table.
CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
    INSERT INTO items_fts(rowid, title, description, author, source_name)
    VALUES (new.id, new.title, new.description, new.author, new.source_name);
END;
CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, description, author, source_name)
    VALUES ('delete', old.id, old.title, old.description, old.author, old.source_name);
END;
CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, description, author, source_name)
    VALUES ('delete', old.id, old.title, old.description, old.author, old.source_name);
    INSERT INTO items_fts(rowid, title, description, author, source_name)
    VALUES (new.id, new.title, new.description, new.author, new.source_name);
END;
"""


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def upsert_item(conn: sqlite3.Connection, item: Dict[str, Any]) -> None:
    """Insert or refresh a single normalized item dict.

    JSON-encodes list/dict fields (tags, engagement_raw, raw_json).
    On conflict (same source_type+external_id) updates the mutable fields.
    """
    row = dict(item)
    row.setdefault("collected_at", utcnow_iso())
    for k in ("tags", "engagement_raw", "raw_json"):
        if k in row and not isinstance(row[k], str):
            row[k] = json.dumps(row[k], default=str)

    cols = [
        "source_type", "source_name", "external_id", "title", "description",
        "url", "author", "published_at", "collected_at", "engagement",
        "engagement_raw", "category", "tags", "relevance_score",
        "quality_score", "raw_json",
    ]
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(
        f"{c}=excluded.{c}" for c in cols
        if c not in ("source_type", "external_id")
    )
    sql = (
        f"INSERT INTO items ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(source_type, external_id) DO UPDATE SET {updates}"
    )
    conn.execute(sql, [row.get(c) for c in cols])


def upsert_many(conn: sqlite3.Connection, items: Iterable[Dict[str, Any]]) -> int:
    n = 0
    for it in items:
        upsert_item(conn, it)
        n += 1
    conn.commit()
    return n


def source_counts(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT source_type, COUNT(*) AS n, AVG(quality_score) AS avg_q "
        "FROM items GROUP BY source_type ORDER BY n DESC"
    ).fetchall()


def search_ids(conn: sqlite3.Connection, query: str) -> List[int]:
    """Return item ids matching an FTS query, ranked by relevance."""
    rows = conn.execute(
        "SELECT rowid FROM items_fts WHERE items_fts MATCH ? ORDER BY rank",
        (query,),
    ).fetchall()
    return [r["rowid"] for r in rows]
