"""Consent forms: printable PDF (fpdf2) and Markdown preview of a form built by
consent_forms.build(). No Streamlit, no database."""
from fpdf import FPDF

import consent_texts as ct

BOX = "☐"


def _latin(text) -> str:
    replacements = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "...",
                    "·": "-", "≥": ">=", "≤": "<=", "œ": "oe", "Œ": "OE", "\u202f": " "}
    text = "".join(replacements.get(ch, ch) for ch in str(text))
    return text.encode("latin-1", "replace").decode("latin-1")  # limit of built-in fonts


def to_markdown(doc: dict, draft: bool = False) -> str:
    T = ct.TEXTS[doc.get("lang", "en")]
    lines = [f"# {doc['title']}", ""]
    if draft:
        lines += [f"*{T['draft_mark']}*", ""]
    lines += [doc["intro"], "", f"## {doc['who_title']}", ""]
    lines += [f"{line}  " for line in doc["who"]] + [""]
    for section in doc["sections"]:
        lines += [f"## {section['title']}", ""]
        for label, values in section["rows"]:
            lines += [f"**{label}**", ""] + [f"- {v}" for v in values if v] + [""]
        for box in section["boxes"]:
            lines += [f"{BOX} " + (f"**{box['text']}**" if box["explicit"] else box["text"]), ""]
    lines += [f"## {doc['choice_title']}", ""]
    for paragraph in doc["choice"]:
        lines += [paragraph, ""]
    lines += [f"## {T['signature']}", ""]
    if doc["minors"]:
        lines += [f"*{T['minor_title']}.* {T['minor_text']}", "",
                  f"{T['child_name']}: ______________________", "",
                  f"{T['child_sign']}: ______________________", "",
                  f"{T['parent_name']}: ______________________", "",
                  f"{T['place_date']}: ______________________", "",
                  f"{T['parent_sign']}: ______________________", ""]
    else:
        lines += [f"{T['name_line']}: ______________________", "",
                  f"{T['place_date']}: ______________________", "",
                  f"{T['sign_line']}: ______________________", ""]
    if doc.get("keep_where"):
        lines += ["---", "", f"*{T['office_title']}:* "
                  + T["office_text"].format(where=doc["keep_where"]), ""]
    return "\n".join(lines).rstrip() + "\n"


class _FormPDF(FPDF):
    footer_text = ""
    draft = False

    def header(self):
        if self.draft:
            self.set_font("Helvetica", "B", 9)
            self.set_text_color(185, 28, 28)
            self.cell(0, 5, _latin(ct.TEXTS["en"]["draft_mark"]), align="R",
                      new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 100, 100)
        self.cell(0, 5, _latin(self.footer_text.format(page=self.page_no())), align="C")
        self.set_text_color(0, 0, 0)


def to_pdf(doc: dict, draft: bool = False) -> bytes:
    """A form to print and sign. draft: marked on every page (not approved yet)."""
    T = ct.TEXTS[doc.get("lang", "en")]
    pdf = _FormPDF()
    pdf.draft = draft
    pdf.footer_text = T["footer"].format(title=doc["title"],
                                         version=doc.get("version") or T["draft_version"],
                                         page="{page}")
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    def text(value, size=10, style="", height=5):
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(width, height, _latin(value), new_x="LMARGIN", new_y="NEXT")

    def heading(value, size=12):
        pdf.ln(2)
        text(value, size, "B", 7)

    def box(value, bold):
        pdf.set_font("Helvetica", "B" if bold else "", 10)
        y = pdf.get_y()
        if y > pdf.h - 30:
            pdf.add_page()
            y = pdf.get_y()
        pdf.rect(pdf.l_margin, y + 0.8, 4, 4)
        pdf.set_x(pdf.l_margin + 7)
        pdf.multi_cell(width - 7, 5.5, _latin(value), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    def line(label):
        pdf.ln(4)
        if pdf.get_y() > pdf.h - 30:
            pdf.add_page()
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, _latin(label), new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 7
        pdf.line(pdf.l_margin, y, pdf.l_margin + width, y)
        pdf.set_y(y + 1)

    text(doc["title"], 16, "B", 9)
    pdf.ln(1)
    text(doc["intro"])
    heading(doc["who_title"])
    for item in doc["who"]:
        text(item)
    for section in doc["sections"]:
        heading(section["title"], 13)
        for label, values in section["rows"]:
            text(label, 10, "B")
            for value in values:
                if value:
                    pdf.set_x(pdf.l_margin + 4)
                    pdf.set_font("Helvetica", "", 10)
                    pdf.multi_cell(width - 4, 5, _latin(f"- {value}"),
                                   new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        pdf.ln(1)
        for item in section["boxes"]:
            box(item["text"], item["explicit"])
    heading(doc["choice_title"])
    for paragraph in doc["choice"]:
        text(paragraph)
        pdf.ln(1)
    if pdf.get_y() > pdf.h - (100 if doc["minors"] else 60):
        pdf.add_page()  # the signature block stays on one page
    heading(T["signature"])
    if doc["minors"]:
        text(f"{T['minor_title']}. {T['minor_text']}", 9, "I")
        for label in ("child_name", "child_sign", "parent_name", "place_date", "parent_sign"):
            line(T[label])
    else:
        for label in ("name_line", "place_date", "sign_line"):
            line(T[label])
    if doc.get("keep_where"):
        pdf.ln(6)
        text(f"{T['office_title']}: " + T["office_text"].format(where=doc["keep_where"]),
             8, "I")
    return bytes(pdf.output())
