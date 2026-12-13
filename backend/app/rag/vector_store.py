"""Qdrant vector store: versioned collections behind an alias (FR-IDX-03), payload filters (RAG-03)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qm

from ..core.config import Settings, get_settings

NS = uuid.UUID("6f1c7c52-3b1e-4b8e-9a51-5b0a5c9d3e11")


def point_id(document_id, version: int, chunk_index: int) -> uuid.UUID:
    return uuid.uuid5(NS, f"{document_id}:{version}:{chunk_index}")


@dataclass
class Hit:
    point_id: str
    score: float
    payload: dict


class VectorStore:
    def __init__(self, settings: Settings | None = None, client: AsyncQdrantClient | None = None,
                 alias: str | None = None):
        self.s = settings or get_settings()
        self.client = client or AsyncQdrantClient(url=self.s.qdrant_url, timeout=10)
        self.alias = alias or self.s.qdrant_collection_alias

    async def health(self) -> bool:
        try:
            await self.client.get_collections()
            return True
        except Exception:
            return False

    async def current_collection(self) -> str | None:
        aliases = await self.client.get_aliases()
        for a in aliases.aliases:
            if a.alias_name == self.alias:
                return a.collection_name
        return None

    async def create_collection(self, name: str) -> None:
        await self.client.create_collection(
            name, vectors_config=qm.VectorParams(size=self.s.embedding_dim, distance=qm.Distance.COSINE),
            optimizers_config=qm.OptimizersConfigDiff(default_segment_number=2),
            hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=128))
        for f in ("category", "language", "document_id"):
            await self.client.create_payload_index(name, f, qm.PayloadSchemaType.KEYWORD)

    async def ensure(self) -> str:
        """Ensure the alias points to a collection; create sbl_kb_v1 when none exists."""
        cur = await self.current_collection()
        if cur:
            return cur
        name = f"{self.alias}_v1"
        existing = {c.name for c in (await self.client.get_collections()).collections}
        if name not in existing:
            await self.create_collection(name)
        await self.switch_alias(name)
        return name

    async def switch_alias(self, name: str) -> str | None:
        old = await self.current_collection()
        ops: list = []
        if old:
            ops.append(qm.DeleteAliasOperation(delete_alias=qm.DeleteAlias(alias_name=self.alias)))
        ops.append(qm.CreateAliasOperation(create_alias=qm.CreateAlias(collection_name=name, alias_name=self.alias)))
        await self.client.update_collection_aliases(change_aliases_operations=ops)
        return old

    async def upsert(self, points: list[tuple[uuid.UUID, list[float], dict]], collection: str | None = None) -> None:
        if not points:
            return
        await self.client.upsert(collection or self.alias, wait=True,
                                 points=[qm.PointStruct(id=str(i), vector=v, payload=p) for i, v, p in points])

    async def delete_document(self, document_id, collection: str | None = None) -> None:
        await self.client.delete(collection or self.alias, wait=True, points_selector=qm.FilterSelector(
            filter=qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=str(document_id)))])))

    async def document_ids(self, collection: str | None = None) -> set[str]:
        """All document_ids present in the collection (payload-only scroll)."""
        out, offset = set(), None
        while True:
            pts, offset = await self.client.scroll(collection or self.alias, limit=1000, offset=offset,
                                                   with_payload=["document_id"], with_vectors=False)
            out.update(str((p.payload or {}).get("document_id")) for p in pts)
            if offset is None:
                return out

    async def delete_points(self, ids: list, collection: str | None = None) -> None:
        if ids:
            await self.client.delete(collection or self.alias, wait=True,
                                     points_selector=qm.PointIdsList(points=[str(i) for i in ids]))

    async def search(self, vector: list[float], limit: int, category: str | None = None) -> list[Hit]:
        flt = None
        if category:
            flt = qm.Filter(must=[qm.FieldCondition(key="category", match=qm.MatchValue(value=category))])
        res = await self.client.query_points(self.alias, query=vector, limit=limit, query_filter=flt,
                                             with_payload=True, search_params=qm.SearchParams(hnsw_ef=128))
        return [Hit(str(p.id), p.score, p.payload or {}) for p in res.points]

    async def count(self) -> int:
        try:
            return (await self.client.count(self.alias, exact=True)).count
        except Exception:
            return 0
