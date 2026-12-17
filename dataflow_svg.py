"""Castrum DPO, data flow map: the drawing as SVG (no Streamlit, no outside library).

The page shows this SVG and lets a person click a box; the same SVG is offered as a download.
All colours of the map are in STYLE, so a later restyle changes only this table (decision F9).
Every text comes from the organisation's own records and is escaped here.
"""
import html

import dataflow as df
import i18n
from i18n import N_

FONT = "Source Sans 3, Source Sans Pro, Helvetica, Arial, sans-serif"

# Colours of the current app (blue top bar). Edge: (colour, width, dashed).
STYLE = {
    "edge": {"": ("#c7cfe0", 2, False), df.SENSITIVE: ("#7c3aed", 3, False),
             df.TO_CHECK: ("#d97706", 3, False), df.NO_SAFEGUARD: ("#dc2626", 3, True)},
    # Box: (fill, border, border width, dashed)
    "node": {"": ("#ffffff", "#d5dbe6", 1, False), df.SENSITIVE: ("#f5f3ff", "#7c3aed", 1.5, False),
             df.NO_SAFEGUARD: ("#fef2f2", "#dc2626", 1.5, False),
             df.NOT_LISTED: ("#fff7ed", "#d97706", 1.5, True),
             df.TO_CHECK: ("#fff7ed", "#d97706", 1.5, False),
             df.SAFE: ("#ffffff", "#15803d", 1.5, False),
             df.SELECTED: ("#eef2ff", "#1d4ed8", 2.5, False)},
    # Pill: (background, text)
    "pill": {df.SENSITIVE: ("#ede9fe", "#6d28d9"), df.ABROAD: ("#fde2e2", "#b91c1c"),
             df.TO_CHECK: ("#ffedd5", "#9a3412")},
    "ink": "#1f2a37", "muted": "#6b7280", "heading": "#1e3a8a",
}
PILL_LABELS = {df.SENSITIVE: N_("Sensitive"), df.ABROAD: N_("Abroad"), df.TO_CHECK: N_("To check")}
LEGEND = ((STYLE["edge"][""], N_("normal flow")),
          (STYLE["edge"][df.SENSITIVE], N_("sensitive data (FADP art. 5 let. c)")),
          (STYLE["edge"][df.NO_SAFEGUARD], N_("abroad, no safeguard (FADP art. 16 para. 2)")),
          (STYLE["edge"][df.TO_CHECK], N_("to check or missing in the record")))
LEGEND_H = 34


def edge_style(flags: set) -> tuple:
    """(colour, width, dashed) of a line: the most urgent flag wins."""
    for flag in (df.NO_SAFEGUARD, df.TO_CHECK, df.SENSITIVE):
        if flag in flags:
            return STYLE["edge"][flag]
    return STYLE["edge"][""]


def node_style(flags: set, selected: bool = False) -> tuple:
    """(fill, border, border width, dashed) of a box."""
    if selected:
        return STYLE["node"][df.SELECTED]
    for flag in (df.NO_SAFEGUARD, df.NOT_LISTED, df.SENSITIVE, df.TO_CHECK, df.SAFE):
        if flag in flags:
            return STYLE["node"][flag]
    return STYLE["node"][""]


def pill_of(node: df.Node) -> str:
    """The flag shown as a small pill in the box, or "" for none."""
    if df.SENSITIVE in node.flags and node.column in (df.PEOPLE, df.ACTIVITY):
        return df.SENSITIVE
    if node.column == df.PLACE and df.ABROAD in node.flags and df.SAFE not in node.flags:
        return df.ABROAD
    if node.column == df.PLACE and df.TO_CHECK in node.flags:
        return df.TO_CHECK
    return ""


def fit(text: str, width: float, size: float) -> str:
    """Cut a text with an ellipsis so it fits about `width` pixels at font size `size`."""
    text = " ".join(str(text or "").split())
    room = max(4, int(width / (size * 0.53)))
    return text if len(text) <= room else text[:room - 1].rstrip() + "…"


def curve(start: tuple, end: tuple) -> tuple:
    """Control points of the S-shaped line from start to end (also used by the PDF)."""
    middle = (start[0] + end[0]) / 2
    return start, (middle, start[1]), (middle, end[1]), end


def render(layout: df.Layout, lang: str = i18n.DEFAULT, selected: str = "",
           standalone: bool = False) -> str:
    """The map as an SVG string. selected: node id drawn as selected. standalone=True writes a
    file of its own (XML header, white background) for the download."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    esc = lambda text: html.escape(str(text), quote=True)  # noqa: E731
    width, height = layout.width + 10, layout.height + LEGEND_H
    parts = []
    for key, x, _w in layout.columns:
        parts.append(f'<text x="{x}" y="18" font-size="12.5" font-weight="700" '
                     f'fill="{STYLE["heading"]}" letter-spacing=".04em">'
                     f'{esc(t(df.COLUMN_TITLES[key]).upper())}</text>'
                     f'<text x="{x}" y="33" font-size="11.5" fill="{STYLE["muted"]}">'
                     f'{esc(t(df.COLUMN_NOTES[key]))}</text>')
    lines = sorted(layout.lines, key=lambda line: edge_style(line[0].flags)[1])
    for edge, start, end in lines:
        colour, stroke, dashed = edge_style(edge.flags)
        a, b, c, d = curve(start, end)
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        parts.append(f'<path d="M{a[0]:.1f},{a[1]:.1f} C{b[0]:.1f},{b[1]:.1f} {c[0]:.1f},'
                     f'{c[1]:.1f} {d[0]:.1f},{d[1]:.1f}" fill="none" stroke="{colour}" '
                     f'stroke-width="{stroke}"{dash}/>')
    for node_id, box in layout.boxes.items():
        node = box.node
        fill, border, stroke, dashed = node_style(node.flags, node_id == selected)
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        label, sub = t(node.label), t(node.sub) if node.sub else ""
        pill = pill_of(node)
        pill_w = 0
        group = [f'<g class="dfm-node" data-node="{esc(node_id)}" tabindex="0" role="button">',
                 f'<title>{esc(label)}{" – " + esc(sub) if sub else ""}</title>',
                 f'<rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" rx="9" '
                 f'fill="{fill}" stroke="{border}" stroke-width="{stroke}"{dash}/>']
        if pill:
            text = t(PILL_LABELS[pill])
            pill_w = len(text) * 6.2 + 14
            background, ink = STYLE["pill"][pill]
            px = box.x + box.w - pill_w - 8
            group.append(f'<rect x="{px:.1f}" y="{box.y + 8}" width="{pill_w:.1f}" height="18" '
                         f'rx="9" fill="{background}"/><text x="{px + pill_w / 2:.1f}" '
                         f'y="{box.y + 21}" font-size="11" font-weight="600" fill="{ink}" '
                         f'text-anchor="middle">{esc(text)}</text>')
        group.append(f'<text x="{box.x + 12}" y="{box.y + 23}" font-size="14" font-weight="600" '
                     f'fill="{STYLE["ink"]}">{esc(fit(label, box.w - 24 - pill_w, 14))}</text>')
        if sub:
            group.append(f'<text x="{box.x + 12}" y="{box.y + 42}" font-size="12" '
                         f'fill="{STYLE["muted"]}">{esc(fit(sub, box.w - 24, 12))}</text>')
        group.append("</g>")
        parts.append("".join(group))
    x, y = 0, layout.height + 18
    for (colour, stroke, dashed), text in LEGEND:
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        label = t(text)
        parts.append(f'<line x1="{x}" y1="{y}" x2="{x + 22}" y2="{y}" stroke="{colour}" '
                     f'stroke-width="3"{dash}/><text x="{x + 28}" y="{y + 4}" font-size="12" '
                     f'fill="#4b5563">{esc(label)}</text>')
        x += 40 + len(label) * 6.3
    width = max(width, x)
    if standalone:
        parts.insert(0, f'<rect x="0" y="0" width="{width:.0f}" height="{height}" fill="#ffffff"/>')
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n' if standalone else "")
    return (f'{head}<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} '
            f'{height:.0f}" width="{width:.0f}" height="{height:.0f}" font-family="{FONT}" '
            f'role="img" aria-label="{esc(t(N_("Data flow map")))}">{"".join(parts)}</svg>')
