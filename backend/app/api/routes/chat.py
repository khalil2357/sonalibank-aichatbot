"""Public chat API (FR-CHAT-01..08). Anonymous, rate-limited, session-scoped. No admin dependencies here."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import get_settings
from ...core.errors import AppError
from ...core.security import new_token
from ...db.models import Conversation, Feedback, Message
from ...db.session import get_db, session_factory
from ...schemas.api import ChatRequest, ChatResponse, ConversationOut, FeedbackRequest, HistoryMessage
from ...security.rate_limit import chat_limit, public_limit
from ...services.chat_service import ChatAnswer, persist_exchange, session_hash

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])
SESSION_COOKIE = "sbl_chat_sid"

SUGGESTIONS = {
    "en": ["What documents do I need for a personal loan?", "What deposit schemes does Sonali Bank offer?",
           "Where are Sonali Bank ATMs in Barguna?", "How can I receive foreign remittance?",
           "What is the Sonali eWallet?", "Which branches are open 24 hours?"],
    "bn": ["ব্যক্তিগত ঋণের জন্য কী কী কাগজপত্র লাগে?", "সোনালী ব্যাংকের আমানত প্রকল্পগুলো কী কী?",
           "বরগুনায় সোনালী ব্যাংকের এটিএম কোথায়?", "বিদেশ থেকে রেমিট্যান্স কিভাবে পাবো?",
           "সোনালী ই-ওয়ালেট কী?", "কোন শাখাগুলো ২৪ ঘণ্টা খোলা থাকে?"],
}


def _session(request: Request, response: Response) -> str:
    """Server-issued random session id in an HttpOnly cookie (SEC-05); never accepted from the body."""
    sid = request.cookies.get(SESSION_COOKIE)
    if not sid or len(sid) < 32 or len(sid) > 64:
        sid = new_token(24)
        response.set_cookie(SESSION_COOKIE, sid, httponly=True, samesite="lax", secure=get_settings().cookie_secure,
                            path="/api/v1/chat", max_age=get_settings().chat_retention_days * 86400)
    return sid


def _out(a: ChatAnswer) -> dict:
    return ChatResponse(answer=a.answer, language=a.language, intent=a.intent, citations=a.citations,
                        last_verified=a.last_verified, refused=a.refused, conversation_id=a.conversation_id,
                        message_id=a.message_id, cached=bool(a.flags.get("cached")), timings=a.timings).model_dump()


@router.post("", response_model=ChatResponse, dependencies=[Depends(chat_limit)])
async def chat(body: ChatRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    sid = _session(request, response)
    ans = await request.app.state.services.chat.answer(db, body.message, body.language)
    ans = await persist_exchange(db, sid, str(body.conversation_id) if body.conversation_id else None, body.message, ans)
    return _out(ans)


@router.post("/stream", dependencies=[Depends(chat_limit)])
async def chat_stream(body: ChatRequest, request: Request):
    """Server-Sent Events: `meta`, provisional `delta` chunks, then `final` with the validated answer."""
    cookie_resp = Response()
    sid = _session(request, cookie_resp)
    svc = request.app.state.services.chat

    async def events():
        async with session_factory()() as db:
            async for ev in svc.stream(db, body.message, body.language):
                if ev["type"] == "final":
                    ans = await persist_exchange(db, sid, str(body.conversation_id) if body.conversation_id else None,
                                                 body.message, ev["answer"])
                    yield f"event: final\ndata: {json.dumps(_out(ans), ensure_ascii=False)}\n\n"
                else:
                    yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    resp = StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    for k, v in cookie_resp.headers.items():
        if k.lower() == "set-cookie":
            resp.headers.append("set-cookie", v)
    return resp


@router.get("/history", response_model=list[ConversationOut], dependencies=[Depends(public_limit)])
async def history(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    sid = _session(request, response)
    convs = (await db.execute(select(Conversation).where(Conversation.session_hash == session_hash(sid))
                              .order_by(Conversation.updated_at.desc()).limit(50))).scalars().all()
    out = []
    for c in convs:
        msgs = (await db.execute(select(Message).where(Message.conversation_id == c.id)
                                 .order_by(Message.created_at))).scalars().all()
        out.append(ConversationOut(id=str(c.id), title=c.title, created_at=c.created_at, updated_at=c.updated_at,
                                   messages=[HistoryMessage(id=str(m.id), role=m.role, content=m.content,
                                                            language=m.language, intent=m.intent,
                                                            citations=m.citations or [], created_at=m.created_at)
                                             for m in msgs]))
    return out


@router.delete("/history", dependencies=[Depends(public_limit)])
async def clear_history(request: Request, response: Response, conversation_id: uuid.UUID | None = None,
                        db: AsyncSession = Depends(get_db)):
    sid = _session(request, response)
    stmt = delete(Conversation).where(Conversation.session_hash == session_hash(sid))
    if conversation_id:
        stmt = stmt.where(Conversation.id == conversation_id)
    res = await db.execute(stmt)
    await db.commit()
    return {"deleted": res.rowcount}


@router.post("/feedback", dependencies=[Depends(public_limit)])
async def feedback(body: FeedbackRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    sid = _session(request, response)
    msg = (await db.execute(select(Message).join(Conversation).where(
        Message.id == body.message_id, Message.role == "assistant",
        Conversation.session_hash == session_hash(sid)))).scalar_one_or_none()
    if msg is None:  # other sessions' messages are indistinguishable from non-existent ones
        raise AppError(404, "not_found", "Message not found")
    existing = (await db.execute(select(Feedback).where(Feedback.message_id == msg.id))).scalar_one_or_none()
    comment = body.comment.strip()[:500] if body.comment else None
    if existing:
        existing.rating, existing.comment = body.rating, comment
    else:
        db.add(Feedback(message_id=msg.id, rating=body.rating, comment=comment))
    await db.commit()
    return {"status": "recorded"}


@router.get("/suggestions", dependencies=[Depends(public_limit)])
async def suggestions(language: str = "en"):
    return {"language": language if language in SUGGESTIONS else "en",
            "suggestions": SUGGESTIONS.get(language, SUGGESTIONS["en"])}
