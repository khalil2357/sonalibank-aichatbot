"""Verification workflow, structured records, JSON import/export (FR-KB-01..09)."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.errors import AppError
from ..db.models import (AdminUser, Category, Document, DocumentVersion, ExtractionStatus, KnowledgeRecord,
                         SourceType, Status)
from ..pipeline.clean import detect_language
from ..pipeline.structure import records_for_document
from ..schemas.knowledge import FILE_FOR_CATEGORY, validate_record
from .audit import audit


# ----------------------------------------------------------------------------- records
def _tables_for(version: DocumentVersion) -> list:
    p = get_settings().data_dir / "processed" / "extracted_text" / f"{version.content_hash}.json"
    try:
        return json.loads(p.read_text()).get("tables", [])
    except (OSError, ValueError):
        return []


async def build_records(db: AsyncSession, doc: Document, version: DocumentVersion) -> int:
    """Regenerate the document's structured records for `version` (status follows the document)."""
    await db.execute(delete(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id,
                                                   KnowledgeRecord.status != Status.approved))
    pairs = records_for_document(doc.category.value, doc.title, doc.source_url, version.extracted_text,
                                 _tables_for(version), doc.description)
    for rtype, data in pairs:
        db.add(KnowledgeRecord(document_id=doc.id, record_type=rtype, data=data, status=Status.pending,
                               version=version.version))
    await db.flush()
    return len(pairs)


async def get_document(db: AsyncSession, doc_id: uuid.UUID) -> Document:
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise AppError(404, "not_found", "Document not found")
    return doc


async def _version(db: AsyncSession, doc: Document, v: int) -> DocumentVersion:
    return (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                           DocumentVersion.version == v))).scalar_one()


# ----------------------------------------------------------------------------- workflow
async def approve(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None, note: str | None = None):
    doc = await get_document(db, doc_id)
    if doc.status == Status.archived:
        raise AppError(409, "conflict", "Archived documents must be restored before approval")
    ver = await _version(db, doc, doc.current_version)
    if ver.extraction_status == ExtractionStatus.failed or not ver.extracted_text.strip():
        raise AppError(409, "conflict", "A document without extracted text cannot be approved")
    now = datetime.now(UTC)
    doc.status, doc.approved_version = Status.approved, doc.current_version
    doc.last_verified_at, doc.verified_by, doc.rejection_reason = now, actor.id, None
    # records of the approved version become approved; older approved records are superseded
    await db.execute(delete(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id,
                                                   KnowledgeRecord.version != ver.version))
    if (await db.execute(select(func.count()).select_from(KnowledgeRecord)
                         .where(KnowledgeRecord.document_id == doc.id))).scalar_one() == 0:
        await build_records(db, doc, ver)
    await db.execute(update(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id)
                     .values(status=Status.approved))
    await audit(db, actor, "document.approve", "document", doc.id,
                {"version": ver.version, "note": note, "flags": doc.flags}, ip)
    return doc


async def reject(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None, reason: str):
    doc = await get_document(db, doc_id)
    if doc.status == Status.approved and doc.current_version != doc.approved_version:
        # reject only the pending new version: the approved version keeps serving
        await audit(db, actor, "document.reject_version", "document", doc.id,
                    {"version": doc.current_version, "reason": reason}, ip)
        doc.rejection_reason = reason
        await db.execute(delete(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id,
                                                       KnowledgeRecord.version == doc.current_version))
        return doc, False
    was_live = doc.status == Status.approved
    doc.status, doc.rejection_reason = Status.rejected, reason
    doc.approved_version = None
    await db.execute(update(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id)
                     .values(status=Status.rejected))
    await audit(db, actor, "document.reject", "document", doc.id, {"reason": reason}, ip)
    return doc, was_live


async def archive(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None, reason: str | None):
    doc = await get_document(db, doc_id)
    doc.status, doc.approved_version = Status.archived, None
    await db.execute(update(KnowledgeRecord).where(KnowledgeRecord.document_id == doc.id)
                     .values(status=Status.archived))
    await audit(db, actor, "document.archive", "document", doc.id, {"reason": reason}, ip)
    return doc


async def restore(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None):
    doc = await get_document(db, doc_id)
    if doc.status not in (Status.archived, Status.rejected):
        raise AppError(409, "conflict", "Only archived or rejected documents can be restored")
    doc.status = Status.pending
    await build_records(db, doc, await _version(db, doc, doc.current_version))
    await audit(db, actor, "document.restore", "document", doc.id, {}, ip)
    return doc


async def update_document(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None, *,
                          title: str | None = None, category: str | None = None, description: str | None = None,
                          publication_date: date | None = None, text: str | None = None) -> Document:
    """Metadata edits apply in place; a text edit creates a new PENDING version (history preserved)."""
    doc = await get_document(db, doc_id)
    changes: dict = {}
    if title is not None and title != doc.title:
        changes["title"] = [doc.title, title]
        doc.title = title
    if category is not None and category != doc.category.value:
        changes["category"] = [doc.category.value, category]
        doc.category = Category(category)
    if description is not None and description != doc.description:
        changes["description"] = True
        doc.description = description
    if publication_date is not None:
        changes["publication_date"] = publication_date.isoformat()
        doc.publication_date = publication_date
    if text is not None:
        cur = await _version(db, doc, doc.current_version)
        if text.strip() != cur.extracted_text.strip():
            v = doc.current_version + 1
            db.add(DocumentVersion(document_id=doc.id, version=v, content_hash=hashlib.sha256(text.encode()).hexdigest(),
                                   raw_path=cur.raw_path, extracted_text=text.strip(),
                                   extraction_status=ExtractionStatus.ok, extraction_error="manually edited"))
            doc.current_version = v
            if doc.status != Status.approved:
                doc.status = Status.pending
            changes["text"] = f"new version {v}"
            await db.flush()
            await build_records(db, doc, await _version(db, doc, v))
    if changes:
        await audit(db, actor, "document.update", "document", doc.id, changes, ip)
    return doc


async def reextract(db: AsyncSession, doc_id: uuid.UUID, actor: AdminUser, ip: str | None) -> tuple[Document, bool]:
    """Re-run the current extractor on the stored original of the current version (FR-PROC-07).

    The original file is never modified. If the extracted text differs, a new PENDING version is created so the
    change goes through verification; the approved version keeps serving until then. Returns (doc, created).
    """
    from ..services.ingest_service import extract_bytes
    doc = await get_document(db, doc_id)
    cur = await _version(db, doc, doc.current_version)
    base = get_settings().data_dir.resolve()
    p = (base / cur.raw_path).resolve() if cur.raw_path else None
    if p is None or base not in p.parents or not p.is_file():
        raise AppError(409, "no_original", "The original file for this version is not available")
    ex = extract_bytes(p.read_bytes(), "pdf" if p.suffix == ".pdf" else "html")
    text_hash = hashlib.sha256(ex.text.encode()).hexdigest()
    same = ex.text.strip() == cur.extracted_text.strip() and ex.status == cur.extraction_status.value
    known = (await db.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                            DocumentVersion.content_hash == text_hash))).scalar_one_or_none()
    flags = {k: v for k, v in (doc.flags or {}).items() if k not in ("extraction", "scanned_pages")}
    if ex.status != "ok":
        flags["extraction"] = ex.error
    if ex.scanned_pages:
        flags["scanned_pages"] = f"{ex.scanned_pages} of {ex.pages} pages are scanned images; check the text against the original"
    created = False
    if not same and known is None:
        v = doc.current_version + 1
        db.add(DocumentVersion(document_id=doc.id, version=v, content_hash=text_hash, raw_path=cur.raw_path,
                               extracted_text=ex.text, extraction_status=ExtractionStatus(ex.status),
                               extraction_error=ex.error))
        doc.current_version = v
        if doc.status in (Status.rejected, Status.archived):
            doc.status = Status.pending
        await db.flush()
        await build_records(db, doc, await _version(db, doc, v))
        created = True
    doc.flags = flags
    await audit(db, actor, "document.reextract", "document", doc.id,
                {"new_version": doc.current_version if created else None, "extraction": ex.status}, ip)
    return doc, created


# ----------------------------------------------------------------------------- export / import
def _envelope(rec: KnowledgeRecord, doc: Document | None) -> dict:
    cat = rec.record_type
    title = rec.data.get("product_name") or rec.data.get("name") or rec.data.get("question") or (doc.title if doc else "")
    return {
        "id": f"{cat}-{rec.id}", "category": cat, "title": str(title)[:300],
        "description": doc.description if doc and cat in ("deposit", "loan", "service", "policy") else None,
        "source_url": doc.source_url if doc else None, "source_type": doc.source_type.value if doc else "json_import",
        "publication_date": doc.publication_date.isoformat() if doc and doc.publication_date else None,
        "collection_timestamp": (doc.collected_at if doc else rec.created_at).isoformat(),
        "last_verification_date": doc.last_verified_at.date().isoformat() if doc and doc.last_verified_at else None,
        "verification_status": rec.status.value, "document_version": rec.version, "data": rec.data}


async def export_structured(db: AsyncSession, include_pending: bool = False) -> dict[str, int]:
    """Write data/structured/*.json (approved records by default) and metadata/verification.json."""
    statuses = [Status.approved] + ([Status.pending] if include_pending else [])
    rows = (await db.execute(select(KnowledgeRecord, Document).outerjoin(Document, KnowledgeRecord.document_id == Document.id)
                             .where(KnowledgeRecord.status.in_(statuses))
                             .order_by(KnowledgeRecord.record_type, KnowledgeRecord.created_at))).all()
    by_file: dict[str, list] = {f: [] for f in FILE_FOR_CATEGORY.values()}
    invalid = 0
    for rec, doc in rows:
        env = _envelope(rec, doc)
        if validate_record(env):
            invalid += 1
            continue
        by_file[FILE_FOR_CATEGORY[rec.record_type]].append(env)
    out_dir = get_settings().data_dir / "structured"
    out_dir.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(UTC).isoformat()
    for fname, recs in by_file.items():
        (out_dir / fname).write_text(json.dumps({"generated_at": generated, "schema_version": "1.0",
                                                 "record_count": len(recs), "records": recs},
                                                ensure_ascii=False, indent=2))
    docs = (await db.execute(select(Document).order_by(Document.category, Document.title))).scalars().all()
    (get_settings().data_dir / "metadata" / "verification.json").write_text(json.dumps({
        "generated_at": generated, "documents": [
            {"document_id": str(d.id), "title": d.title, "category": d.category.value, "source_url": d.source_url,
             "status": d.status.value, "current_version": d.current_version, "approved_version": d.approved_version,
             "last_verified_at": d.last_verified_at.isoformat() if d.last_verified_at else None,
             "verified_by": str(d.verified_by) if d.verified_by else None} for d in docs]},
        ensure_ascii=False, indent=2))
    counts = {k: len(v) for k, v in by_file.items()}
    counts["invalid_skipped"] = invalid
    return counts


async def import_json(db: AsyncSession, payload: dict | list, filename: str, actor: AdminUser,
                      ip: str | None) -> dict:
    """Validate records and import valid ones as PENDING under a json_import document per category."""
    records = payload.get("records", []) if isinstance(payload, dict) else payload
    if not isinstance(records, list) or not records:
        raise AppError(422, "validation_error", "Expected a non-empty list of records")
    if len(records) > 5000:
        raise AppError(413, "payload_too_large", "At most 5000 records per import")
    errors, valid = [], []
    for i, r in enumerate(records):
        errs = validate_record(r) if isinstance(r, dict) else ["record must be an object"]
        (errors.append({"index": i, "errors": errs[:5]}) if errs else valid.append(r))
    by_cat: dict[str, list] = {}
    for r in valid:
        by_cat.setdefault(r["category"], []).append(r)
    created = []
    for cat, recs in by_cat.items():
        text = "\n\n".join(_record_text(r) for r in recs)
        sha = hashlib.sha256(text.encode()).hexdigest()
        doc = Document(category=Category(cat), title=f"JSON import: {filename[:80]} ({cat})",
                       description=f"{len(recs)} records imported from {filename[:80]}",
                       source_url=None, source_type=SourceType.json_import, language=_lang(text),
                       status=Status.pending, current_version=1, flags={"import_file": filename[:120]})
        db.add(doc)
        await db.flush()
        db.add(DocumentVersion(document_id=doc.id, version=1, content_hash=sha, raw_path=None, extracted_text=text,
                               extraction_status=ExtractionStatus.ok))
        for r in recs:
            db.add(KnowledgeRecord(document_id=doc.id, record_type=cat, data=r["data"], status=Status.pending,
                                   version=1))
        created.append(str(doc.id))
    await audit(db, actor, "knowledge.import", "import", filename[:64],
                {"valid": len(valid), "invalid": len(errors), "documents": created}, ip)
    return {"imported": len(valid), "invalid": len(errors), "errors": errors[:50], "documents": created}


def _lang(text: str):
    from ..db.models import Language
    return Language(detect_language(text))


def _record_text(r: dict) -> str:
    d = r["data"]
    lines = [r["title"]]
    for k, v in d.items():
        if v in (None, [], ""):
            continue
        label = k.replace("_", " ").capitalize()
        lines.append(f"{label}: {'; '.join(v) if isinstance(v, list) else v}")
    if r.get("source_url"):
        lines.append(f"Source: {r['source_url']}")
    return "\n".join(lines)
