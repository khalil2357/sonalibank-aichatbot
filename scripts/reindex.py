#!/usr/bin/env python
"""Run an indexing job from the command line (same code path as the admin dashboard).

Usage: python scripts/reindex.py [full|incremental]
A full job builds a new Qdrant collection from approved documents and switches the alias atomically.
"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))
from app.db.session import init_engine  # noqa: E402
from app.services.indexing_service import run_job  # noqa: E402


async def main(kind: str) -> int:
    init_engine()
    job = await run_job(kind)
    print(f"{kind} index job {job.status}: {job.chunks_indexed} chunks" + (f" - {job.error}" if job.error else ""))
    return 0 if job.status == "succeeded" else 1


if __name__ == "__main__":
    k = sys.argv[1] if len(sys.argv) > 1 else "incremental"
    if k not in ("full", "incremental"):
        sys.exit("usage: reindex.py [full|incremental]")
    sys.exit(asyncio.run(main(k)))
