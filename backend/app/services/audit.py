"""Append-only audit log writer (NFR-SEC-11)."""
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import AdminUser, AuditLog


async def audit(db: AsyncSession, actor: AdminUser | None, action: str, target_type: str | None = None,
                target_id=None, details: dict | None = None, ip: str | None = None, result: str = "success",
                username: str | None = None) -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, actor_username=actor.username if actor else username,
                    action=action, target_type=target_type, target_id=str(target_id) if target_id else None,
                    details=details or {}, ip=ip, result=result))
