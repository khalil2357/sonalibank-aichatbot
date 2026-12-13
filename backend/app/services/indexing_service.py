"""Chunking, embedding and Qdrant indexing of APPROVED document versions only (FR-IDX-01..05, RAG-01)."""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.cache import bump_index_version
from ..core.config import get_settings
from ..db.models import Chunk, Document, DocumentVersion, IndexJob, Language, Status
from ..llm.ollama import OllamaClient
from ..pipeline.chunker import chunk_text, contextualise
from ..pipeline.clean import detect_language
from ..pipeline.injection import neutralise
from ..rag.vector_store import VectorStore, point_id

log = logging.getLogger("indexing")
BATCH = 16


def _iso(dt):
    return dt.isoformat() if dt else None


async def _embed_points(embedder: OllamaClient, rows: list[tuple[Chunk, Document]]) -> list:
    points = []
    for i in range(0, len(rows), BATCH):
        batch = rows[i:i + BATCH]
        vecs = await embedder.embed([contextualise(c.text, d.title, d.category.value) for c, d in batch])
        for (c, d), v in zip(batch, vecs):
            points.append((c.point_id, v, {
                "document_id": str(d.id), "version": c.version, "chunk_index": c.chunk_index,
                "category": d.category.value, "language": c.language.value, "title": d.title,
                "source_url": d.source_url, "source_type": d.source_type.value,
                "last_verified_at": _iso(d.last_verified_at),
                "publication_date": d.publication_date.isoformat() if d.publication_date else None,
                "text": c.text}))
    return points


async def build_chunks(db: AsyncSession, doc: Document, version: DocumentVersion) -> list[Chunk]:
    """(Re)create chunk rows for an approved version, removing rows of other versions."""
    await db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    chunks = []
    for i, txt in enumerate(chunk_text(neutralise(version.extracted_text))):
        lang = detect_language(txt)
        c = Chunk(document_id=doc.id, version=version.version, chunk_index=i, text=txt, char_count=len(txt),
                  category=doc.category, language=Language(lang), point_id=point_id(doc.id, version.version, i))
        db.add(c)
        chunks.append(c)
    await db.flush()
    return chunks


async def index_document(db: AsyncSession, doc: Document, embedder: OllamaClient, store: VectorStore) -> int:
    """Index the approved version of one document; idempotent (deterministic point ids)."""
    if doc.status != Status.approved or doc.approved_version is None:
        await remove_document(db, doc, store)
        return 0
    ver = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                          DocumentVersion.version == doc.approved_version))).scalar_one()
    await store.ensure()
    await store.delete_document(doc.id)
    chunks = await build_chunks(db, doc, ver)
    points = await _embed_points(embedder, [(c, doc) for c in chunks])
    await store.upsert(points)
    for c in chunks:
        c.indexed = True
    await db.flush()
    return len(chunks)


async def remove_document(db: AsyncSession, doc: Document, store: VectorStore) -> None:
    try:
        await store.delete_document(doc.id)
    except Exception as e:
        # Only a missing collection is harmless. Any other failure must fail the job so the DB keeps saying
        # "indexed" (truthfully) and a retry or the incremental reconciliation removes the vectors later.
        if "not found" not in str(e).lower():
            raise
        log.warning("qdrant collection missing while removing %s", doc.id)
    await db.execute(update(Chunk).where(Chunk.document_id == doc.id).values(indexed=False))


async def full_reindex(db: AsyncSession, embedder: OllamaClient, store: VectorStore, job: IndexJob) -> int:
    """Build a new collection from all approved documents and switch the alias atomically."""
    existing = {c.name for c in (await store.client.get_collections()).collections}
    n = 1
    while f"{store.alias}_v{n}" in existing:
        n += 1
    name = f"{store.alias}_v{n}"
    await store.create_collection(name)
    job.collection_name = name
    docs = (await db.execute(select(Document).where(Document.status == Status.approved,
                                                    Document.approved_version.is_not(None)))).scalars().all()
    total = 0
    try:
        for d in docs:
            ver = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == d.id,
                                                                  DocumentVersion.version == d.approved_version))).scalar_one()
            chunks = await build_chunks(db, d, ver)
            points = await _embed_points(embedder, [(c, d) for c in chunks])
            await store.upsert(points, collection=name)
            for c in chunks:
                c.indexed = True
            total += len(chunks)
            job.chunks_indexed = total
            await db.flush()
    except Exception:
        await store.client.delete_collection(name)
        raise
    old = await store.switch_alias(name)
    # rows of non-approved documents are no longer indexed
    await db.execute(update(Chunk).where(Chunk.document_id.not_in([d.id for d in docs] or [uuid.uuid4()]))
                     .values(indexed=False))
    for c in existing:
        if c.startswith(f"{store.alias}_v") and c != name:
            await store.client.delete_collection(c)
    log.info("full reindex built %s (%d chunks), previous %s", name, total, old)
    return total


async def run_job(kind: str, document_id: str | None = None, job_id: uuid.UUID | None = None) -> IndexJob:
    """Run an indexing job in its own session (used by background tasks and the CLI)."""
    from ..db.session import session_factory
    embedder, store = OllamaClient(), VectorStore()
    async with session_factory()() as db:
        job = (await db.get(IndexJob, job_id)) if job_id else None
        if job is None:
            job = IndexJob(kind=kind)
            db.add(job)
        job.status, job.started_at = "running", datetime.now(UTC)
        await db.commit()
        try:
            if kind == "full":
                job.chunks_indexed = await full_reindex(db, embedder, store, job)
            elif kind == "document" and document_id:
                doc = await db.get(Document, uuid.UUID(document_id))
                job.chunks_indexed = await index_document(db, doc, embedder, store) if doc else 0
            else:  # incremental: approved docs whose chunks are missing or stale
                docs = (await db.execute(select(Document).where(Document.status == Status.approved))).scalars().all()
                total = 0
                for d in docs:
                    have = (await db.execute(select(Chunk.version, Chunk.indexed).where(Chunk.document_id == d.id)
                                             .limit(1))).first()
                    if not have or have[0] != d.approved_version or not have[1]:
                        total += await index_document(db, d, embedder, store)
                # reconcile: remove vectors of documents that are no longer approved (e.g. a delete that failed)
                live = {str(d.id) for d in docs}
                orphans = await store.document_ids() - live
                for doc_id in orphans:
                    await store.delete_document(doc_id)
                if orphans:
                    log.info("removed vectors of %d unapproved documents", len(orphans))
                job.chunks_indexed = total
            job.status = "succeeded"
        except Exception as e:
            log.exception("index job failed")
            await db.rollback()
            job = await db.get(IndexJob, job.id) or job
            job.status, job.error = "failed", f"{type(e).__name__}: {str(e)[:300]}"
        job.finished_at = datetime.now(UTC)
        await db.commit()
        await bump_index_version()
        await embedder.aclose()
        return job
