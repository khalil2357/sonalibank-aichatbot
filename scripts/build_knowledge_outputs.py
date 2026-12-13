#!/usr/bin/env python
"""Generate the knowledge-base deliverables from the database (approved content only):

  data/structured/*.json, data/metadata/verification.json      (export_structured)
  data/reports/knowledge/<Category>.md + .pdf                   (seven categorised knowledge documents)
  data/reports/collection_report.md/.pdf, data_quality_report.md/.pdf

Every value is copied from an approved record; nothing is inferred. Missing values are printed as
"Not stated in source". All counts are computed from the database at generation time.

Usage: python scripts/build_knowledge_outputs.py
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts" / "pdf"))

from sqlalchemy import func, select, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import (Chunk, CollectionRun, Document, DocumentVersion, KnowledgeRecord,  # noqa: E402
                           Status)
from app.db.session import init_engine, session_factory  # noqa: E402
from app.services import reports_service  # noqa: E402
from app.services.knowledge_service import export_structured  # noqa: E402
from md_to_pdf import render  # noqa: E402

NA = "Not stated in source"
TODAY = datetime.now(UTC)
DATE = f"{TODAY.day} {TODAY:%B %Y}"
OUT = ROOT / "data" / "reports"
MAX_CELL = 1500
# characters missing from Times New Roman -> typographic equivalents it has (content unchanged)
GLYPH_MAP = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-", "\u00a0": " ",
                           "\u200b": "", "\u2009": " ", "\u202f": " ", "\uffff": "", "\ufffe": ""})


def clean(v) -> str:
    if v is None or v == "" or v == []:
        return NA
    if isinstance(v, list):
        v = "; ".join(str(x).strip() for x in v if str(x).strip())
    s = str(v).translate(GLYPH_MAP)
    s = re.sub(r"\s+", " ", s).strip().replace("|", "/").replace("`", "'").replace("*", "")
    if len(s) > MAX_CELL:
        s = s[:MAX_CELL].rsplit(" ", 1)[0] + " [shortened here; full text in the source document]"
    return s or NA


def front(title: str, doc_id: str, n: int, what: str) -> str:
    return f"""---
title: {title}
subtitle: Sonali Bank PLC - Verified Knowledge Base Extract
doc_id: {doc_id}
version: 1.0
status: Generated from approved knowledge records
date: {DATE}
prepared_by: Sonali Bank AI Knowledge System (automated export); content approved by a Knowledge Administrator
classification: Internal - Knowledge Base
history:
  - 1.0 | {DATE} | Generated from {n} approved {what} | build_knowledge_outputs.py
---
"""


def about(n: int, what: str) -> str:
    return f"""# 1. About this Document

This document is generated from the approved records of the Sonali Bank AI knowledge base on {DATE}. It contains {n} approved {what}. Only content that a Knowledge Administrator has verified against the official source is included; pending, rejected and archived content is excluded.

Values are reproduced as they appear in the official source. Where a source does not state a value, the entry reads "{NA}". No information has been added, estimated or inferred. Each entry gives its official source address and the date it was last verified, so it can be checked against the original.

Customers should confirm current rates, charges and conditions with a branch or the official hotline 16639 (+880 9610016639) before making decisions.
"""


def src_line(env: dict) -> list[tuple[str, str]]:
    return [("Official source", clean(env.get("source_url"))), ("Document version", str(env.get("document_version"))),
            ("Last verified", clean(env.get("last_verification_date")))]


PRODUCT_FIELDS = [("summary", "Summary"), ("interest_rate_text", "Interest / profit rate"),
                  ("loan_amount_text", "Loan amount"), ("tenure_text", "Tenure"), ("eligibility", "Eligibility"),
                  ("required_documents", "Required documents"), ("features", "Features"),
                  ("conditions", "Conditions"), ("key_figures", "Key figures stated in the source")]


def kv_table(rows: list[tuple[str, str]]) -> str:
    return "| Field | Value |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows) + "\n"


def product_doc(title: str, doc_id: str, recs: list[dict], what: str) -> str:
    def has_content(r):
        return any(clean(r["data"].get(k)) != NA for k, _ in PRODUCT_FIELDS)
    empty = [r for r in recs if not has_content(r)]
    recs = [r for r in recs if has_content(r)]
    md = [front(title, doc_id, len(recs), what), about(len(recs), what), "# 2. Summary\n",
          "| No. | Name | Last verified |\n|---|---|---|"]
    for i, r in enumerate(recs, 1):
        md.append(f"| {i} | {clean(r['title'])} | {clean(r.get('last_verification_date'))} |")
    if empty:
        md.append("\nApproved sources that state no product details (listed for completeness, not reproduced): " +
                  "; ".join(f"{clean(r['title'])} ({clean(r.get('source_url'))})" for r in empty) + ".")
    md.append("\n# 3. Details\n")
    for i, r in enumerate(recs, 1):
        d = r["data"]
        rows = [(label, clean(d.get(k))) for k, label in PRODUCT_FIELDS if k in d]
        rows = [x for x in rows if x[1] != NA] or [("Content", NA)]
        md.append(f"## 3.{i} {clean(r['title'])}\n")
        md.append(kv_table(rows + src_line(r)))
    return "\n".join(md)


def directory_doc(title: str, doc_id: str, recs: list[dict], what: str, groups_key: str | None,
                  columns: list[tuple[str, str]]) -> str:
    md = [front(title, doc_id, len(recs), what), about(len(recs), what)]
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        groups[clean(r["data"].get(groups_key)) if groups_key else "All"].append(r)
    labels = {"ad_branch": "Authorised Dealer (AD) branches", "swift_branch": "SWIFT-enabled branches",
              "islami_window": "Islami banking windows", "extended_hours": "Branches with extended hours",
              "treasury": "Treasury", "branch": "Branches"}
    md.append("# 2. Summary\n\n| Group | Entries |\n|---|---|")
    for g in sorted(groups):
        md.append(f"| {labels.get(g, g)} | {len(groups[g])} |")
    sources = sorted({r.get("source_url") or "" for r in recs})
    md.append("\nOfficial sources: " + "; ".join(s for s in sources if s) + "\n")
    for n, g in enumerate(sorted(groups), 3):
        rs = groups[g]
        cols = [(k, h) for k, h in columns if any(r["data"].get(k) for r in rs)]
        md.append(f"# {n}. {labels.get(g, g)}\n")
        md.append("| No. | " + " | ".join(h for _, h in cols) + " |")
        md.append("|---|" + "---|" * len(cols))
        for i, r in enumerate(sorted(rs, key=lambda r: (str(r["data"].get("district") or ""), str(r["data"].get("name") or ""))), 1):
            md.append(f"| {i} | " + " | ".join(clean(r["data"].get(k)) for k, _ in cols) + " |")
        md.append("")
    return "\n".join(md)


def faq_doc(recs: list[dict]) -> str:
    md = [front("Banking FAQ", "SBL-KB-FAQ-001", len(recs), "questions and answers"),
          about(len(recs), "questions and answers"), "# 2. Questions and Answers\n"]
    for i, r in enumerate(recs, 1):
        d = r["data"]
        md.append(f"## 2.{i} {clean(d.get('question'))}\n")
        md.append(clean(d.get("answer")) + "\n")
        md.append(f"Source: {clean(r.get('source_url'))} (last verified {clean(r.get('last_verification_date'))})\n")
    return "\n".join(md)


async def collection_report(db, now: str) -> str:
    s = get_settings()
    sources = json.loads((s.data_dir / "metadata" / "sources.json").read_text())
    logs = json.loads((s.data_dir / "metadata" / "collection_logs.json").read_text())
    seeds = json.loads((s.data_dir / "metadata" / "seed_urls.json").read_text())
    n_seeds = len(seeds["seeds"]) if isinstance(seeds, dict) and "seeds" in seeds else len(seeds)
    ev = Counter()
    reasons = Counter()
    skipped_examples: dict[str, list[str]] = defaultdict(list)
    for run in logs:
        for e in run.get("events", []):
            ev[e.get("outcome") or "other"] += 1
            r = e.get("reason")
            if r and e.get("outcome") not in ("new", "new_version", "unchanged"):
                key = f"{e.get('outcome')}: {str(r)[:60]}"
                reasons[key] += 1
                if len(skipped_examples[key]) < 2 and e.get("url"):
                    skipped_examples[key].append(e["url"])
    by_type = Counter(v.get("content_type") for v in sources.values())
    status = Counter(str(v.get("last_status")) for v in sources.values())
    versions = sum(len(v.get("versions", [])) for v in sources.values())
    docs = (await db.execute(select(Document).order_by(Document.category, Document.title))).scalars().all()
    runs = (await db.execute(select(CollectionRun).order_by(CollectionRun.started_at))).scalars().all()
    md = [f"""---
title: Data Collection Report
subtitle: Sonali Bank AI Knowledge Base - Public Information Collection
doc_id: SBL-AICB-RPT-COL-001
version: 1.0
status: Generated from collection logs and the knowledge base
date: {DATE}
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance; figures generated by build_knowledge_outputs.py
classification: Internal - Project Documentation
history:
  - 1.0 | {DATE} | First collection report | build_knowledge_outputs.py
---

# 1. Scope and Method

Information was collected only from Sonali Bank PLC's public website (hosts: {", ".join(s.collector_allowed_hosts)}). The collector reads robots.txt before any request and does not request disallowed paths; if robots.txt cannot be read, nothing is collected. Requests are made one at a time with a {s.collector_delay_seconds:g}-second delay, to a maximum depth of {s.collector_max_depth} links from {n_seeds} seed addresses and at most {s.collector_max_pages} pages per run. No login, form submission, customer data or non-public system was accessed. Original files are stored unchanged under a content hash and are never overwritten.

All figures in this report were computed from the collection logs and the knowledge base on {now}.

# 2. Collection Runs

| Started (UTC) | Events logged | Outcome summary |
|---|---|---|"""]
    for run in logs:
        summ = ", ".join(f"{k} {v}" for k, v in (run.get("summary") or {}).items()) or "re-ingest of stored files (no web requests)"
        md.append(f"| {run['started_at'][:16].replace('T', ' ')} | {len(run.get('events', []))} | {summ} |")
    md.append(f"""
Database collection-run records: {len(runs)}. Events recorded across runs: {sum(ev.values())}.

| Event outcome | Count |
|---|---|""")
    for k, v in ev.most_common():
        md.append(f"| {k} | {v} |")
    md.append(f"""
# 3. Source Inventory

Distinct source addresses tracked: {len(sources)}. Stored file versions: {versions}.

| Content type | Sources |
|---|---|""")
    for k, v in by_type.most_common():
        md.append(f"| {k} | {v} |")
    md.append("\n| Last HTTP status | Sources |\n|---|---|")
    for k, v in status.most_common():
        md.append(f"| {k} | {v} |")
    md.append("\n# 4. Skipped and Excluded Addresses\n\n| Reason | Occurrences | Example |\n|---|---|---|")
    for k, v in reasons.most_common(25):
        md.append(f"| {clean(k)} | {v} | {clean(', '.join(skipped_examples[k]) or '-')} |")
    md.append(f"""
# 5. Documents in the Knowledge Base

Documents: {len(docs)}.

| No. | Title | Category | Type | Status |
|---|---|---|---|---|""")
    for i, d in enumerate(docs, 1):
        md.append(f"| {i} | {clean(d.title)[:90]} | {d.category.value} | {d.source_type.value} | {d.status.value} |")
    return "\n".join(md)


async def quality_report(db, now: str, export_counts: dict) -> str:
    q = await reports_service.quality(db)
    docs = (await db.execute(select(Document, DocumentVersion).join(DocumentVersion, (DocumentVersion.document_id == Document.id)
                                                                     & (DocumentVersion.version == Document.current_version)))).all()
    st = Counter(d.status.value for d, _ in docs)
    ext = Counter(v.extraction_status.value for _, v in docs)
    flags = Counter(k for d, _ in docs for k in (d.flags or {}) if k != "pages")
    rec = (await db.execute(select(KnowledgeRecord.record_type, KnowledgeRecord.status, func.count())
                            .group_by(KnowledgeRecord.record_type, KnowledgeRecord.status))).all()
    chunks = (await db.execute(select(func.count(), func.avg(Chunk.char_count), func.min(Chunk.char_count), func.max(Chunk.char_count))
                               .where(Chunk.indexed))).one()
    chunk_lang = (await db.execute(select(Chunk.language, func.count()).where(Chunk.indexed).group_by(Chunk.language))).all()
    nulls = (await db.execute(text("""
        SELECT record_type, key, count(*) FILTER (WHERE value = 'null'::jsonb OR value = '""'::jsonb) AS empty, count(*) AS total
        FROM knowledge_records, jsonb_each(data) WHERE status = 'approved' AND record_type IN ('branch','atm')
        GROUP BY 1, 2 ORDER BY 1, 2"""))).all()
    md = [f"""---
title: Data Quality Report
subtitle: Sonali Bank AI Knowledge Base - Extraction, Verification and Index Quality
doc_id: SBL-AICB-RPT-DQ-001
version: 1.0
status: Generated from the knowledge base
date: {DATE}
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance; figures generated by build_knowledge_outputs.py
classification: Internal - Project Documentation
history:
  - 1.0 | {DATE} | First data quality report | build_knowledge_outputs.py
---

# 1. Summary

All figures were computed from the knowledge base on {now}. Documents: {len(docs)}. Indexed chunks: {chunks[0]}.

| Verification status | Documents |
|---|---|"""]
    for k in ("approved", "pending", "rejected", "archived"):
        md.append(f"| {k} | {st.get(k, 0)} |")
    md.append("\n| Extraction status (current version) | Documents |\n|---|---|")
    for k, v in ext.most_common():
        md.append(f"| {k} | {v} |")
    md.append("\n# 2. Extraction Problems\n\n| Document | Status | Extraction | Reason |\n|---|---|---|---|")
    for f in q["failed_or_partial_extractions"]:
        md.append(f"| {clean(f['title'])[:70]} | {f['status']} | {f['extraction']} | {clean(f['error'])} |")
    md.append("\n# 3. Review Flags\n\n| Flag | Documents |\n|---|---|")
    for k, v in flags.most_common():
        md.append(f"| {k} | {v} |")
    if not flags:
        md.append("| none | 0 |")
    sc = [(d, v) for d, v in docs if (d.flags or {}).get("scanned_pages")]
    md.append("\nScanned documents (text comes from an embedded OCR layer of unknown quality and must be checked against the original):\n")
    md.append("| Document | Status | Detail |\n|---|---|---|")
    for d, _ in sc:
        md.append(f"| {clean(d.title)[:70]} | {d.status.value} | {clean(d.flags['scanned_pages'])} |")
    md.append(f"\nInjection-like text found in documents: {len(q['injection_suspects'])}. Documents without a stated publication date: {q['missing_publication_date']}.")
    md.append("\n# 4. Archived and Rejected Documents\n\n| Document | Status | Reason recorded |\n|---|---|---|")
    reasons = dict((await db.execute(text("""SELECT DISTINCT ON (target_id) target_id, coalesce(details->>'reason', details->>'note')
        FROM audit_logs WHERE action IN ('document.archive','document.reject') ORDER BY target_id, at DESC"""))).all())
    for d, _ in docs:
        if d.status in (Status.archived, Status.rejected):
            md.append(f"| {clean(d.title)[:70]} | {d.status.value} | {clean(reasons.get(str(d.id)))} |")
    md.append("\n# 5. Structured Records\n\n| Record type | Status | Records |\n|---|---|---|")
    for t, s_, n in sorted(rec, key=lambda x: (x[0], x[1].value)):
        md.append(f"| {t} | {s_.value} | {n} |")
    md.append(f"\nExport to data/structured: " + ", ".join(f"{k} {v}" for k, v in export_counts.items()) +
              ". Every exported record passed JSON Schema validation (records failing validation are counted as invalid_skipped).")
    md.append("\nDirectory field completeness (approved records; empty means the source does not state the value):\n")
    md.append("| Record type | Field | Empty | Total |\n|---|---|---|---|")
    for t, k, e, n in nulls:
        md.append(f"| {t} | {k} | {e} | {n} |")
    md.append(f"""
Product records without eligibility, documents or figures: {q['product_records_without_structured_fields']}.

# 6. Index

| Measure | Value |
|---|---|
| Indexed chunks | {chunks[0]} |
| Mean chunk length (characters) | {round(chunks[1] or 0)} |
| Shortest / longest chunk | {chunks[2]} / {chunks[3]} |""")
    for lang_, n in chunk_lang:
        md.append(f"| Chunks in language '{lang_.value}' | {n} |")
    md.append("\n# 7. Near-duplicate Documents\n")
    if q["duplicates"]:
        md.append("| Document A | Document B | Similarity |\n|---|---|---|")
        for d in q["duplicates"]:
            md.append(f"| {clean(d['a']['title'])[:60]} | {clean(d['b']['title'])[:60]} | {d['similarity']} |")
    else:
        md.append("No pair of current document texts was 95% or more similar.")
    return "\n".join(md)


async def export_chunks(db) -> dict:
    """data/processed/chunks/<document_id>.jsonl (indexed chunks of approved versions) and an embeddings manifest.
    The vectors themselves live in Qdrant; they are rebuilt deterministically by a full re-index."""
    s = get_settings()
    cdir = s.data_dir / "processed" / "chunks"
    cdir.mkdir(parents=True, exist_ok=True)
    for old in cdir.glob("*.jsonl"):
        old.unlink()
    rows = (await db.execute(select(Chunk, Document).join(Document, Document.id == Chunk.document_id)
                             .where(Chunk.indexed, Document.status == Status.approved, Chunk.version == Document.approved_version)
                             .order_by(Chunk.document_id, Chunk.chunk_index))).all()
    by: dict[str, list[str]] = defaultdict(list)
    for c, d in rows:
        by[str(d.id)].append(json.dumps({"point_id": str(c.point_id), "document_id": str(d.id), "version": c.version,
                                         "chunk_index": c.chunk_index, "category": c.category.value,
                                         "language": c.language.value, "title": d.title, "source_url": d.source_url,
                                         "text": c.text}, ensure_ascii=False))
    for doc_id, lines in by.items():
        (cdir / f"{doc_id}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    from app.rag.vector_store import VectorStore
    store = VectorStore(s)
    try:
        coll, points = await store.current_collection(), await store.count()
    except Exception:
        coll, points = None, None
    edir = s.data_dir / "processed" / "embeddings"
    edir.mkdir(parents=True, exist_ok=True)
    manifest = {"generated_at": TODAY.isoformat(timespec="seconds"), "embedding_model": s.embedding_model,
                "dimension": s.embedding_dim, "normalisation": "L2 (cosine distance)", "vector_store": "Qdrant",
                "alias": s.qdrant_collection_alias, "live_collection": coll, "points": points,
                "chunks_exported": len(rows), "documents": len(by),
                "point_id_scheme": "uuid5(document_id, version, chunk_index) - deterministic, so a re-index reproduces the same ids",
                "note": "Vectors are stored in Qdrant and are not duplicated here; rebuild with scripts/reindex.py full."}
    (edir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return {"chunks": len(rows), "documents": len(by), "points": points}


async def main() -> int:
    init_engine()
    now = TODAY.strftime("%Y-%m-%d %H:%M UTC")
    async with session_factory()() as db:
        counts = await export_structured(db)
        print("structured export:", counts)
        print("chunk export:", await export_chunks(db))
        rows = (await db.execute(select(KnowledgeRecord, Document).outerjoin(Document, KnowledgeRecord.document_id == Document.id)
                                 .where(KnowledgeRecord.status == Status.approved)
                                 .order_by(KnowledgeRecord.record_type, KnowledgeRecord.created_at))).all()
        from app.services.knowledge_service import _envelope
        by: dict[str, list[dict]] = defaultdict(list)
        for r, d in rows:
            by[r.record_type].append(_envelope(r, d))
        kdir = OUT / "knowledge"
        kdir.mkdir(parents=True, exist_ok=True)
        branch_cols = [("name", "Name"), ("district", "District"), ("address", "Address"), ("phone", "Phone"),
                       ("swift_code", "SWIFT"), ("routing_number", "Routing no."), ("business_hours", "Hours")]
        docs = {
            "Deposit_Information": product_doc("Deposit Information", "SBL-KB-DEP-001", by["deposit"], "deposit product records"),
            "Loan_Information": product_doc("Loan Information", "SBL-KB-LOAN-001", by["loan"], "loan product records"),
            "Banking_Services": product_doc("Banking Services", "SBL-KB-SRV-001", by["service"], "service records"),
            "Banking_Policies": product_doc("Banking Policies", "SBL-KB-POL-001", by["policy"], "policy records"),
            "Branch_Directory": directory_doc("Branch Directory", "SBL-KB-BR-001", by["branch"], "branch records",
                                              "branch_type", branch_cols),
            "ATM_Directory": directory_doc("ATM Directory", "SBL-KB-ATM-001", by["atm"], "ATM records", "division",
                                           [("name", "ATM"), ("district", "District"), ("related_branch", "Related branch"),
                                            ("address", "Address"), ("atm_code", "ATM code")]),
            "Banking_FAQ": faq_doc(by["faq"]),
            "../collection_report": await collection_report(db, now),
            "../data_quality_report": await quality_report(db, now, counts),
        }
    for name, md in docs.items():
        mdp = (kdir / f"{name}.md").resolve()
        mdp.write_text(md, encoding="utf-8")
        info = render(mdp, mdp.with_suffix(".pdf"))
        print(f"{mdp.with_suffix('.pdf').relative_to(ROOT)}: {info['pages']} pages, font={info['font_family']}" + (f" notes={info['notes']}" if info['notes'] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
