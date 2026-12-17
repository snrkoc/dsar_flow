"""Tests for library.py: which documents an organisation needs, statuses, file checks."""
import io
import unittest
import zipfile
from datetime import date

import library as lib

TODAY = date(2026, 12, 17)
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def zipped(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def context(large="no", profiling="no", gdpr="no", processors=()):
    return {"org": {"gdpr_applies": gdpr}, "large_scale": large, "profiling": profiling,
            "processors": [{"id": i, "name": n} for i, n in processors]}


def document(doc_id, doc_type, approved=None, next_review=None, draft=False, processor=None,
             archived=None):
    current = {"version_no": 1, "approved_at": approved} if approved else None
    return {"id": doc_id, "doc_type": doc_type, "title": f"Doc {doc_id}",
            "processor_id": processor, "next_review": next_review, "archived_at": archived,
            "current": current, "draft": {"version_no": 2} if draft else None}


class NeedTest(unittest.TestCase):
    def test_processing_regulation_follows_opdo_art_5(self):
        self.assertEqual(lib.need_for("processing_regulation", context(large="yes")),
                         lib.REQUIRED)
        self.assertEqual(lib.need_for("processing_regulation", context(profiling="yes")),
                         lib.REQUIRED)
        self.assertEqual(lib.need_for("processing_regulation", context(large="unsure")),
                         lib.TO_CHECK)
        self.assertEqual(lib.need_for("processing_regulation", context()), lib.NOT_NEEDED)
        self.assertIn("large scale",
                      lib.need_reason("processing_regulation", context(large="yes")))

    def test_policy_required_only_under_gdpr(self):
        self.assertEqual(lib.need_for("dp_policy", context(gdpr="yes")), lib.REQUIRED)
        self.assertEqual(lib.need_for("dp_policy", context(gdpr="unsure")), lib.RECOMMENDED)

    def test_other_types(self):
        self.assertEqual(lib.need_for("dpa", context()), lib.REQUIRED)
        self.assertEqual(lib.need_for("breach_procedure", context()), lib.RECOMMENDED)
        self.assertEqual(lib.need_for("other", context()), lib.OPTIONAL)
        for kind in lib.TYPES:
            self.assertTrue(lib.need_reason(kind.key, context()))

    def test_catalogue(self):
        self.assertEqual(len(lib.TYPES), 9)
        self.assertEqual(set(lib.TEMPLATE_TYPES), {"processing_regulation", "dp_policy",
                                                   "breach_procedure", "confidentiality"})
        for kind in lib.TYPES:
            self.assertIn(kind.review_months, lib.REVIEW_CHOICES)
            self.assertNotIn("nLPD", kind.ref)


class DateTest(unittest.TestCase):
    def test_add_months(self):
        self.assertEqual(lib.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(lib.add_months(date(2026, 11, 3), 12), date(2027, 11, 3))
        self.assertEqual(lib.add_months(date(2026, 12, 15), 24), date(2028, 12, 15))
        self.assertIsNone(lib.next_review(TODAY, 0))

    def test_review_status(self):
        self.assertEqual(lib.review_status(None, TODAY), lib.APPROVED)
        self.assertEqual(lib.review_status("2027-06-01", TODAY), lib.APPROVED)
        self.assertEqual(lib.review_status("2027-01-10", TODAY), lib.REVIEW_DUE)
        self.assertEqual(lib.review_status("2026-12-17", TODAY), lib.REVIEW_DUE)
        self.assertEqual(lib.review_status("2026-12-16", TODAY), lib.OVERDUE)

    def test_document_status(self):
        self.assertEqual(lib.document_status(document(1, "other", draft=True), TODAY), lib.DRAFT)
        self.assertEqual(lib.document_status(document(1, "other", "2026-01-01", "2027-06-01"),
                                             TODAY), lib.APPROVED)
        self.assertEqual(lib.document_status(document(1, "other", "2025-01-01", "2026-01-01",
                                                      draft=True), TODAY), lib.OVERDUE)

    def test_training_status(self):
        self.assertEqual(lib.training_status([], TODAY), (lib.MISSING, None))
        self.assertEqual(lib.training_status([{"day": "2026-09-05"}], TODAY),
                         (lib.APPROVED, date(2026, 9, 5)))
        self.assertEqual(lib.training_status([{"day": "2026-01-05"}], TODAY)[0], lib.REVIEW_DUE)
        self.assertEqual(lib.training_status([{"day": "2025-09-05"}], TODAY)[0], lib.OVERDUE)
        self.assertEqual(lib.training_status([{"day": "2027-09-05"}], TODAY)[0], lib.MISSING)


class RowsTest(unittest.TestCase):
    def test_empty_organisation(self):
        found = lib.rows(context(processors=[(1, "Infomaniak")]), [], [], TODAY)
        by_type = {r.doc_type: r for r in found}
        self.assertNotIn("other", by_type)
        self.assertEqual(by_type["processing_regulation"].status, lib.NONE)
        self.assertEqual(by_type["dpa"].status, lib.MISSING)
        self.assertEqual(by_type["dpa"].processor["name"], "Infomaniak")
        self.assertEqual(found[0].status, lib.MISSING)
        self.assertEqual(found[0].need, lib.REQUIRED)
        self.assertEqual(found[-1].status, lib.NONE)
        self.assertEqual(lib.counts(found)["missing"], 7)

    def test_documents_fill_the_rows(self):
        docs = [document(1, "dpa", "2026-01-10", "2028-01-10", processor=1),
                document(2, "dp_policy", "2026-01-10", "2027-01-10"),
                document(3, "dpa", draft=True, processor=2),
                document(4, "other", "2026-05-01"),
                document(5, "breach_procedure", "2025-01-10", "2026-01-10", archived="2026-02"),
                document(6, "dpa", "2026-01-10", "2028-01-10", processor=99)]
        ctx = context(gdpr="yes", processors=[(1, "Infomaniak"), (2, "Bexio")])
        found = lib.rows(ctx, docs, [{"day": "2026-09-05"}], TODAY)
        keys = [r.key for r in found]
        self.assertIn("doc-1", keys)
        self.assertIn("doc-3", keys)
        self.assertNotIn("doc-5", keys)  # archived
        self.assertIn("type-breach_procedure", keys)
        orphan = next(r for r in found if r.key == "doc-6")
        self.assertEqual(orphan.need, lib.OPTIONAL)
        policy = next(r for r in found if r.key == "doc-2")
        self.assertEqual((policy.status, policy.need), (lib.REVIEW_DUE, lib.REQUIRED))
        self.assertEqual(next(r for r in found if r.doc_type == "training").status,
                         lib.APPROVED)
        numbers = lib.counts(found)
        self.assertEqual(numbers["approved"], 4)
        self.assertEqual(numbers["drafts"], 1)
        self.assertEqual(numbers["review"], 1)
        done, total = lib.score(found)
        self.assertEqual(total, 8)  # 2 DPAs, policy, security, breach, access, confid., training
        self.assertEqual(done, 3)   # DPA 1, policy (due, not overdue), training
        self.assertEqual(lib.urgent(found), [])  # the Bexio agreement is a draft, not missing
        self.assertEqual(len(lib.due_soon(found)), 1)
        self.assertEqual(lib.evidence_for("G2", found)[0].doc_type, "training")
        self.assertEqual(lib.evidence_for("G1", found), [])

    def test_urgent(self):
        docs = [document(1, "dp_policy", "2025-01-10", "2026-01-10")]
        found = lib.rows(context(gdpr="yes", processors=[(1, "X")]), docs, [], TODAY)
        self.assertEqual({r.key for r in lib.urgent(found)}, {"doc-1"})  # missing DPA: no date

    def test_sorted_open_first(self):
        docs = [document(1, "security_policy", "2026-11-03", "2027-11-03")]
        found = lib.rows(context(), docs, [], TODAY)
        statuses = [r.status for r in found]
        self.assertEqual(statuses, sorted(statuses, key=lambda s: lib.STATUS_ORDER[s]))


class FileTest(unittest.TestCase):
    def test_accepted(self):
        docx = zipped({"[Content_Types].xml": "<x/>", "word/document.xml": "<x/>"})
        odt = zipped({"mimetype": "application/vnd.oasis.opendocument.text"})
        cases = {"a.pdf": PDF, "b.docx": docx, "c.ODT": odt, "d.png": b"\x89PNG\r\n\x1a\nxx",
                 "e.jpg": b"\xff\xd8\xffxx"}
        for name, data in cases.items():
            clean, mime = lib.check_file(name, data)
            self.assertEqual(clean, name)
            self.assertIn("/", mime)

    def test_refused(self):
        macro = zipped({"[Content_Types].xml": "<x/>", "word/vbaProject.bin": "x"})
        cases = [("a.exe", b"MZ"), ("a.pdf", b"MZ not a pdf"), ("a.docx", b"plain"),
                 ("a.docx", macro), ("a.pdf", b""), ("a", PDF),
                 ("a.pdf", b"%PDF-" + b"0" * lib.MAX_FILE_BYTES),
                 ("a.odt", zipped({"mimetype": "application/x-other"}))]
        for name, data in cases:
            with self.assertRaises(ValueError, msg=name):
                lib.check_file(name, data)

    def test_filename_cleaned(self):
        self.assertEqual(lib.clean_filename("C:\\Users\\x\\..\\pol\x01icy.pdf"), "policy.pdf")
        long = lib.clean_filename("x" * 300 + ".pdf")
        self.assertEqual(len(long), lib.MAX_FILENAME)
        self.assertTrue(long.endswith(".pdf"))
        with self.assertRaises(ValueError):
            lib.clean_filename("../")


class InputTest(unittest.TestCase):
    def test_titles_and_notes(self):
        self.assertEqual(lib.check_title("  Policy "), "Policy")
        for bad in ("", "x" * 121, "a\x00b"):
            with self.assertRaises(ValueError):
                lib.check_title(bad)
        with self.assertRaises(ValueError):
            lib.check_note("x" * 1001)
        with self.assertRaises(ValueError):
            lib.check_type("nope")
        self.assertEqual(lib.check_review_months("24"), 24)
        with self.assertRaises(ValueError):
            lib.check_review_months(5)

    def test_session(self):
        self.assertEqual(lib.check_session("2026-09-05", "Phishing", "staff", "12"),
                         (date(2026, 9, 5), "Phishing", "staff", 12, ""))
        for args in (("x", "T", "staff", 1), ("2026-09-05", "", "staff", 1),
                     ("2026-09-05", "T", "family", 1), ("2026-09-05", "T", "staff", 0)):
            with self.assertRaises(ValueError):
                lib.check_session(*args)


if __name__ == "__main__":
    unittest.main()
