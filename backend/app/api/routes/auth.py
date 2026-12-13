"""Administrator authentication endpoints (FR-AUTH-01..05)."""
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db
from ...schemas.api import LoginRequest, MeOut
from ...security.rate_limit import client_ip, login_limit
from ...services import auth_service
from ..deps import AdminContext, current_admin

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=MeOut, dependencies=[Depends(login_limit)])
async def login(body: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    user = await auth_service.login(db, body.username, body.password, client_ip(request), response)
    return MeOut(id=str(user.id), username=user.username, role=user.role.value)


@router.post("/refresh", response_model=MeOut, dependencies=[Depends(login_limit)])
async def refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    user = await auth_service.refresh(db, request.cookies.get(auth_service.REFRESH_COOKIE), response)
    return MeOut(id=str(user.id), username=user.username, role=user.role.value)


@router.post("/logout")
async def logout(response: Response, ctx: AdminContext = Depends(current_admin), db: AsyncSession = Depends(get_db)):
    await auth_service.logout(db, ctx.session.id, ctx.user, ctx.ip, response)
    return {"status": "logged_out"}


@router.get("/me", response_model=MeOut)
async def me(ctx: AdminContext = Depends(current_admin)):
    return MeOut(id=str(ctx.user.id), username=ctx.user.username, role=ctx.user.role.value)
