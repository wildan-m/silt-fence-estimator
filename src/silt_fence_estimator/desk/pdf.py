"""The quote as a PDF, laid out like a plan sheet: drawing on top, figures below, a title block at the foot."""

import io
from datetime import date
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table

from silt_fence_estimator.desk import business
from silt_fence_estimator.desk.drawing import FAINT, INK, MUTED, ORANGE, Drawing, draw_plan, to_canvas
from silt_fence_estimator.desk.pricing import SQFT_PER_ACRE, dollars

if TYPE_CHECKING:
    from silt_fence_estimator.desk.quotes import Snapshot

FONTS = Path(__file__).parent.parent / "data" / "fonts"
MARGIN = 34.0
BLOCK = 58.0  # height of the title block
WIDTH, HEIGHT = letter
INSIDE = WIDTH - 2 * MARGIN
LABEL, LABEL_BOLD, BODY, BODY_BOLD = "Label", "LabelBold", "Body", "BodyBold"


@cache
def _fonts() -> dict[str, TTFont]:
    files = {
        LABEL: "BarlowCondensed-500.ttf",
        LABEL_BOLD: "BarlowCondensed-600.ttf",
        BODY: "BarlowSemiCondensed-400.ttf",  # the only one that prints typed words, and so the only full one
        BODY_BOLD: "BarlowSemiCondensed-600.ttf",
    }
    fonts = {name: TTFont(name, io.BytesIO((FONTS / file).read_bytes())) for name, file in files.items()}
    for font in fonts.values():
        pdfmetrics.registerFont(font)
    return fonts


def cannot_print(words: str) -> str | None:
    """The first character that is not in the font for typed words. The PDF would leave it out without a sign."""
    known = _fonts()[BODY].face.charToGlyph
    return next((one for one in words if one != "\n" and ord(one) not in known), None)


class _Plan(Flowable):
    def __init__(self, drawing: Drawing) -> None:
        super().__init__()
        self.drawing = drawing
        self.width, self.height = drawing.width, drawing.height

    def draw(self) -> None:
        canvas: Canvas = self.canv
        to_canvas(self.drawing, canvas, (LABEL, LABEL_BOLD))
        canvas.setStrokeColor(INK)
        canvas.setLineWidth(0.6)
        canvas.rect(0, 0, self.width, self.height)


def quote_pdf(snapshot: Snapshot) -> bytes:
    """Laid out twice: the first time only to learn the number of sheets for the title block."""
    _, sheets = _laid_out(snapshot, 1)
    return _laid_out(snapshot, sheets)[0]


def _laid_out(snapshot: Snapshot, sheets: int) -> tuple[bytes, int]:
    _fonts()
    buffer = io.BytesIO()
    frame = Frame(MARGIN, MARGIN + BLOCK + 8, INSIDE, HEIGHT - 2 * MARGIN - BLOCK - 8, 0, 0, 0, 0)

    def foot(canvas: Canvas, document: BaseDocTemplate) -> None:
        _title_block(canvas, snapshot, document.page, sheets)

    document = BaseDocTemplate(
        buffer,
        pagesize=letter,
        pageTemplates=[PageTemplate(frames=[frame], onPage=foot)],
        title=f"Quote {snapshot.number}, {snapshot.site_name}",
        author=business.NAME,
        subject="Silt fence quote",
        invariant=1,
    )
    drawing = draw_plan(snapshot.rings, snapshot.stretches, snapshot.gathers, snapshot.terrain, INSIDE, 300)
    document.build(
        [
            _heading(snapshot),
            Spacer(0, 8),
            _Plan(drawing),
            Spacer(0, 10),
            _price_table(snapshot),
            Spacer(0, 10),
            _run_table(snapshot),
            Spacer(0, 8),
            *_note(snapshot),
            KeepTogether([Paragraph(words, SMALL) for words in _small_print(snapshot)]),
        ]
    )
    return buffer.getvalue(), document.page


SMALL = ParagraphStyle("small", fontName=BODY, fontSize=8, leading=10.5, textColor=HexColor(MUTED), spaceAfter=3)
LEAD = ParagraphStyle("lead", fontName=BODY, fontSize=9.5, leading=12.5, textColor=HexColor(INK))


def _escaped(words: str) -> str:
    return words.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _heading(snapshot: Snapshot) -> Table:
    big = ParagraphStyle("big", fontName=LABEL_BOLD, fontSize=22, leading=24, textColor=HexColor(INK))
    right = ParagraphStyle("right", fontName=LABEL_BOLD, fontSize=22, leading=24, textColor=HexColor(INK), alignment=2)
    where = _escaped(", ".join(part for part in (snapshot.site_name, snapshot.place) if part))
    under = ParagraphStyle("under", parent=LEAD, alignment=2)
    table = Table(
        [
            [Paragraph("Silt fence quote", big), Paragraph(dollars(snapshot.price.total_cents), right)],
            [
                Paragraph(f"For {_escaped(snapshot.customer)}<br/>{where}", LEAD),
                Paragraph(
                    f"{snapshot.price.fence_ft:,} ft of fence<br/>Valid until {_day(snapshot.expires_on)}", under
                ),
            ],
        ],
        colWidths=[INSIDE * 0.64, INSIDE * 0.36],
    )
    table.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), *_tight()])
    return table


def _tight(sides: float = 0, ends: float = 0) -> list[Any]:
    everywhere = (0, 0), (-1, -1)
    return [
        ("LEFTPADDING", *everywhere, sides),
        ("RIGHTPADDING", *everywhere, sides),
        ("TOPPADDING", *everywhere, ends),
        ("BOTTOMPADDING", *everywhere, ends),
    ]


def _ruled(rows: int) -> list[Any]:
    return [
        ("FONT", (0, 0), (-1, 0), LABEL_BOLD, 8.5),
        ("FONT", (0, 1), (-1, -1), BODY, 9),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
        *[("LINEBELOW", (0, row), (-1, row), 0.3, FAINT) for row in range(1, rows)],
        *_tight(3, 2.6),
    ]


def _price_table(snapshot: Snapshot) -> Table:
    rows = [["Item", "Quantity", "Each", "Amount"]]
    for line in snapshot.price.lines:
        each = dollars(line.each_cents) if line.each_cents is not None else ""
        quantity = f"{line.quantity:,} {line.unit}" if line.unit != "job" else ""
        rows.append([line.label, quantity, each, dollars(line.total_cents)])
    rows.append(["Total", "", "", dollars(snapshot.price.total_cents)])
    table = Table(rows, colWidths=[INSIDE * 0.49, INSIDE * 0.17, INSIDE * 0.15, INSIDE * 0.19], repeatRows=1)
    table.setStyle(
        [
            *_ruled(len(rows) - 1),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("FONT", (0, -1), (-1, -1), BODY_BOLD, 10.5),
            ("LINEABOVE", (0, -1), (-1, -1), 1.4, ORANGE),
        ]
    )
    return table


def in_acres(sqft: int) -> str:
    """Two places, and never 0.00 for a little that is there."""
    size = f"{sqft / SQFT_PER_ACRE:.2f}"
    return "under 0.01" if sqft and size == "0.00" else size


def _run_table(snapshot: Snapshot) -> Table:
    rows = [["Run", "From", "To", "Feet", "Fence", "Drains, acres"]]
    for run in snapshot.runs:
        where = "" if run.ring == 0 else f" (hole {run.ring})"
        rows.append([run.label, run.start, run.end, f"{run.feet:,}", run.fence_name + where, in_acres(run.drains_sqft)])
    shares = (0.08, 0.13, 0.13, 0.12, 0.38, 0.16)
    table = Table(rows, colWidths=[INSIDE * share for share in shares], repeatRows=1)
    table.setStyle(
        [
            *_ruled(len(rows)),
            ("ALIGN", (1, 0), (3, -1), "RIGHT"),
            ("ALIGN", (5, 0), (5, -1), "RIGHT"),
            ("LEFTPADDING", (4, 0), (4, -1), 16),
        ]
    )
    return table


def _small_print(snapshot: Snapshot) -> list[str]:
    words = [
        "From and To are feet along the outline, clockwise from its first corner: 3+25 is 325 ft. Each run is charged "
        "at its length rounded to the nearest foot.",
        snapshot.ground,
    ]
    if snapshot.gathers:
        words.append("A small triangle marks a place where water gathers. Fence alone does not hold a stream.")
    return words


def _note(snapshot: Snapshot) -> list[Flowable]:
    """What the office wrote to the customer."""
    if not snapshot.note:
        return []
    return [Paragraph(_escaped(snapshot.note).replace("\n", "<br/>"), LEAD), Spacer(0, 6)]


def _day(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day:%B} {day.day}, {day.year}"


def _short_day(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day:%b} {day.day}, {day.year}"


def _title_block(canvas: Canvas, snapshot: Snapshot, number: int, count: int) -> None:
    canvas.saveState()
    canvas.setStrokeColor(INK)
    canvas.setLineWidth(1.2)
    canvas.rect(MARGIN, MARGIN, INSIDE, BLOCK)
    left = MARGIN + 10
    canvas.setFillColor(INK)
    canvas.setFont(LABEL_BOLD, 17)
    canvas.drawString(left, MARGIN + 34, business.NAME)
    canvas.setFont(BODY, 8.5)
    canvas.drawString(left, MARGIN + 21, business.TRADE)
    canvas.drawString(left, MARGIN + 10, f"{business.PHONE}   {business.EMAIL}")
    cells = (
        ("Quote", snapshot.number, 74.0),
        ("Issued", _short_day(snapshot.issued_on), 70.0),
        ("Valid until", _short_day(snapshot.expires_on), 70.0),
        ("Sheet", f"{number} of {count}", 44.0),
    )
    x = MARGIN + INSIDE - sum(cell[2] for cell in cells)
    canvas.setLineWidth(0.6)
    for label, value, wide in cells:
        canvas.line(x, MARGIN, x, MARGIN + BLOCK)
        canvas.setFont(LABEL, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(x + 6, MARGIN + 38, label)
        canvas.setFont(LABEL_BOLD, 12)
        canvas.setFillColor(INK)
        canvas.drawString(x + 6, MARGIN + 21, value)
        x += wide
    canvas.restoreState()
