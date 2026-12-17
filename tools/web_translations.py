"""Fill empty French entries of the React app catalogue (web/locale/fr/messages.po) with the
translation the Python catalogue already has for the same English text, so a sentence is
translated the same way in both apps. Prints the entries that still need French.

Run from the repo root: python -m tools.web_translations
"""
from pathlib import Path

from babel.messages.pofile import read_po, write_po

ROOT = Path(__file__).resolve().parent.parent
PYTHON_PO = ROOT / "locale" / "fr" / "LC_MESSAGES" / "messages.po"
WEB_PO = ROOT / "web" / "locale" / "fr" / "messages.po"
WEB_EN_PO = ROOT / "web" / "locale" / "en" / "messages.po"


def read(path: Path):
    """A catalogue read with Babel."""
    with open(path, "rb") as handle:
        return read_po(handle, locale="fr")


def python_french(web_id: str, english: dict, known: dict):
    """The Python app's French for a React message id, or None. Ids "menu.<key>" are menu
    headings: their English (from the English catalogue) is looked up in context "menu"."""
    if web_id.startswith("menu."):
        return known.get(("menu", english.get(web_id, "")))
    return known.get((None, web_id))


def fill(python_po: Path = PYTHON_PO, web_po: Path = WEB_PO, web_en_po: Path = WEB_EN_PO) -> list:
    """Copy matching translations; return the message ids that still have no French."""
    known = {(message.context, message.id): message.string for message in read(python_po)
             if message.id and message.string}
    english = {message.id: message.string for message in read(web_en_po) if message.id}
    web = read(web_po)
    missing = []
    for message in web:
        if not message.id or message.string:
            continue
        found = python_french(message.id, english, known)
        if found:
            message.string = found
        else:
            missing.append(message.id)
    with open(web_po, "wb") as handle:
        write_po(handle, web, width=0, omit_header=False, sort_output=True)
    return missing


if __name__ == "__main__":
    for text in fill():
        print(text)
