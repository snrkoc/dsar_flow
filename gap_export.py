"""Castrum DPO, gap analysis report of an approved check, as PDF (fpdf2) and Word (python-docx).

No Streamlit, no database: the caller passes the approved check (with its frozen snapshot) and
the organisation. The report is written in the language lang (the organisation's document
language). A draft cannot be exported: only what a named person approved goes out.
"""
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor
from fpdf import FPDF
from fpdf.fonts import FontFace

import gap
import gap_catalogue as gc
import i18n
from i18n import N_

FONT_DIR = Path(__file__).parent / "fonts"
FONT = "DejaVu"
TITLE = N_("Gap analysis report")
INK, MUTED, RULE, BRAND = (17, 24, 39), (107, 114, 128), (229, 231, 235), (30, 58, 95)
PRIORITY_COLOURS = {gc.CRITICAL: (185, 28, 28), gc.IMPORTANT: (194, 65, 12),
                    gc.GOOD: (29, 78, 216)}


@dataclass
class Row:
    """One item of the report, all texts already in the report's language."""
    priority: str
    priority_label: str
    result_label: str
    title: str
    found: str
    source: str
    refs: str
    why: str = ""


@dataclass
class GapReport:
    org_name: str
    ref: str
    approved_by: str
    approved_at: str
    next_due: str
    score: int
    lang: str
    generated_at: datetime
    facts: list = field(default_factory=list)    # (label, value)
    themes: list = field(default_factory=list)   # (theme, percent, in place, gaps)
    plan: list = field(default_factory=list)     # Row, most important first
    in_place: list = field(default_factory=list)  # Row
    method: list = field(default_factory=list)   # sentences
    answers: list = field(default_factory=list)  # (theme, question, answer, reason)


def build(check: dict, org: dict, lang: str = i18n.DEFAULT, now: datetime = None) -> GapReport:
    """The report of an approved check, from its frozen snapshot. Pure."""
    if not check or check.get("status") != gap.APPROVED:
        raise ValueError(N_("Only an approved gap analysis can be exported"))
    t = lambda value: str(i18n.translated(value, lang)) if value else ""  # noqa: E731
    day = lambda value: i18n.format_date(value, lang) if value else "-"  # noqa: E731
    results = gap.from_snapshot(check.get("snapshot") or [])
    counts = gap.counts(results)
    report = GapReport(org_name=dict(org or {}).get("name", ""), ref=check["ref"],
                       approved_by=check.get("approved_by") or "",
                       approved_at=day(check.get("approved_at")),
                       next_due=day(gap.next_due(check.get("approved_at"))),
                       score=int(check.get("score") or gap.score(results)), lang=lang,
                       generated_at=now or datetime.now())
    report.facts = [
        (t(N_("Organisation")), report.org_name),
        (t(N_("Reference")), report.ref),
        (t(N_("Approved by")), report.approved_by),
        (t(N_("Approved on")), report.approved_at),
        (t(N_("Gap score")), f"{report.score} %" if lang == "fr" else f"{report.score}%"),
        (t(N_("Critical gaps")), str(counts["critical"])),
        (t(N_("Important gaps")), str(counts["important"])),
        (t(N_("Good practice gaps")), str(counts["good"])),
        (t(N_("To check with the DPO")), str(counts["to_check"])),
        (t(N_("In place")), str(counts["in_place"])),
        (t(N_("Next check due")), report.next_due),
        (t(N_("Rules")), check.get("rule_version") or gap.RULE_VERSION),
    ]
    for summary in gap.themes(results):
        report.themes.append((t(summary.title), f"{summary.percent}%",
                              t(i18n.fmt(N_("{ok} of {total}"), ok=summary.ok,
                                         total=summary.relevant)),
                              str(summary.critical + summary.important)))

    def row(result: gap.Result) -> Row:
        item = result.item
        if result.kind == gc.AUTO:
            found = t(result.detail)
            source = t(gc.SOURCES.get(item.module, "")) if item.module else ""
        else:
            found = (t(i18n.fmt(N_("Your answer: {answer}"),
                                answer=gc.ANSWER_LABELS.get(result.answer, result.answer)))
                     if result.answer else t(N_("Not answered yet.")))
            if result.reason:
                found += f" ({result.reason})"
            source = t(N_("Your answer"))
        return Row(result.priority, t(gc.PRIORITY_LABELS[result.priority]),
                   t(gap.RESULT_LABELS[result.result]), t(item.title), found, source,
                   (" ; " if lang == "fr" else "; ").join(t(ref) for ref in result.refs),
                   t(item.why))

    report.plan = [row(r) for r in gap.action_plan(results)]
    report.in_place = [row(r) for r in gap.in_place(results)]
    for result in results:
        if result.kind == gc.QUESTION:
            report.answers.append((
                t(gc.THEME_BY_KEY[result.theme].title), t(result.item.question),
                t(gc.ANSWER_LABELS.get(result.answer, "")) if result.answer else "-",
                result.reason or ""))
    report.method = [t(N_(
        "The results are those of the day of approval. Automatic checks were read from the "
        "other pages of Castrum DPO; the other items were answered by the organisation. Fixed "
        "rules give the priority: Critical for a legal duty whose wilful breach is a criminal "
        "offence on complaint (FADP art. 60 and art. 61), Important for another legal duty, "
        "Good practice otherwise. Score: Critical counts 3, Important 2, Good practice 1; "
        "Partly counts half, Not sure counts nothing.")),
        t(N_("This report is a self-assessment, not a certification and not legal advice. "
             "Questions that need judgement go to the data protection adviser."))]
    return report


def file_name(report: GapReport, extension: str) -> str:
    """For example gap_analysis_GA-2026-01.pdf."""
    stem = "analyse_ecarts" if report.lang == "fr" else "gap_analysis"
    return f"{stem}_{re.sub(r'[^A-Za-z0-9-]', '', report.ref)}.{extension}"


# --- PDF -------------------------------------------------------------------------------------

class _GapPDF(FPDF):
    def __init__(self, report: GapReport):
        super().__init__(format="A4")
        self.report = report
        for style, name in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"),
                            ("I", "DejaVuSans-Oblique.ttf")):
            self.add_font(FONT, style, str(FONT_DIR / name))
        self.set_auto_page_break(True, margin=18)
        self.set_margins(15, 16, 15)
        self.alias_nb_pages()
        self.set_title(f"{self.t(TITLE)} - {report.org_name}")
        self.set_author("Castrum DPO")
        self.set_creator("Castrum DPO")

    def t(self, text) -> str:
        return i18n.gettext(text, self.report.lang)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font(FONT, "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, f"{self.report.org_name} · {self.t(TITLE)} · {self.report.ref}",
                  align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*RULE)
        self.line(15, self.get_y() + 1, 195, self.get_y() + 1)
        self.ln(5)
        self.set_text_color(*INK)

    def footer(self):
        self.set_y(-13)
        self.set_font(FONT, "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, self.t(N_("Castrum DPO · generated {time} · page {page} of {pages}"))
                  .format(time=f"{self.report.generated_at:%Y-%m-%d %H:%M}",
                          page=self.page_no(), pages="{nb}"), align="C")
        self.set_text_color(*INK)


def _heading(pdf: _GapPDF, text: str) -> None:
    if pdf.get_y() > 245:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_fill_color(*BRAND)
    pdf.rect(15, pdf.get_y() + 0.8, 1.6, 6.5, style="F")
    pdf.set_x(19)
    pdf.set_font(FONT, "B", 13)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.ln(1)


def _grid(pdf: _GapPDF, header: tuple, rows: list, widths: tuple, size: float = 8) -> None:
    pdf.set_font(FONT, "", size)
    pdf.set_fill_color(255, 255, 255)  # the heading bar leaves the brand colour set
    pdf.set_draw_color(*RULE)
    heading = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=BRAND)
    with pdf.table(col_widths=widths, line_height=4.6, headings_style=heading,
                   borders_layout="SINGLE_TOP_LINE", cell_fill_color=(248, 250, 252),
                   cell_fill_mode="ROWS", padding=(1, 1.5), text_align="LEFT") as table:
        table.row(list(header))
        for values in rows:
            table.row([str(v) for v in values])
    pdf.ln(3)


def _plan_row(pdf: _GapPDF, row: Row) -> None:
    if pdf.get_y() > 250:
        pdf.add_page()
    pdf.set_font(FONT, "B", 8)
    label = f"{row.priority_label} · {row.result_label}"
    pdf.set_text_color(*PRIORITY_COLOURS.get(row.priority, MUTED))
    pdf.cell(0, 5, label, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.set_font(FONT, "B", 10)
    pdf.multi_cell(0, 5, row.title, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "", 9)
    pdf.multi_cell(0, 4.8, f"{row.found} ({row.source})", align="L", new_x="LMARGIN",
                   new_y="NEXT")
    pdf.set_text_color(*MUTED)
    pdf.set_font(FONT, "I", 8)
    pdf.multi_cell(0, 4.4, f"{row.why} {row.refs}", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.set_draw_color(*RULE)
    pdf.line(15, pdf.get_y() + 1.5, 195, pdf.get_y() + 1.5)
    pdf.ln(3.5)


def to_pdf(report: GapReport) -> bytes:
    pdf = _GapPDF(report)
    t = pdf.t
    pdf.add_page()
    pdf.set_font(FONT, "B", 20)
    pdf.set_text_color(*BRAND)
    pdf.multi_cell(0, 10, t(TITLE), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "", 12)
    pdf.set_text_color(*INK)
    pdf.cell(0, 7, report.org_name, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font(FONT, "B", 30)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 14, f"{report.score} %" if report.lang == "fr" else f"{report.score}%",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "", 9)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 5, t(N_("Gap score: weighted share of the items in place")),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.ln(3)
    _grid(pdf, (t(N_("Item")), t(N_("Value"))), report.facts, (70, 110), 9)
    _heading(pdf, t(N_("Results by theme")))
    _grid(pdf, (t(N_("Theme")), t(N_("Score")), t(N_("In place")),
                t(N_("Critical and important gaps"))), report.themes, (74, 26, 36, 44))
    _heading(pdf, t(N_("Action plan")))
    if not report.plan:
        pdf.set_font(FONT, "I", 9)
        pdf.multi_cell(0, 5, t(N_("No gaps found.")), new_x="LMARGIN", new_y="NEXT")
    for row in report.plan:
        _plan_row(pdf, row)
    _heading(pdf, t(N_("Already in place")))
    _grid(pdf, (t(N_("Item")), t(N_("Result")), t(N_("Found"))),
          [(r.title, r.result_label, r.found) for r in report.in_place], (78, 26, 76))
    _heading(pdf, t(N_("Method")))
    pdf.set_font(FONT, "", 9)
    for sentence in report.method:
        pdf.multi_cell(0, 5, sentence, align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
    pdf.add_page()
    _heading(pdf, t(N_("Appendix: the answers given")))
    _grid(pdf, (t(N_("Theme")), t(N_("Question")), t(N_("Answer")), t(N_("Reason"))),
          report.answers, (34, 90, 22, 34))
    return bytes(pdf.output())


# --- Word ------------------------------------------------------------------------------------

def _table(word, header: tuple, rows: list) -> None:
    table = word.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    for cell, text in zip(table.rows[0].cells, header):
        cell.text = str(text)
    for values in rows:
        for cell, text in zip(table.add_row().cells, values):
            cell.text = str(text)


def to_docx(report: GapReport) -> bytes:
    """The same report as an editable Word file."""
    t = lambda text: i18n.gettext(text, report.lang)  # noqa: E731
    word = Document()
    word.styles["Normal"].font.name = "Calibri"
    word.styles["Normal"].font.size = Pt(10.5)
    note = word.add_paragraph().add_run(t(N_(
        "Editable copy. The official version is the PDF of the approved gap analysis.")))
    note.italic, note.font.color.rgb = True, RGBColor(0xB4, 0x53, 0x09)
    word.add_heading(t(TITLE), level=0)
    word.add_paragraph(report.org_name)
    score = word.add_paragraph().add_run(f"{report.score} %" if report.lang == "fr"
                                         else f"{report.score}%")
    score.bold, score.font.size, score.font.color.rgb = True, Pt(26), RGBColor(*BRAND)
    word.add_paragraph(t(N_("Gap score: weighted share of the items in place")))
    _table(word, (t(N_("Item")), t(N_("Value"))), report.facts)
    word.add_heading(t(N_("Results by theme")), level=1)
    _table(word, (t(N_("Theme")), t(N_("Score")), t(N_("In place")),
                  t(N_("Critical and important gaps"))), report.themes)
    word.add_heading(t(N_("Action plan")), level=1)
    if not report.plan:
        word.add_paragraph(t(N_("No gaps found.")))
    for row in report.plan:
        label = word.add_paragraph().add_run(f"{row.priority_label} · {row.result_label}")
        label.bold, label.font.size = True, Pt(9)
        label.font.color.rgb = RGBColor(*PRIORITY_COLOURS.get(row.priority, MUTED))
        word.add_heading(row.title, level=3)
        word.add_paragraph(f"{row.found} ({row.source})")
        note = word.add_paragraph().add_run(f"{row.why} {row.refs}")
        note.italic, note.font.size = True, Pt(9)
    word.add_heading(t(N_("Already in place")), level=1)
    _table(word, (t(N_("Item")), t(N_("Result")), t(N_("Found"))),
           [(r.title, r.result_label, r.found) for r in report.in_place])
    word.add_heading(t(N_("Method")), level=1)
    for sentence in report.method:
        word.add_paragraph(sentence)
    word.add_heading(t(N_("Appendix: the answers given")), level=1)
    _table(word, (t(N_("Theme")), t(N_("Question")), t(N_("Answer")), t(N_("Reason"))),
           report.answers)
    word.core_properties.title = f"{t(TITLE)} {report.ref}"
    word.core_properties.author = "Castrum DPO"
    buffer = io.BytesIO()
    word.save(buffer)
    return buffer.getvalue()
