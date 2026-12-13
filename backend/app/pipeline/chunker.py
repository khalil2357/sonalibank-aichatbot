"""Boundary-aware chunking (FR-PROC-05): paragraphs, then sentences (incl. Bengali danda); table rows kept whole."""
import re

SENT_SPLIT = re.compile(r"(?<=[.!?।])\s+")


def _units(text: str) -> list[str]:
    units = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        lines = para.split("\n")
        # table-like rows ("A: x; B: y") and short list lines stay as their own units
        if len(lines) > 1 and sum(1 for ln in lines if ": " in ln or len(ln) < 100) >= len(lines) * 0.6:
            units.extend(ln.strip() for ln in lines if ln.strip())
        else:
            units.append(" ".join(ln.strip() for ln in lines))
    return units


def _split_long(unit: str, size: int) -> list[str]:
    if len(unit) <= size:
        return [unit]
    out, cur = [], ""
    for s in SENT_SPLIT.split(unit):
        if len(s) > size:  # hard split very long sentence on whitespace
            words, buf = s.split(), ""
            for w in words:
                if len(buf) + len(w) + 1 > size and buf:
                    out.append(buf)
                    buf = w
                else:
                    buf = f"{buf} {w}".strip()
            s = buf
        if len(cur) + len(s) + 1 > size and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def chunk_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    pieces: list[str] = []
    for u in _units(text):
        pieces.extend(_split_long(u, size))
    chunks, cur = [], []
    cur_len = 0
    for p in pieces:
        if cur and cur_len + len(p) + 1 > size:
            chunks.append("\n".join(cur))
            # overlap: carry trailing pieces up to `overlap` characters
            carry, clen = [], 0
            for q in reversed(cur):
                if clen + len(q) > overlap:
                    break
                carry.insert(0, q)
                clen += len(q) + 1
            cur, cur_len = carry, clen
        cur.append(p)
        cur_len += len(p) + 1
    if cur:
        last = "\n".join(cur)
        if not chunks or last not in chunks[-1]:
            chunks.append(last)
    return [c for c in chunks if len(c.strip()) >= 20]


def contextualise(chunk: str, title: str, category: str) -> str:
    """Text that is embedded: title and category prefix give the vector document context."""
    return f"{title} — {category}\n{chunk}"
