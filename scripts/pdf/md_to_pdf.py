"""Professional banking-document PDF renderer (Markdown subset -> A4 PDF) using ReportLab.

Supports: YAML front matter (title page, document control, version history), automatic table of
contents, headings (#, ##, ###), paragraphs, bullet and numbered lists, pipe tables, **bold**,
`code`, header/footer with "Page X of Y". Black text on white; no colour, underline or decoration.

Fonts: Times New Roman is used when an installed copy permitting embedding is found; otherwise a
metrically compatible open font (Liberation Serif / TeX Gyre Termes) is used and the substitution
is reported in the PDF metadata and on stdout. Bengali text runs are set in Noto Serif Bengali
(SIL OFL) with HarfBuzz shaping (uharfbuzz) so conjuncts render correctly.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

import yaml
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, ListFlowable, ListItem,
                                NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

FONT_DIR = Path(__file__).resolve().parent / "fonts"
SERIF_CANDIDATES = [
    ("Times New Roman", [Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts"),
                          Path("/usr/share/fonts/truetype/msttcorefonts"), Path("C:/Windows/Fonts")],
     {"regular": ["Times New Roman.ttf", "times.ttf", "Times_New_Roman.ttf"],
      "bold": ["Times New Roman Bold.ttf", "timesbd.ttf", "Times_New_Roman_Bold.ttf"],
      "italic": ["Times New Roman Italic.ttf", "timesi.ttf"],
      "bolditalic": ["Times New Roman Bold Italic.ttf", "timesbi.ttf"]}),
    ("Liberation Serif", [Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/liberation"),
                           FONT_DIR],
     {"regular": ["LiberationSerif-Regular.ttf"], "bold": ["LiberationSerif-Bold.ttf"],
      "italic": ["LiberationSerif-Italic.ttf"], "bolditalic": ["LiberationSerif-BoldItalic.ttf"]}),
]
_BN = "\u0980-\u09FF\u0964\u0965\u200C\u200D"
BENGALI_RE = re.compile(rf"([{_BN}]+(?:[\s,.()\-:;/+]+[{_BN}]+)*)")


@dataclass
class FontSet:
    family: str
    regular: str = "Serif"
    bold: str = "Serif-Bold"
    italic: str = "Serif-Italic"
    bengali: str | None = None
    bengali_bold: str | None = None
    notes: list[str] = field(default_factory=list)


def _find(dirs, names):
    for d in dirs:
        for n in names:
            p = d / n
            if p.exists():
                return p
    return None


def _embeddable(path: Path) -> bool:
    try:
        from fontTools.ttLib import TTFont as FT
        fs = FT(str(path))["OS/2"].fsType
        return not (fs & 0x0002) or bool(fs & 0x000C)  # restricted-licence bit without override
    except Exception:  # fontTools absent: assume permitted only for open fonts
        return "Liberation" in path.name


def register_fonts() -> FontSet:
    for family, dirs, files in SERIF_CANDIDATES:
        paths = {k: _find(dirs, v) for k, v in files.items()}
        if paths["regular"] and paths["bold"] and _embeddable(paths["regular"]):
            fs = FontSet(family=family)
            pdfmetrics.registerFont(TTFont("Serif", str(paths["regular"])))
            pdfmetrics.registerFont(TTFont("Serif-Bold", str(paths["bold"])))
            pdfmetrics.registerFont(TTFont("Serif-Italic", str(paths["italic"] or paths["regular"])))
            pdfmetrics.registerFont(TTFont("Serif-BoldItalic", str(paths["bolditalic"] or paths["bold"])))
            pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-Bold",
                                          italic="Serif-Italic", boldItalic="Serif-BoldItalic")
            if family != "Times New Roman":
                fs.notes.append(f"Times New Roman not available; substituted metric-compatible {family}.")
            break
    else:
        raise SystemExit("No embeddable serif font found (Times New Roman or Liberation Serif). "
                         "Install fonts-liberation or place LiberationSerif-*.ttf in scripts/pdf/fonts.")
    breg, bbold = FONT_DIR / "NotoSerifBengali-Regular.ttf", FONT_DIR / "NotoSerifBengali-Bold.ttf"
    if breg.exists():
        pdfmetrics.registerFont(TTFont("Bengali", str(breg), shapable=True))
        pdfmetrics.registerFont(TTFont("Bengali-Bold", str(bbold if bbold.exists() else breg), shapable=True))
        pdfmetrics.registerFontFamily("Bengali", normal="Bengali", bold="Bengali-Bold",
                                      italic="Bengali", boldItalic="Bengali-Bold")
        fs.bengali, fs.bengali_bold = "Bengali", "Bengali-Bold"
    else:
        fs.notes.append("Noto Serif Bengali not found; Bangla text may not render.")
    _register_mono(fs)
    return fs


def _register_mono(fs: "FontSet") -> None:
    """Code is set in the serif font. Built-in Type 1 Courier cannot be shaped (shaping is required for Bangla), and
    ReportLab 4 fails to measure shaped text in Courier New; the serif keeps documents consistent and plain."""
    if "Mono" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Mono", pdfmetrics.getFont("Serif").face.filename))


# ----------------------------------------------------------------------------- styles
def make_styles(body_size: float = 11.5):
    base = dict(fontName="Serif", textColor=colors.black, leading=body_size * 1.38, shaping=1)
    s = {
        "body": ParagraphStyle("body", fontSize=body_size, alignment=TA_JUSTIFY, spaceAfter=6, **base),
        "cell": ParagraphStyle("cell", fontSize=body_size - 1.5, alignment=TA_LEFT,
                               **{**base, "leading": (body_size - 1.5) * 1.3}),
        "cellh": ParagraphStyle("cellh", fontSize=body_size - 1.5, alignment=TA_LEFT,
                                **{**base, "fontName": "Serif-Bold", "leading": (body_size - 1.5) * 1.3}),
        "h1": ParagraphStyle("h1", fontSize=16, spaceBefore=16, spaceAfter=8, keepWithNext=1,
                             **{**base, "fontName": "Serif-Bold", "leading": 20}),
        "h2": ParagraphStyle("h2", fontSize=13.5, spaceBefore=12, spaceAfter=6, keepWithNext=1,
                             **{**base, "fontName": "Serif-Bold", "leading": 17}),
        "h3": ParagraphStyle("h3", fontSize=12, spaceBefore=9, spaceAfter=4, keepWithNext=1,
                             **{**base, "fontName": "Serif-Bold", "leading": 15}),
        "title": ParagraphStyle("title", fontSize=24, alignment=TA_CENTER, spaceAfter=14,
                                **{**base, "fontName": "Serif-Bold", "leading": 30}),
        "subtitle": ParagraphStyle("subtitle", fontSize=15, alignment=TA_CENTER, spaceAfter=10,
                                   **{**base, "leading": 20}),
        "center": ParagraphStyle("center", fontSize=12, alignment=TA_CENTER, **base),
        "org": ParagraphStyle("org", fontSize=18, alignment=TA_CENTER, spaceAfter=4,
                              **{**base, "fontName": "Serif-Bold", "leading": 22}),
        "toc_title": ParagraphStyle("toc_title", fontSize=16, spaceAfter=12,
                                    **{**base, "fontName": "Serif-Bold", "leading": 20}),
        "code": ParagraphStyle("code", fontSize=body_size - 2, leftIndent=12, spaceAfter=6,
                               **{**base, "fontName": "Mono", "leading": (body_size - 2) * 1.3}),
    }
    return s


# ----------------------------------------------------------------------------- inline markup
def inline(text: str, fonts: FontSet) -> str:
    """Convert inline Markdown to ReportLab mini-markup, escaping XML and switching Bengali runs."""
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`", text):
        out.append(_inline_plain(text[pos:m.start()], fonts))
        code = escape(_font_safe(m.group(1)))
        if fonts.bengali:
            code = _bengali_re(fonts.bengali).sub(lambda b: f'<font name="{fonts.bengali}">{b.group(1)}</font>', code)
        out.append(f'<font name="Mono">{code}</font>')
        pos = m.end()
    out.append(_inline_plain(text[pos:], fonts))
    return "".join(out)


# Symbols the serif font lacks: replaced by words (never drawn as an empty box). Others are dropped and reported.
SYMBOL_WORDS = {"\u260e": "Tel.", "\u2706": "Tel.", "\u260f": "Tel.", "\u2709": "Email", "\u2713": "yes",
                "\uf0b7": "-", "\uf0a7": "-", "\uf076": "-", "\u25cf": "-", "\u25aa": "-", "\u27a2": "-",
                "\u2010": "-", "\u2011": "-", "\u00a0": " ",
                "\u2282": "within", "\u2286": "within", "\u2208": "in", "\u2209": "not in", "\u2227": "and",
                "\u222a": "or"}
SUBSTITUTED: dict[str, int] = {}


def _font_safe(text: str) -> str:
    cmap = pdfmetrics.getFont("Serif").face.charToGlyph
    out = []
    for ch in text:
        if ord(ch) in cmap or ch in "\n\t" or "\u0980" <= ch <= "\u09ff" or ch in "\u0964\u0965\u200c\u200d":
            out.append(ch)
        else:
            SUBSTITUTED[f"U+{ord(ch):04X}"] = SUBSTITUTED.get(f"U+{ord(ch):04X}", 0) + 1
            rep = SYMBOL_WORDS.get(ch, "")
            out.append(f" {rep} " if rep and rep not in "- " else rep)
    return re.sub(r"  +", " ", "".join(out))


def _inline_plain(text: str, fonts: FontSet) -> str:
    t = escape(_font_safe(text))
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", t)  # links as plain text: no underline/colour
    if fonts.bengali:
        t = _bengali_re(fonts.bengali).sub(lambda m: f'<font name="{fonts.bengali}">{m.group(1)}</font>', t)
        # ReportLab's shaper emits notdef when a Latin letter and a Bengali run share one word across fonts:
        # separate them with a space (counted, so the change is reported rather than silent).
        t, n = re.subn(rf'(?<=[A-Za-z])(<font name="{fonts.bengali}">)', r" \1", t)
        t, n2 = re.subn(rf'(<font name="{fonts.bengali}">[^<]*</font>)(?=[A-Za-z])', r"\1 ", t)
        if n + n2:
            SUBSTITUTED["latin-bengali word split"] = SUBSTITUTED.get("latin-bengali word split", 0) + n + n2
    return t


_BN_RE_CACHE: dict[str, re.Pattern] = {}


def _bengali_re(font: str) -> re.Pattern:
    """Bengali runs plus adjacent punctuation/digits the Bengali font can draw. A run must not begin or end in
    the middle of a word in another font: ReportLab shapes per word and then draws empty boxes."""
    if font not in _BN_RE_CACHE:
        cmap = pdfmetrics.getFont(font).face.charToGlyph
        edge = "".join(re.escape(chr(c)) for c in list(range(33, 127)) + [0x2018, 0x2019, 0x201C, 0x201D]
                       if c in cmap and not chr(c).isalpha() and chr(c) not in "<>&;")
        _BN_RE_CACHE[font] = re.compile(rf"([{edge}]*[{_BN}]+(?:[\s,.()\-:;/+]+[{_BN}]+)*[{edge}]*)")
    return _BN_RE_CACHE[font]


# ----------------------------------------------------------------------------- markdown parse
def parse_front_matter(md: str):
    if md.startswith("---\n"):
        end = md.find("\n---", 4)
        meta = yaml.safe_load(md[4:end]) or {}
        return meta, md[end + 4:].lstrip("\n")
    return {}, md


def split_row(line: str):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def build_table(rows, fonts, st, avail_width):
    header, body = rows[0], rows[1:]
    ncol = len(header)
    body = [(r + [""] * ncol)[:ncol] for r in body]
    # column widths proportional to content length, clamped
    lens = []
    for c in range(ncol):
        col = [header[c]] + [r[c] for r in body]
        longest_word = max((len(w) for cell in col for w in cell.split()), default=4)
        avg = sum(len(x) for x in col) / len(col)
        lens.append(max(avg, longest_word * 1.1, 6))
    total = sum(lens)
    widths = [avail_width * l / total for l in lens]
    # Never break inside a word: each column is at least as wide as its longest word (capped at 40% of the
    # line so a long URL cannot squeeze the others). Extra width is taken from columns with slack.
    pad = 9
    def word_w(text, font, size):
        return max((pdfmetrics.stringWidth(w, font, size) for w in re.sub(r"[*`]", "", text).split()), default=0)
    floor = []
    for c in range(ncol):
        need = max([word_w(header[c], "Serif-Bold", st["cellh"].fontSize)] +
                   [word_w(r[c], "Serif", st["cell"].fontSize) for r in body]) + pad
        floor.append(min(max(need, 12 * mm), 0.4 * avail_width))
    if sum(floor) >= avail_width:
        widths = [avail_width * f / sum(floor) for f in floor]
    else:
        widths = [max(w, f) for w, f in zip(widths, floor)]
        excess = sum(widths) - avail_width
        slack = [w - f for w, f in zip(widths, floor)]
        if excess > 0 and sum(slack) > 0:
            widths = [w - excess * sl / sum(slack) for w, sl in zip(widths, slack)]
    data = [[Paragraph(inline(h, fonts), st["cellh"]) for h in header]]
    data += [[Paragraph(inline(c, fonts), st["cell"]) for c in r] for r in body]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


class Heading(Paragraph):
    def __init__(self, text, style, level, key):
        super().__init__(text, style)
        self.toc_level, self.key, self.plain = level, key, text


def md_to_flowables(md: str, fonts: FontSet, st, avail_width):
    lines = md.splitlines()
    flow, i, hcount = [], 0, 0
    para: list[str] = []

    def flush_para():
        if para:
            flow.append(Paragraph(inline(" ".join(para), fonts), st["body"]))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush_para(); i += 1; continue
        if s.startswith("```"):
            flush_para(); i += 1; code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i]); i += 1
            i += 1
            for cl in code:
                flow.append(Paragraph(escape(_font_safe(cl)).replace(" ", "&nbsp;") or "&nbsp;", st["code"]))
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            flush_para()
            level = len(m.group(1)); hcount += 1
            text = inline(m.group(2).strip(), fonts)
            flow.append(Heading(text, st[f"h{level}"], level - 1, f"h{hcount}"))
            i += 1; continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{3,}", lines[i + 1].strip()):
            flush_para()
            rows = [split_row(s)]; i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i])); i += 1
            flow.append(Spacer(1, 3))
            flow.append(build_table(rows, fonts, st, avail_width))
            flow.append(Spacer(1, 8))
            continue
        lm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if lm:
            flush_para()
            ordered = lm.group(2)[0].isdigit()
            items = []
            while i < len(lines):
                lm2 = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
                if not lm2 or (lm2.group(2)[0].isdigit()) != ordered:
                    if lines[i].startswith("  ") and items and lines[i].strip():
                        items[-1] += " " + lines[i].strip(); i += 1; continue
                    break
                items.append(lm2.group(3)); i += 1
            lf = ListFlowable(
                [ListItem(Paragraph(inline(t, fonts), st["body"]), leftIndent=18) for t in items],
                bulletType="1" if ordered else "bullet", start=1 if ordered else "\u2022", leftIndent=18,
                bulletFontName="Serif", bulletFontSize=st["body"].fontSize - 1,
                bulletFormat="%s." if ordered else None, bulletColor=colors.black)
            flow.append(lf)
            continue
        para.append(s); i += 1
    flush_para()
    return flow


# ----------------------------------------------------------------------------- document
class NumberedDoc(BaseDocTemplate):
    def __init__(self, filename, meta, fonts, **kw):
        super().__init__(filename, pagesize=A4, leftMargin=25 * mm, rightMargin=22 * mm,
                         topMargin=25 * mm, bottomMargin=22 * mm,
                         title=meta.get("title", ""), author=meta.get("prepared_by", ""),
                         subject=meta.get("subtitle", ""), creator="SBL AICB md_to_pdf (ReportLab)",
                         keywords=" ".join(fonts.notes), **kw)
        self.meta, self.fonts = meta, fonts
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("title", [frame], onPage=lambda c, d: None),
                               PageTemplate("body", [frame], onPage=self._decorate)])

    def afterFlowable(self, f):
        if isinstance(f, Heading) and f.toc_level <= 1:
            self.canv.bookmarkPage(f.key)
            self.canv.addOutlineEntry(re.sub("<[^>]+>", "", f.plain), f.key, level=f.toc_level)
            self.notify("TOCEntry", (f.toc_level, f.plain, self.page, f.key))

    def _decorate(self, canv, doc):
        canv.saveState()
        canv.setFillColor(colors.black); canv.setStrokeColor(colors.black)
        w, h = A4
        top = h - 15 * mm
        canv.setFont("Serif", 9)
        canv.drawString(self.leftMargin, top, "Sonali Bank PLC")
        canv.drawRightString(w - self.rightMargin, top,
                             f"{self.meta.get('title', '')}  |  {self.meta.get('doc_id', '')}")
        canv.setLineWidth(0.5)
        canv.line(self.leftMargin, top - 3, w - self.rightMargin, top - 3)
        bot = 13 * mm
        canv.line(self.leftMargin, bot + 9, w - self.rightMargin, bot + 9)
        canv.drawString(self.leftMargin, bot, f"{self.meta.get('classification', '')}   Version {self.meta.get('version', '')}")
        canv._sbl_pn = (w - self.rightMargin, bot, doc.page)
        canv.restoreState()


def _total_pages_canvas(total_holder):
    from reportlab.pdfgen.canvas import Canvas

    class C(Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._sbl_pn = None
            self._startPage()

        def save(self):
            n = len(self._saved)
            total_holder[0] = n
            for state in self._saved:
                self.__dict__.update(state)
                pn = state.get("_sbl_pn")
                if pn:
                    self.setFont("Serif", 9)
                    self.setFillColor(colors.black)
                    self.drawRightString(pn[0], pn[1], f"Page {pn[2]} of {n}")
                super().showPage()
            super().save()
    return C


def title_page(meta, fonts, st):
    f = [Spacer(1, 30 * mm),
         Paragraph("SONALI BANK PLC", st["org"]),
         Paragraph(inline(meta.get("subtitle", ""), fonts), st["subtitle"]),
         Spacer(1, 25 * mm),
         Paragraph(inline(meta.get("title", ""), fonts), st["title"]),
         Spacer(1, 10 * mm)]
    rows = [["Document identifier", meta.get("doc_id", "")], ["Version", str(meta.get("version", ""))],
            ["Status", meta.get("status", "")], ["Date of issue", meta.get("date", "")],
            ["Prepared by", meta.get("prepared_by", "")], ["Classification", meta.get("classification", "")]]
    t = Table([[Paragraph(f"<b>{escape(a)}</b>", st["cell"]), Paragraph(inline(b, fonts), st["cell"])]
               for a, b in rows], colWidths=[55 * mm, 95 * mm], hAlign="CENTER")
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    f += [t, Spacer(1, 30 * mm),
          Paragraph("Local AI Banking Chatbot and Knowledge Management System Project", st["center"])]
    return f


def control_page(meta, fonts, st, avail):
    f = [Heading("Document Control Information", st["h1"], 0, "doccontrol")]
    rows = [["Field", "Value"], ["Document title", meta.get("title", "")],
            ["Project", meta.get("subtitle", "")], ["Document identifier", meta.get("doc_id", "")],
            ["Current version", str(meta.get("version", ""))], ["Status", meta.get("status", "")],
            ["Owner", meta.get("prepared_by", "")], ["Classification", meta.get("classification", "")],
            ["Distribution", meta.get("distribution", "Project sponsor, supervising officers, ICT Division, Information Security")],
            ["Review cycle", meta.get("review_cycle", "On each phase completion or material scope change")]]
    f.append(build_table(rows, fonts, st, avail))
    f.append(Spacer(1, 10))
    f.append(Paragraph("<b>Version History</b>", st["h2"]))
    hist = [["Version", "Date", "Description of change", "Author"]]
    for h in meta.get("history", []):
        hist.append([p.strip() for p in str(h).split("|")])
    f.append(build_table(hist, fonts, st, avail))
    if fonts.notes:
        f.append(Spacer(1, 8))
        f.append(Paragraph("<b>Rendering note:</b> " + escape(" ".join(fonts.notes)), st["body"]))
    return f


def render(md_path: Path, pdf_path: Path, extra_meta: dict | None = None) -> dict:
    fonts = register_fonts()
    meta, body = parse_front_matter(md_path.read_text(encoding="utf-8"))
    meta.update(extra_meta or {})
    st = make_styles()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = NumberedDoc(str(pdf_path), meta, fonts)
    avail = doc.width
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("toc1", fontName="Serif-Bold", fontSize=11, leading=15, leftIndent=0, firstLineIndent=0),
        ParagraphStyle("toc2", fontName="Serif", fontSize=10.5, leading=13.5, leftIndent=14, firstLineIndent=0),
    ]
    toc.dotsMinLevel = 0
    story = title_page(meta, fonts, st)
    story += [NextPageTemplate("body"), PageBreak()]
    story += control_page(meta, fonts, st, avail)
    story += [PageBreak(), Paragraph("Table of Contents", st["toc_title"]), toc, PageBreak()]
    story += md_to_flowables(body, fonts, st, avail)
    holder = [0]
    doc.multiBuild(story, canvasmaker=_total_pages_canvas(holder))
    notes = list(fonts.notes)
    if SUBSTITUTED:
        notes.append("symbols not in the serif font replaced or removed: " +
                     ", ".join(f"{k} x{v}" for k, v in sorted(SUBSTITUTED.items())))
        SUBSTITUTED.clear()
    return {"pages": holder[0], "font_family": fonts.family, "notes": notes}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("markdown", type=Path)
    ap.add_argument("pdf", type=Path)
    a = ap.parse_args(argv)
    info = render(a.markdown, a.pdf)
    print(f"{a.pdf}: {info['pages']} pages, font={info['font_family']}" +
          (f" notes={info['notes']}" if info["notes"] else ""))


if __name__ == "__main__":
    sys.exit(main())
