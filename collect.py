"""CLI entry point: collect from sources, score, and store.

Usage:
    python collect.py                       # all sources, default limit
    python collect.py --sources reddit,github
    python collect.py --limit 10
    python collect.py --stats               # just print DB stats, no collection

Each source runs in isolation: if one fails, the others still complete.
Designed so a scheduler can call it unchanged.
"""
from __future__ import annotations

import argparse
import sys
import traceback
from typing import Any, Dict, List

from dotenv import load_dotenv

import db
from scoring import load_config, score_item
from collectors import github, reddit, youtube, newsletters

COLLECTORS = {
    "github": github.collect,
    "reddit": reddit.collect,
    "youtube": youtube.collect,
    "newsletters": newsletters.collect,
}


def print_stats(conn) -> None:
    rows = db.source_counts(conn)
    total = sum(r["n"] for r in rows)
    print("\n=== Database stats ===")
    print(f"  total items: {total}")
    for r in rows:
        avg_q = r["avg_q"] or 0
        print(f"  {r['source_type']:<12} {r['n']:>5} items   avg quality {avg_q:5.1f}")
    cats = conn.execute(
        "SELECT category, COUNT(*) n FROM items GROUP BY category ORDER BY n DESC"
    ).fetchall()
    print("  categories:")
    for c in cats:
        print(f"    {c['category']:<36} {c['n']:>4}")


def run(sources: List[str], limit: int) -> None:
    load_dotenv()
    config = load_config()
    conn = db.connect()
    db.init_db(conn)

    grand_total = 0
    for name in sources:
        fn = COLLECTORS[name]
        print(f"\n>>> Collecting from {name} ...")
        try:
            items = fn(config, limit)
        except Exception:
            print(f"   ! {name} collector crashed; skipping:")
            traceback.print_exc()
            continue
        for it in items:
            score_item(it, config)
        saved = db.upsert_many(conn, items)
        grand_total += saved
        print(f"   -> stored/updated {saved} items from {name}")

    print(f"\nDone. Stored/updated {grand_total} items total.")
    print_stats(conn)
    conn.close()


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Collect AI-in-blue-collar signals.")
    parser.add_argument(
        "--sources",
        help="comma-separated subset of: " + ", ".join(COLLECTORS),
        default=",".join(COLLECTORS),
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="items per query/source (default: config.default_limit)")
    parser.add_argument("--stats", action="store_true",
                        help="print DB stats only; do not collect")
    args = parser.parse_args(argv)

    if args.stats:
        conn = db.connect()
        db.init_db(conn)
        print_stats(conn)
        conn.close()
        return 0

    requested = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = [s for s in requested if s not in COLLECTORS]
    if unknown:
        parser.error(f"unknown source(s): {', '.join(unknown)}")

    limit = args.limit
    if limit is None:
        limit = int(load_config().get("default_limit", 25))

    run(requested, limit)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
