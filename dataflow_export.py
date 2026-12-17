"""Castrum DPO, data flow map: downloads (PDF on A4 landscape, SVG) and the drawing used by the
Compliance report. No Streamlit. The PDF draws the same layout and colours as the screen
(dataflow.layout, dataflow_svg.STYLE) with fpdf2, so no image converter is needed.
"""
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

import dataflow as df
import dataflow_svg as sv
import i18n
from i18n import N_

FONT_DIR = Path(__file__).parent / "fonts"
FONT = "DejaVu"
TITLE = N_("Data flow map")
INK, MUTED, RULE = (31, 42, 55), (107, 114, 128), (229, 231, 235)
LEVEL_COLOURS = {df.ACTION: (185, 28, 28), df.CHECK: (194, 65, 12), df.MISSING: (138, 90, 0)}
PX = 0.75  # points per screen pixel before scaling


def rgb(colour: str) -> tuple:
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def add_fonts(pdf: FPDF) -> None:
    for style, name in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"),
                        ("I", "DejaVuSans-Oblique.ttf")):
        pdf.add_font(FONT, style, str(FONT_DIR / name))


def to_svg(layout: df.Layout, lang: str = i18n.DEFAULT) -> bytes:
    """The map as a file of its own."""
    return sv.render(layout, lang, standalone=True).encode("utf-8")


def draw_map(pdf: FPDF, layout: df.Layout, x: float, y: float, max_w: float, max_h: float,
             lang: str = i18n.DEFAULT) -> float:
    """Draw the map into the box (x, y, max_w, max_h) in mm, scaled to fit. Returns the height
    used. The fonts of add_fonts() must be loaded."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    total_h = layout.height + sv.LEGEND_H
    scale = min(max_w / layout.width, max_h / total_h)
    X = lambda px: x + px * scale  # noqa: E731
    Y = lambda px: y + px * scale  # noqa: E731
    for key, cx, _w in layout.columns:
        pdf.set_text_color(*rgb(sv.STYLE["heading"]))
        pdf.set_font(FONT, "B", 12.5 * scale / 0.3528 * 0.85)
        pdf.set_xy(X(cx), Y(6))
        pdf.cell(0, 12 * scale, t(df.COLUMN_TITLES[key]).upper())
        pdf.set_text_color(*MUTED)
        pdf.set_font(FONT, "", 11 * scale / 0.3528 * 0.85)
        pdf.set_xy(X(cx), Y(22))
        pdf.cell(0, 12 * scale, t(df.COLUMN_NOTES[key]))
    for edge, start, end in sorted(layout.lines, key=lambda l: sv.edge_style(l[0].flags)[1]):
        colour, stroke, dashed = sv.edge_style(edge.flags)
        pdf.set_draw_color(*rgb(colour))
        pdf.set_line_width(stroke * scale * 0.8)
        pdf.set_dash_pattern(dash=6 * scale, gap=4 * scale) if dashed else pdf.set_dash_pattern()
        pdf.bezier([(X(px), Y(py)) for px, py in sv.curve(start, end)])
    pdf.set_dash_pattern()
    size = 14 * scale / 0.3528 * 0.85
    for node_id, box in layout.boxes.items():
        node = box.node
        fill, border, stroke, dashed = sv.node_style(node.flags)
        pdf.set_fill_color(*rgb(fill))
        pdf.set_draw_color(*rgb(border))
        pdf.set_line_width(stroke * scale * 0.8)
        pdf.set_dash_pattern(dash=5 * scale, gap=4 * scale) if dashed else pdf.set_dash_pattern()
        pdf.rect(X(box.x), Y(box.y), box.w * scale, box.h * scale, style="DF",
                 round_corners=True, corner_radius=9 * scale)
        pdf.set_dash_pattern()
        pill = sv.pill_of(node)
        pill_w = 0
        if pill:
            text = t(sv.PILL_LABELS[pill])
            pill_w = len(text) * 6.2 + 14
            background, ink = sv.STYLE["pill"][pill]
            pdf.set_fill_color(*rgb(background))
            px = box.x + box.w - pill_w - 8
            pdf.rect(X(px), Y(box.y + 8), pill_w * scale, 18 * scale, style="F",
                     round_corners=True, corner_radius=9 * scale)
            pdf.set_text_color(*rgb(ink))
            pdf.set_font(FONT, "B", size * 0.75)
            pdf.set_xy(X(px), Y(box.y + 8))
            pdf.cell(pill_w * scale, 18 * scale, text, align="C")
        pdf.set_text_color(*INK)
        pdf.set_font(FONT, "B", size)
        pdf.set_xy(X(box.x + 10), Y(box.y + 7))
        pdf.cell((box.w - 20 - pill_w) * scale, 20 * scale,
                 sv.fit(t(node.label), box.w - 24 - pill_w, 15))
        if node.sub:
            pdf.set_text_color(*MUTED)
            pdf.set_font(FONT, "", size * 0.85)
            pdf.set_xy(X(box.x + 10), Y(box.y + 28))
            pdf.cell((box.w - 20) * scale, 18 * scale, sv.fit(t(node.sub), box.w - 24, 13))
    lx, ly = 0, layout.height + 18
    pdf.set_font(FONT, "", size * 0.85)
    for (colour, stroke, dashed), text in sv.LEGEND:
        pdf.set_draw_color(*rgb(colour))
        pdf.set_line_width(3 * scale * 0.8)
        pdf.set_dash_pattern(dash=6 * scale, gap=4 * scale) if dashed else pdf.set_dash_pattern()
        pdf.line(X(lx), Y(ly), X(lx + 22), Y(ly))
        pdf.set_dash_pattern()
        pdf.set_text_color(75, 85, 99)
        pdf.set_xy(X(lx + 28), Y(ly - 8))
        label = t(text)
        pdf.cell(0, 16 * scale, label)
        lx += 40 + pdf.get_string_width(label) / scale
    pdf.set_text_color(*INK)
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.2)
    return total_h * scale


def fix_lines(flow: df.FlowMap, lang: str = i18n.DEFAULT) -> list:
    """(level label, text, references) of the "To fix" list, in the language."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    return [(t(df.LEVEL_LABELS[fix.level]), t(fix.text), " · ".join(t(r) for r in fix.refs),
             fix.level) for fix in flow.fixes]


def to_pdf(org_name: str, flow: df.FlowMap, lang: str = i18n.DEFAULT,
           now: datetime = None, note: str = "") -> bytes:
    """The map on A4 landscape: title, counts, the map, then the "To fix" list."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    now = now or datetime.now()
    pdf = FPDF(orientation="L", format="A4")
    add_fonts(pdf)
    pdf.set_title(f"{t(TITLE)} - {org_name}")
    pdf.set_author("Castrum DPO")
    pdf.set_creator("Castrum DPO")
    pdf.set_auto_page_break(True, margin=14)
    pdf.set_margins(12, 12, 12)
    pdf.add_page()
    pdf.set_font(FONT, "B", 16)
    pdf.set_text_color(*INK)
    pdf.cell(0, 8, f"{t(TITLE)} · {org_name}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "", 9)
    pdf.set_text_color(*MUTED)
    numbers = df.counts(flow)
    pdf.multi_cell(0, 5, t(i18n.fmt(
        N_("Drawn on {day} from the RoPA and the list of data processors. {activities} "
           "activities, {no_safeguard} flow(s) abroad without a safeguard, {sensitive} "
           "activity(ies) with sensitive data, {to_check} item(s) to check or fill in."),
        day=i18n.format_date(now.date(), lang), **{k: numbers[k] for k in (
            "activities", "no_safeguard", "sensitive", "to_check")})),
        new_x="LMARGIN", new_y="NEXT")
    if note:
        pdf.multi_cell(0, 5, t(note), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    if flow.nodes:
        draw_map(pdf, df.layout(flow), 12, pdf.get_y() + 2, 273, 150, lang)
    else:
        pdf.set_text_color(*INK)
        pdf.cell(0, 8, t(N_("Nothing to draw yet: add activities to the RoPA first.")))
    fixes = fix_lines(flow, lang)
    if fixes:
        pdf.add_page()
        pdf.set_font(FONT, "B", 12)
        pdf.set_text_color(*INK)
        pdf.cell(0, 8, t(N_("To fix before the map is complete")), new_x="LMARGIN",
                 new_y="NEXT")
        for label, text, refs, level in fixes:
            pdf.set_font(FONT, "B", 9)
            pdf.set_text_color(*LEVEL_COLOURS[level])
            pdf.cell(32, 5, label)
            pdf.set_text_color(*INK)
            pdf.set_font(FONT, "", 9)
            pdf.multi_cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(44)
            pdf.set_font(FONT, "", 8)
            pdf.set_text_color(*MUTED)
            pdf.multi_cell(0, 4.5, refs, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)
    return bytes(pdf.output())


def file_name(today=None, ext: str = "pdf") -> str:
    today = today or datetime.now().date()
    return f"data_flow_map_{today.isoformat()}.{ext}"
