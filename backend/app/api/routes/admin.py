"""Administration: overview, reports, feedback, audit log and user management (FR-ADM-01/08/10/11)."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.errors import AppError
from ...core.security import hash_password, password_policy_errors
from ...db.models import AdminUser, AuditLog, Feedback, Message, Role
from ...db.session import get_db
from ...schemas.api import UserCreate, UserOut, UserUpdate
from ...services import reports_service
from ...services.audit import audit
from ...services.auth_service import create_user, revoke_all_sessions
from ..deps import AdminContext, super_admin, viewer

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/overview")
async def overview(request: Request, _: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return await reports_service.overview(db, await request.app.state.services.store.count())


@router.get("/reports/quality")
async def quality(_: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    return await reports_service.quality(db)


@router.get("/feedback")
async def feedback(rating: str | None = Query(None, pattern="^(helpful|not_helpful)$"), page: int = Query(1, ge=1),
                   page_size: int = Query(25, ge=1, le=100), _: AdminContext = Depends(viewer),
                   db: AsyncSession = Depends(get_db)):
    stmt = select(Feedback, Message).join(Message, Message.id == Feedback.message_id)
    if rating:
        stmt = stmt.where(Feedback.rating == rating)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(Feedback.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    return {"items": [{"id": str(f.id), "rating": f.rating, "comment": f.comment, "created_at": f.created_at,
                       "answer": m.content[:600], "intent": m.intent, "language": m.language,
                       "citations": [c.get("title") for c in (m.citations or [])]} for f, m in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/audit")
async def audit_log(action: str | None = Query(None, max_length=64), actor: str | None = Query(None, max_length=64),
                    date_from: datetime | None = None, date_to: datetime | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
                    ctx: AdminContext = Depends(viewer), db: AsyncSession = Depends(get_db)):
    stmt = select(AuditLog)
    if ctx.user.role != Role.super_admin:  # non-super admins see only their own actions (SEC-01)
        stmt = stmt.where(AuditLog.actor_id == ctx.user.id)
    elif actor:
        stmt = stmt.where(AuditLog.actor_username == actor)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if date_from:
        stmt = stmt.where(AuditLog.at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.at <= date_to)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size))).scalars()
    return {"items": [{"id": a.id, "at": a.at, "actor": a.actor_username, "action": a.action,
                       "target_type": a.target_type, "target_id": a.target_id, "details": a.details,
                       "ip": str(a.ip) if a.ip else None, "result": a.result} for a in rows],
            "total": total, "page": page, "page_size": page_size}


def _user_out(u: AdminUser) -> UserOut:
    return UserOut(id=str(u.id), username=u.username, role=u.role.value, is_active=u.is_active,
                   created_at=u.created_at, last_login_at=u.last_login_at,
                   locked=bool(u.locked_until and u.locked_until > datetime.now(UTC)))


@router.get("/users", response_model=list[UserOut])
async def users(_: AdminContext = Depends(super_admin), db: AsyncSession = Depends(get_db)):
    return [_user_out(u) for u in (await db.execute(select(AdminUser).order_by(AdminUser.username))).scalars()]


@router.post("/users", response_model=UserOut, status_code=201)
async def add_user(body: UserCreate, ctx: AdminContext = Depends(super_admin), db: AsyncSession = Depends(get_db)):
    u = await create_user(db, body.username, body.password, Role(body.role))
    await audit(db, ctx.user, "user.create", "admin_user", u.id, {"username": u.username, "role": body.role}, ctx.ip)
    await db.commit()
    return _user_out(u)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: uuid.UUID, body: UserUpdate, ctx: AdminContext = Depends(super_admin),
                      db: AsyncSession = Depends(get_db)):
    u = await db.get(AdminUser, user_id)
    if not u:
        raise AppError(404, "not_found", "User not found")
    if u.id == ctx.user.id and (body.is_active is False or (body.role and body.role != "super_admin")):
        raise AppError(409, "conflict", "You cannot disable or demote your own account")
    changes = {}
    if body.role:
        u.role, changes["role"] = Role(body.role), body.role
    if body.is_active is not None:
        u.is_active, changes["is_active"] = body.is_active, body.is_active
        if not body.is_active:
            await revoke_all_sessions(db, u.id)
    if body.password:
        errs = password_policy_errors(body.password)
        if errs:
            raise AppError(422, "validation_error", "Password must have " + ", ".join(errs))
        u.password_hash, u.failed_attempts, u.locked_until = hash_password(body.password), 0, None
        await revoke_all_sessions(db, u.id)
        changes["password"] = "reset"  # nosec B105 - audit marker that a reset happened; no secret
    await audit(db, ctx.user, "user.update", "admin_user", u.id, changes, ctx.ip)
    await db.commit()
    return _user_out(u)
