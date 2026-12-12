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

import registre_check as rc


def _names(options: dict, keys) -> str:
    return ", ".join(options.get(key, key) for key in keys)


def controller_rows(org) -> list:
    """Identity block of the register (FADP art. 12 para. 2 let. a; CNIL tab 2)."""
    org = dict(org)
    address = " ".join(part for part in (org.get("address"), org.get("postcode"), org.get("town"))
                       if part)
    rows = [
        ("Organisation", org["name"]),
        ("Legal form", rc.LEGAL_FORMS.get(org["legal_form"], org["legal_form"])),
        ("UID number", org.get("uid_number") or ""),
        ("Address", address + (f" ({org['canton']})" if org.get("canton") else "")),
        ("Contact", " · ".join(p for p in (org.get("contact_email"), org.get("contact_phone")) if p)),
        ("Responsible person", org.get("responsible_name") or ""),
        ("Data protection adviser", " · ".join(p for p in (
            org.get("adviser_name"), org.get("adviser_company"), org.get("adviser_email")) if p)),
        ("EU representative", org.get("eu_representative") or ""),
        ("Role", rc.ROLES.get(org.get("role"), org.get("role") or "")),
    ]
    return [row for row in rows if row[1]]


def list_rows(activities) -> list:
    """The list of processing activities (CNIL tab 2)."""
    header = ("Ref", "Activity", "Purpose", "Sensitive data", "Abroad", "Status", "Created",
              "Updated")
    rows = [header]
    for a in activities:
        rows.append((a["ref"], a["name"], a["purpose"], "yes" if a["sensitive"] else "no",
                     ", ".join(t["country"] for t in a["transfers"]) or "no",
                     rc.ACTIVITY_STATUSES.get(a["status"], a["status"]), a["created_at"][:10],
                     a["updated_at"][:10]))
    return rows


def fiche_rows(activity) -> list:
    """One register fiche (CNIL tab 3), with the FADP art. 12 para. 2 letter for each block."""
    a = activity
    rows = [("Ref", a["ref"]), ("Activity", a["name"]),
            ("Role", rc.ROLES.get(a["role"], a["role"]))]
    if a.get("controller_name"):
        rows.append(("Data controller (art. 12 para. 3)", a["controller_name"]))
    if a.get("joint_controllers"):
        rows.append(("Joint data controllers", ", ".join(a["joint_controllers"])))
    rows.append(("Purpose (let. b)", a["purpose"]))
    for number, sub in enumerate(a.get("sub_purposes") or [], 1):
        rows.append((f"Sub-purpose {number}", sub))
    rows.append(("People concerned (let. c)", _names(rc.DATA_SUBJECTS, a["data_subjects"])
                 + (f" ({a['data_subjects_note']})" if a.get("data_subjects_note") else "")))
    for item in a["data_categories"]:
        rows.append((f"Data: {rc.DATA_CATEGORIES.get(item['category'], item['category'])}",
                     " · ".join(p for p in (item.get("description"),
                                           f"retention: {item['retention']}" if item.get("retention")
                                           else "") if p)))
    rows.append(("Sensitive data (art. 5 let. c)", _names(rc.SENSITIVE_CATEGORIES, a["sensitive"])
                 or "none"))
    if not a["recipients"]:
        rows.append(("Recipients (let. d)", "none"))
    for item in a["recipients"]:
        rows.append((f"Recipient: {rc.RECIPIENTS.get(item['type'], item['type'])}",
                     item.get("detail") or ""))
    if a.get("recipients_note"):
        rows.append(("Recipients, general note", a["recipients_note"]))
    if "security_text" in a:  # from the Security module, the single source (FADP art. 8)
        rows.append(("Security measures (let. f)", a["security_text"]
                     or "none recorded in Security yet"))
    else:
        rows.append(("Security measures (let. f)", _names(rc.SECURITY_MEASURES, a["security"])
                     + (f" ({a['security_note']})" if a.get("security_note") else "")))
    if not a["transfers"]:
        rows.append(("Disclosure abroad (let. g)", "none"))
    for t in a["transfers"]:
        status, _note = rc.adequacy(t["country"])
        rows.append((f"Abroad: {t['country']}", " · ".join(p for p in (
            t.get("recipient"), rc.ADEQUACY_LABELS[status],
            rc.SAFEGUARDS.get(t["safeguard"], t["safeguard"]), t.get("note")) if p)))
    rows += [("Status", rc.ACTIVITY_STATUSES.get(a["status"], a["status"])),
             ("Owner", a.get("owner") or ""), ("Created", a["created_at"][:10]),
             ("Last update", f"{a['updated_at'][:10]} by {a['updated_by']}")]
    return [row for row in rows if row[1] != ""]


def _check_rows(check) -> list:
    if not check:
        return [("Register check", "not done yet")]
    return [("Register check", f"{check['reference_year']}: {check['decision'].replace('_', ' ')} "
                               f"({check['collaborators']} collaborators), confirmed by "
                               f"{check['confirmed_by']} on {check['confirmed_at'][:10]}")]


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


def to_xlsx(org, activities, check=None) -> bytes:
    """Workbook: 'RoPA' (controller + list) and one sheet per entry, as in the CNIL template."""
    generated = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    first = ([("Record of processing activities (RoPA)", ""), ("Generated", generated),
              ("References", rc.LEGAL_REFERENCES)]
             + controller_rows(org) + _check_rows(check) + [("", "")])
    sheets = [("RoPA", first + list_rows(activities),
               {0, len(first)})]
    used = {"RoPA"}
    for a in activities:
        sheets.append((_sheet_name(f"{a['ref']} {a['name']}", used), fiche_rows(a), {0}))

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
                    "·": "-", "≥": ">=", "≤": "<="}
    text = "".join(replacements.get(ch, ch) for ch in str(text))
    return text.encode("latin-1", "replace").decode("latin-1")  # limit of built-in fonts


class _RegisterPDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.cell(0, 5, _latin(f"Castrum DPO - record of processing activities - page "
                               f"{self.page_no()}"), align="C")


def to_pdf(org, activities, check=None) -> bytes:
    pdf = _RegisterPDF()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 9, _latin("Record of processing activities (RoPA)"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _latin(f"Generated {datetime.now().astimezone():%Y-%m-%d %H:%M} · "
                          "FADP art. 12"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5, _latin(rc.LEGAL_REFERENCES), new_x="LMARGIN", new_y="NEXT")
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

    block(controller_rows(org) + _check_rows(check))
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _latin(f"Processing activities ({len(activities)})"),
             new_x="LMARGIN", new_y="NEXT")
    if not activities:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, "None recorded yet.", new_x="LMARGIN", new_y="NEXT")
    for a in activities:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, _latin(f"{a['ref']} - {a['name']}"), new_x="LMARGIN", new_y="NEXT")
        block(fiche_rows(a)[2:])  # ref and name are in the heading
    return bytes(pdf.output())
