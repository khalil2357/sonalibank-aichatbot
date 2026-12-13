"""Ingestion: collected or uploaded files -> extracted, cleaned, flagged documents in PENDING state.

Never overwrites: a changed source becomes a new DocumentVersion; an approved version stays in service until
the new version is approved (PRD 8.10).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..db.models import (Category, CollectionEvent, CollectionRun, Document, DocumentVersion, ExtractionStatus,
                         Language, SourceType, Status)
from ..db.session import session_factory
from ..pipeline.categorize import guess_category
from ..pipeline.clean import detect_language
from ..pipeline.collector import Event
from ..pipeline.extract import Extraction, extract_html, extract_pdf
from ..pipeline.injection import find_injection

log = logging.getLogger("ingest")


@dataclass
class IngestResult:
    document_id: str
    version: int
    created: bool
    new_version: bool
    duplicate: bool
    extraction_status: str


def extract_bytes(data: bytes, kind: str) -> Extraction:
    return extract_pdf(data) if kind == "pdf" else extract_html(data)


def _write_processed(sha: str, ex: Extraction) -> None:
    base = get_settings().data_dir / "processed"
    (base / "extracted_text").mkdir(parents=True, exist_ok=True)
    (base / "cleaned_text").mkdir(parents=True, exist_ok=True)
    (base / "extracted_text" / f"{sha}.json").write_text(json.dumps(
        {"title": ex.title, "status": ex.status, "error": ex.error, "pages": ex.pages, "tables": ex.tables},
        ensure_ascii=False, indent=1))
    (base / "cleaned_text" / f"{sha}.txt").write_text(ex.text)


async def _build_records(db: AsyncSession, doc: Document, version: int) -> None:
    from .knowledge_service import build_records
    ver = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                          DocumentVersion.version == version))).scalar_one()
    await build_records(db, doc, ver)


def _description(text: str) -> str | None:
    for para in text.split("\n"):
        p = para.strip()
        if len(p) >= 60:
            return p[:400]
    return None


async def ingest_bytes(db: AsyncSession, *, data: bytes, kind: str, raw_path: str | None, source_url: str | None,
                       source_type: SourceType, title: str | None = None, category: str | None = None,
                       publication_date: date | None = None, collected_at: datetime | None = None) -> IngestResult:
    ex = extract_bytes(data, kind)
    # same rule as the collector: main text for HTML (dynamic markup), raw bytes for PDF
    sha = hashlib.sha256(ex.text.encode() if kind == "html" else data).hexdigest()
    _write_processed(sha, ex)
    flags: dict = {}
    inj = find_injection(ex.text)
    if inj:
        flags["injection_suspect"] = inj[:80]
    if ex.status != "ok":
        flags["extraction"] = ex.error
    if ex.pages:
        flags["pages"] = ex.pages
    if ex.scanned_pages:
        flags["scanned_pages"] = f"{ex.scanned_pages} of {ex.pages} pages are scanned images; check the text against the original"

    doc = None
    if source_url:
        doc = (await db.execute(select(Document).where(Document.source_url == source_url))).scalar_one_or_none()
    if doc is None:  # exact duplicate of another document's content?
        dup = (await db.execute(select(DocumentVersion).where(DocumentVersion.content_hash == sha))).scalars().first()
        if dup is not None:
            return IngestResult(str(dup.document_id), dup.version, False, False, True, dup.extraction_status.value)

    lang = detect_language(ex.text)
    the_title = (title or ex.title or (source_url or "Untitled document").rsplit("/", 1)[-1])[:300]
    cat = category or guess_category(source_url or "", the_title, ex.text)
    if doc is None:
        doc = Document(category=Category(cat), title=the_title, description=_description(ex.text),
                       source_url=source_url, source_type=source_type, language=Language(lang),
                       status=Status.pending, current_version=1, publication_date=publication_date,
                       collected_at=collected_at or datetime.now(UTC), flags=flags)
        db.add(doc)
        await db.flush()
        db.add(DocumentVersion(document_id=doc.id, version=1, content_hash=sha, raw_path=raw_path,
                               extracted_text=ex.text, extraction_status=ExtractionStatus(ex.status),
                               extraction_error=ex.error))
        await db.flush()
        await _build_records(db, doc, 1)
        return IngestResult(str(doc.id), 1, True, False, False, ex.status)

    existing = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                               DocumentVersion.content_hash == sha))).scalar_one_or_none()
    if existing:
        return IngestResult(str(doc.id), existing.version, False, False, True, existing.extraction_status.value)
    v = doc.current_version + 1
    db.add(DocumentVersion(document_id=doc.id, version=v, content_hash=sha, raw_path=raw_path,
                           extracted_text=ex.text, extraction_status=ExtractionStatus(ex.status),
                           extraction_error=ex.error))
    doc.current_version = v
    doc.flags = {**(doc.flags or {}), **flags}
    doc.collected_at = collected_at or datetime.now(UTC)
    if publication_date:
        doc.publication_date = publication_date
    if doc.status in (Status.rejected, Status.archived):
        doc.status = Status.pending  # changed content deserves a fresh review
    # status 'approved' stays: approved_version keeps serving while version v awaits review
    await db.flush()
    await _build_records(db, doc, v)
    return IngestResult(str(doc.id), v, False, True, False, ex.status)


async def record_run_and_ingest(run_id: str, started_at: str, events, items, trigger: str = "cli") -> dict:
    """Persist a collector run (runs + events) and ingest its new/changed items."""
    data_dir = get_settings().data_dir
    async with session_factory()() as db:
        run = await db.get(CollectionRun, uuid.UUID(run_id))
        if run is None:
            run = CollectionRun(id=uuid.UUID(run_id), trigger=trigger, status="running",
                                started_at=datetime.fromisoformat(started_at))
            db.add(run)
            await db.flush()
        counts = {"new": 0, "changed": 0, "duplicate": 0, "failed_extraction": 0}
        for it in items:
            try:
                data = (data_dir / it.raw_path).read_bytes()
                pub = date.fromisoformat(it.publication_date) if it.publication_date else None
                res = await ingest_bytes(db, data=data, kind=it.content_type, raw_path=it.raw_path,
                                         source_url=it.url,
                                         source_type=SourceType.pdf if it.content_type == "pdf" else SourceType.website,
                                         title=it.title, category=it.category_hint, publication_date=pub,
                                         collected_at=datetime.fromisoformat(it.collected_at))
                counts["new" if res.created else "changed" if res.new_version else "duplicate"] += 1
                if res.extraction_status != "ok":
                    counts["failed_extraction"] += 1
            except Exception as e:  # one bad file must not abort the run
                log.exception("ingest failed for %s", it.url)
                events.append(Event(it.url, "failed", reason=f"ingest: {type(e).__name__}"))
        for e in events:
            db.add(CollectionEvent(run_id=run.id, url=e.url, outcome=e.outcome, http_status=e.http_status,
                                   reason=e.reason, at=datetime.fromisoformat(e.at)))
        outcomes = [e.outcome for e in events]
        run.pages_fetched = sum(1 for o in outcomes if o in ("new", "new_version", "unchanged", "duplicate"))
        run.documents_new, run.documents_changed = counts["new"], counts["changed"]
        run.documents_unchanged = outcomes.count("unchanged")
        run.failures = outcomes.count("failed")
        run.status = "succeeded" if run.failures == 0 else "partial"
        run.finished_at = datetime.now(UTC)
        await db.commit()
        return {"run_id": run_id, **counts, "failures": run.failures}


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def store_upload(data: bytes, original_name: str, kind: str = "pdf") -> str:
    """Store an uploaded file content-addressed under data/raw/public_documents; returns the relative path."""
    sha = hashlib.sha256(data).hexdigest()
    rel = f"raw/public_documents/{sha}.{kind}"
    p = get_settings().data_dir / rel
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    meta = p.with_suffix(".json")
    if not meta.exists():
        meta.write_text(json.dumps({"original_name": _SAFE_NAME.sub("_", Path(original_name).name)[:120],
                                    "stored_at": datetime.now(UTC).isoformat()}))
    return rel
