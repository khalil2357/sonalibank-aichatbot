"""Administrator authentication, sessions and lockout (FR-AUTH-01..05)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.errors import AppError
from ..core.security import (USERNAME_RE, create_access_token, hash_password, new_token, password_policy_errors,
                             sha256, verify_password)
from ..db.models import AdminSession, AdminUser, Role
from .audit import audit

MAX_FAILED = 5
LOCK_MINUTES = 15
ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE = "sbl_access", "sbl_refresh", "sbl_csrf"
GENERIC_FAILURE = "Invalid username or password"


def _set_cookies(resp: Response, access: str, refresh: str | None, csrf: str | None, refresh_max_age: int | None):
    s = get_settings()
    common = {"secure": s.cookie_secure, "samesite": "strict"}
    resp.set_cookie(ACCESS_COOKIE, access, httponly=True, path="/api", max_age=s.access_token_minutes * 60, **common)
    if refresh:
        resp.set_cookie(REFRESH_COOKIE, refresh, httponly=True, path="/api/v1/auth", max_age=refresh_max_age, **common)
    if csrf:
        resp.set_cookie(CSRF_COOKIE, csrf, httponly=False, path="/", max_age=refresh_max_age, **common)


def clear_cookies(resp: Response):
    for name, path in ((ACCESS_COOKIE, "/api"), (REFRESH_COOKIE, "/api/v1/auth"), (CSRF_COOKIE, "/")):
        resp.delete_cookie(name, path=path)


async def login(db: AsyncSession, username: str, password: str, ip: str | None, resp: Response) -> AdminUser:
    now = datetime.now(UTC)
    user = None
    if USERNAME_RE.match(username or ""):
        user = (await db.execute(select(AdminUser).where(AdminUser.username == username))).scalar_one_or_none()
    ok = verify_password(password, user.password_hash if user else None)  # constant work for unknown users
    if user is None:
        await audit(db, None, "auth.login", "admin_user", None, {"reason": "unknown user"}, ip, "failure",
                    username=username[:64] if username else None)
        await db.commit()
        raise AppError(401, "not_authenticated", GENERIC_FAILURE)
    if user.locked_until and user.locked_until > now:
        await audit(db, user, "auth.login", "admin_user", user.id, {"reason": "locked"}, ip, "failure")
        await db.commit()
        raise AppError(401, "not_authenticated", GENERIC_FAILURE)
    if not ok or not user.is_active:
        user.failed_attempts = (user.failed_attempts or 0) + (0 if ok else 1)
        if user.failed_attempts >= MAX_FAILED:
            user.locked_until, user.failed_attempts = now + timedelta(minutes=LOCK_MINUTES), 0
        await audit(db, user, "auth.login", "admin_user", user.id,
                    {"reason": "inactive" if ok else "bad password", "locked": bool(user.locked_until and user.locked_until > now)},
                    ip, "failure")
        await db.commit()
        raise AppError(401, "not_authenticated", GENERIC_FAILURE)
    user.failed_attempts, user.locked_until, user.last_login_at = 0, None, now
    await _start_session(db, user, resp)
    await audit(db, user, "auth.login", "admin_user", user.id, {}, ip)
    await db.commit()
    return user


async def _start_session(db: AsyncSession, user: AdminUser, resp: Response) -> AdminSession:
    s = get_settings()
    refresh, csrf = new_token(), new_token()
    sess = AdminSession(user_id=user.id, refresh_hash=sha256(refresh), csrf_hash=sha256(csrf),
                        expires_at=datetime.now(UTC) + timedelta(hours=s.session_absolute_hours))
    db.add(sess)
    await db.flush()
    _set_cookies(resp, create_access_token(user.id, user.role.value, sess.id), refresh, csrf,
                 s.session_absolute_hours * 3600)
    return sess


async def refresh(db: AsyncSession, refresh_token: str | None, resp: Response) -> AdminUser:
    if not refresh_token:
        raise AppError(401, "not_authenticated", "Session expired")
    sess = (await db.execute(select(AdminSession).where(AdminSession.refresh_hash == sha256(refresh_token)))).scalar_one_or_none()
    now = datetime.now(UTC)
    if not sess or sess.revoked_at or sess.expires_at <= now or not sess.user.is_active:
        raise AppError(401, "not_authenticated", "Session expired")
    new_refresh = new_token()  # rotate refresh token; absolute lifetime unchanged
    sess.refresh_hash = sha256(new_refresh)
    _set_cookies(resp, create_access_token(sess.user.id, sess.user.role.value, sess.id), new_refresh, None,
                 int((sess.expires_at - now).total_seconds()))
    await db.commit()
    return sess.user


async def logout(db: AsyncSession, session_id: uuid.UUID, user: AdminUser, ip: str | None, resp: Response):
    await db.execute(update(AdminSession).where(AdminSession.id == session_id).values(revoked_at=datetime.now(UTC)))
    await audit(db, user, "auth.logout", "admin_user", user.id, {}, ip)
    await db.commit()
    clear_cookies(resp)


async def create_user(db: AsyncSession, username: str, password: str, role: Role) -> AdminUser:
    if not USERNAME_RE.match(username):
        raise AppError(422, "validation_error", "Username must be 3-64 letters, digits, dot, underscore or hyphen")
    errs = password_policy_errors(password)
    if errs:
        raise AppError(422, "validation_error", "Password must have " + ", ".join(errs))
    if (await db.execute(select(AdminUser).where(AdminUser.username == username))).scalar_one_or_none():
        raise AppError(409, "conflict", "Username already exists")
    u = AdminUser(username=username, password_hash=hash_password(password), role=role, is_active=True)
    db.add(u)
    await db.flush()
    return u


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(AdminSession).where(AdminSession.user_id == user_id, AdminSession.revoked_at.is_(None))
                     .values(revoked_at=datetime.now(UTC)))
