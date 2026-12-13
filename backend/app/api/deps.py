"""Shared dependencies: DB session, singletons, admin authentication, RBAC and CSRF (FR-AUTH-03/06)."""
from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import AppError
from ..core.security import decode_access_token, sha256
from ..db.models import AdminSession, AdminUser, Role
from ..db.session import get_db
from ..security.rate_limit import client_ip
from ..services.auth_service import ACCESS_COOKIE, CSRF_COOKIE

ROLE_RANK = {Role.viewer: 1, Role.knowledge_admin: 2, Role.super_admin: 3}


@dataclass
class AdminContext:
    user: AdminUser
    session: AdminSession
    ip: str


async def current_admin(request: Request, db: AsyncSession = Depends(get_db)) -> AdminContext:
    token = request.cookies.get(ACCESS_COOKIE)
    data = decode_access_token(token) if token else None
    if not data:
        raise AppError(401, "not_authenticated", "Authentication required")
    try:
        sess = await db.get(AdminSession, uuid.UUID(data["sid"]))
    except (KeyError, ValueError):
        sess = None
    now = datetime.now(UTC)
    if not sess or sess.revoked_at or sess.expires_at <= now or str(sess.user_id) != data["sub"]:
        raise AppError(401, "not_authenticated", "Session expired")
    if not sess.user.is_active:
        raise AppError(401, "not_authenticated", "Account disabled")
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        header = request.headers.get("x-csrf-token", "")
        cookie = request.cookies.get(CSRF_COOKIE, "")
        if not header or not hmac.compare_digest(header, cookie) or not hmac.compare_digest(sha256(header), sess.csrf_hash):
            raise AppError(403, "csrf_failed", "CSRF validation failed")
    return AdminContext(sess.user, sess, client_ip(request))


def require_role(minimum: Role):
    async def _dep(ctx: AdminContext = Depends(current_admin)) -> AdminContext:
        if ROLE_RANK[ctx.user.role] < ROLE_RANK[minimum]:
            raise AppError(403, "forbidden", "Insufficient permissions")
        return ctx
    return _dep


viewer = require_role(Role.viewer)
knowledge_admin = require_role(Role.knowledge_admin)
super_admin = require_role(Role.super_admin)


def services(request: Request):
    return request.app.state.services
