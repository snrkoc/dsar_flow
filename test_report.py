import io
import unittest

import report

try:
    from pypdf import PdfReader
except ImportError:  # optional, only used to read the PDF back in tests
    PdfReader = None

CASE = {"id": 1, "requester": "Anna Example", "received": "2026-12-01", "law": "both",
        "decision": "partial", "decision_ground": "third_party", "decision_note": "Names a colleague"}


REFUSAL = dict(CASE, decision="refused", decision_ground="unfounded", decision_note="Abusive")


class ReportTests(unittest.TestCase):
    def test_only_own_records_and_no_internal_notes(self):
        records, held_back = report.collect("C001")
        self.assertEqual(len(records["billing"]), 2)
        self.assertTrue(all(r["customer_id"] == "C001" for rows in records.values() for r in rows))
        self.assertNotIn("Imaginaire", str(records))
        self.assertEqual(held_back, 2)

    def test_pdf_is_created(self):
        self.assertTrue(report.build_pdf(CASE, "C001", approved=False).startswith(b"%PDF"))

    @unittest.skipIf(PdfReader is None, "pypdf not installed")
    def test_draft_mark_and_content(self):
        def text(approved):
            pdf = PdfReader(io.BytesIO(report.build_pdf(CASE, "C001", approved)))
            return " ".join(page.extract_text() for page in pdf.pages)
        self.assertIn("NON APPROUVE", text(False))
        self.assertNotIn("NON APPROUVE", text(True))
        self.assertNotIn("Marc", text(True))
        self.assertNotIn("Imaginaire", text(True))

    @unittest.skipIf(PdfReader is None, "pypdf not installed")
    def test_refusal_and_partial_texts(self):
        def text(case):
            pdf = PdfReader(io.BytesIO(report.build_pdf(case, "C001", True)))
            return " ".join(page.extract_text() for page in pdf.pages)
        refusal = text(REFUSAL)
        self.assertIn("manifestement infond", refusal)
        self.assertIn("Abusive", refusal)
        self.assertNotIn("Anna Example Rue", refusal)  # no personal data in a refusal
        self.assertNotIn("Facturation", refusal)
        partial = text(dict(CASE, decision="partial", decision_ground="third_party",
                            decision_note="Names a colleague"))
        self.assertIn("Communication partielle", partial)
        self.assertIn("Facturation", partial)

    def test_lexicon_covers_every_data_column(self):
        folder = report.DATA
        for source in report.SOURCES:
            for key in report._read(source, folder)[0]:
                if not key.startswith("internal_"):
                    self.assertIn(key, report.lexicon(), f"{source}.{key}")

    @unittest.skipIf(PdfReader is None, "pypdf not installed")
    def test_report_has_lexicon_for_terms_used_only(self):
        pdf = PdfReader(io.BytesIO(report.build_pdf(CASE, "C002", True)))  # billing only
        text = " ".join(page.extract_text() for page in pdf.pages)
        self.assertIn("Lexique", text)
        self.assertIn("Numéro de facture", text)
        self.assertIn("Ouverte", text)
        self.assertNotIn("Numéro de ticket", text)

    def test_unexplained_fields_are_found(self):
        self.assertEqual(report.unexplained_fields({"crm": [{"name": "A", "shoe_size": "42"}]}),
                         ["shoe_size"])

    def test_register_is_complete(self):
        entries = report.register()
        self.assertEqual(set(entries), set(report.SOURCES))
        for entry in entries.values():
            for key in ("purpose", "retention", "origin", "recipients", "location",
                        "processor", "security"):
                self.assertTrue(entry[key].strip(), key)

    @unittest.skipIf(PdfReader is None, "pypdf not installed")
    def test_report_shows_location_and_abroad_but_not_security(self):
        pdf = PdfReader(io.BytesIO(report.build_pdf(CASE, "C001", True)))
        text = " ".join(page.extract_text() for page in pdf.pages)
        self.assertIn("HostCH", text)
        self.assertIn("Irlande", text)
        self.assertIn("garanties", text)
        self.assertNotIn("Encryption", text)
        self.assertNotIn("Two-factor", text)

    def test_full_answer_needs_notes_to_be_reviewed(self):
        full = dict(CASE, decision="full", decision_ground=None, decision_note=None)
        with self.assertRaises(ValueError):
            report.build_pdf(full, "C001", False)
        self.assertTrue(report.build_pdf(dict(full, include_internal=1), "C001", False)
                        .startswith(b"%PDF"))
        self.assertTrue(report.build_pdf(full, "C002", False).startswith(b"%PDF"))  # no notes

    @unittest.skipIf(PdfReader is None, "pypdf not installed")
    def test_reviewed_notes_appear_only_when_included(self):
        full = dict(CASE, decision="full", decision_ground=None, include_internal=1)
        pdf = PdfReader(io.BytesIO(report.build_pdf(full, "C001", True)))
        text = " ".join(page.extract_text() for page in pdf.pages)
        self.assertIn("Imaginaire", text)
        self.assertIn("Note interne", text)

    def test_internal_notes_are_listed_for_review(self):
        notes = report.internal_notes("C001")
        self.assertEqual(len(notes), 2)
        self.assertEqual(report.internal_notes("C002"), [])

    def test_refusal_needs_no_customer(self):
        self.assertTrue(report.build_pdf(REFUSAL, None, False).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
