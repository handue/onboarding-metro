"""Build a PDF progress report with fpdf2 (US Letter, Helvetica only)."""

from __future__ import annotations

import datetime

from fpdf import FPDF
from fpdf.enums import MethodReturnValue, TableBordersLayout, TableCellFillMode, XPos, YPos
from fpdf.fonts import FontFace

# ---------------------------------------------------------------------------
# Color constants  (R, G, B)
# ---------------------------------------------------------------------------
_INK = (36, 28, 20)
_MUTED = (90, 77, 64)
_TEAL = (11, 125, 110)
_RULE = (217, 201, 160)
_SOFT = (255, 244, 214)

_PAGE_W = 215.9  # US Letter mm
_PAGE_H = 279.4
_MARGIN = 20.0


def _latin1(text: str) -> str:
    """Sanitize text to latin-1 for core PDF fonts."""
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = text.replace("\u2026", "...")
    text = text.replace("\u2022", "\xb7")
    text = text.replace("\u00a0", " ")
    return text.encode("latin-1", "replace").decode("latin-1")


def _owner_label(owner: str) -> str:
    if owner == "Manager":
        return "Hiring manager"
    if owner == "Buddy":
        return "Onboarding buddy"
    return owner


class _PDF(FPDF):
    """FPDF subclass that adds a standard footer to every page."""

    _total_pages_alias = "{nb}"

    def __init__(self, title_line: str, map_title: str, hires: int, generated: datetime.date):
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.alias_nb_pages("{nb}")
        self.set_margins(_MARGIN, _MARGIN, _MARGIN)
        self.set_auto_page_break(auto=True, margin=15)
        self._report_title = title_line
        self._map_title = map_title
        self._hires = hires
        self._generated = generated

    def footer(self) -> None:  # type: ignore[override]
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        r, g, b = _MUTED
        self.set_text_color(r, g, b)
        note = _latin1(
            "Numbers come from saved progress. "
            "The summary is written by IBM Granite, and code checks every number in it."
        )
        self.cell(0, 4, note, align="L")
        self.set_y(-12)
        page_txt = _latin1(f"Page {self.page_no()} of {{nb}}")
        self.cell(0, 4, page_txt, align="R")

    def _set_ink(self) -> None:
        r, g, b = _INK
        self.set_text_color(r, g, b)

    def _set_muted(self) -> None:
        r, g, b = _MUTED
        self.set_text_color(r, g, b)

    def _set_teal(self) -> None:
        r, g, b = _TEAL
        self.set_text_color(r, g, b)

    def _section_heading(self, text: str) -> None:
        self.ln(6)
        self._set_ink()
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 7, _latin1(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def _draw_header(self) -> None:
        # "ONBOARDING METRO" with letter spacing effect using individual cells
        self._set_teal()
        self.set_font("Helvetica", "B", 9)
        self.set_char_spacing(1)
        self.cell(0, 5, "ONBOARDING METRO", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_char_spacing(0)

        # Main title
        self._set_ink()
        self.set_font("Helvetica", "B", 22)
        self.cell(0, 10, _latin1("New-hire progress report"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Subtitle
        month_str = self._generated.strftime("%B %-d, %Y")
        noun = "hire" if self._hires == 1 else "hires"
        subtitle = (
            f"{self._map_title} \u00b7 {month_str} "
            f"\u00b7 From the progress of {self._hires} new {noun}"
        )
        self._set_muted()
        self.set_font("Helvetica", "", 10)
        self.cell(0, 5, _latin1(subtitle), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Rule line
        self.ln(2)
        r, g, b = _RULE
        self.set_draw_color(r, g, b)
        self.set_line_width(0.4)
        x = self.get_x()
        y = self.get_y()
        self.line(x, y, x + self.epw, y)
        self.ln(3)


def build_pdf(
    agg: dict,
    *,
    title: str,
    summary: str | None,
    summary_note: str | None,
    generated: datetime.date,
) -> bytes:
    """Build and return a US Letter PDF report as bytes."""
    stuck = agg.get("stuck", [])
    owners = agg.get("owners", {})
    hires = agg.get("hires", 0)

    pdf = _PDF(
        title_line="New-hire progress report",
        map_title=title,
        hires=hires,
        generated=generated,
    )
    pdf.set_title("New-hire progress report")
    pdf.set_author("Onboarding Metro")
    pdf.set_creation_date(datetime.datetime(generated.year, generated.month, generated.day))

    pdf.add_page()
    pdf._draw_header()

    # --- Summary section ---
    pdf._section_heading("Summary")
    content_w = pdf.epw

    if summary:
        # Soft-fill box with rounded corners: measure the text, draw the box, then write in it.
        pad = 4.0
        line_h = 5.5
        x0, y0 = pdf.get_x(), pdf.get_y()
        inner_w = content_w - 2 * pad
        text = _latin1(summary)
        pdf.set_font("Helvetica", "", 11)
        text_h = pdf.multi_cell(
            inner_w, line_h, text, dry_run=True, output=MethodReturnValue.HEIGHT
        )
        box_h = text_h + 2 * pad
        if y0 + box_h > pdf.page_break_trigger:
            pdf.add_page()
            x0, y0 = pdf.get_x(), pdf.get_y()
        pdf.set_fill_color(*_SOFT)
        pdf.rect(x0, y0, content_w, box_h, style="F", round_corners=True, corner_radius=2.5)
        pdf.set_text_color(*_INK)
        pdf.set_xy(x0 + pad, y0 + pad)
        pdf.multi_cell(
            inner_w, line_h, text, border=0, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )
        pdf.set_y(y0 + box_h + 1.5)
        if summary_note:
            pdf.ln(1)
            pdf.set_text_color(*_MUTED)
            pdf.set_font("Helvetica", "I", 9)
            pdf.multi_cell(
                content_w,
                4.5,
                _latin1(summary_note),
                border=0,
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
    else:
        pdf.set_text_color(*_MUTED)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, _latin1("No summary was written."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if summary_note:
            pdf.ln(1)
            pdf.set_font("Helvetica", "I", 9)
            pdf.multi_cell(
                content_w, 4.5, _latin1(summary_note), border=0, new_x=XPos.LMARGIN, new_y=YPos.NEXT
            )

    # --- Stuck section ---
    pdf._section_heading("Where new hires get stuck")
    if not stuck:
        pdf.set_text_color(*_MUTED)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, _latin1("No new hire is behind."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        # col_widths as fractions (sum = 1.0 equivalent; fpdf treats them as proportions)
        col_widths = (50, 12, 18, 10, 10)
        headers = ["Step", "Day", "Owner", "Late", "Done"]

        pdf.set_draw_color(*_RULE)
        pdf.set_text_color(*_INK)
        pdf.set_font("Helvetica", "", 10)

        # Header row: bold on the soft fill; body rows stay white (fill state reset first).
        heading_style = FontFace(emphasis="B", fill_color=_SOFT)
        pdf.set_fill_color(255, 255, 255)

        with pdf.table(
            borders_layout=TableBordersLayout.HORIZONTAL_LINES,
            line_height=6,
            col_widths=col_widths,
            headings_style=heading_style,
            first_row_as_headings=True,
            cell_fill_mode=TableCellFillMode.NONE,
            text_align=("LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT"),
            padding=(1.5, 2),
        ) as table:
            # Header row
            row = table.row()
            for h in headers:
                row.cell(_latin1(h))
            # Data rows
            for s in stuck:
                row = table.row()
                row.cell(_latin1(s["name"]))
                row.cell(_latin1(f"Day {s['day']}"))
                row.cell(_latin1(_owner_label(s["owner"])))
                row.cell(_latin1(f"{s['late']} of {hires}"))
                row.cell(_latin1(str(s["done"])))

    # --- Who follows up ---
    pdf._section_heading("Who follows up")
    sorted_owners = sorted(owners.items(), key=lambda kv: -kv[1])
    if not sorted_owners:
        pdf.set_text_color(*_MUTED)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, _latin1("No follow-ups needed."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.set_text_color(*_INK)
        pdf.set_font("Helvetica", "", 11)
        for owner, count in sorted_owners:
            checkin = "check-in" if count == 1 else "check-ins"
            line = f"{_owner_label(owner)}: {count} late {checkin}"
            pdf.cell(0, 6, _latin1(line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # --- What the guides say ---
    pdf._section_heading("What the guides say")
    guide_items = [s for s in stuck if s.get("quote")]
    if not guide_items:
        pdf.set_text_color(*_MUTED)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 6, _latin1("No guide passages available."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for i, s in enumerate(guide_items):
            if i > 0:
                pdf.ln(3)
            # Keep a step name with the start of its quote: no lone heading at a page foot.
            if pdf.get_y() > pdf.page_break_trigger - 22:
                pdf.add_page()
            # Step name
            pdf.set_text_color(*_INK)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.cell(0, 5.5, _latin1(s["name"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            # Quote
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(*_INK)
            pdf.multi_cell(
                0,
                5,
                _latin1(f'"{s["quote"]}"'),
                border=0,
                align="L",
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
            # Doc and page
            page_part = f", page {s['page']}" if s.get("page") is not None else ""
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(*_MUTED)
            pdf.cell(0, 4.5, _latin1(f"{s['doc']}{page_part}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())
