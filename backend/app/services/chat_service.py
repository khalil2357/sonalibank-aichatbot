"""Chat orchestration: screen -> language -> intent -> retrieve -> generate -> validate -> persist (SRS 4.1, 4.2)."""
from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import metrics
from ..core.cache import cache_get, cache_set, get_index_version
from ..core.config import get_settings
from ..core.logging import log_event
from ..db.models import Conversation, Message
from ..llm.ollama import LLMUnavailable, OllamaClient
from ..pipeline.clean import detect_language
from ..rag import prompts
from ..rag.classifier import CATEGORY_FOR_INTENT, classify
from ..rag.context import Source, build_context
from ..rag.directory import format_records, lookup
from ..rag.retriever import Retriever
from ..rag.validator import validate
from ..security.input_guard import screen

log = logging.getLogger("chat")


@dataclass
class ChatAnswer:
    answer: str
    language: str
    intent: str
    citations: list[dict] = field(default_factory=list)
    last_verified: str | None = None
    refused: bool = False
    flags: dict = field(default_factory=dict)
    timings: dict = field(default_factory=dict)
    conversation_id: str | None = None
    message_id: str | None = None


def resolve_language(text: str, requested: str) -> str:
    if requested in ("bn", "en"):
        return requested
    return "bn" if detect_language(text) in ("bn", "mixed") else "en"


def _norm_q(q: str) -> str:
    return re.sub(r"[\s?!.।,]+", " ", q.lower()).strip()


def _last_verified(sources: list[Source]) -> str | None:
    dates = [s.last_verified_at[:10] for s in sources if s.last_verified_at]
    return min(dates) if dates else None


def _footer(lang: str, date: str | None) -> str:
    return f"\n\n{prompts.VERIFIED_LABEL[lang]}: {date}" if date else ""


class ChatService:
    def __init__(self, llm: OllamaClient, retriever: Retriever):
        self.s = get_settings()
        self.llm, self.retriever = llm, retriever

    # ------------------------------------------------------------------ preparation (shared)
    async def prepare(self, db: AsyncSession, raw: str, requested_lang: str):
        """Returns (early ChatAnswer | None, state). The state carries everything generation needs."""
        t0 = time.perf_counter()
        sc = screen(raw)
        lang = resolve_language(sc.text, requested_lang)
        flags: dict = {"masked": True} if sc.masked else {}
        if sc.injection:
            metrics.INJECTION_BLOCKED.inc()
            log_event(log, "prompt injection blocked", pattern=sc.injection[:40])
            return ChatAnswer(prompts.INJECTION_REFUSAL[lang], lang, "blocked", refused=True,
                              flags={**flags, "injection": True}), None
        intent = classify(sc.text)
        prefix = prompts.SENSITIVE_WARNING[lang] + "\n\n" if sc.masked else ""
        if intent == "greeting":
            return ChatAnswer(prefix + prompts.GREETING[lang], lang, intent, flags=flags), None
        if intent == "out_of_scope":
            return ChatAnswer(prefix + prompts.OUT_OF_SCOPE[lang], lang, intent, refused=True, flags=flags), None

        version = await get_index_version()
        ckey = f"sbl:ans:{version}:{prompts.PROMPT_VERSION}:{hashlib.sha256(f'{lang}|{_norm_q(sc.text)}'.encode()).hexdigest()}"
        if version >= 0 and not sc.masked:
            cached = await cache_get(ckey)
            if cached:
                metrics.CACHE_HITS.inc()
                ans = ChatAnswer(**{**cached, "flags": {**cached.get("flags", {}), "cached": True}})
                ans.timings = {"total_ms": round((time.perf_counter() - t0) * 1000)}
                return ans, None

        category = CATEGORY_FOR_INTENT.get(intent)
        try:
            res = await self.retriever.retrieve(db, sc.text, category)
        except LLMUnavailable:
            return ChatAnswer(prompts.SERVICE_UNAVAILABLE[lang], lang, intent, refused=True,
                              flags={**flags, "unavailable": True}), None
        metrics.RETRIEVAL_SECONDS.observe(res.timings["retrieval_ms"] / 1000)
        items = [{"title": c.title, "source_url": c.source_url, "category": c.category, "text": c.text,
                  "last_verified_at": c.last_verified_at, "document_id": c.document_id,
                  "publication_date": c.publication_date} for c in res.candidates]
        if intent in ("atm", "branch"):
            recs, src = await lookup(db, intent, sc.text)
            if recs and src:
                items.insert(0, {**src, "text": format_records(intent, recs)})
        ctx, sources = build_context(items, self.s.context_token_budget)
        timings = dict(res.timings)
        if not sources:
            metrics.REFUSALS.labels("no_context").inc()
            return ChatAnswer(prefix + prompts.UNAVAILABLE[lang], lang, intent, refused=True, flags=flags,
                              timings=timings), None
        state = {"lang": lang, "intent": intent, "question": sc.text, "ctx": ctx, "sources": sources, "flags": flags,
                 "prefix": prefix, "timings": timings, "cache_key": ckey if version >= 0 and not sc.masked else None,
                 "t0": t0, "reranked": res.reranked}
        return None, state

    def _user_prompt(self, st) -> str:
        return prompts.USER_TEMPLATE.format(sources=st["ctx"], question=st["question"],
                                            language_name=prompts.LANGUAGE_NAME[st["lang"]])

    async def finalise(self, st, raw_answer: str) -> ChatAnswer:
        lang, sources = st["lang"], st["sources"]
        v = validate(raw_answer, st["ctx"], st["question"], len(sources))
        flags = dict(st["flags"])
        if not v.ok:
            metrics.VALIDATION_FAILURES.inc()
            log_event(log, "answer failed validation", problems=v.problems)
            flags["validation"] = v.problems
            text, cited, refused = prompts.SAFE_ANSWER[lang], sources, False
        elif v.refused:
            metrics.REFUSALS.labels("model").inc()
            text, cited, refused = prompts.UNAVAILABLE[lang], [], True
        else:
            text = v.answer
            cited = [s for s in sources if s.n in v.cited] or sources
            refused = False
        lv = _last_verified(cited) if cited else None
        if not refused:
            text = text + _footer(lang, lv)
        ans = ChatAnswer(st["prefix"] + text, lang, st["intent"], [s.citation() for s in cited], lv, refused, flags,
                         st["timings"])
        ans.timings["total_ms"] = round((time.perf_counter() - st["t0"]) * 1000)
        if st["cache_key"] and v.ok and not refused:
            await cache_set(st["cache_key"], {k: getattr(ans, k) for k in
                                              ("answer", "language", "intent", "citations", "last_verified", "refused",
                                               "flags")}, self.s.answer_cache_ttl)
        return ans

    # ------------------------------------------------------------------ non-streaming
    async def answer(self, db: AsyncSession, raw: str, requested_lang: str = "auto") -> ChatAnswer:
        early, st = await self.prepare(db, raw, requested_lang)
        if early:
            return early
        t = time.perf_counter()
        try:
            out = await self.llm.generate(prompts.system_prompt(st["lang"]), self._user_prompt(st))
        except LLMUnavailable:
            return ChatAnswer(prompts.SERVICE_UNAVAILABLE[st["lang"]], st["lang"], st["intent"], refused=True,
                              flags={"unavailable": True})
        st["timings"]["llm_ms"] = round((time.perf_counter() - t) * 1000)
        metrics.LLM_SECONDS.observe(st["timings"]["llm_ms"] / 1000)
        return await self.finalise(st, out)

    # ------------------------------------------------------------------ streaming
    async def stream(self, db: AsyncSession, raw: str, requested_lang: str = "auto") -> AsyncIterator[dict]:
        """Yields {"type": "meta"|"delta"|"final", ...}. Deltas are provisional; "final" carries the validated
        answer which the client must display in place of the streamed draft.
        "status" events report real progress (searching -> reading -> writing -> checking) so the client can
        show what is happening while the local model works."""
        yield {"type": "status", "stage": "searching"}
        early, st = await self.prepare(db, raw, requested_lang)
        if early:
            yield {"type": "final", "answer": early}
            return
        yield {"type": "meta", "language": st["lang"], "intent": st["intent"]}
        seen: set[str] = set()
        titles = [x.title for x in st["sources"] if not (x.title in seen or seen.add(x.title))]
        yield {"type": "status", "stage": "reading", "count": len(titles), "titles": titles[:4]}
        yield {"type": "status", "stage": "writing"}
        t = time.perf_counter()
        parts: list[str] = []
        try:
            async for piece in self.llm.stream(prompts.system_prompt(st["lang"]), self._user_prompt(st)):
                if not parts:
                    st["timings"]["first_token_ms"] = round((time.perf_counter() - t) * 1000)
                parts.append(piece)
                yield {"type": "delta", "text": piece}
        except LLMUnavailable:
            yield {"type": "final", "answer": ChatAnswer(prompts.SERVICE_UNAVAILABLE[st["lang"]], st["lang"],
                                                         st["intent"], refused=True, flags={"unavailable": True})}
            return
        st["timings"]["llm_ms"] = round((time.perf_counter() - t) * 1000)
        yield {"type": "status", "stage": "checking"}
        metrics.LLM_SECONDS.observe(st["timings"]["llm_ms"] / 1000)
        from ..llm.ollama import strip_think
        yield {"type": "final", "answer": await self.finalise(st, strip_think("".join(parts)))}


# ---------------------------------------------------------------------- persistence (session-scoped)
def session_hash(session_id: str) -> str:
    return hashlib.sha256(session_id.encode()).hexdigest()


async def persist_exchange(db: AsyncSession, sess: str, conversation_id: str | None, question: str,
                           ans: ChatAnswer) -> ChatAnswer:
    shash = session_hash(sess)
    conv = None
    if conversation_id:
        try:
            conv = (await db.execute(select(Conversation).where(Conversation.id == uuid.UUID(conversation_id),
                                                                Conversation.session_hash == shash))).scalar_one_or_none()
        except ValueError:
            conv = None
    if conv is None:
        masked_q = screen(question).text
        conv = Conversation(session_hash=shash, title=masked_q[:80])
        db.add(conv)
        await db.flush()
    db.add(Message(conversation_id=conv.id, role="user", content=screen(question).text, language=ans.language,
                   intent=ans.intent, flags={"masked": True} if ans.flags.get("masked") else {}))
    await db.flush()
    m = Message(conversation_id=conv.id, role="assistant", content=ans.answer, language=ans.language,
                intent=ans.intent, citations=ans.citations, latency_ms=ans.timings.get("total_ms"),
                flags={k: v for k, v in ans.flags.items() if k in ("cached", "validation", "injection", "unavailable")})
    db.add(m)
    conv.updated_at = conv.updated_at  # touch
    await db.flush()
    await db.commit()
    ans.conversation_id, ans.message_id = str(conv.id), str(m.id)
    return ans
