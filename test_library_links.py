"""Tests for the links of the Document library to the Dashboard, urgent items, the compliance
report and Processors and transfers."""
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import audit_report as ar
import dashboard
import i18n
import library as lib
import progress
import storage

PDF = b"%PDF-1.4\n%%EOF\n"


class LibraryLinksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def area(self, data):
        return next(a for a in dashboard.areas(data) if a.key == "library")

    def test_dashboard_area_and_status(self):
        data = dashboard.collect(self.db, self.org)
        self.assertIn("library", data)
        area = self.area(data)
        self.assertEqual(area.page, "modules/documents.py")
        rows = dashboard.library_rows(data, date.today())
        status, detail = lib.dashboard_status(rows)
        self.assertEqual(area.status, status)
        self.assertIn("needed documents in order", str(detail))
        self.assertIsNone(dashboard.library_rows({}, date.today()))

    def test_dashboard_status_levels(self):
        def row(status, need=lib.REQUIRED, doc_type="dp_policy"):
            return lib.Row(doc_type=doc_type, title="Policy", need=need, status=status)
        self.assertEqual(lib.dashboard_status([row(lib.MISSING)])[0], "todo")
        self.assertEqual(lib.dashboard_status([row(lib.OVERDUE, lib.RECOMMENDED)])[0], "todo")
        self.assertEqual(lib.dashboard_status([row(lib.APPROVED)])[0], "done")
        self.assertEqual(lib.dashboard_status([row(lib.APPROVED), row(lib.DRAFT,
                                                lib.RECOMMENDED, "training")])[0], "check")

    def test_urgent_items_are_overdue_reviews_only(self):
        data = dashboard.collect(self.db, self.org)
        self.assertFalse([u for u in progress.urgent_items(data, datetime.now())
                          if u.page == "modules/documents.py"])  # missing is not a deadline
        doc_id = storage.add_library_document(self.db, self.org, "demo", "dp_policy", "Policy",
                                              "p.pdf", PDF)
        storage.approve_library_version(self.db, self.org, doc_id, "demo", date(2024, 1, 10))
        data = dashboard.collect(self.db, self.org)
        items = [u for u in progress.urgent_items(data, datetime.now())
                 if u.page == "modules/documents.py"]
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0].overdue)
        self.assertEqual(i18n.translated(items[0].text, "fr"), "Document\u00a0: Policy")

    def test_suggest_signed(self):
        proc_id = storage.add_processor(self.db, self.org, "demo", "Infomaniak")
        proc = dict(storage.get_processor(self.db, self.org, proc_id))
        self.assertIsNone(storage.library_dpa(self.db, self.org, proc_id))
        doc_id = storage.add_library_document(self.db, self.org, "demo", "dpa", "DPA", "dpa.pdf",
                                              PDF, processor_id=proc_id)
        doc = storage.library_dpa(self.db, self.org, proc_id)
        self.assertEqual(doc["id"], doc_id)
        self.assertFalse(lib.suggest_signed(proc, doc))  # draft only
        storage.approve_library_version(self.db, self.org, doc_id, "demo")
        doc = storage.library_dpa(self.db, self.org, proc_id)
        self.assertTrue(lib.suggest_signed(proc, doc))
        self.assertFalse(lib.suggest_signed(dict(proc, contract_status="signed"), doc))
        self.assertFalse(lib.suggest_signed(proc, None))

    def test_compliance_report_section(self):
        start, end = date(2026, 1, 1), date.today()
        report = ar.build(ar.collect(self.db, self.org, start, end), "Ana Muster")
        section = next(s for s in report.sections if s.key == "library")
        self.assertEqual(section.empty, "No approved document in the library yet.")
        self.assertIn("OPDo art. 5", section.basis)
        doc_id = storage.add_library_document(self.db, self.org, "demo", "dp_policy",
                                              "Secret title of Marie", "p.pdf", PDF)
        storage.approve_library_version(self.db, self.org, doc_id, "demo")
        report = ar.build(ar.collect(self.db, self.org, start, end), "Ana Muster")
        section = next(s for s in report.sections if s.key == "library")
        self.assertTrue(section.tables)
        self.assertEqual(section.tables[0].rows[0][0], "DOC-001")
        text = str(section.tables[0].rows)
        self.assertNotIn("Marie", text)  # free titles are not printed
        self.assertTrue(ar.to_pdf(report).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
