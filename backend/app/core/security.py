"""Password hashing (Argon2id), password policy, JWT access tokens, random tokens and hashing."""
import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import get_settings

_ph = PasswordHasher()  # Argon2id, t=3, m=64 MiB, p=4
_DUMMY_HASH = _ph.hash("timing-equaliser-not-a-password")
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,64}$")


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    try:
        return _ph.verify(hashed or _DUMMY_HASH, pw) and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def password_policy_errors(pw: str) -> list[str]:
    errs = []
    if len(pw) < 12:
        errs.append("at least 12 characters")
    if len(pw) > 128:
        errs.append("at most 128 characters")
    classes = sum(bool(re.search(p, pw)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if classes < 3:
        errs.append("at least three of: lowercase, uppercase, digit, symbol")
    return errs


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def create_access_token(user_id: uuid.UUID, role: str, session_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "role": role, "sid": str(session_id), "iat": now,
               "exp": now + timedelta(minutes=s.access_token_minutes), "typ": "access"}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        return data if data.get("typ") == "access" else None
    except jwt.PyJWTError:
        return None
