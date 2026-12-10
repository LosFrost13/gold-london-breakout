"""Shared PDF styling for the strategy specification and the interview guide."""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Table, TableStyle

HERE = Path(__file__).parent
R = json.loads((HERE / "results" / "results.json").read_text())
TIMELINE = "Strategy research: 20 May – 23 July 2026 · Final backtest and report: November 2026 (data to 23 October 2026)"

FD = "/usr/share/fonts/truetype/dejavu/"
for name, f in [("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf"), ("Sans-Italic", "DejaVuSans-Oblique.ttf"),
                ("Mono", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(name, FD + f))
registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-Italic", boldItalic="Sans-Bold")

INK, MUTED, RULE = colors.HexColor("#1a1a19"), colors.HexColor("#5f5e5a"), colors.HexColor("#d6d5d0")
ACCENT, TINT, WARM = colors.HexColor("#2a78d6"), colors.HexColor("#eef3fb"), colors.HexColor("#fdf0e8")
W = A4[0] - 36 * mm

body = ParagraphStyle("body", fontName="Sans", fontSize=9, leading=13, textColor=INK, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.2, textColor=MUTED, spaceAfter=3)
h1 = ParagraphStyle("h1", fontName="Sans-Bold", fontSize=16, leading=20.5, textColor=INK, spaceAfter=3)
sub = ParagraphStyle("sub", parent=body, fontSize=10, leading=13.5, textColor=MUTED, spaceAfter=2)
h2 = ParagraphStyle("h2", fontName="Sans-Bold", fontSize=11.5, leading=15, textColor=INK, spaceBefore=9, spaceAfter=4, keepWithNext=1)
h3 = ParagraphStyle("h3", fontName="Sans-Bold", fontSize=9.4, leading=13, textColor=INK, spaceBefore=5, spaceAfter=2, keepWithNext=1)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=11, bulletIndent=0, spaceAfter=2.5)
quote = ParagraphStyle("quote", parent=body, leftIndent=10, textColor=colors.HexColor("#2b2b29"), fontName="Sans-Italic")
cell = ParagraphStyle("cell", fontName="Sans", fontSize=7.8, leading=10.2, textColor=INK)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Sans-Bold")
mono = ParagraphStyle("mono", fontName="Mono", fontSize=7.4, leading=9.6, textColor=INK, backColor=colors.HexColor("#f4f3ef"),
                      borderPadding=6, leftIndent=4, rightIndent=4, spaceBefore=4, spaceAfter=8)

pct = lambda v, d=1: (f"{v * 100:+.{d}f}%" if v is not None else "–").replace("-", "−")
pctu = lambda v, d=0: (f"{v * 100:.{d}f}%" if v is not None else "–").replace("-", "−")
rr = lambda v: (f"{v:+.2f}R" if v is not None else "–").replace("-", "−")
num = lambda v, d=2: (f"{v:.{d}f}" if v is not None else "–").replace("-", "−")


def table(rows, widths, first_col_bold=True, highlight=(), warm=()):
    data = [[Paragraph(str(c), cellb if i == 0 or (first_col_bold and j == 0) else cell) for j, c in enumerate(row)]
            for i, row in enumerate(rows)]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    st = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("LINEBELOW", (0, 0), (-1, 0), 0.9, INK)]
    st += [("BACKGROUND", (c, 0), (c, -1), TINT) for c in highlight]
    st += [("BACKGROUND", (c, 0), (c, -1), WARM) for c in warm]
    t.setStyle(TableStyle(st))
    return t


def bullets(items):
    return [Paragraph(x, bullet, bulletText="•") for x in items]


def callout(title, items):
    box = Table([[[Paragraph(f"<b>{title}</b>", body)] + bullets(items)]], colWidths=[W])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TINT), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 7),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT)]))
    return box


def code(text):
    return Preformatted(text.strip("\n"), mono)


def build(path, story, footer, title):
    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Sans", 7.5); canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, footer)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
        canvas.restoreState()
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=16 * mm,
                      title=title, author="Harshit Vijay").build(story, onFirstPage=on_page, onLaterPages=on_page)
