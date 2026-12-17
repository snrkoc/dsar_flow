"""Streamlit app tests for the Document library page (temporary folder, fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest  # noqa: F401

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import auth  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")
PDF = b"%PDF-1.4\n%%EOF\n"


class LibraryPageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        self.org = storage.add_organisation(db, "demo", "Asso Lac", "association")
        self.proc = storage.add_processor(db, self.org, "demo", "Infomaniak")
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_page(self, app=None):
        app = apptest_login.app(APP) if app is None else app
        app.run()
        app.switch_page("modules/documents.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def key(self, name):
        return f"{name}__{self.org}"

    def texts(self, app):
        return " ".join(m.value for m in app.markdown)

    def test_empty_library(self):
        app = self.run_page()
        texts = self.texts(app)
        self.assertIn("What you need", texts)
        self.assertIn("Data processing agreement\\: Infomaniak", texts)
        self.assertIn("Missing", texts)
        self.assertIn("Not needed", texts)  # processing regulation: no sensitive data
        self.assertIn("Training log", " ".join(e.label for e in app.expander))
        app.button(key=self.key("lib_go_type-breach_procedure")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Get the draft", self.texts(app))

    def test_approve_from_the_page(self):
        db = storage.connect()
        doc = storage.add_library_document(db, self.org, "demo", "dpa", "DPA Infomaniak",
                                           "dpa.pdf", PDF, processor_id=self.proc)
        db.close()
        app = self.run_page()
        self.assertIn("DPA Infomaniak", self.texts(app))
        app.button(key=self.key(f"lib_open_doc-{doc}")).click().run()
        self.assertIn("waiting for approval", self.texts(app))
        app.checkbox(key=self.key("lib_agree")).check().run()
        app.button(key=self.key("lib_approve")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        found = storage.get_library_document(db, self.org, doc)
        db.close()
        self.assertEqual(found["current"]["version_no"], 1)
        self.assertIsNotNone(found["next_review"])

    def test_viewer_reads_only(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "vic")
        storage.add_member(db, self.org, "vic", "viewer", "demo")
        storage.add_library_document(db, self.org, "demo", "other", "Board decision", "b.pdf",
                                     PDF)
        db.close()
        app = self.run_page(apptest_login.app(APP, "vic"))
        keys = [b.key for b in app.button]
        self.assertNotIn(self.key("lib_add"), keys)
        self.assertFalse(any(k and k.startswith("lib_go_") for k in keys))
        self.assertIn("Board decision", self.texts(app))

    def test_french(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "demo")
        auth.set_language(db, "demo", "fr")
        db.close()
        app = self.run_page()
        texts = self.texts(app)
        self.assertIn("Bibliothèque de documents", texts)
        self.assertIn("Manquant", texts)


    def approved_dpa(self, doc_type="dpa"):
        db = storage.connect()
        kwargs = {"processor_id": self.proc} if doc_type == "dpa" else {}
        doc_id = storage.add_library_document(db, self.org, "demo", doc_type, "Agreement",
                                              "a.pdf", PDF, **kwargs)
        storage.approve_library_version(db, self.org, doc_id, "demo")
        db.close()

    def test_processor_page_suggests_signed(self):
        self.approved_dpa()
        app = apptest_login.app(APP)
        app.run()
        app.switch_page("modules/processors.py")
        app.run()
        app.selectbox(key=self.key("dp_open")).set_value(self.proc).run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("DOC-001, version 1", " ".join(c.value for c in app.caption))
        app.button(key=self.key(f"dp_dpa_sign_{self.proc}")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.get_processor(db, self.org, self.proc)["contract_status"],
                         "signed")
        db.close()

    def test_security_page_shows_evidence(self):
        self.approved_dpa("breach_procedure")
        app = apptest_login.app(APP)
        app.run()
        app.switch_page("modules/security.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Evidence in the Document library: DOC-001 v1",
                      " ".join(c.value for c in app.caption))


if __name__ == "__main__":
    unittest.main()
