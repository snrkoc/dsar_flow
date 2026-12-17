"""Tests for gap_export.py: the report of an approved gap analysis as PDF and Word."""
import io
import unittest
from datetime import datetime

import pypdf
from docx import Document

import gap_catalogue as gc
import gap_export
import storage


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(data)).pages)


def docx_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    return "\n".join([p.text for p in doc.paragraphs] + cells)


class GapExportTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")
        self.check_id = storage.start_gap_check(self.db, self.org, "demo")

    def tearDown(self):
        self.db.close()

    def approve(self):
        for number, item in enumerate(gc.QUESTIONS):
            answer = gc.NOT_RELEVANT if number == 0 else (gc.NO if number % 2 else gc.UNSURE)
            storage.save_gap_answer(self.db, self.org, self.check_id, "demo", item.key, answer,
                                    "No staff" if answer == gc.NOT_RELEVANT else "")
        storage.approve_gap_check(self.db, self.org, self.check_id, "demo")
        return storage.get_gap_check(self.db, self.org, self.check_id)

    def report(self, lang="en"):
        org = dict(storage.get_organisation(self.db, self.org))
        return gap_export.build(self.approve(), org, lang, datetime(2026, 12, 17, 10, 0))

    def test_draft_is_refused(self):
        draft = storage.get_gap_check(self.db, self.org, self.check_id)
        with self.assertRaises(ValueError):
            gap_export.build(draft, {"name": "Asso Test"})

    def test_content(self):
        report = self.report()
        self.assertEqual(report.ref, storage.get_gap_check(self.db, self.org,
                                                           self.check_id)["ref"])
        self.assertEqual(len(report.themes), len(gc.THEMES))
        self.assertTrue(report.plan)
        self.assertEqual(report.plan[0].priority, gc.CRITICAL)  # most important first
        self.assertEqual(len(report.answers), len(gc.QUESTIONS))
        self.assertIn("No staff", [a[3] for a in report.answers])
        self.assertTrue(gap_export.file_name(report, "pdf").startswith("gap_analysis_GA-"))

    def test_pdf_and_word(self):
        report = self.report()
        text = pdf_text(gap_export.to_pdf(report))
        for expected in ("Gap analysis report", "Asso Test", "Action plan",
                         "FADP art. 60 para. 1 let. b", "Appendix: the answers given"):
            self.assertIn(expected, text)
        word = docx_text(gap_export.to_docx(report))
        self.assertIn("Action plan", word)
        self.assertIn("official version is the PDF", word)
        self.assertNotIn("nLPD", text + word)

    def test_french(self):
        report = self.report("fr")
        text = pdf_text(gap_export.to_pdf(report))
        self.assertIn("Rapport d'analyse des écarts", text)
        self.assertIn("LPD", text)
        self.assertIn("Plan d'action", docx_text(gap_export.to_docx(report)))
        self.assertTrue(gap_export.file_name(report, "docx").startswith("analyse_ecarts_"))


if __name__ == "__main__":
    unittest.main()
