"""Robots-aware, polite, incremental collector for the official public website (SRS FR-COL-01..10).

Raw bytes are stored as data/raw/<type>/<sha256>.<ext>: content addressing guarantees an original is never
overwritten (FR-COL-06). Provenance is kept in data/metadata/sources.json and every attempt is appended to
data/metadata/collection_logs.json (FR-COL-08).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import urllib.robotparser
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .categorize import guess_category
from .extract import extract_html

log = logging.getLogger("collector")
USER_AGENT = "SonaliBankKB-Collector/1.0 (+authorised public knowledge-base project)"
MAX_PDF_BYTES = 25 * 1024 * 1024
SKIP_EXT = re.compile(r"\.(jpe?g|png|gif|svg|webp|ico|css|js|mp4|mp3|zip|rar|docx?|xlsx?|pptx?)(\?|$)", re.I)
RELEVANT = re.compile(
    r"deposit|saving|scheme|loan|advance|card|remit|branch|atm|charge|rate|interest|digital|banking|app|sheba|"
    r"wallet|faq|polic|islami|hajj|locker|sms|binimoy|nano|cmsme|udyog|swift|treasury|exchange|unclaimed|"
    r"ancillary|blaze|account|nrb|pension|sanchay|probash|student|farmer|rural|micro|financ|fc_ac|bond|"
    r"investment|complain|aml|brochure|customer_service|প্রকল্প|সঞ্চয়|ঋণ|আমানত|হিসাব|স্কিম", re.I)
EXCLUDE = re.compile(
    r"chairman|director|ceo\.php|dmd\.php|gmlist|organogram|tender|auction|recruit|sblrec|csr|financialreport|"
    r"apa(-|\.)|wb_comments|credit-rating|half_fs|annual|cdn-cgi|feedback|video|rcd_taget|fxrate", re.I)


@dataclass
class Event:
    url: str
    outcome: str  # fetched | new | new_version | unchanged | skipped_robots | skipped_irrelevant | failed | duplicate
    http_status: int | None = None
    reason: str | None = None
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass
class CollectedItem:
    url: str
    sha256: str
    raw_path: str  # relative to data dir
    content_type: str  # html | pdf
    title: str | None
    category_hint: str
    is_new: bool
    is_changed: bool
    publication_date: str | None
    collected_at: str


def content_hash(body: bytes, kind: str) -> str:
    """Hash used for change/duplicate detection: main text for HTML, raw bytes for PDF."""
    if kind == "html":
        return hashlib.sha256(extract_html(body).text.encode()).hexdigest()
    return hashlib.sha256(body).hexdigest()


def _norm(url: str) -> str:
    url, _ = urldefrag(url)
    p = urlparse(url)
    scheme = "https" if p.scheme in ("http", "https") else p.scheme
    host = p.netloc.lower()
    if host == "sonalibank.com.bd":
        host = "www.sonalibank.com.bd"
    return p._replace(scheme=scheme, netloc=host).geturl()


_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b"), "dmy"),
    (re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b"), "ymd"),
]


def find_publication_date(text: str) -> str | None:
    """Return an ISO date only when one is explicitly labelled as effective/published/dated; never guess."""
    m = re.search(r"(effective|published|dated?|w\.e\.f\.?|তারিখ|কার্যকর)[^0-9]{0,25}(\d{1,2}[./-]\d{1,2}[./-]20\d{2}|20\d{2}-\d{2}-\d{2})",
                  text, re.I)
    if not m:
        return None
    s = m.group(2)
    for rx, kind in _DATE_PATTERNS:
        mm = rx.search(s)
        if mm:
            try:
                if kind == "dmy":
                    d, mo, y = map(int, mm.groups())
                else:
                    y, mo, d = map(int, mm.groups())
                return datetime(y, mo, d).date().isoformat()
            except ValueError:
                return None
    return None


class Collector:
    def __init__(self, data_dir: Path, allowed_hosts: list[str], delay: float = 2.0, max_pages: int = 300,
                 max_depth: int = 2, client: httpx.Client | None = None, sleep=time.sleep):
        self.data_dir = data_dir
        self.allowed = {h.lower() for h in allowed_hosts}
        self.delay, self.max_pages, self.max_depth = delay, max_pages, max_depth
        self.client = client or httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
        self._sleep = sleep
        self._last = 0.0
        self.meta_dir = data_dir / "metadata"
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        self.sources_path = self.meta_dir / "sources.json"
        self.sources: dict = json.loads(self.sources_path.read_text()) if self.sources_path.exists() else {}
        self.events: list[Event] = []
        self.robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._hash_to_url = {v.get("content_hash", v["sha256"]): u
                             for u, s in self.sources.items() for v in s.get("versions", [])}

    # ------------------------------------------------------------------ politeness
    def _wait(self):
        dt = time.monotonic() - self._last
        if dt < self.delay:
            self._sleep(self.delay - dt)
        self._last = time.monotonic()

    def _get(self, url: str, headers: dict | None = None) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(3):
            self._wait()
            try:
                r = self.client.get(url, headers=headers or {})
                if r.status_code >= 500:
                    last_exc = httpx.HTTPStatusError(f"{r.status_code}", request=r.request, response=r)
                    self._sleep(2 ** attempt)
                    continue
                return r
            except httpx.TransportError as e:
                last_exc = e
                self._sleep(2 ** attempt)
        raise last_exc if last_exc else RuntimeError("fetch failed without an exception")

    def allowed_by_robots(self, url: str) -> bool:
        p = urlparse(url)
        host = f"{p.scheme}://{p.netloc}"
        if host not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self._get(host + "/robots.txt")
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
                if r.status_code in (401, 403):
                    rp.disallow_all = True
            except httpx.HTTPError:
                rp.disallow_all = True  # cannot verify policy: do not crawl
            self.robots[host] = rp
        return self.robots[host].can_fetch(USER_AGENT, url)

    def in_scope(self, url: str) -> bool:
        p = urlparse(url)
        return p.scheme in ("http", "https") and p.netloc.lower() in self.allowed

    # ------------------------------------------------------------------ crawl
    def crawl(self, seeds: list[str], incremental: bool = True) -> list[CollectedItem]:
        queue: deque[tuple[str, int, str]] = deque((_norm(s), 0, "") for s in seeds)
        seen: set[str] = set()
        items: list[CollectedItem] = []
        fetched = 0
        while queue and fetched < self.max_pages:
            url, depth, anchor = queue.popleft()
            if url in seen:
                continue
            seen.add(url)
            if not self.in_scope(url) or SKIP_EXT.search(url):
                continue
            if not self.allowed_by_robots(url):  # checked first so the log states the true reason
                self.events.append(Event(url, "skipped_robots", reason="disallowed by robots.txt"))
                continue
            if EXCLUDE.search(url):
                self.events.append(Event(url, "skipped_irrelevant", reason="excluded pattern"))
                continue
            if depth > 0 and not (RELEVANT.search(url) or RELEVANT.search(anchor)):
                self.events.append(Event(url, "skipped_irrelevant", reason="not banking-product related"))
                continue
            item, links = self.fetch(url, incremental)
            fetched += 1
            if item:
                items.append(item)
            if depth < self.max_depth:
                for href, text in links:
                    queue.append((href, depth + 1, text))
        return items

    def fetch(self, url: str, incremental: bool = True) -> tuple[CollectedItem | None, list[tuple[str, str]]]:
        prev = self.sources.get(url, {})
        headers = {}
        if incremental and prev.get("etag"):
            headers["If-None-Match"] = prev["etag"]
        if incremental and prev.get("last_modified"):
            headers["If-Modified-Since"] = prev["last_modified"]
        try:
            r = self._get(url, headers)
        except httpx.HTTPError as e:
            self.events.append(Event(url, "failed", reason=type(e).__name__))
            return None, []
        if r.status_code == 304:
            self.events.append(Event(url, "unchanged", 304))
            return None, []
        if r.status_code != 200:
            self.events.append(Event(url, "failed", r.status_code, reason=f"HTTP {r.status_code}"))
            return None, []
        ctype = r.headers.get("content-type", "").lower()
        body = r.content
        is_pdf = "pdf" in ctype or body[:5] == b"%PDF-"
        if is_pdf and len(body) > MAX_PDF_BYTES:
            self.events.append(Event(url, "failed", 200, reason="PDF exceeds size limit"))
            return None, []
        if not is_pdf and "html" not in ctype:
            self.events.append(Event(url, "skipped_irrelevant", 200, reason=f"content-type {ctype}"))
            return None, []
        sha = hashlib.sha256(body).hexdigest()
        kind = "pdf" if is_pdf else "html"
        sub = "pdf" if is_pdf else "website"
        rel = f"raw/{sub}/{sha}.{kind}"
        path = self.data_dir / rel
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        title, links, text = None, [], ""
        if not is_pdf:
            html = r.text
            soup = BeautifulSoup(html, "lxml")
            title = soup.title.get_text(" ", strip=True) if soup.title else None
            text = soup.get_text(" ", strip=True)[:20000]
            for el in soup.find_all(["iframe", "embed", "object"]):  # embedded documents (e.g. PDFs)
                src = (el.get("src") or el.get("data") or "").strip()
                if src:
                    links.append((_norm(urljoin(url, src)), title or ""))
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                    continue
                links.append((_norm(urljoin(url, href)), " ".join(a.get_text().split())[:80]))
        now = datetime.now(UTC).isoformat()
        versions = prev.get("versions", [])
        # Change detection on the normalised main text: pages embed dynamic markup (tokens, timestamps)
        # that changes raw bytes on every request without any change to the published information.
        chash = content_hash(body, kind)
        latest = versions[-1].get("content_hash", versions[-1]["sha256"]) if versions else None
        dup_of = self._hash_to_url.get(chash)
        if latest == chash:
            self.events.append(Event(url, "unchanged", 200))
            return None, links
        if dup_of and dup_of != url:
            self.events.append(Event(url, "duplicate", 200, reason=f"same content as {dup_of}"))
            return None, links
        is_new = not versions
        versions.append({"sha256": sha, "content_hash": chash, "path": rel, "collected_at": now,
                         "publication_date": find_publication_date(text) if text else None})
        self.sources[url] = {"url": url, "content_type": kind, "title": title or prev.get("title"),
                             "category_hint": guess_category(url, title or "", text),
                             "etag": r.headers.get("etag"), "last_modified": r.headers.get("last-modified"),
                             "last_status": 200, "last_checked": now, "versions": versions}
        self._hash_to_url[chash] = url
        self.events.append(Event(url, "new" if is_new else "new_version", 200))
        return CollectedItem(url=url, sha256=sha, raw_path=rel, content_type=kind, title=title,
                             category_hint=self.sources[url]["category_hint"], is_new=is_new,
                             is_changed=not is_new, publication_date=versions[-1]["publication_date"],
                             collected_at=now), links

    # ------------------------------------------------------------------ persistence
    def save(self, run_id: str, started_at: str) -> dict:
        self.sources_path.write_text(json.dumps(self.sources, ensure_ascii=False, indent=2))
        logp = self.meta_dir / "collection_logs.json"
        logs = json.loads(logp.read_text()) if logp.exists() else []
        summary: dict[str, int] = {}
        for e in self.events:
            summary[e.outcome] = summary.get(e.outcome, 0) + 1
        run = {"run_id": run_id, "started_at": started_at, "finished_at": datetime.now(UTC).isoformat(),
               "user_agent": USER_AGENT, "summary": summary, "events": [asdict(e) for e in self.events]}
        logs.append(run)
        logp.write_text(json.dumps(logs, ensure_ascii=False, indent=2))
        return summary
