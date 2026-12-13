"""Hybrid retrieval over APPROVED content: Qdrant dense + PostgreSQL full-text, fused by RRF (FR-RAG-02..05)."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..llm.ollama import OllamaClient
from .reranker import Reranker
from .vector_store import VectorStore

log = logging.getLogger("retriever")
RRF_K = 60
_TOKEN = re.compile(r"[\wঀ-৿]+", re.U)
STOP = {"the", "a", "an", "is", "are", "of", "for", "to", "in", "on", "and", "or", "what", "how", "which", "do", "does",
        "i", "my", "me", "can", "you", "your", "with", "about", "sonali", "bank", "please", "tell", "কি", "কী", "কত",
        "এর", "ও", "এবং", "আমি", "আমার", "জন্য", "সম্পর্কে", "বলুন", "কোন", "কিভাবে", "কীভাবে", "সোনালী", "ব্যাংক", "ব্যাংকের"}


@dataclass
class Candidate:
    point_id: str
    text: str
    title: str
    category: str
    source_url: str | None
    document_id: str
    last_verified_at: str | None
    publication_date: str | None = None
    dense_score: float = 0.0
    rrf: float = 0.0
    rerank: float | None = None
    via: set = field(default_factory=set)


@dataclass
class RetrievalResult:
    candidates: list[Candidate]
    timings: dict
    reranked: bool
    used_filter: str | None


def keyword_terms(q: str) -> list[str]:
    return [t for t in (m.lower() for m in _TOKEN.findall(q)) if t not in STOP and len(t) > 1][:12]


# Defence in depth (SEC: unverified content never retrieved): a vector hit is used only if its chunk is
# still approved and indexed in Postgres, the source of truth. Orphan points left by a failed delete are dropped.
LIVE_POINTS_SQL = text("""
SELECT c.point_id::text FROM chunks c
JOIN documents d ON d.id = c.document_id
     AND d.status = 'approved' AND c.version = d.approved_version AND c.indexed
WHERE c.point_id = ANY(CAST(:ids AS uuid[]))
""")

KEYWORD_SQL = text("""
SELECT c.point_id::text AS point_id, c.text, d.title, d.category::text AS category, d.source_url,
       d.id::text AS document_id, d.last_verified_at, d.publication_date,
       ts_rank_cd(c.tsv, q) AS rank
FROM chunks c
JOIN documents d ON d.id = c.document_id
     AND d.status = 'approved' AND c.version = d.approved_version AND c.indexed
, to_tsquery('simple', :tsq) q
WHERE c.tsv @@ q AND (CAST(:category AS text) IS NULL OR d.category::text = :category)
ORDER BY rank DESC
LIMIT :limit
""")


class Retriever:
    def __init__(self, embedder: OllamaClient, store: VectorStore, reranker: Reranker | None):
        self.s = get_settings()
        self.embedder, self.store, self.reranker = embedder, store, reranker

    async def keyword(self, db: AsyncSession, query: str, category: str | None, limit: int) -> list[Candidate]:
        terms = keyword_terms(query)
        if not terms:
            return []
        # OR of terms, each a prefix match; values are bound parameters (no SQL injection surface)
        tsq = " | ".join(re.sub(r"[^\wঀ-৿]", "", t) + ":*" for t in terms)
        rows = (await db.execute(KEYWORD_SQL, {"tsq": tsq, "category": category, "limit": limit})).mappings().all()
        return [Candidate(r["point_id"], r["text"], r["title"], r["category"], r["source_url"], r["document_id"],
                          r["last_verified_at"].isoformat() if r["last_verified_at"] else None,
                          r["publication_date"].isoformat() if r["publication_date"] else None, via={"keyword"})
                for r in rows]

    async def dense(self, db: AsyncSession, vector: list[float], category: str | None, limit: int) -> list[Candidate]:
        hits = await self.store.search(vector, limit, category)
        if hits:
            live = set((await db.execute(LIVE_POINTS_SQL, {"ids": [h.point_id for h in hits]})).scalars().all())
            if len(live) < len(hits):
                log.warning("dropped %d vector hits without a live approved chunk", len(hits) - len(live))
            hits = [h for h in hits if h.point_id in live]
        return [Candidate(h.point_id, h.payload.get("text", ""), h.payload.get("title", ""), h.payload.get("category", ""),
                          h.payload.get("source_url"), h.payload.get("document_id", ""), h.payload.get("last_verified_at"),
                          h.payload.get("publication_date"), dense_score=h.score, via={"dense"}) for h in hits]

    @staticmethod
    def fuse(*lists: list[Candidate]) -> list[Candidate]:
        merged: dict[str, Candidate] = {}
        for lst in lists:
            for rank, c in enumerate(lst):
                m = merged.setdefault(c.point_id, c)
                if m is not c:
                    m.via |= c.via
                    m.dense_score = max(m.dense_score, c.dense_score)
                m.rrf += 1.0 / (RRF_K + rank + 1)
        return sorted(merged.values(), key=lambda c: c.rrf, reverse=True)

    async def retrieve(self, db: AsyncSession, query: str, category: str | None) -> RetrievalResult:
        s, t = self.s, {}
        t0 = time.perf_counter()
        vec = (await self.embedder.embed([query]))[0]
        t["embed_ms"] = round((time.perf_counter() - t0) * 1000)
        t1 = time.perf_counter()
        used = category
        dense = await self.dense(db, vec, category, s.retrieval_top_n) if category else []
        kw = await self.keyword(db, query, category, s.retrieval_top_n) if category else []
        if len(dense) < 2:  # FR-RAG-04 fallback: unfiltered search
            used = None
            dense = await self.dense(db, vec, None, s.retrieval_top_n)
            kw = await self.keyword(db, query, None, s.retrieval_top_n)
        t["search_ms"] = round((time.perf_counter() - t1) * 1000)
        fused = self.fuse(dense, kw)[: s.rerank_candidates]
        t2 = time.perf_counter()
        scores = await self.reranker.score(query, [f"{c.title}\n{c.text}" for c in fused]) if self.reranker else None
        t["rerank_ms"] = round((time.perf_counter() - t2) * 1000)
        if scores is not None:
            for c, sc in zip(fused, scores):
                c.rerank = sc
            kept = [c for c in sorted(fused, key=lambda c: c.rerank or 0, reverse=True) if (c.rerank or 0) >= s.rerank_min_score]
        else:  # fallback: fused order, require some semantic similarity
            kept = [c for c in fused if c.dense_score >= s.dense_min_score]
        t["retrieval_ms"] = round((time.perf_counter() - t0) * 1000)
        return RetrievalResult(kept[: s.rerank_top_k], t, scores is not None, used)
