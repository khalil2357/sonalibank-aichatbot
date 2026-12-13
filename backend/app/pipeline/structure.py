"""Structured knowledge records from extracted documents (FR-PROC-07, FR-KB-09).

Only values present in the source are filled; everything else is None. Nothing is inferred or estimated.
"""
from __future__ import annotations

import re

OBFUSCATED = re.compile(r"\[\s*email\s*(?:&#160;|\s)*protected\s*\]", re.I)
SECTION_HEADS = {
    "eligibility": re.compile(r"^(eligib|who can (apply|open)|যোগ্যতা)", re.I),
    "required_documents": re.compile(r"^(required documents?|documents? required|documents? needed|"
                                     r"necessary documents?|প্রয়োজনীয় কাগজ|প্রয়োজনীয় দলিল|কাগজপত্র)", re.I),
    "features": re.compile(r"^(key features|features|benefits|সুবিধা|বৈশিষ্ট্য)", re.I),
    "conditions": re.compile(r"^(terms|conditions|other eligibility|notes?|শর্ত)", re.I),
}
FIGURE = re.compile(r"(\d[\d,.]*\s*(%|percent|শতাংশ|lakh|লক্ষ|crore|কোটি|tk\.?|taka|টাকা|bdt|months?|years?|মাস|বছর))"
                    r"|((tk\.?|bdt|৳)\s*\d)", re.I)


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = OBFUSCATED.sub("", " ".join(str(v).split())).strip(" ,;")
    return v or None


def _header_index(header: list[str], *names: str) -> int | None:
    h = [x.lower().strip() for x in header]
    for n in names:
        for i, x in enumerate(h):
            if n in x:
                return i
    return None


def _cell(row: list[str], i: int | None) -> str | None:
    return _clean(row[i]) if i is not None and i < len(row) else None


# ----------------------------------------------------------------------------- directories
def atm_records(tables: list[list[list[str]]]) -> list[dict]:
    out = []
    for t in tables:
        hdr = t[0]
        i_name, i_code = _header_index(hdr, "atm name"), _header_index(hdr, "code")
        if i_name is None:
            continue
        i_br, i_dist, i_city = _header_index(hdr, "branch"), _header_index(hdr, "division"), _header_index(hdr, "city")
        for r in t[1:]:
            name = _cell(r, i_name)
            if not name:
                continue
            # On the official page the column labelled DIVISION holds the district and CITY holds the division.
            out.append({"atm_code": _cell(r, i_code), "name": name, "related_branch": _cell(r, i_br),
                        "district": _cell(r, i_dist), "division": _cell(r, i_city), "address": None,
                        "availability": None})
    return out


def branch_records(tables: list[list[list[str]]], page: str) -> list[dict]:
    out = []
    for t in tables:
        hdr = t[0]
        if len(hdr) < 2:
            continue
        i_name = _header_index(hdr, "branch name", "branch/office", "name")
        if i_name is None:
            continue
        i_dist = _header_index(hdr, "district")
        i_addr = _header_index(hdr, "address")
        i_mob = _header_index(hdr, "mobile", "phone")
        i_swift = _header_index(hdr, "swift")
        i_route = _header_index(hdr, "routing")
        i_hours = _header_index(hdr, "business hours", "hours")
        for r in t[1:]:
            name = _cell(r, i_name)
            if not name or name.lower() in ("branch name", "name"):
                continue
            addr = _cell(r, i_addr)
            out.append({"name": name, "branch_type": page, "district": _cell(r, i_dist), "division": None,
                        "address": addr, "phone": _cell(r, i_mob), "email": None, "swift_code": _cell(r, i_swift),
                        "routing_number": _cell(r, i_route), "business_hours": _cell(r, i_hours)})
    return out


# ----------------------------------------------------------------------------- products
def _sections(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    current = None
    for line in text.split("\n"):
        ln = line.strip()
        if not ln:
            continue
        hit = next((k for k, rx in SECTION_HEADS.items() if rx.match(ln) and len(ln) < 60), None)
        if hit:
            current = hit
            found.setdefault(hit, [])
            continue
        if current and len(ln) < 400:
            # a new short Title-Case line that is not a list item ends the section
            if len(found[current]) >= 3 and len(ln) < 40 and ln[:1].isupper() and not ln.endswith((".", ":", "।")):
                if not any(rx.match(ln) for rx in SECTION_HEADS.values()):
                    current = None
                    continue
            found[current].append(ln)
    return {k: v[:25] for k, v in found.items() if v}


def product_record(category: str, title: str, text: str, description: str | None) -> dict:
    secs = _sections(text)
    figures = []
    for line in text.split("\n"):
        ln = line.strip()
        if FIGURE.search(ln) and 8 <= len(ln) <= 300 and ln not in figures:
            figures.append(ln)
    rec = {"product_name": _clean(title), "summary": _clean(description),
           "key_figures": figures[:30] or None,
           "eligibility": secs.get("eligibility"), "required_documents": secs.get("required_documents"),
           "features": secs.get("features"), "conditions": secs.get("conditions")}
    if category == "deposit":
        rec["interest_rate_text"] = next((f for f in figures if re.search(r"%|rate|হার", f, re.I)), None)
    if category == "loan":
        rec["loan_amount_text"] = next((f for f in figures if re.search(r"lakh|লক্ষ|crore|tk|bdt|টাকা", f, re.I)), None)
        rec["tenure_text"] = next((f for f in figures if re.search(r"month|year|মাস|বছর", f, re.I)), None)
    return rec


def faq_records(text: str) -> list[dict]:
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    out = []
    for i, ln in enumerate(lines):
        if (ln.endswith("?") or ln.endswith("?")) and 10 <= len(ln) <= 250 and i + 1 < len(lines):
            ans = []
            for nxt in lines[i + 1:i + 6]:
                if nxt.endswith("?"):
                    break
                ans.append(nxt)
            if ans:
                out.append({"question": ln, "answer": " ".join(ans)[:1500]})
    return out


DIRECTORY_PAGES = {"atm_location.php": "atm", "ad_branch.php": "ad_branch", "swift_branch.php": "swift_branch",
                   "islami_banking_window_list.php": "islami_window", "branch_open_close_time.php": "extended_hours",
                   "inland_branch.php": "branch", "treasury.php": "treasury"}


def records_for_document(category: str, title: str, url: str | None, text: str, tables: list,
                         description: str | None) -> list[tuple[str, dict]]:
    """Return (record_type, data) pairs for one document."""
    page = (url or "").rsplit("/", 1)[-1].split("?")[0]
    kind = DIRECTORY_PAGES.get(page)
    if kind == "atm":
        return [("atm", r) for r in atm_records(tables)]
    if kind:
        return [("branch", r) for r in branch_records(tables, kind)]
    out: list[tuple[str, dict]] = []
    if category in ("deposit", "loan", "service", "policy", "general"):
        rtype = {"general": "service"}.get(category, category)
        out.append((rtype, product_record(category, title, text, description)))
    out.extend(("faq", f) for f in faq_records(text))
    return out
