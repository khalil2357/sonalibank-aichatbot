#!/usr/bin/env python
"""Import contributor-supplied JSON (branch list, ATM list, deposit rules) into the knowledge base.

Usage:
  python scripts/import_contributor_data.py --branches data.json --atms atm-data.json --deposit rules.json
         [--approve USERNAME] [--archive-superseded]

Without --approve every document is created PENDING and waits in the admin verification queue.
With --approve the named administrator approves them (audited) and they are indexed.
--archive-superseded archives (never deletes) the website-scraped ATM list that the new ATM list replaces.

Cleaning rules (nothing is invented; unknown values stay null):
  * branch contact: "<br>" split into "; ", Bangla digits converted to ASCII digits
  * routing numbers: surrounding whitespace / CR-LF removed
  * ATM coordinates outside Bangladesh (lat 20.5-26.7, lon 88.0-92.7) or missing -> latitude, longitude
    and map_url set to null and counted in the import report
  * ATM with no name -> "ATM <code>" (the code is real; the name is labelled, not guessed)
"""
import argparse
import asyncio
import hashlib
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from sqlalchemy import select  # noqa: E402

from app.db.models import (AdminUser, Category, Document, DocumentVersion, ExtractionStatus,  # noqa: E402
                           KnowledgeRecord, Language, SourceType, Status)
from app.db.session import dispose_engine, session_factory  # noqa: E402
from app.schemas.knowledge import validate_record  # noqa: E402
from app.services import knowledge_service as ks  # noqa: E402
from app.services.audit import audit  # noqa: E402
from app.services.indexing_service import run_job  # noqa: E402

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
LAT, LON = (20.5, 26.7), (88.0, 92.7)
RAW_DIR = ROOT / "data" / "raw" / "public_documents" / "contributor_import"
SUPERSEDED_ATM_URL = "https://www.sonalibank.com.bd/atm_location.php"


def _s(v) -> str | None:
    if v is None:
        return None
    v = re.sub(r"\s+", " ", str(v)).strip()
    return v or None


def _title(v: str | None) -> str | None:
    return v.title() if v and v.isupper() else v


def clean_branch(r: dict) -> dict:
    contact = _s(r.get("contact"))
    if contact:
        contact = re.sub(r"\s*<br\s*/?>\s*", "; ", contact, flags=re.I).translate(BN_DIGITS)
    return {"name": _title(_s(r["name"])), "branch_code": _s(r.get("code")), "district": _title(_s(r.get("district"))),
            "division": None, "address": _s(r.get("address")), "phone": contact, "email": _s(r.get("email")),
            "routing_number": _s(r.get("routing")), "branch_type": None, "swift_code": None, "business_hours": None}


def clean_atm(r: dict, stats: dict) -> dict:
    lat, lon = r.get("latitude"), r.get("longitude")
    ok = isinstance(lat, (int, float)) and isinstance(lon, (int, float)) \
        and LAT[0] <= lat <= LAT[1] and LON[0] <= lon <= LON[1]
    if not ok:
        stats["coordinates_nulled"] += 1
        stats["coordinates_nulled_codes"].append(r.get("atm_code"))
        lat = lon = None
    name = _s(r.get("atm_name"))
    if not name:
        stats["unnamed_atms"] += 1
        name = f"ATM {_s(r.get('atm_code'))}"
    # in the supplied file "division" holds the district and "city" holds the division
    return {"atm_code": _s(r.get("atm_code")), "name": name, "related_branch": _s(r.get("related_branch")),
            "district": _s(r.get("division")), "division": _s(r.get("city")), "address": None,
            "availability": None, "latitude": lat, "longitude": lon,
            "map_url": f"https://www.google.com/maps?q={lat},{lon}" if ok else None}


def record_block(kind: str, d: dict) -> str:
    labels = {"branch_code": "Branch code", "routing_number": "Routing number", "related_branch": "Related branch",
              "atm_code": "ATM code", "phone": "Contact"}
    head = f"{d['name']} ({'Sonali Bank branch' if kind == 'branch' else 'Sonali Bank ATM'})"
    lines = [head]
    for k, v in d.items():
        if k in ("name", "map_url", "latitude", "longitude") or v in (None, ""):
            continue
        lines.append(f"{labels.get(k, k.replace('_', ' ').capitalize())}: {v}")
    if d.get("latitude") is not None:
        lines.append(f"Location: {d['latitude']}, {d['longitude']}")
    return "\n".join(lines)


def deposit_text(j: dict) -> str:
    out = [f"{j.get('bank', 'Sonali Bank PLC')} - {j.get('document_type', 'Deposit rules and regulations')}",
           f"Note: {j['disclaimer']}" if j.get("disclaimer") else ""]

    def lab(k: str) -> str:
        k = k.replace("_", " ").capitalize()
        return re.sub(r" (bdt)$", " (BDT)", re.sub(r" range bdt$", " (BDT)", k))

    def walk(v, depth: int, label: str | None = None):
        if isinstance(v, dict):
            if label:
                out.append(("\n" if depth <= 1 else "") + label)
            for k, x in v.items():
                walk(x, depth + 1, lab(k))
        elif isinstance(v, list):
            if v and all(isinstance(x, dict) for x in v):
                out.append(("\n" if depth <= 1 else "") + (label or ""))
                for x in v:
                    out.append("- " + "; ".join(f"{k.replace('_', ' ')}: {y}" for k, y in x.items()))
            elif len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
                out.append(f"{label}: {v[0]:,} to {v[1]:,}")
            else:
                out.append(f"{label}: " + "; ".join(str(x) for x in v))
        elif v is not None:
            out.append(f"{label}: {'Yes' if v is True else 'No' if v is False else v}")

    for key in ("deposit_accounts", "recurring_deposit_rules", "scheme_specific_rules",
                "account_opening_and_compliance", "deposit_secured_digital_loan", "fees_and_circulars"):
        if key in j:
            walk(j[key], 0, key.replace("_", " ").capitalize())
    if j.get("sources"):
        out.append("\nSources")
        out += [f"- {s['title']}" for s in j["sources"]]
    return "\n".join(x for x in out if x is not None).strip()


def save_raw(src: Path) -> tuple[Path, str]:
    data = src.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dst = RAW_DIR / f"{src.stem}_{sha[:12]}{src.suffix}"
    if not dst.exists():  # never overwrite an original
        shutil.copyfile(src, dst)
    return dst, sha


async def create_doc(db, *, title, category, description, text, raw: Path, sha, records, lang, extra_flags):
    existing = (await db.execute(select(DocumentVersion).where(DocumentVersion.content_hash == sha))).scalars().first()
    if existing:
        return existing.document_id, False
    doc = Document(category=Category(category), title=title, description=description, source_url=None,
                   source_type=SourceType.json_import, language=Language(lang), status=Status.pending,
                   current_version=1, flags={"import_file": raw.name, "supplied_by": "project contributor",
                                             **extra_flags})
    db.add(doc)
    await db.flush()
    db.add(DocumentVersion(document_id=doc.id, version=1, content_hash=sha, raw_path=str(raw.relative_to(ROOT)),
                           extracted_text=text, extraction_status=ExtractionStatus.ok))
    for rtype, data in records:
        db.add(KnowledgeRecord(document_id=doc.id, record_type=rtype, data=data, status=Status.pending, version=1))
    await db.flush()
    return doc.id, True


def validated(kind: str, rows: list[dict]) -> list[dict]:
    now = datetime.now(UTC).isoformat()
    bad = 0
    good = []
    for i, d in enumerate(rows):
        env = {"id": f"{kind}-{i}", "category": kind, "title": d["name"][:300], "source_type": "json_import",
               "collection_timestamp": now, "verification_status": "pending", "document_version": 1, "data": d}
        errs = validate_record(env)
        if errs:
            bad += 1
            print(f"  invalid {kind} #{i}: {errs[:2]}", file=sys.stderr)
        else:
            good.append(d)
    if bad:
        print(f"  {bad} invalid {kind} records skipped", file=sys.stderr)
    return good


async def main(a) -> int:
    report = {"run_at": datetime.now(UTC).isoformat(), "documents": []}
    stats = {"coordinates_nulled": 0, "coordinates_nulled_codes": [], "unnamed_atms": 0}
    created_ids = []
    async with session_factory()() as db:
        actor = None
        if a.approve:
            actor = (await db.execute(select(AdminUser).where(AdminUser.username == a.approve))).scalar_one_or_none()
            if actor is None:
                print(f"error: no administrator '{a.approve}'", file=sys.stderr)
                return 1
        if a.branches:
            raw, sha = save_raw(Path(a.branches))
            rows = validated("branch", [clean_branch(r) for r in json.loads(Path(a.branches).read_text())])
            text = "\n\n".join(record_block("branch", d) for d in rows)
            did, new = await create_doc(db, title="Sonali Bank Branch Directory", category="branch",
                                        description=f"{len(rows)} branches with code, district, address, contact, "
                                                    "email and routing number (contributor-supplied list)",
                                        text=text, raw=raw, sha=sha, records=[("branch", d) for d in rows],
                                        lang="en", extra_flags={})
            created_ids.append(did)
            report["documents"].append({"title": "Sonali Bank Branch Directory", "id": str(did), "new": new,
                                        "records": len(rows), "raw": raw.name})
        if a.atms:
            raw, sha = save_raw(Path(a.atms))
            rows = validated("atm", [clean_atm(r, stats) for r in json.loads(Path(a.atms).read_text())])
            text = "\n\n".join(record_block("atm", d) for d in rows)
            flags = {"coordinates_nulled": f"{stats['coordinates_nulled']} ATMs had missing or out-of-Bangladesh "
                                           "coordinates; set to null"} if stats["coordinates_nulled"] else {}
            did, new = await create_doc(db, title="Sonali Bank ATM Directory", category="atm",
                                        description=f"{len(rows)} ATMs with code, related branch, district, "
                                                    "division and map location where valid (contributor-supplied list)",
                                        text=text, raw=raw, sha=sha, records=[("atm", d) for d in rows],
                                        lang="en", extra_flags=flags)
            created_ids.append(did)
            report["documents"].append({"title": "Sonali Bank ATM Directory", "id": str(did), "new": new,
                                        "records": len(rows), "raw": raw.name, **stats})
        if a.deposit:
            raw, sha = save_raw(Path(a.deposit))
            j = json.loads(Path(a.deposit).read_text())
            text = deposit_text(j)
            did, new = await create_doc(db, title="Deposit Accounts and Schemes: Rules and Regulations",
                                        category="deposit",
                                        description="Savings, current, SND, daily profit, school banking, FDR and "
                                                    "foreign currency accounts; recurring deposit schemes; EDS rule; "
                                                    "KYC; deposit-secured loan; fees",
                                        text=text, raw=raw, sha=sha, records=[], lang="en",
                                        extra_flags={"source_pages": [s["url"] for s in j.get("sources", [])][:10]})
            created_ids.append(did)
            report["documents"].append({"title": "Deposit rules", "id": str(did), "new": new, "raw": raw.name,
                                        "chars": len(text)})
        await audit(db, actor, "knowledge.import", "import", "contributor_json",
                    {"documents": [str(i) for i in created_ids], "coordinates_nulled": stats["coordinates_nulled"]},
                    None, username=a.approve or "cli")
        await db.commit()

        if actor:
            for did in created_ids:
                doc = await db.get(Document, did)
                if doc.status != Status.approved:
                    await ks.approve(db, did, actor, None, "contributor-supplied directory import (CLI)")
            if a.archive_superseded:
                old = (await db.execute(select(Document).where(Document.source_url == SUPERSEDED_ATM_URL)))\
                    .scalar_one_or_none()
                if old and old.status == Status.approved:
                    await ks.archive(db, old.id, actor, None, "superseded by the contributor-supplied ATM directory")
                    created_ids.append(old.id)  # re-index removes its vectors
                    report["archived"] = [str(old.id)]
            await db.commit()
    if actor:
        for did in created_ids:
            job = await run_job("document", str(did))
            print(f"index {did}: {job.status} ({job.chunks_indexed} chunks)")
    out = ROOT / "data" / "reports" / "contributor_import_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in report.items()}, ensure_ascii=False)[:1500])
    await dispose_engine()
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--branches")
    ap.add_argument("--atms")
    ap.add_argument("--deposit")
    ap.add_argument("--approve", metavar="USERNAME")
    ap.add_argument("--archive-superseded", action="store_true")
    sys.exit(asyncio.run(main(ap.parse_args())))
