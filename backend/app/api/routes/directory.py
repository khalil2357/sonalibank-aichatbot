"""Public branch and ATM directory (FR-DIR-01/02): approved structured records only."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.models import Document, KnowledgeRecord, Status
from ...db.session import get_db
from ...security.rate_limit import public_limit

router = APIRouter(prefix="/api/v1", tags=["directory"], dependencies=[Depends(public_limit)])


async def _list(db, rtype: str, q: str | None, district: str | None, division: str | None, page: int, page_size: int):
    stmt = (select(KnowledgeRecord, Document).join(Document, Document.id == KnowledgeRecord.document_id)
            .where(KnowledgeRecord.record_type == rtype, KnowledgeRecord.status == Status.approved,
                   Document.status == Status.approved))
    if q:
        stmt = stmt.where(func.lower(cast(KnowledgeRecord.data, String)).contains(q.lower()))
    if district:
        stmt = stmt.where(func.lower(KnowledgeRecord.data["district"].astext) == district.lower())
    if division:
        stmt = stmt.where(func.lower(KnowledgeRecord.data["division"].astext) == division.lower())
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(KnowledgeRecord.data["name"].astext)
                             .offset((page - 1) * page_size).limit(page_size))).all()
    items = [{**r.data, "id": str(r.id), "source": {"title": d.title, "url": d.source_url,
                                                     "last_verified_at": d.last_verified_at}} for r, d in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/branches")
async def branches(q: str | None = Query(None, max_length=100), district: str | None = Query(None, max_length=60),
                   division: str | None = Query(None, max_length=60), page: int = Query(1, ge=1),
                   page_size: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    return await _list(db, "branch", q, district, division, page, page_size)


@router.get("/atms")
async def atms(q: str | None = Query(None, max_length=100), district: str | None = Query(None, max_length=60),
               division: str | None = Query(None, max_length=60), page: int = Query(1, ge=1),
               page_size: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    return await _list(db, "atm", q, district, division, page, page_size)
