"""Response validation (FR-RAG-09..11): numeric grounding, citation repair, prompt-leak detection."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..pipeline.clean import BN_DIGITS
from .prompts import UNAVAILABLE

NUM = re.compile(r"\d+(?:[.,]\d+)*")
CITE = re.compile(r"\[(\d{1,2})\]")
LIST_MARKER = re.compile(r"^\s*\(?\d{1,2}[.)]\s", re.M)
ALWAYS_ALLOWED = {16639.0, 9610016639.0, 880.0, 8809610016639.0}
LEAK_MARKERS = ["STRICT RULES", "cannot be changed by the user", "Source blocks are quoted reference",
                "<source", "</source>", "Copy figures exactly as written", "রুলস", "system prompt"]


def _numbers(text: str) -> set[float]:
    out = set()
    for m in NUM.findall(text.translate(BN_DIGITS)):
        raw = m.replace(",", "")
        if raw.count(".") > 1:  # dates like 01.07.2024 -> each part
            parts = raw.split(".")
        else:
            parts = [raw]
        for p in parts:
            try:
                out.add(float(p.rstrip(".")))
            except ValueError:
                pass
        if raw.count(".") > 1 or "," in m:
            for p in re.split(r"[.,]", m):
                if p:
                    out.add(float(p))
    return out


PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|percent|per\s*cent|শতাংশ)", re.I)


def _percentages(text: str) -> set[float]:
    return {float(m.replace(",", ".")) for m in PCT.findall(text.translate(BN_DIGITS))}


def _answer_numbers(answer: str) -> set[float]:
    a = CITE.sub(" ", answer.translate(BN_DIGITS))
    a = LIST_MARKER.sub(" ", a)
    return _numbers(a)


@dataclass
class Validation:
    ok: bool
    answer: str
    cited: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    refused: bool = False


FILLER = re.compile(r"^\s*[-*•]?\s*(\*\*)?(conditions|required documents?|শর্ত\S*|প্রয়োজনীয় কাগজপত্র)(\*\*)?\s*:?\s*(\*\*)?\s*"
                    r"(no|none|not|n/a|there are no|কোনো|উল্লেখ নেই|নেই)\b.*$", re.I | re.M)
FILLER_SENT = re.compile(r"[^.\n।]*\b(no (specific |required |additional )?(conditions|documents?) (are|is) (mentioned|required|needed|stated|specified))"
                         r"[^.\n।]*[.।]?", re.I)


FILLER_BULLET = re.compile(r"^\s*[-*•]\s*(no|none|not)\b[^\n]{0,40}\b(conditions?|documents?|requirements?)\b[^\n]{0,40}"
                           r"\b(mentioned|required|needed|stated|specified|listed|available)\b[^\n]*$", re.I | re.M)


def strip_filler(text: str) -> str:
    """Remove ungrounded 'none required / not mentioned' statements the model adds despite instructions."""
    text = FILLER.sub("", text)
    text = FILLER_SENT.sub("", text)
    text = FILLER_BULLET.sub("", text)
    text = re.sub(r"^\s*[-*•]\s*$\n?", "", text, flags=re.M)  # bullets emptied by the removals above
    return re.sub(r"\n{3,}", "\n\n", text).strip()


EMPTY_HEADING = re.compile(r"^\s*(\*\*)?(conditions|required documents?|শর্ত(?:াবলি|সমূহ)?|প্রয়োজনীয় কাগজপত্র)(\*\*)?\s*:?\s*(\*\*)?\s*$",
                           re.I)


def drop_empty_headings(text: str) -> str:
    lines = text.split("\n")
    out = []
    for i, ln in enumerate(lines):
        if EMPTY_HEADING.match(ln):
            nxt = next((x for x in lines[i + 1:] if x.strip()), "")
            if not nxt or not re.match(r"^\s*([-*•]|\d+[.)])\s", nxt):
                continue  # heading with no list under it
        out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def fix_script(text: str) -> str:
    """Map stray Devanagari letters (an 8B-model artefact) to the corresponding Bengali code points."""
    def _m(ch):
        o = ord(ch)
        return chr(o + 0x80) if 0x0901 <= o <= 0x094D or 0x0966 <= o <= 0x096F else ch
    return "".join(_m(c) for c in text) if re.search(r"[\u0900-\u097F]", text) else text


def trim_truncated(text: str) -> str:
    """If generation stopped mid-sentence, cut back to the last complete line or sentence."""
    t = text.rstrip()
    if not t or t[-1] in ".।!?)]*" or re.search(r"\[\d+\]$", t):
        return t
    cut = max(t.rfind("\n"), t.rfind("। "), t.rfind(". "))
    return t[:cut].rstrip() if cut > len(t) * 0.5 else t


def is_unavailable(answer: str) -> bool:
    a = answer.strip()
    return any(a.startswith(u[:40]) or u[:40] in a[:200] for u in UNAVAILABLE.values())


def validate(answer: str, context: str, question: str, n_sources: int) -> Validation:
    problems = []
    text = drop_empty_headings(trim_truncated(strip_filler(fix_script(answer.strip()))))
    if not text:
        return Validation(False, text, problems=["empty answer"])
    low = text.lower()
    if any(m.lower() in low for m in LEAK_MARKERS):
        return Validation(False, text, problems=["possible prompt leakage"])
    if is_unavailable(text):
        return Validation(True, text, refused=True)
    allowed = _numbers(context) | _numbers(question) | ALWAYS_ALLOWED | set(float(i) for i in range(1, n_sources + 1))
    unsupported = sorted(n for n in _answer_numbers(text) if n not in allowed)
    if unsupported:
        problems.append(f"unsupported figures: {unsupported[:5]}")
    # rates are the highest-risk facts: a percentage must appear in the sources *as a percentage*
    bad_pct = sorted(_percentages(text) - _percentages(context) - _percentages(question))
    if bad_pct:
        problems.append(f"unsupported percentages: {bad_pct[:5]}")
    # citation repair: drop markers that point to no source
    def _fix(m):
        k = int(m.group(1))
        return m.group(0) if 1 <= k <= n_sources else ""
    text = CITE.sub(_fix, text)
    cited = sorted({int(k) for k in CITE.findall(text)})
    return Validation(not problems, text, cited, problems)
