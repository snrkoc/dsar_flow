"""Tests for library_export.py and library_texts.py: template drafts as Word files."""
import io
import unittest
from datetime import date

from docx import Document

import glossary
import i18n
import library
import library_export as le
import library_texts as lt

ORG = {"name": "Asso Lac", "address": "Rue du Lac 1", "postcode": "1000", "town": "Lausanne",
       "contact_email": "info@asso.ch", "responsible_name": "Anne Dupont"}
ACTIVITIES = [{"name": "Members", "sensitive": []},
              {"name": "Social help", "sensitive": ["social_assistance"]},
              {"name": "Old", "sensitive": ["health"], "status": "retired"}]
PROCESSORS = [{"name": "Infomaniak"}]


def text_of(data: bytes) -> str:
    return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)


def flat(template: dict) -> list:
    out = [template["title"]]
    for section in template["sections"]:
        out += [section["title"], *section.get("paragraphs", []), *section.get("items", [])]
    return out


class BuildTest(unittest.TestCase):
    def test_every_template_in_both_languages(self):
        for lang in ("en", "fr"):
            for doc_type in library.TEMPLATE_TYPES:
                doc = le.build(doc_type, ORG, ACTIVITIES, PROCESSORS, lang, date(2026, 12, 17))
                data = le.to_docx(doc)
                self.assertEqual(library.check_file(le.filename(doc), data)[0], le.filename(doc))
                text = text_of(data)
                self.assertIn("Asso Lac", text)
                self.assertNotIn("{", text)
                self.assertNotIn("nLPD", text)

    def test_data_filled_in(self):
        doc = le.build("processing_regulation", ORG, ACTIVITIES, PROCESSORS, "en")
        text = text_of(le.to_docx(doc))
        self.assertIn("Social help", text)
        self.assertNotIn("Old", text.replace("Older", ""))
        self.assertIn("Infomaniak", text)
        self.assertIn("Rue du Lac 1, 1000 Lausanne", text)
        self.assertIn("Anne Dupont", text)
        self.assertIn("[to complete]", text)  # no adviser given
        policy = le.build("dp_policy", ORG, ACTIVITIES, [], "fr", date(2026, 12, 17))
        self.assertIn("Social help (données sensibles)", policy["sections"][4]["items"])
        self.assertEqual(le.filename(policy), "dp-policy-projet.docx")

    def test_empty_lists_ask_to_complete(self):
        doc = le.build("processing_regulation", {}, [], [], "en")
        items = doc["sections"][2]["items"]
        self.assertEqual(items, [lt.COMMON["en"]["none_recorded"]])

    def test_placeholders_highlighted(self):
        data = le.to_docx(le.build("confidentiality", ORG, [], [], "en"))
        runs = [r for p in Document(io.BytesIO(data)).paragraphs for r in p.runs
                if r.text.startswith("[")]
        self.assertTrue(runs)
        self.assertTrue(all(r.font.highlight_color for r in runs))

    def test_no_template(self):
        with self.assertRaises(ValueError):
            le.build("dpa", ORG, [], [], "en")


class TextsTest(unittest.TestCase):
    def test_same_structure_and_references(self):
        for doc_type in library.TEMPLATE_TYPES:
            en, fr = lt.TEMPLATES["en"][doc_type], lt.TEMPLATES["fr"][doc_type]
            self.assertEqual(len(en["sections"]), len(fr["sections"]), doc_type)
            for one, two in zip(flat(en), flat(fr)):
                self.assertEqual(i18n.find_refs(one, "en"), i18n.find_refs(two, "fr"),
                                 f"{doc_type}: {one}")
                self.assertEqual(glossary.missing_terms(one, two), [], f"{doc_type}: {one}")
                self.assertEqual(sorted(set(le.PLACEHOLDER.findall(one)) and [1]),
                                 sorted(set(le.PLACEHOLDER.findall(two)) and [1]), one)
        self.assertEqual(set(lt.COMMON["en"]), set(lt.COMMON["fr"]))


if __name__ == "__main__":
    unittest.main()
