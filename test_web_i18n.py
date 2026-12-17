"""French of the React app (web/locale/fr/messages.po): complete, glossary terms, no "nLPD",
and the same French as the Python catalogue for the same English text."""
import unittest
from pathlib import Path

from babel.messages.pofile import read_po

import glossary
from tools import web_translations

WEB_PO = Path(__file__).parent / "web" / "locale" / "fr" / "messages.po"


def entries(path: Path) -> list:
    with open(path, "rb") as handle:
        return [message for message in read_po(handle, locale="fr") if message.id]


class WebFrenchTest(unittest.TestCase):
    def test_every_text_has_french(self):
        missing = [message.id for message in entries(WEB_PO) if not message.string]
        self.assertEqual(missing, [], "run: python -m tools.web_translations, then fill in")

    def test_glossary_and_forbidden_words(self):
        english = {m.id: m.string for m in entries(web_translations.WEB_EN_PO)}
        for message in entries(WEB_PO):
            source = english.get(message.id) or message.id
            self.assertEqual(glossary.missing_terms(source, message.string), [], message.id)
            for word in glossary.FORBIDDEN:
                self.assertNotIn(word, message.string)
                self.assertNotIn(word, message.id)

    def test_placeholders_kept(self):
        import re
        names = re.compile(r"\{(\w+)\}")
        for message in entries(WEB_PO):
            self.assertEqual(sorted(names.findall(message.id)), sorted(names.findall(message.string)),
                             message.id)

    def test_same_french_as_python_app(self):
        python = {(m.context, m.id): m.string for m in entries(web_translations.PYTHON_PO)
                  if m.string}
        english = {m.id: m.string for m in entries(web_translations.WEB_EN_PO)}
        for message in entries(WEB_PO):
            found = web_translations.python_french(message.id, english, python)
            if found:
                self.assertEqual(message.string, found, message.id)

    def test_menu_headings_as_in_python_menu(self):
        french = {m.id: m.string for m in entries(WEB_PO)}
        self.assertEqual(french["menu.records"], "Registres")
        self.assertEqual(french["menu.overview"], "Vue d'ensemble")


if __name__ == "__main__":
    unittest.main()
