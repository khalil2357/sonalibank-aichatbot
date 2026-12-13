"""Collection runs (FR-ADM-06): start a robots-aware crawl, view history and events."""
import asyncio
import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import get_settings
from ...core.errors import AppError
from ...db.models import CollectionEvent, CollectionRun, Source
from ...db.session import get_db, session_factory
from ...pipeline.collector import Collector
from ...schemas.api import CollectionRunIn
from ...services.audit import audit
from ...services.ingest_service import record_run_and_ingest
from ..deps import AdminContext, knowledge_admin, viewer

router = APIRouter(prefix="/api/v1/collections", tags=["collections"])
_running = asyncio.Lock()


async def _seeds(db: AsyncSession) -> list[str]:
    s = get_settings()
    seeds = json.loads((s.data_dir / "metadata" / "seed_urls.json").read_text())["seeds"]
    extra = (await db.execute(select(Source.url).where(Source.enabled))).scalars().all()
    disabled = set((await db.execute(select(Source.url).where(Source.enabled.is_(False)))).scalars().all())
    return [u for u in dict.fromkeys([*seeds, *extra]) if u not in disabled]


async def _run(run_id: uuid.UUID, seeds: list[str], max_pages: int, full: bool):
    s = get_settings()
    async with _running:
        started = datetime.now(UTC).isoformat()
        c = Collector(s.data_dir, s.collector_allowed_hosts, s.collector_delay_seconds, max_pages, s.collector_max_depth)
        try:
            items = await asyncio.to_thread(c.crawl, seeds, not full)
            await asyncio.to_thread(c.save, str(run_id), started)
            await record_run_and_ingest(str(run_id), started, c.events, items, trigger="admin")
        except Exception as e:
            async with session_factory()() as db:
                run = await db.get(CollectionRun, run_id)
                if run:
                    run.status, run.error, run.finished_at = "failed", f"{type(e).__name__}", datetime.now(UTC)
                    await db.commit()


@router.post("/run", status_code=202)
async def start(body: CollectionRunIn, bg: BackgroundTasks, ctx: AdminContext = Depends(knowledge_admin),
                db: AsyncSession = Depends(get_db)):
    if _running.locked():
        raise AppError(409, "conflict", "A collection run is already in progress")
    run_id = uuid.uuid4()
    db.add(CollectionRun(id=run_id, trigger="admin", status="running"))
    await audit(db, ctx.user, "collection.run", "collection_run", run_id, body.model_dump(), ctx.ip)
    await db.commit()
    bg.add_task(_run, run_id, await _seeds(db), body.max_pages, body.full)
    return {"run_id": str(run_id), "status": "running"}


@router.get("")
async def runs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    total = (await db.execute(select(func.count()).select_from(CollectionRun))).scalar_one()
    rows = (await db.execute(select(CollectionRun).order_by(CollectionRun.started_at.desc())
                             .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{c: getattr(r, c) for c in ("trigger", "status", "started_at", "finished_at", "pages_fetched",
                                                  "documents_new", "documents_changed", "documents_unchanged",
                                                  "failures", "error")} | {"id": str(r.id)} for r in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/{run_id}/events")
async def events(run_id: uuid.UUID, outcome: str | None = Query(None, max_length=24), page: int = Query(1, ge=1),
                 page_size: int = Query(50, ge=1, le=100), _: AdminContext = Depends(viewer),
                 db: AsyncSession = Depends(get_db)):
    stmt = select(CollectionEvent).where(CollectionEvent.run_id == run_id)
    if outcome:
        stmt = stmt.where(CollectionEvent.outcome == outcome)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(CollectionEvent.id).offset((page - 1) * page_size).limit(page_size))).scalars()
    return {"items": [{"url": e.url, "outcome": e.outcome, "http_status": e.http_status, "reason": e.reason, "at": e.at}
                      for e in rows], "total": total, "page": page, "page_size": page_size}
