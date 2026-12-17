"""Castrum DPO, module RoPA: export of the record as Excel (CNIL layout) and PDF.

The register is kept by the organisation. The FDPIC can ask for it during an investigation
(FADP art. 49 para. 3, art. 50 para. 1 let. a); these exports give a readable copy to send.
The Excel file is written with the standard library only (no extra dependency).
"""
import io
import re
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape

from fpdf import FPDF
from fpdf.fonts import FontFace

import i18n
import registre_check as rc
from i18n import N_


def _translator(lang: str):
    return lambda text: i18n.gettext(text, lang)


def _names(options: dict, keys, lang: str = i18n.DEFAULT) -> str:
    return ", ".join(i18n.gettext(options.get(key, key), lang) for key in keys)


def controller_rows(org, lang: str = i18n.DEFAULT) -> list:
    """Identity block of the register (FADP art. 12 para. 2 let. a; CNIL tab 2), in the
    language lang (the organisation's document language)."""
    t = _translator(lang)
    org = dict(org)
    address = " ".join(part for part in (org.get("address"), org.get("postcode"), org.get("town"))
                       if part)
    rows = [
        (t(N_("Organisation")), org["name"]),
        (t(N_("Legal form")), t(rc.LEGAL_FORMS.get(org["legal_form"], org["legal_form"]))),
        (t(N_("UID number")), org.get("uid_number") or ""),
        (t(N_("Address")), address + (f" ({org['canton']})" if org.get("canton") else "")),
        (t(N_("Contact")), " · ".join(p for p in (org.get("contact_email"),
                                                  org.get("contact_phone")) if p)),
        (t(N_("Responsible person")), org.get("responsible_name") or ""),
        (t(N_("Data protection adviser")), " · ".join(p for p in (
            org.get("adviser_name"), org.get("adviser_company"), org.get("adviser_email")) if p)),
        (t(N_("EU representative")), org.get("eu_representative") or ""),
        (t(N_("Role")), t(rc.ROLES.get(org.get("role"), org.get("role") or ""))),
    ]
    return [row for row in rows if row[1]]


def list_rows(activities, lang: str = i18n.DEFAULT) -> list:
    """The list of processing activities (CNIL tab 2)."""
    t = _translator(lang)
    header = tuple(t(label) for label in (
        N_("Ref"), N_("Activity"), N_("Purpose"), N_("Sensitive data"), N_("Abroad"),
        N_("Status"), N_("Created"), N_("Updated")))
    rows = [header]
    for a in activities:
        rows.append((a["ref"], a["name"], a["purpose"], t(N_("yes")) if a["sensitive"]
                     else t(N_("no")),
                     ", ".join(x["country"] for x in a["transfers"]) or t(N_("no")),
                     t(rc.ACTIVITY_STATUSES.get(a["status"], a["status"])), a["created_at"][:10],
                     a["updated_at"][:10]))
    return rows


def fiche_rows(activity, lang: str = i18n.DEFAULT) -> list:
    """One register fiche (CNIL tab 3), with the FADP art. 12 para. 2 letter for each block."""
    t = _translator(lang)
    a = activity
    none = t(N_("none"))
    rows = [(t(N_("Ref")), a["ref"]), (t(N_("Activity")), a["name"]),
            (t(N_("Role")), t(rc.ROLES.get(a["role"], a["role"])))]
    if a.get("controller_name"):
        rows.append((t(N_("Data controller (art. 12 para. 3)")), a["controller_name"]))
    if a.get("joint_controllers"):
        rows.append((t(N_("Joint data controllers")), ", ".join(a["joint_controllers"])))
    rows.append((t(N_("Purpose (let. b)")), a["purpose"]))
    for number, sub in enumerate(a.get("sub_purposes") or [], 1):
        rows.append((t(N_("Sub-purpose {number}")).format(number=number), sub))
    rows.append((t(N_("People concerned (let. c)")), _names(rc.DATA_SUBJECTS, a["data_subjects"],
                                                         lang)
                 + (f" ({a['data_subjects_note']})" if a.get("data_subjects_note") else "")))
    for item in a["data_categories"]:
        retention = (t(N_("retention: {retention}")).format(retention=item["retention"])
                     if item.get("retention") else "")
        rows.append((t(N_("Data: {category}")).format(
                         category=t(rc.DATA_CATEGORIES.get(item["category"], item["category"]))),
                     " · ".join(p for p in (item.get("description"), retention) if p)))
    rows.append((t(N_("Sensitive data (art. 5 let. c)")),
                 _names(rc.SENSITIVE_CATEGORIES, a["sensitive"], lang) or none))
    if not a["recipients"]:
        rows.append((t(N_("Recipients (let. d)")), none))
    for item in a["recipients"]:
        rows.append((t(N_("Recipient: {type}")).format(
                         type=t(rc.RECIPIENTS.get(item["type"], item["type"]))),
                     item.get("detail") or ""))
    if a.get("recipients_note"):
        rows.append((t(N_("Recipients, general note")), a["recipients_note"]))
    if "security_text" in a:  # from the Security module, the single source (FADP art. 8)
        rows.append((t(N_("Security measures (let. f)")), a["security_text"]
                     or t(N_("none recorded in Security yet"))))
    else:
        rows.append((t(N_("Security measures (let. f)")),
                     _names(rc.SECURITY_MEASURES, a["security"], lang)
                     + (f" ({a['security_note']})" if a.get("security_note") else "")))
    if not a["transfers"]:
        rows.append((t(N_("Disclosure abroad (let. g)")), none))
    for x in a["transfers"]:
        status, _note = rc.adequacy(x["country"])
        rows.append((t(N_("Abroad: {country}")).format(country=x["country"]), " · ".join(
            p for p in (x.get("recipient"), t(rc.ADEQUACY_LABELS[status]),
                        t(rc.SAFEGUARDS.get(x["safeguard"], x["safeguard"])) if x["safeguard"]
                        else "", x.get("note")) if p)))
    rows += [(t(N_("Status")), t(rc.ACTIVITY_STATUSES.get(a["status"], a["status"]))),
             (t(N_("Owner")), a.get("owner") or ""), (t(N_("Created")), a["created_at"][:10]),
             (t(N_("Last update")), t(N_("{date} by {who}")).format(
                 date=a["updated_at"][:10], who=a["updated_by"]))]
    return [row for row in rows if row[1] != ""]


def check_rows(check, lang: str = i18n.DEFAULT) -> list:
    t = _translator(lang)
    if not check:
        return [(t(N_("Register check")), t(N_("not done yet")))]
    return [(t(N_("Register check")), t(N_(
        "{year}: {decision} ({collaborators} collaborators), confirmed by {who} on {date}")).format(
            year=check["reference_year"],
            decision=t(rc.DECISION_WORDS.get(check["decision"],
                                             check["decision"].replace("_", " "))),
            collaborators=check["collaborators"], who=check["confirmed_by"],
            date=check["confirmed_at"][:10]))]


# --- Excel (Office Open XML written by hand) -------------------------------------------------

def _sheet_name(text: str, used: set) -> str:
    name = re.sub(r"[\[\]:*?/\\]", " ", text)[:31].strip() or "Sheet"
    base, number = name, 2
    while name in used:
        name = f"{base[:28]} {number}"
        number += 1
    used.add(name)
    return name


def _cell_ref(row: int, col: int) -> str:
    letters = ""
    col += 1
    while col:
        col, rest = divmod(col - 1, 26)
        letters = chr(65 + rest) + letters
    return f"{letters}{row + 1}"


def _sheet_xml(rows, bold_rows=(0,)) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<cols><col min="1" max="1" width="32" customWidth="1"/>'
           '<col min="2" max="8" width="45" customWidth="1"/></cols><sheetData>']
    for r, row in enumerate(rows):
        out.append(f'<row r="{r + 1}">')
        for c, value in enumerate(row):
            style = ' s="1"' if r in bold_rows or c == 0 and len(row) == 2 else ' s="2"'
            text = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value)))
            out.append(f'<c r="{_cell_ref(r, c)}" t="inlineStr"{style}>'
                       f'<is><t xml:space="preserve">{text}</t></is></c>')
        out.append("</row>")
    out.append("</sheetData></worksheet>")
    return "".join(out)


def to_xlsx(org, activities, check=None, lang: str = i18n.DEFAULT) -> bytes:
    """Workbook: 'RoPA' (controller + list) and one sheet per entry, as in the CNIL template,
    in the language lang (the organisation's document language)."""
    t = _translator(lang)
    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    first = ([(t(N_("Record of processing activities (RoPA)")), ""), (t(N_("Generated")), generated),
              (t(N_("References")), t(rc.LEGAL_REFERENCES))]
             + controller_rows(org, lang) + check_rows(check, lang) + [("", "")])
    title = t(N_("RoPA"))
    sheets = [(title, first + list_rows(activities, lang),
               {0, len(first)})]
    used = {title}
    for a in activities:
        sheets.append((_sheet_name(f"{a['ref']} {a['name']}", used), fiche_rows(a, lang), {0}))

    content_types = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                     '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    workbook = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>']
    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as xlsx:
        for number, (name, rows, bold) in enumerate(sheets, 1):
            xlsx.writestr(f"xl/worksheets/sheet{number}.xml", _sheet_xml(rows, bold))
            content_types.append(f'<Override PartName="/xl/worksheets/sheet{number}.xml" '
                                 'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            workbook.append(f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{number}" '
                            f'r:id="rId{number}"/>')
            rels.append(f'<Relationship Id="rId{number}" Type="http://schemas.openxmlformats.org/'
                        f'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{number}.xml"/>')
        rels.append(f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/'
                    'officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        xlsx.writestr("[Content_Types].xml", "".join(content_types) + "</Types>")
        xlsx.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
                      '2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        xlsx.writestr("xl/workbook.xml", "".join(workbook) + "</sheets></workbook>")
        xlsx.writestr("xl/_rels/workbook.xml.rels", "".join(rels) + "</Relationships>")
        xlsx.writestr("xl/styles.xml",
                      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                      '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                      '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
                      '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                      '<fills count="2"><fill><patternFill patternType="none"/></fill>'
                      '<fill><patternFill patternType="gray125"/></fill></fills>'
                      '<borders count="1"><border/></borders>'
                      '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
                      '<cellXfs count="3"><xf/><xf fontId="1" applyFont="1">'
                      '<alignment vertical="top" wrapText="1"/></xf>'
                      '<xf applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
                      '</styleSheet>')
    return buffer.getvalue()


# --- PDF -------------------------------------------------------------------------------------

def _latin(text) -> str:
    replacements = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "...",
                    "·": "-", "≥": ">=", "≤": "<=", "œ": "oe", "Œ": "OE", "\u202f": " "}
    text = "".join(replacements.get(ch, ch) for ch in str(text))
    return text.encode("latin-1", "replace").decode("latin-1")  # limit of built-in fonts


class _RegisterPDF(FPDF):
    lang = i18n.DEFAULT

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 5, _latin(i18n.gettext(N_(
            "Castrum DPO - record of processing activities - page {page}"), self.lang).format(
                page=self.page_no())), align="C")


def to_pdf(org, activities, check=None, lang: str = i18n.DEFAULT) -> bytes:
    """The register as PDF, in the language lang (the organisation's document language)."""
    t = _translator(lang)
    pdf = _RegisterPDF()
    pdf.lang = lang
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 9, _latin(t(N_("Record of processing activities (RoPA)"))), new_x="LMARGIN",
             new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _latin(t(N_("Generated {time} · FADP art. 12")).format(
        time=f"{datetime.now().astimezone():%Y-%m-%d %H:%M}")), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5, _latin(t(rc.LEGAL_REFERENCES)), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    def block(rows):
        pdf.set_font("Helvetica", "", 9)
        with pdf.table(col_widths=(55, 135), first_row_as_headings=False, line_height=5,
                       borders_layout="HORIZONTAL_LINES") as table:
            for label, value in rows:
                row = table.row()
                row.cell(_latin(label), style=FontFace(emphasis="BOLD"))
                row.cell(_latin(value))
        pdf.ln(3)

    block(controller_rows(org, lang) + check_rows(check, lang))
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _latin(t(N_("Processing activities ({count})")).format(count=len(activities))),
             new_x="LMARGIN", new_y="NEXT")
    if not activities:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, _latin(t(N_("None recorded yet."))), new_x="LMARGIN", new_y="NEXT")
    for a in activities:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, _latin(f"{a['ref']} - {a['name']}"), new_x="LMARGIN", new_y="NEXT")
        block(fiche_rows(a, lang)[2:])  # ref and name are in the heading
    return bytes(pdf.output())
