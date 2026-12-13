"""Data quality, duplicate and overview reporting (FR-ADM-01, FR-ADM-08, FR-PROC-06)."""
from __future__ import annotations

import difflib
import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (Chunk, CollectionRun, Document, DocumentVersion, Feedback, IndexJob, KnowledgeRecord,
                         Status)


def _norm(t: str) -> str:
    return re.sub(r"\W+", " ", t.lower()).strip()


async def overview(db: AsyncSession, vector_count: int) -> dict:
    by_status = dict((await db.execute(select(Document.status, func.count()).group_by(Document.status))).all())
    by_cat = dict((await db.execute(select(Document.category, func.count()).group_by(Document.category))).all())
    review = (await db.execute(select(func.count()).select_from(Document).where(
        (Document.status == Status.pending) |
        ((Document.status == Status.approved) & (Document.current_version != Document.approved_version))))).scalar_one()
    chunks = (await db.execute(select(func.count()).select_from(Chunk).where(Chunk.indexed))).scalar_one()
    records = dict((await db.execute(select(KnowledgeRecord.record_type, func.count())
                                     .where(KnowledgeRecord.status == Status.approved)
                                     .group_by(KnowledgeRecord.record_type))).all())
    last_run = (await db.execute(select(CollectionRun).order_by(CollectionRun.started_at.desc()).limit(1))).scalar_one_or_none()
    last_job = (await db.execute(select(IndexJob).order_by(IndexJob.created_at.desc()).limit(1))).scalar_one_or_none()
    fb = dict((await db.execute(select(Feedback.rating, func.count()).group_by(Feedback.rating))).all())
    return {
        "documents_by_status": {k.value: v for k, v in by_status.items()},
        "documents_by_category": {k.value: v for k, v in by_cat.items()},
        "verification_queue": review, "indexed_chunks": chunks, "vector_points": vector_count,
        "approved_records": records, "feedback": fb,
        "last_collection": None if not last_run else {
            "id": str(last_run.id), "status": last_run.status, "started_at": last_run.started_at,
            "finished_at": last_run.finished_at, "new": last_run.documents_new,
            "changed": last_run.documents_changed, "failures": last_run.failures},
        "last_index_job": None if not last_job else {
            "id": str(last_job.id), "kind": last_job.kind, "status": last_job.status,
            "finished_at": last_job.finished_at, "chunks_indexed": last_job.chunks_indexed, "error": last_job.error},
    }


async def quality(db: AsyncSession) -> dict:
    rows = (await db.execute(select(Document, DocumentVersion).join(
        DocumentVersion, (DocumentVersion.document_id == Document.id) &
        (DocumentVersion.version == Document.current_version)))).all()
    failed, image_pdfs, short, no_pub, suspects = [], [], [], 0, []
    lang: dict[str, int] = {}
    for d, v in rows:
        lang[d.language.value] = lang.get(d.language.value, 0) + 1
        item = {"id": str(d.id), "title": d.title, "url": d.source_url, "status": d.status.value}
        if v.extraction_status.value != "ok":
            failed.append({**item, "extraction": v.extraction_status.value, "error": v.extraction_error})
            if v.extraction_error and "image-based" in v.extraction_error:
                image_pdfs.append(item)
        elif len(v.extracted_text) < 300:
            short.append({**item, "chars": len(v.extracted_text)})
        if d.publication_date is None:
            no_pub += 1
        if (d.flags or {}).get("injection_suspect"):
            suspects.append({**item, "pattern": d.flags["injection_suspect"]})
    empty_records = (await db.execute(select(func.count()).select_from(KnowledgeRecord).where(
        KnowledgeRecord.record_type.in_(["deposit", "loan", "service", "policy"]),
        KnowledgeRecord.data["key_figures"].astext == "null",
        KnowledgeRecord.data["eligibility"].astext == "null",
        KnowledgeRecord.data["required_documents"].astext == "null"))).scalar_one()
    return {"documents": len(rows), "failed_or_partial_extractions": failed, "image_based_pdfs": image_pdfs,
            "short_documents": short, "missing_publication_date": no_pub, "injection_suspects": suspects,
            "language_distribution": lang, "product_records_without_structured_fields": empty_records,
            "duplicates": await duplicates(db)}


async def duplicates(db: AsyncSession, threshold: float = 0.95) -> list[dict]:
    rows = (await db.execute(select(Document.id, Document.title, DocumentVersion.extracted_text).join(
        DocumentVersion, (DocumentVersion.document_id == Document.id) &
        (DocumentVersion.version == Document.current_version)).where(Document.status != Status.archived))).all()
    normed = [(str(i), t, _norm(x)[:20000]) for i, t, x in rows if len(x) > 200]
    out = []
    for a in range(len(normed)):
        for b in range(a + 1, len(normed)):
            la, lb = len(normed[a][2]), len(normed[b][2])
            if min(la, lb) / max(la, lb) < threshold:
                continue
            sm = difflib.SequenceMatcher(None, normed[a][2], normed[b][2], autojunk=False)
            if sm.quick_ratio() >= threshold and sm.ratio() >= threshold:
                out.append({"a": {"id": normed[a][0], "title": normed[a][1]},
                            "b": {"id": normed[b][0], "title": normed[b][1]}, "similarity": round(sm.ratio(), 3)})
    return out
