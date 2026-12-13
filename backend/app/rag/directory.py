"""Branch / ATM directory lookup over APPROVED structured records (FR-DIR-03)."""
from __future__ import annotations

import re

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Document, KnowledgeRecord, SourceType, Status
from .gazetteer import expand_place_terms
from .retriever import keyword_terms

GENERIC = {"atm", "atms", "branch", "branches", "near", "nearest", "where", "list", "address", "location", "located",
           "এটিএম", "শাখা", "কোথায়", "ঠিকানা", "কাছে", "নিকটতম", "বুথ", "আছে", "find", "show", "booth", "office",
           "corporate", "swift", "code", "routing", "number", "hours", "open", "time"}


async def lookup(db: AsyncSession, record_type: str, query: str, limit: int = 12) -> tuple[list[dict], dict | None]:
    places = [p.lower() for p in expand_place_terms(query)]
    others = [t for t in keyword_terms(query) if t not in GENERIC and not t.isdigit() and not re.search(r"[\u0980-\u09FF]", t)]
    terms = places or others  # a recognised place name is the precise filter; otherwise English keywords
    if not terms:
        return [], None
    blob = func.lower(cast(KnowledgeRecord.data, String))
    stmt = (select(KnowledgeRecord, Document).join(Document, Document.id == KnowledgeRecord.document_id)
            .where(KnowledgeRecord.record_type == record_type, KnowledgeRecord.status == Status.approved,
                   Document.status == Status.approved)
            .where(or_(*[blob.contains(t.lower()) for t in terms])).limit(200))
    rows = (await db.execute(stmt)).all()
    scored = []
    for rec, doc in rows:
        b = str(rec.data).lower()
        loc = " ".join(str(rec.data.get(k) or "") for k in ("district", "division", "name", "related_branch", "address")).lower()
        score = sum(2 if t in loc else 1 for t in terms if re.search(rf"\b{re.escape(t.lower())}", b))
        scored.append((score, rec, doc))
    if not scored:
        return [], None
    # the full directory (a structured import) outranks the partial lists (SWIFT, AD, Islami window) on ties
    scored.sort(key=lambda x: (-x[0], x[2].source_type != SourceType.json_import))
    merged: dict[str, dict] = {}
    for _, rec, _ in scored:  # one entry per branch/ATM: partial lists only fill fields the first entry lacks
        key = _norm(rec.data.get("atm_code") or rec.data.get("name"))
        if key in merged:
            for k, v in rec.data.items():
                if v and not merged[key].get(k):
                    merged[key][k] = v
        elif len(merged) < limit:
            merged[key] = dict(rec.data)
    doc = scored[0][2]
    return list(merged.values()), {
        "title": doc.title, "source_url": doc.source_url, "document_id": str(doc.id), "category": doc.category.value,
        "last_verified_at": doc.last_verified_at.isoformat() if doc.last_verified_at else None}


def _norm(name) -> str:
    n = re.sub(r"[^a-z0-9\u0980-\u09ff]+", " ", str(name or "").lower())
    return " ".join(re.sub(r"\b(branch|br|sonali bank|plc|ltd|limited)\b", " ", n).split())


def format_records(record_type: str, records: list[dict]) -> str:
    lines = []
    for r in records:
        parts = [f"{k.replace('_', ' ')}: {v}" for k, v in r.items() if v and k not in ("latitude", "longitude")]
        lines.append("; ".join(parts))
    return f"{'ATM' if record_type == 'atm' else 'Branch'} directory entries:\n" + "\n".join(lines)
