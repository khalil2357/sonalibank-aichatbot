"""Text normalisation for Bangla and English (FR-PROC-04)."""
import re
import unicodedata

_ZW_OUTSIDE_BN = re.compile(r"(?<![ঀ-৿])[​-‍﻿]|[​﻿]")
_SPACES = re.compile(r"[ \t  -   　]+")
_CTRL = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\uFDD0-\uFDEF\uFFFE\uFFFF]")  # controls + Unicode noncharacters
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def clean_text(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = _CTRL.sub("", t)
    t = _ZW_OUTSIDE_BN.sub("", t)  # keep ZWJ/ZWNJ inside Bengali words (they affect conjunct rendering)
    t = _SPACES.sub(" ", t)
    lines = [ln.strip() for ln in t.splitlines()]
    out, blank = [], 0
    for ln in lines:
        if not ln:
            blank += 1
            if blank <= 1:
                out.append("")
            continue
        blank = 0
        out.append(ln)
    return "\n".join(out).strip()


def remove_repeated_lines(pages: list[str], min_pages: int = 3) -> list[str]:
    """Drop header/footer lines that repeat on most pages of a PDF."""
    if len(pages) < min_pages:
        return pages
    counts: dict[str, int] = {}
    for p in pages:
        for ln in set(x.strip() for x in p.splitlines() if x.strip()):
            counts[ln] = counts.get(ln, 0) + 1
    rep = {ln for ln, c in counts.items() if c >= max(min_pages, int(len(pages) * 0.6)) and len(ln) < 120}
    return ["\n".join(x for x in p.splitlines() if x.strip() not in rep) for p in pages]


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    bn = sum(1 for c in letters if "ঀ" <= c <= "৿")
    ratio = bn / len(letters)
    return "bn" if ratio >= 0.6 else ("mixed" if ratio >= 0.15 else "en")


_DOUBLE_SIGN = re.compile(r"[া-ৌৗ][া-ৌৗ]")


def bangla_misencoded(text: str) -> bool:
    """True when a Bangla text layer was mis-mapped by the PDF producer (e.g. "বাাংলাদেশ").

    Two consecutive dependent vowel signs never occur in well-formed Bangla. Measured on the collected
    corpus: 0 per 1000 Bengali characters for well-formed documents, 19-27 for broken PDF text layers.
    """
    bn = sum(1 for ch in text if "ঀ" <= ch <= "৿")
    return bn >= 200 and len(_DOUBLE_SIGN.findall(text)) * 1000 / bn >= 3


_WORDLIKE = re.compile(r"^[A-Za-z][a-z]+[.,;:)]?$|^[A-Z]{2,}[.,;:]?$|^[\d০-৯][\d০-৯,./%-]*$|^[ঀ-৿]+[।,]?$")


def wordlike_ratio(text: str) -> float:
    toks = text.split()
    return sum(bool(_WORDLIKE.match(t)) for t in toks) / len(toks) if toks else 1.0


def text_layer_unreadable(text: str) -> bool:
    """True for PDF text layers that are not real text: broken OCR of scans, or legacy non-Unicode Bangla fonts
    (SutonnyMJ/Bijoy, e.g. "gybvdv" for মুনাফা). Measured on the corpus: unreadable layers 0.14-0.22 word-like
    tokens, readable documents >= 0.46."""
    return len(text.split()) >= 30 and wordlike_ratio(text) < 0.35
