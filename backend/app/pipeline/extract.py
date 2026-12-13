"""Text and table extraction from HTML and PDF (FR-PROC-01..03)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymupdf
from bs4 import BeautifulSoup, Tag

from .clean import bangla_misencoded, clean_text, remove_repeated_lines, text_layer_unreadable

BOILERPLATE = ["script", "style", "noscript", "nav", "header", "footer", "form", "iframe", "svg", "button", "aside"]
# whole class names only: "section-header" / "card-header" are content, "site-header" / "navbar" are chrome
BOILERPLATE_CLASS = re.compile(r"^(nav|navbar[\w-]*|main-?nav|menu|main-?menu|mega-?menu|top-?bar|footer|site-?footer|"
                               r"header|site-?header|page-?header-?top|breadcrumbs?|sidebar|social[\w-]*|cookie[\w-]*|"
                               r"modal|marquee|carousel|offcanvas[\w-]*)$", re.I)
BLOCK = {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br", "ul", "ol",
         "table", "dt", "dd", "blockquote", "main"}


@dataclass
class Extraction:
    text: str
    title: str | None = None
    status: str = "ok"  # ok | partial | failed
    error: str | None = None
    tables: list[list[list[str]]] = field(default_factory=list)
    pages: int = 0
    scanned_pages: int = 0  # pages that are a full-page image (any text layer is OCR of unknown quality)


def _table_rows(table: Tag) -> list[list[str]]:
    rows = []
    for tr in table.find_all("tr"):
        cells = [" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["th", "td"])]
        if any(cells):
            rows.append(cells)
    return rows


def table_to_text(rows: list[list[str]]) -> str:
    """Render a table as 'Header: value; Header: value' lines so each row is self-describing for retrieval."""
    if not rows:
        return ""
    header = rows[0]
    out = []
    if len(rows) == 1 or len(header) < 2:
        return "\n".join(" | ".join(r) for r in rows)
    for r in rows[1:]:
        parts = [f"{h}: {v}" if h else v for h, v in zip(header, r) if v]
        if parts:
            out.append("; ".join(parts))
    return "\n".join(out)


def extract_html(html: str | bytes) -> Extraction:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    if title:
        title = re.sub(r"\s*[—|\-]\s*Sonali Bank( PLC| Limited)?\s*$", "", title).strip() or title
    for b in soup.find_all("button"):  # accordion/heading toggles carry section titles: keep their text
        if b.find_parent(["h1", "h2", "h3", "h4", "h5", "h6"]) or "accordion-button" in (b.get("class") or []):
            b.unwrap()
    for t in soup(BOILERPLATE):
        t.decompose()
    for t in soup.find_all(lambda el: any(BOILERPLATE_CLASS.match(c) for c in (el.get("class") or []))):
        if t.name not in ("main", "body", "html") and t.find("table") is None:
            t.decompose()
    body = soup.body or soup
    body_len = len(body.get_text(" ", strip=True)) or 1
    candidates = [el for el in (soup.find("main"), soup.find("article"),
                                soup.find(id=re.compile(r"^(main|content|main-?content|page-?content)$", re.I)))
                  if el is not None]
    # a semantic container is used only when it holds most of the page text; otherwise take the body
    root = next((c for c in candidates if len(c.get_text(" ", strip=True)) >= 0.5 * body_len), body)
    tables = []
    for tbl in root.find_all("table"):
        rows = _table_rows(tbl)
        if rows:
            tables.append(rows)
            tbl.replace_with(soup.new_string("\n" + table_to_text(rows) + "\n"))
    for el in root.find_all(BLOCK):
        el.insert_before("\n")
        el.insert_after("\n")
    text = clean_text(root.get_text(""))
    # join list-like fragments split into single words by inline markup
    status = "ok" if len(text) >= 80 else ("partial" if text else "failed")
    return Extraction(text=text, title=title, status=status, tables=tables,
                      error=None if status == "ok" else "little or no main content found")


_WORD = re.compile(r"[a-z]{4,}|[\u0980-\u09FF]{3,}", re.I)


def _table_is_faithful(rows: list[list[str]], page_words: set[str]) -> bool:
    """Reject tables whose cells were clipped mid-word by the table detector.

    PyMuPDF can cut cell text at a misdetected column edge ("lesale" for "Wholesale"). A faithful table's
    words almost all occur in the page's plain text layer; if they do not, the plain text is used instead.
    """
    words = [w.lower() for r in rows for c in r for w in _WORD.findall(c)]
    if len(words) < 5:
        return True
    return sum(w in page_words for w in words) / len(words) >= 0.9


def _is_scanned(page) -> bool:
    area = abs(page.rect)
    try:
        return any(abs(r & page.rect) >= 0.8 * area for img in page.get_images(full=True)
                   for r in page.get_image_rects(img[0]))
    except Exception:
        return False


def extract_pdf(data: bytes) -> Extraction:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:  # corrupt or encrypted
        return Extraction(text="", status="failed", error=f"cannot open PDF: {type(e).__name__}")
    if doc.needs_pass:
        return Extraction(text="", status="failed", error="encrypted PDF")
    pages, tables, scanned = [], [], 0
    for page in doc:
        parts = []
        scanned += _is_scanned(page)
        page_words = set(_WORD.findall(page.get_text("text").lower()))
        try:
            found = page.find_tables()
            tbl_rects = []
            for t in found.tables:
                rows = [[(c or "").replace("\n", " ").strip() for c in row] for row in t.extract()]
                rows = [r for r in rows if any(r)]
                if len(rows) >= 2 and _table_is_faithful(rows, page_words):
                    tables.append(rows)
                    tbl_rects.append(pymupdf.Rect(t.bbox))
                    parts.append(table_to_text(rows))
        except Exception:
            tbl_rects = []
        blocks = page.get_text("blocks", sort=True)
        text_parts = [b[4] for b in blocks if b[6] == 0 and not any(pymupdf.Rect(b[:4]).intersects(r) for r in tbl_rects)]
        pages.append("\n".join(text_parts + parts))
    title = (doc.metadata or {}).get("title") or None
    n = len(pages)
    pages = remove_repeated_lines(pages)
    text = clean_text("\n\n".join(pages))
    chars_per_page = len(text) / max(n, 1)
    if chars_per_page < 50:
        status, err = ("failed" if len(text) < 20 else "partial"), "image-based PDF: text layer missing (OCR required)"
    elif text_layer_unreadable(text):
        status, err = "partial", "PDF text layer is unreadable (scan with poor OCR or legacy non-Unicode Bangla font); OCR or conversion required"
    elif bangla_misencoded(text):
        status, err = "partial", "Bangla text layer is mis-encoded by the PDF producer (OCR or a corrected source required)"
    else:
        status, err = "ok", None
    return Extraction(text=text, title=title, status=status, error=err, tables=tables, pages=n, scanned_pages=scanned)
