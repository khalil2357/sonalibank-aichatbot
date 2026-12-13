"""Document management and verification workflow (FR-ADM-02..04, FR-ADM-07, FR-KB)."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import get_settings
from ...core.errors import AppError
from ...db.models import Chunk, Document, DocumentVersion, KnowledgeRecord, SourceType, Status
from ...db.session import get_db
from ...schemas.api import DocumentOut, DocumentUpdate, Page, RejectAction, ReviewAction, VersionOut
from ...services import knowledge_service as ks
from ...services.audit import audit
from ...services.indexing_service import run_job
from ...services.ingest_service import ingest_bytes, store_upload
from ..deps import AdminContext, knowledge_admin, viewer

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


async def doc_out(db: AsyncSession, d: Document, detail: bool = False) -> DocumentOut:
    o = DocumentOut(id=str(d.id), category=d.category.value, title=d.title, description=d.description,
                    source_url=d.source_url, source_type=d.source_type.value, language=d.language.value,
                    status=d.status.value, current_version=d.current_version, approved_version=d.approved_version,
                    has_pending_version=d.status == Status.approved and d.current_version != d.approved_version,
                    publication_date=d.publication_date, collected_at=d.collected_at,
                    last_verified_at=d.last_verified_at, verified_by=str(d.verified_by) if d.verified_by else None,
                    rejection_reason=d.rejection_reason, flags=d.flags or {})
    if detail:
        o.extraction_status = (await db.execute(select(DocumentVersion.extraction_status).where(
            DocumentVersion.document_id == d.id, DocumentVersion.version == d.current_version))).scalar_one().value
        o.chunk_count = (await db.execute(select(func.count()).select_from(Chunk).where(
            Chunk.document_id == d.id, Chunk.indexed))).scalar_one()
        o.record_count = (await db.execute(select(func.count()).select_from(KnowledgeRecord).where(
            KnowledgeRecord.document_id == d.id))).scalar_one()
    return o


@router.get("", response_model=Page[DocumentOut])
async def list_documents(status: str | None = Query(None, pattern="^(pending|approved|rejected|archived|review)$"),
                         category: str | None = Query(None, max_length=16), q: str | None = Query(None, max_length=200),
                         flagged: bool | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                         _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    stmt = select(Document)
    if status == "review":  # verification queue: new documents + new versions of approved documents
        stmt = stmt.where(or_(Document.status == Status.pending,
                              (Document.status == Status.approved) & (Document.current_version != Document.approved_version)))
    elif status:
        stmt = stmt.where(Document.status == Status(status))
    if category:
        stmt = stmt.where(Document.category == category)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Document.title).like(like), func.lower(Document.source_url).like(like)))
    if flagged:
        stmt = stmt.where(Document.flags != {})
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    docs = (await db.execute(stmt.order_by(Document.updated_at.desc()).offset((page - 1) * page_size)
                             .limit(page_size))).scalars().all()
    return Page(items=[await doc_out(db, d) for d in docs], total=total, page=page, page_size=page_size)


@router.get("/{doc_id}", response_model=DocumentOut)
async def get_document(doc_id: uuid.UUID, _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return await doc_out(db, await ks.get_document(db, doc_id), detail=True)


@router.get("/{doc_id}/versions", response_model=list[VersionOut])
async def versions(doc_id: uuid.UUID, _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    await ks.get_document(db, doc_id)
    vs = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc_id)
                           .order_by(DocumentVersion.version.desc()))).scalars().all()
    return [VersionOut(version=v.version, content_hash=v.content_hash, raw_path=v.raw_path,
                       extraction_status=v.extraction_status.value, extraction_error=v.extraction_error,
                       created_at=v.created_at, char_count=len(v.extracted_text)) for v in vs]


@router.get("/{doc_id}/versions/{version}", response_model=VersionOut)
async def version_text(doc_id: uuid.UUID, version: int, _: AdminContext = Depends(viewer),
                       db: AsyncSession = Depends(get_db)):
    v = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc_id,
                                                        DocumentVersion.version == version))).scalar_one_or_none()
    if not v:
        raise AppError(404, "not_found", "Version not found")
    return VersionOut(version=v.version, content_hash=v.content_hash, raw_path=v.raw_path,
                      extraction_status=v.extraction_status.value, extraction_error=v.extraction_error,
                      created_at=v.created_at, char_count=len(v.extracted_text), text=v.extracted_text)


@router.get("/{doc_id}/versions/{version}/raw")
async def version_raw(doc_id: uuid.UUID, version: int, _: AdminContext = Depends(viewer),
                      db: AsyncSession = Depends(get_db)):
    """Original collected file, served as an attachment (never rendered inline from our origin)."""
    v = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc_id,
                                                        DocumentVersion.version == version))).scalar_one_or_none()
    if not v or not v.raw_path:
        raise AppError(404, "not_found", "Raw file not available")
    base = get_settings().data_dir.resolve()
    p = (base / v.raw_path).resolve()
    if base not in p.parents or not p.is_file():
        raise AppError(404, "not_found", "Raw file not available")
    pdf = p.suffix == ".pdf"
    return Response(p.read_bytes(), media_type="application/pdf" if pdf else "text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{doc_id}-v{version}{p.suffix if pdf else ".html.txt"}"',
                             "Content-Security-Policy": "sandbox; default-src 'none'"})


def _schedule_index(bg: BackgroundTasks, doc_id: uuid.UUID):
    bg.add_task(run_job, "document", str(doc_id))


@router.post("/{doc_id}/approve", response_model=DocumentOut)
async def approve(doc_id: uuid.UUID, body: ReviewAction, bg: BackgroundTasks,
                  ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    d = await ks.approve(db, doc_id, ctx.user, ctx.ip, body.note)
    await db.commit()
    _schedule_index(bg, doc_id)
    return await doc_out(db, d)


@router.post("/{doc_id}/reject", response_model=DocumentOut)
async def reject(doc_id: uuid.UUID, body: RejectAction, bg: BackgroundTasks,
                 ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    d, was_live = await ks.reject(db, doc_id, ctx.user, ctx.ip, body.reason)
    await db.commit()
    if was_live:
        _schedule_index(bg, doc_id)  # removes chunks from the index
    return await doc_out(db, d)


@router.post("/{doc_id}/archive", response_model=DocumentOut)
async def archive(doc_id: uuid.UUID, body: ReviewAction, bg: BackgroundTasks,
                  ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    d = await ks.archive(db, doc_id, ctx.user, ctx.ip, body.note)
    await db.commit()
    _schedule_index(bg, doc_id)
    return await doc_out(db, d)


@router.post("/{doc_id}/reextract", response_model=DocumentOut)
async def reextract(doc_id: uuid.UUID, ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    """Re-run extraction on the stored original; a changed result becomes a new version awaiting review."""
    d, _ = await ks.reextract(db, doc_id, ctx.user, ctx.ip)
    await db.commit()
    return await doc_out(db, d)


@router.post("/{doc_id}/restore", response_model=DocumentOut)
async def restore(doc_id: uuid.UUID, ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    d = await ks.restore(db, doc_id, ctx.user, ctx.ip)
    await db.commit()
    return await doc_out(db, d)


@router.patch("/{doc_id}", response_model=DocumentOut)
async def update(doc_id: uuid.UUID, body: DocumentUpdate, bg: BackgroundTasks,
                 ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    d = await ks.update_document(db, doc_id, ctx.user, ctx.ip, **body.model_dump(exclude_unset=True))
    await db.commit()
    if d.status == Status.approved and d.current_version == d.approved_version:
        _schedule_index(bg, doc_id)  # metadata (title/category) is part of the index payload
    return await doc_out(db, d)


@router.post("/upload", response_model=DocumentOut, status_code=201)
async def upload(file: UploadFile = File(...), category: str = Form(..., pattern="^(deposit|loan|service|branch|atm|faq|policy|general)$"),
                 title: str = Form(..., min_length=3, max_length=300),
                 source_url: str | None = Form(None, max_length=2000),
                 source_type: str = Form("manual_upload", pattern="^(manual_upload|circular|public_document|faq|pdf)$"),
                 publication_date: date | None = Form(None),
                 ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise AppError(413, "payload_too_large", f"File exceeds {s.max_upload_mb} MB")
    if not data.startswith(b"%PDF-"):  # validate by signature, not by name or declared type
        raise AppError(415, "unsupported_media_type", "Only PDF files are accepted")
    if source_url:
        from urllib.parse import urlparse
        u = urlparse(source_url)
        if u.scheme != "https" or u.netloc.lower() not in s.collector_allowed_hosts:
            raise AppError(422, "validation_error", "source_url must be an HTTPS URL on an official bank host")
    rel = store_upload(data, file.filename or "upload.pdf")
    res = await ingest_bytes(db, data=data, kind="pdf", raw_path=rel, source_url=source_url,
                             source_type=SourceType(source_type), title=title, category=category,
                             publication_date=publication_date)
    await audit(db, ctx.user, "document.upload", "document", res.document_id,
                {"title": title, "bytes": len(data), "duplicate": res.duplicate, "version": res.version}, ctx.ip)
    await db.commit()
    return await doc_out(db, await ks.get_document(db, uuid.UUID(res.document_id)), detail=True)
