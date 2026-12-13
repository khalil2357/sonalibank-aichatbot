"""Context builder: numbered, delimited, budgeted source blocks (FR-RAG-06, RAG-05/06)."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape

from ..pipeline.injection import neutralise


def approx_tokens(text: str) -> int:
    # conservative: Bengali script tokenises to more tokens per character than Latin
    bn = sum(1 for ch in text if "ঀ" <= ch <= "৿")
    return int(bn / 1.6 + (len(text) - bn) / 3.5) + 1


@dataclass
class Source:
    n: int
    title: str
    url: str | None
    category: str
    last_verified_at: str | None
    text: str
    document_id: str
    publication_date: str | None = None

    def citation(self) -> dict:
        return {"id": self.n, "title": self.title, "url": self.url, "category": self.category,
                "last_verified_at": self.last_verified_at, "publication_date": self.publication_date,
                "excerpt": self.text[:300]}


def build_context(items: list[dict], budget: int) -> tuple[str, list[Source]]:
    """items: dicts with title, source_url, category, last_verified_at, text, document_id."""
    sources: list[Source] = []
    blocks, used, seen = [], 0, set()
    for it in items:
        body = neutralise(it["text"].strip())
        key = body[:200]
        if not body or key in seen:
            continue
        cost = approx_tokens(body) + 40
        if used + cost > budget and sources:
            continue
        seen.add(key)
        n = len(sources) + 1
        src = Source(n, it["title"], it.get("source_url"), it.get("category", ""), it.get("last_verified_at"), body,
                     it.get("document_id", ""), it.get("publication_date"))
        sources.append(src)
        blocks.append(f'<source id="{n}" title="{escape(src.title, quote=True)}" category="{src.category}">\n'
                      f"{body}\n</source>")
        used += cost
    return "\n\n".join(blocks), sources
