#!/usr/bin/env python
"""Collect public content from the official website (robots-aware, incremental).

Usage: python scripts/collect.py [--max-pages N] [--full] [--no-db]
Writes raw files under data/raw, provenance to data/metadata, and (unless --no-db) records the run and
ingests new/changed documents into PostgreSQL as PENDING for administrator verification.
"""
import argparse
import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.config import get_settings  # noqa: E402
from app.core.logging import setup_logging  # noqa: E402
from app.pipeline.collector import Collector  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-pages", type=int)
    ap.add_argument("--full", action="store_true", help="ignore ETag/Last-Modified")
    ap.add_argument("--no-db", action="store_true")
    ap.add_argument("--no-crawl", action="store_true",
                    help="do not contact the website; re-ingest stored raw files (implies --ingest-all)")
    ap.add_argument("--ingest-all", action="store_true",
                    help="also (re)ingest the latest version of every known source (idempotent by content hash)")
    a = ap.parse_args()
    s = get_settings()
    setup_logging(s.log_level)
    seeds = json.loads((s.data_dir / "metadata" / "seed_urls.json").read_text())["seeds"]
    started = datetime.now(UTC).isoformat()
    run_id = str(uuid.uuid4())
    c = Collector(s.data_dir, s.collector_allowed_hosts, delay=s.collector_delay_seconds,
                  max_pages=a.max_pages or s.collector_max_pages, max_depth=s.collector_max_depth)
    items = [] if a.no_crawl else c.crawl(seeds, incremental=not a.full)
    a.ingest_all = a.ingest_all or a.no_crawl
    summary = c.save(run_id, started)
    print(json.dumps({"run_id": run_id, "items_new_or_changed": len(items), "summary": summary}, indent=2))
    if not a.no_db:
        from app.services.ingest_service import record_run_and_ingest
        if a.ingest_all:
            from app.pipeline.collector import CollectedItem
            have = {i.url for i in items}
            for url, src in c.sources.items():
                v = src["versions"][-1]
                if url not in have:
                    items.append(CollectedItem(url=url, sha256=v["sha256"], raw_path=v["path"],
                                               content_type=src["content_type"], title=src.get("title"),
                                               category_hint=src["category_hint"], is_new=False, is_changed=False,
                                               publication_date=v.get("publication_date"),
                                               collected_at=v["collected_at"]))
        res = asyncio.run(record_run_and_ingest(run_id, started, c.events, items, trigger="cli"))
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
