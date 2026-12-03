"""Convert the project's Markdown documents to Word (.docx) and PDF.

Supports the subset of Markdown used in docs/: headings, paragraphs,
bullets, numbered lists, tables, block quotes, horizontal rules and **bold**/*italic*.

Usage:  python -m fraud_agent.reports.md_export docs/01_Project_Charter.md [more.md ...]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (HRFlowable, ListFlowable, ListItem, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

NAVY = "1F3A5F"
TEAL = "2A7F8E"
FOOTER = "Fraud Detection Agent | Portfolio project by Sharmila Adhya | Synthetic data, fictional bank"


# ---------------------------------------------------------------- parsing
def parse(md: str):
    """Yield (kind, payload) blocks."""
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if m := re.match(r"^!\[(.*?)\]\((.+?)\)$", line.strip()):
            yield "img", (m.group(1), m.group(2))
        elif line.strip() == "<<<PAGEBREAK>>>":
            yield "pagebreak", None
        elif m := re.match(r"^(#{1,4})\s+(.*)", line):
            yield "h", (len(m.group(1)), m.group(2))
        elif line.strip() == "---":
            yield "hr", None
        elif line.startswith(">"):
            yield "quote", line.lstrip("> ").strip()
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            yield "table", rows
            continue
        elif re.match(r"^\s*[-*]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]).strip())
                i += 1
            yield "ul", items
            continue
        elif re.match(r"^\s*\d+\.\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip())
                i += 1
            yield "ol", items
            continue
        else:
            yield "p", line.strip()
        i += 1


INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")


def runs(text: str):
    """Split text into (segment, bold, italic, code)."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            yield part[2:-2], True, False, False
        elif part.startswith("`"):
            yield part[1:-1], False, False, True
        elif part.startswith("*") and len(part) > 2:
            yield part[1:-1], False, True, False
        else:
            yield part, False, False, False


# ---------------------------------------------------------------- Word
def _add_runs(par, text):
    for seg, b, it, code in runs(text):
        r = par.add_run(seg)
        r.bold, r.italic = b, it
        if code:
            r.font.name = "Consolas"


def _shade(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def to_docx(md: str, out: Path, base: Path | None = None, footer: str = FOOTER):
    from docx.enum.text import WD_BREAK
    from docx.shared import Inches
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Inches(0.8)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    for lvl, size in ((1, 20), (2, 14), (3, 12)):
        h = doc.styles[f"Heading {lvl}"]
        h.font.color.rgb = RGBColor.from_string(NAVY)
        h.font.size = Pt(size)
    doc.sections[0].footer.paragraphs[0].text = footer

    for kind, val in parse(md):
        if kind == "img":
            p = Path(val[1]) if base is None else base / val[1]
            if p.exists():
                doc.add_picture(str(p), width=Inches(6.6))
                if val[0]:
                    cap = doc.add_paragraph(val[0])
                    cap.runs[0].italic = True
                    cap.runs[0].font.size = Pt(8.5)
            continue
        if kind == "pagebreak":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            continue
        if kind == "h":
            doc.add_heading(re.sub(r"\*", "", val[1]), level=min(val[0], 3))
        elif kind == "p":
            _add_runs(doc.add_paragraph(), val)
        elif kind == "quote":
            p = doc.add_paragraph()
            _add_runs(p, val)
            for r in p.runs:
                r.italic = True
                r.font.color.rgb = RGBColor.from_string(TEAL)
        elif kind in ("ul", "ol"):
            style = "List Bullet" if kind == "ul" else "List Number"
            for item in val:
                _add_runs(doc.add_paragraph(style=style), item)
        elif kind == "table":
            t = doc.add_table(rows=len(val), cols=len(val[0]))
            t.style = "Table Grid"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for r_i, row in enumerate(val):
                for c_i, cell_text in enumerate(row[: len(val[0])]):
                    cell = t.cell(r_i, c_i)
                    cell.text = ""
                    _add_runs(cell.paragraphs[0], cell_text)
                    for run in cell.paragraphs[0].runs:
                        run.font.size = Pt(9)
                        if r_i == 0:
                            run.bold = True
                            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    if r_i == 0:
                        _shade(cell, NAVY)
            doc.add_paragraph()
        elif kind == "hr":
            pass
    doc.save(out)


# ---------------------------------------------------------------- PDF
def _rl(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = []
    for seg, b, it, code in runs(text):
        if b:
            seg = f"<b>{seg}</b>"
        if it:
            seg = f"<i>{seg}</i>"
        if code:
            seg = f"<font face='Courier'>{seg}</font>"
        out.append(seg)
    return "".join(out).replace("☐", "[ ]").replace("≥", "&gt;=").replace("→", "-&gt;").replace("–", "-").replace("—", "-")


def to_pdf(md: str, out: Path, base: Path | None = None, footer_text: str = FOOTER, col_widths: dict | None = None):
    from reportlab.platypus import Image, PageBreak
    ss = getSampleStyleSheet()
    navy = colors.HexColor("#" + NAVY)
    styles = {
        1: ParagraphStyle("h1", parent=ss["Heading1"], textColor=navy, fontSize=18, spaceAfter=8),
        2: ParagraphStyle("h2", parent=ss["Heading2"], textColor=navy, fontSize=13, spaceBefore=10),
        3: ParagraphStyle("h3", parent=ss["Heading3"], textColor=navy, fontSize=11),
    }
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13, alignment=TA_LEFT)
    cell = ParagraphStyle("c", parent=body, fontSize=8, leading=10)
    cellh = ParagraphStyle("ch", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    quote = ParagraphStyle("q", parent=body, textColor=colors.HexColor("#" + TEAL), fontName="Helvetica-Oblique",
                           backColor=colors.HexColor("#EEF5F7"), borderPadding=6, spaceBefore=4, spaceAfter=8)

    flow = []
    width = LETTER[0] - 1.5 * inch
    for kind, val in parse(md):
        if kind == "img":
            p = Path(val[1]) if base is None else base / val[1]
            if p.exists():
                from reportlab.lib.utils import ImageReader
                iw, ih = ImageReader(str(p)).getSize()
                w = width
                flow.append(Image(str(p), width=w, height=w * ih / iw))
                if val[0]:
                    flow.append(Paragraph(f"<i>{_rl(val[0])}</i>", ParagraphStyle("cap", parent=body, fontSize=8)))
                flow.append(Spacer(1, 6))
            continue
        if kind == "pagebreak":
            flow.append(PageBreak())
            continue
        if kind == "h":
            flow.append(Paragraph(_rl(val[1]), styles[min(val[0], 3)]))
        elif kind == "p":
            flow.append(Paragraph(_rl(val), body))
        elif kind == "quote":
            flow.append(Paragraph(_rl(val), quote))
        elif kind in ("ul", "ol"):
            flow.append(ListFlowable([ListItem(Paragraph(_rl(x), body)) for x in val],
                                     bulletType="bullet" if kind == "ul" else "1", leftIndent=14))
        elif kind == "table":
            ncol = len(val[0])
            data = [[Paragraph(_rl(c), cellh if r == 0 else cell) for c in row[:ncol]] for r, row in enumerate(val)]
            ratios = (col_widths or {}).get(tuple(val[0]))
            cw = [width * x / sum(ratios) for x in ratios] if ratios and len(ratios) == ncol else [width / ncol] * ncol
            t = Table(data, colWidths=cw, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4D0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FA")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            flow += [t, Spacer(1, 8)]
        elif kind == "hr":
            flow.append(HRFlowable(width="100%", color=colors.HexColor("#B8C4D0")))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(0.75 * inch, 0.5 * inch, footer_text)
        canvas.drawRightString(LETTER[0] - 0.75 * inch, 0.5 * inch, f"Page {doc_.page}")
        canvas.restoreState()

    SimpleDocTemplate(str(out), pagesize=LETTER, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                      topMargin=0.7 * inch, bottomMargin=0.8 * inch).build(flow, onFirstPage=footer, onLaterPages=footer)


def export(path: Path):
    md = path.read_text(encoding="utf-8")
    to_docx(md, path.with_suffix(".docx"))
    to_pdf(md, path.with_suffix(".pdf"))
    print(f"Exported {path.stem}.docx and .pdf")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        export(Path(p))
