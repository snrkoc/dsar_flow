import io
import unittest

import report

try:
    from pypdf import PdfReader
except ImportError:  # optional, only used to read the PDF back in tests
    PdfReader = None

CASE = {"id": 1, "requester": "Anna Example", "received": "2026-12-01", "law": "both"}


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


if __name__ == "__main__":
    unittest.main()
