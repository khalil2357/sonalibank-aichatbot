"""Structured knowledge records: list, JSON import/export (FR-KB-07/08, FR-ADM-02)."""
import json

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.errors import AppError
from ...db.models import Document, KnowledgeRecord, Status
from ...db.session import get_db
from ...schemas.knowledge import FILE_FOR_CATEGORY, record_schema
from ...services import knowledge_service as ks
from ...services.audit import audit
from ..deps import AdminContext, knowledge_admin, viewer

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


@router.get("/records")
async def records(record_type: str | None = Query(None, pattern="^(deposit|loan|service|branch|atm|faq|policy)$"),
                  status: str | None = Query(None, pattern="^(pending|approved|rejected|archived)$"),
                  document_id: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    stmt = select(KnowledgeRecord)
    if record_type:
        stmt = stmt.where(KnowledgeRecord.record_type == record_type)
    if status:
        stmt = stmt.where(KnowledgeRecord.status == Status(status))
    if document_id:
        stmt = stmt.where(KnowledgeRecord.document_id == document_id)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(KnowledgeRecord.created_at).offset((page - 1) * page_size)
                             .limit(page_size))).scalars().all()
    return {"items": [{"id": str(r.id), "document_id": str(r.document_id) if r.document_id else None,
                       "record_type": r.record_type, "status": r.status.value, "version": r.version, "data": r.data}
                      for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/schema/{category}")
async def schema(category: str, _: AdminContext = Depends(viewer)):
    if category not in FILE_FOR_CATEGORY:
        raise AppError(404, "not_found", "Unknown category")
    return record_schema(category)


@router.get("/export")
async def export(category: str = Query(..., pattern="^(deposit|loan|service|branch|atm|faq|policy)$"),
                 ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(KnowledgeRecord, Document).outerjoin(Document, Document.id == KnowledgeRecord.document_id)
                             .where(KnowledgeRecord.record_type == category, KnowledgeRecord.status == Status.approved)
                             )).all()
    await audit(db, ctx.user, "knowledge.export", "category", category, {"records": len(rows)}, ctx.ip)
    await db.commit()
    return {"category": category, "records": [ks._envelope(r, d) for r, d in rows]}


@router.post("/export/files")
async def export_files(ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    counts = await ks.export_structured(db)
    await audit(db, ctx.user, "knowledge.export_files", None, None, counts, ctx.ip)
    await db.commit()
    return counts


@router.post("/import")
async def import_json(file: UploadFile = File(...), ctx: AdminContext = Depends(knowledge_admin),
                      db: AsyncSession = Depends(get_db)):
    raw = await file.read(10 * 1024 * 1024 + 1)
    if len(raw) > 10 * 1024 * 1024:
        raise AppError(413, "payload_too_large", "JSON import is limited to 10 MB")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AppError(422, "validation_error", "File is not valid UTF-8 JSON")
    res = await ks.import_json(db, payload, file.filename or "import.json", ctx.user, ctx.ip)
    await db.commit()
    return res
