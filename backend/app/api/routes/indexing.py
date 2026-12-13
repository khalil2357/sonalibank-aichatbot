"""Indexing management (FR-ADM-09, FR-IDX-04)."""
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cache import get_index_version
from ...core.errors import AppError
from ...db.models import Chunk, IndexJob
from ...db.session import get_db
from ...schemas.api import IndexRunIn
from ...services.audit import audit
from ...services.indexing_service import run_job
from ..deps import AdminContext, knowledge_admin, viewer

router = APIRouter(prefix="/api/v1/indexing", tags=["indexing"])


@router.post("/run", status_code=202)
async def start(body: IndexRunIn, bg: BackgroundTasks, ctx: AdminContext = Depends(knowledge_admin),
                db: AsyncSession = Depends(get_db)):
    if (await db.execute(select(func.count()).select_from(IndexJob).where(IndexJob.status.in_(["queued", "running"])))).scalar_one():
        raise AppError(409, "conflict", "An indexing job is already queued or running")
    job = IndexJob(kind=body.kind, status="queued")
    db.add(job)
    await db.flush()
    await audit(db, ctx.user, "indexing.run", "index_job", job.id, {"kind": body.kind}, ctx.ip)
    await db.commit()
    bg.add_task(run_job, body.kind, None, job.id)
    return {"job_id": str(job.id), "status": "queued"}


@router.get("/jobs")
async def jobs(_: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(IndexJob).order_by(IndexJob.created_at.desc()).limit(50))).scalars()
    return [{"id": str(j.id), "kind": j.kind, "status": j.status, "created_at": j.created_at,
             "started_at": j.started_at, "finished_at": j.finished_at, "chunks_indexed": j.chunks_indexed,
             "collection": j.collection_name, "error": j.error} for j in rows]


@router.get("/status")
async def status(request: Request, _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    store = request.app.state.services.store
    return {"collection": await store.current_collection(), "vector_points": await store.count(),
            "indexed_chunks": (await db.execute(select(func.count()).select_from(Chunk).where(Chunk.indexed))).scalar_one(),
            "index_version": await get_index_version(),
            "embedding_model": request.app.state.services.settings.embedding_model}
