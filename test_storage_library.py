"""Tests for the document library in storage.py: versions, approval, review, deletion rules,
roles, audit log."""
import tempfile
import unittest
from datetime import date
from pathlib import Path

import access
import audit
import auth
import library as lib
import storage

PDF = b"%PDF-1.4\n%%EOF\n"
PDF2 = b"%PDF-1.4\n% second\n%%EOF\n"
PW = "Correct-Horse-9-Battery"


class LibraryStorageTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")
        self.proc = storage.add_processor(self.db, self.org, "demo", "Infomaniak")

    def tearDown(self):
        self.db.close()

    def add(self, doc_type="dp_policy", **kwargs):
        return storage.add_library_document(self.db, self.org, "demo", doc_type, "Policy",
                                            "policy.pdf", PDF, **kwargs)

    def test_upload_approve_replace(self):
        doc_id = self.add()
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual((doc["ref"], doc["current"], doc["draft"]["version_no"]),
                         ("DOC-001", None, 1))
        self.assertEqual(len(doc["draft"]["sha256"]), 64)
        storage.approve_library_version(self.db, self.org, doc_id, "demo", date(2026, 12, 17))
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual(doc["current"]["approved_by"], "demo")
        self.assertEqual(doc["next_review"], "2027-12-17")
        storage.add_library_version(self.db, self.org, doc_id, "demo", "v2.pdf", PDF2, "update")
        with self.assertRaises(ValueError):  # one draft at a time
            storage.add_library_version(self.db, self.org, doc_id, "demo", "v3.pdf", PDF)
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual((doc["current"]["version_no"], doc["draft"]["version_no"]), (1, 2))
        storage.approve_library_version(self.db, self.org, doc_id, "demo", date(2027, 1, 5))
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual((doc["current"]["version_no"], doc["draft"]), (2, None))
        archived = storage.archived_library_versions(self.db, self.org)
        self.assertEqual([v["version_no"] for v in archived], [1])
        self.assertNotIn("content", archived[0])
        with self.assertRaises(ValueError):
            storage.approve_library_version(self.db, self.org, doc_id, "demo")
        self.assertEqual(len(storage.list_library_versions(self.db, self.org, doc_id)), 2)

    def test_review_and_cycle(self):
        doc_id = self.add()
        with self.assertRaises(ValueError):
            storage.confirm_library_review(self.db, self.org, doc_id, "demo")
        storage.approve_library_version(self.db, self.org, doc_id, "demo", date(2026, 1, 10))
        storage.confirm_library_review(self.db, self.org, doc_id, "demo", date(2026, 12, 20))
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual(doc["next_review"], "2027-12-20")
        self.assertTrue(storage.set_library_document(self.db, self.org, doc_id, "demo",
                                                     review_months=0))
        self.assertIsNone(storage.get_library_document(self.db, self.org, doc_id)["next_review"])
        self.assertFalse(storage.set_library_document(self.db, self.org, doc_id, "demo",
                                                      review_months=0))
        storage.set_library_document(self.db, self.org, doc_id, "demo", title="New title",
                                     review_months=6)
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual(doc["title"], "New title")
        self.assertEqual(doc["next_review"][:7], lib.add_months(date.today(), 6).isoformat()[:7])

    def test_dpa_needs_own_processor(self):
        with self.assertRaises(ValueError):
            self.add("dpa")
        other = storage.add_organisation(self.db, "demo", "Other", "association")
        foreign = storage.add_processor(self.db, other, "demo", "Foreign")
        with self.assertRaises(ValueError):
            self.add("dpa", processor_id=foreign)
        doc_id = self.add("dpa", processor_id=self.proc)
        self.assertEqual(storage.get_library_document(self.db, self.org, doc_id)["processor_id"],
                         self.proc)
        rows = storage.library_rows(self.db, self.org)
        dpa = next(r for r in rows if r.doc_type == "dpa")
        self.assertEqual((dpa.status, dpa.document["id"]), (lib.DRAFT, doc_id))

    def test_bad_input(self):
        for kwargs in ({"doc_type": "nope"}, {"review_months": 7}):
            with self.assertRaises(ValueError):
                self.add(**kwargs)
        with self.assertRaises(ValueError):
            storage.add_library_document(self.db, self.org, "demo", "other", "X", "x.exe", b"MZ")
        with self.assertRaises(ValueError):
            storage.add_library_document(self.db, self.org, "", "other", "X", "x.pdf", PDF)
        self.assertEqual(storage.list_library_documents(self.db, self.org), [])

    def test_only_drafts_are_deleted(self):
        doc_id = self.add()
        storage.delete_library_draft(self.db, self.org, doc_id, "demo")
        with self.assertRaises(ValueError):
            storage.get_library_document(self.db, self.org, doc_id)
        doc_id = self.add()
        storage.approve_library_version(self.db, self.org, doc_id, "demo")
        with self.assertRaises(ValueError):
            storage.delete_library_draft(self.db, self.org, doc_id, "demo")
        storage.add_library_version(self.db, self.org, doc_id, "demo", "v2.pdf", PDF2)
        with self.assertRaises(ValueError):  # archive needs the draft gone first
            storage.archive_library_document(self.db, self.org, doc_id, "demo")
        storage.delete_library_draft(self.db, self.org, doc_id, "demo")
        self.assertEqual(storage.get_library_document(self.db, self.org, doc_id)["versions"], 1)
        storage.archive_library_document(self.db, self.org, doc_id, "demo")
        self.assertEqual(storage.list_library_documents(self.db, self.org), [])
        self.assertEqual(len(storage.list_library_documents(self.db, self.org, archived=True)), 1)
        self.assertEqual(len(storage.archived_library_versions(self.db, self.org)), 1)
        with self.assertRaises(ValueError):
            storage.add_library_version(self.db, self.org, doc_id, "demo", "v3.pdf", PDF)

    def test_download(self):
        doc_id = self.add()
        version = storage.get_library_document(self.db, self.org, doc_id)["draft"]
        found = storage.get_library_file(self.db, self.org, version["id"], "demo")
        self.assertEqual((found["content"], found["filename"]), (PDF, "policy.pdf"))
        other = storage.add_organisation(self.db, "demo", "Other", "association")
        with self.assertRaises(ValueError):
            storage.get_library_file(self.db, other, version["id"], "demo")
        events = [e["action"] for e in storage.list_registre_events(self.db, self.org)]
        self.assertIn("downloaded", events[-1])

    def test_training_sessions(self):
        sheet = storage.add_library_document(self.db, self.org, "demo", "training",
                                             "Attendance 2026", "sheet.pdf", PDF)
        session = storage.add_training_session(self.db, self.org, "demo", "2026-09-05",
                                               "Phishing", "staff", 12, document_id=sheet)
        with self.assertRaises(ValueError):
            storage.add_training_session(self.db, self.org, "demo", "2026-09-05", "X", "staff",
                                         3, document_id=self.add())
        storage.update_training_session(self.db, self.org, session, "demo", "2026-09-06",
                                        "Phishing and passwords", "mixed", 15)
        found = storage.list_training_sessions(self.db, self.org)
        self.assertEqual((found[0]["day"], found[0]["participants"], found[0]["document_id"]),
                         ("2026-09-06", 15, None))
        rows = storage.library_rows(self.db, self.org, date(2026, 12, 17))
        training = next(r for r in rows if r.doc_type == "training" and r.document is None)
        self.assertEqual(training.status, lib.APPROVED)
        storage.delete_training_session(self.db, self.org, session, "demo")
        self.assertEqual(storage.list_training_sessions(self.db, self.org), [])

    def test_organisation_delete_removes_library(self):
        doc_id = self.add()
        storage.add_training_session(self.db, self.org, "demo", "2026-09-05", "T", "staff", 3)
        storage.delete_organisation(self.db, self.org, "demo", "Asso Test")
        for table in ("library_documents", "library_versions", "training_sessions"):
            self.assertEqual(self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0,
                             table)
        self.assertTrue(doc_id)


class LibraryAccessTest(unittest.TestCase):
    """With accounts: roles and the audit log."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        for name in ("ada", "eve", "rex", "vic"):
            auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner="ada")
        storage.add_member(db, self.org, "eve", "editor", "ada")
        storage.add_member(db, self.org, "rex", "reporter", "ada")
        storage.add_member(db, self.org, "vic", "viewer", "ada")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_roles(self):
        db, org = self.db, self.org
        for user in ("ada", "eve"):
            self.assertTrue(storage.library_may_edit(db, org, user))
        self.assertFalse(storage.library_may_edit(db, org, "vic"))
        self.assertTrue(storage.library_may_read(db, org, "vic"))
        for user in ("rex", self.root):
            self.assertFalse(storage.library_may_read(db, org, user))
        doc_id = storage.add_library_document(db, org, "eve", "dp_policy", "Policy", "p.pdf", PDF)
        for user in ("vic", "rex", self.root):
            with self.assertRaises(access.AccessDenied):
                storage.add_library_document(db, org, user, "other", "X", "x.pdf", PDF)
            with self.assertRaises(access.AccessDenied):
                storage.approve_library_version(db, org, doc_id, user)
            with self.assertRaises(access.AccessDenied):
                storage.delete_library_draft(db, org, doc_id, user)
            with self.assertRaises(access.AccessDenied):
                storage.add_training_session(db, org, user, "2026-09-05", "T", "staff", 3)
        version = storage.get_library_document(db, org, doc_id)["draft"]
        self.assertEqual(storage.get_library_file(db, org, version["id"], "vic")["content"], PDF)
        for user in ("rex", self.root):
            with self.assertRaises(access.AccessDenied):
                storage.get_library_file(db, org, version["id"], user)
        self.assertEqual(storage.get_library_document(db, org, doc_id)["versions"], 1)

    def test_audit_entries_carry_the_fingerprint(self):
        doc_id = storage.add_library_document(self.db, self.org, "eve", "dp_policy", "Policy",
                                              "p.pdf", PDF)
        storage.approve_library_version(self.db, self.org, doc_id, "ada")
        doc = storage.get_library_document(self.db, self.org, doc_id)
        self.assertEqual(doc["current"]["approved_by"], "Ada (Org Admin)")
        storage.get_library_file(self.db, self.org, doc["current"]["id"], "vic")
        actions = [e["action"] for e in audit.entries(self.db, org_id=self.org, limit=3)]
        self.assertIn("downloaded", actions[0])
        self.assertIn("approved", actions[1])
        self.assertIn(doc["current"]["sha256"], actions[1])
        self.assertIsNone(audit.verify_chain(self.db))


if __name__ == "__main__":
    unittest.main()
