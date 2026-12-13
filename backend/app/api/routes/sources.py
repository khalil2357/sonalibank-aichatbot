"""Website source management (FR-ADM-05): allow-listed HTTPS hosts only."""
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import get_settings
from ...core.errors import AppError
from ...db.models import Source
from ...db.session import get_db
from ...schemas.api import SourceIn, SourceOut, SourcePatch
from ...services.audit import audit
from ..deps import AdminContext, knowledge_admin, viewer

router = APIRouter(prefix="/api/v1/sources", tags=["sources"])


def _out(s: Source) -> SourceOut:
    return SourceOut(id=str(s.id), url=s.url, host=s.host, category_hint=s.category_hint, enabled=s.enabled,
                     created_at=s.created_at)


@router.get("", response_model=list[SourceOut])
async def list_sources(_: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return [_out(s) for s in (await db.execute(select(Source).order_by(Source.url))).scalars()]


@router.post("", response_model=SourceOut, status_code=201)
async def add_source(body: SourceIn, ctx: AdminContext = Depends(knowledge_admin), db: AsyncSession = Depends(get_db)):
    u = urlparse(body.url.strip())
    if u.scheme != "https" or u.netloc.lower() not in get_settings().collector_allowed_hosts or u.username or u.password:
        raise AppError(422, "validation_error", "Only HTTPS URLs on official bank hosts are allowed")
    url = u._replace(fragment="").geturl()
    if (await db.execute(select(Source).where(Source.url == url))).scalar_one_or_none():
        raise AppError(409, "conflict", "Source already exists")
    s = Source(url=url, host=u.netloc.lower(), category_hint=body.category_hint, enabled=True)
    db.add(s)
    await db.flush()
    await audit(db, ctx.user, "source.create", "source", s.id, {"url": url}, ctx.ip)
    await db.commit()
    return _out(s)


@router.patch("/{source_id}", response_model=SourceOut)
async def patch_source(source_id: uuid.UUID, body: SourcePatch, ctx: AdminContext = Depends(knowledge_admin),
                       db: AsyncSession = Depends(get_db)):
    s = await db.get(Source, source_id)
    if not s:
        raise AppError(404, "not_found", "Source not found")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(s, k, v)
    await audit(db, ctx.user, "source.update", "source", s.id, changes, ctx.ip)
    await db.commit()
    return _out(s)
