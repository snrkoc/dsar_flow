"""Document library: drafts of internal documents from the fixed templates (library_texts.py),
filled with the organisation's data and written as an editable Word file (python-docx).
No Streamlit, no database: the caller passes the data."""
import io
import re
from datetime import date

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import Pt, RGBColor

import i18n
import library
import library_texts as lt

PLACEHOLDER = re.compile(r"(\[[^\]]*\])")


def _org_values(org: dict, lang: str) -> dict:
    org = dict(org or {})
    unknown = lt.COMMON[lang]["unknown"]
    town = " ".join(p for p in (org.get("postcode"), org.get("town")) if p)
    address = ", ".join(p for p in (org.get("address"), town) if p)
    contact = org.get("contact_email") or org.get("contact_phone") or unknown
    adviser = ", ".join(p for p in (org.get("adviser_name"), org.get("adviser_email")) if p)
    return {"org": org.get("name") or unknown, "address": address or unknown,
            "contact": contact, "responsible": org.get("responsible_name") or unknown,
            "adviser": adviser or unknown}


def _lists(activities: list, processors: list, lang: str) -> dict:
    common = lt.COMMON[lang]
    active = [a for a in activities or [] if a.get("status") != "retired"]
    return {
        "activities": [common["sensitive_mark"].format(name=a["name"]) if a.get("sensitive")
                       else a["name"] for a in active],
        "sensitive_activities": [a["name"] for a in active if a.get("sensitive")],
        "processors": [p["name"] for p in processors or []],
    }


def build(doc_type: str, org: dict, activities: list, processors: list, lang: str,
          today: date = None) -> dict:
    """The text of a draft: {"title", "lang", "header": [lines], "sections": [{"title",
    "paragraphs", "items"}]}. Only the four template types exist."""
    if doc_type not in library.TEMPLATE_TYPES:
        raise ValueError("No template for this type of document")
    lang = i18n.normalise(lang)
    template, common = lt.TEMPLATES[lang][doc_type], lt.COMMON[lang]
    values = _org_values(org, lang)
    lists = _lists(activities, processors, lang)
    day = i18n.format_date(today or date.today(), lang)
    sections = []
    for section in template["sections"]:
        items = [text.format(**values) for text in section.get("items", [])]
        if section.get("list"):
            items += lists[section["list"]] or [common["none_recorded"]]
        sections.append({"title": section["title"],
                         "paragraphs": [p.format(**values) for p in section.get("paragraphs",
                                                                                 [])],
                         "items": items})
    return {"title": template["title"], "lang": lang, "doc_type": doc_type,
            "header": [common["org_line"].format(**values),
                       common["address_line"].format(**values),
                       common["version_line"].format(date=day)],
            "sections": sections}


def _add_text(paragraph, text: str) -> None:
    """Text with the [parts to complete] highlighted in yellow."""
    for part in PLACEHOLDER.split(text):
        if not part:
            continue
        run = paragraph.add_run(part)
        if PLACEHOLDER.fullmatch(part):
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def to_docx(doc: dict) -> bytes:
    """An editable Word file of a draft built by build()."""
    common = lt.COMMON[doc["lang"]]
    word = Document()
    word.styles["Normal"].font.name = "Calibri"
    word.styles["Normal"].font.size = Pt(11)
    mark = word.add_paragraph().add_run(common["draft_mark"])
    mark.italic, mark.font.color.rgb = True, RGBColor(0xB4, 0x53, 0x09)
    word.add_heading(doc["title"], level=0)
    for line in doc["header"]:
        _add_text(word.add_paragraph(), line)
    for section in doc["sections"]:
        word.add_heading(section["title"], level=1)
        for text in section["paragraphs"]:
            _add_text(word.add_paragraph(), text)
        for text in section["items"]:
            _add_text(word.add_paragraph(style="List Bullet"), text)
    word.add_heading(common["approval"], level=1)
    for key in ("approved_by", "approved_on", "signature"):
        _add_text(word.add_paragraph(), common[key])
    word.core_properties.title = doc["title"]
    word.core_properties.author = "Castrum DPO"
    buffer = io.BytesIO()
    word.save(buffer)
    return buffer.getvalue()


def filename(doc: dict) -> str:
    """File name of the draft, e.g. "processing-regulation-draft.docx"."""
    stem = re.sub(r"[^a-z0-9]+", "-", doc["doc_type"].replace("_", "-")).strip("-")
    return f"{stem}-{'projet' if doc['lang'] == 'fr' else 'draft'}.docx"
