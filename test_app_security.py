"""Streamlit app tests for the Security page (runs in a temporary folder with a fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class SecurityPageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        self.org = storage.add_organisation(db, "demo", "Asso Secure", "association")
        self.activity = storage.add_activity(
            db, self.org, "demo", "Counselling", "Advise people", data_subjects=["beneficiaries"],
            sensitive=["health"], security=["access_control", "encryption"],
            security_note="Locked cupboard")
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_page(self):
        app = AppTest.from_file(APP, default_timeout=30)
        app.switch_page("modules/security.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def test_first_visit_imports_ropa_and_shows_warnings(self):
        app = self.run_page()
        db = storage.connect()
        answers = storage.security_answers(db, self.org)
        self.assertEqual(answers["B3"]["imported"], 1)
        self.assertEqual(len(storage.list_security_custom(db, self.org)), 1)
        db.close()
        texts = " ".join(e.value for e in app.error) + " ".join(w.value for w in app.warning)
        self.assertIn("Counselling", texts)
        self.assertIn("taken over from your RoPA", texts)
        self.assertTrue(any(b.key and b.key.startswith("sec_edit_list_A1__") for b in app.button))
        # a second visit imports nothing more
        self.run_page()
        db = storage.connect()
        self.assertEqual(len(storage.list_security_custom(db, self.org)), 1)
        db.close()

    def test_edit_dialog_saves_answer(self):
        app = self.run_page()
        next(b for b in app.button if b.key.startswith("sec_edit_list_A4__")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        next(t for t in app.text_input if t.label == "Who is responsible?").input("Ana")
        control = next(c for c in app.button_group if c.label == "Answer")
        control.set_value("yes")
        next(b for b in app.button if b.label == "Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        answer = storage.security_answers(db, self.org)["A4"]
        db.close()
        self.assertEqual((answer["answer"], answer["owner"]), ("yes", "Ana"))

    def test_custom_measure_and_needs_tab(self):
        app = self.run_page()
        next(t for t in app.text_input if t.label == "Measure").input("Alarm system")
        next(b for b in app.button if b.label == "Add").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        titles = [c["title"] for c in storage.list_security_custom(db, self.org)]
        db.close()
        self.assertIn("Alarm system", titles)
        self.assertTrue(app.dataframe)  # protection needs table

    def open_page(self, page, **state):
        app = AppTest.from_file(APP, default_timeout=30)
        app.switch_page(page)
        for key, value in state.items():
            app.session_state[key] = value
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def test_ropa_shows_security_read_only_and_exports(self):
        db = storage.connect()
        storage.save_security_answer(db, self.org, "demo", "B3", answer="yes", owner="Ana",
                                     activity_ids=[self.activity])
        db.close()
        app = self.open_page("modules/ropa.py", org=self.org, reg_activity_next=self.activity)
        text = " ".join(m.value for m in app.markdown)
        self.assertIn("Are laptops and phones encrypted", text)
        self.assertIn("Protection need: **High**", text)
        self.assertFalse([m for m in app.multiselect if m.label == "Measures"])
        self.assertTrue([b for b in app.button if b.label == "Open Security"])
        next(b for b in app.button if b.label == "Save activity").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.get_activity(db, self.org, self.activity)["security"],
                         ["access_control", "encryption"])  # old values kept, not edited
        db.close()

    def test_incident_shows_encryption_hint_and_readiness(self):
        db = storage.connect()
        storage.save_security_answer(db, self.org, "demo", "B3", answer="yes", owner="Ana")
        incident = storage.add_incident(db, self.org, "demo", "Lost laptop",
                                        "2026-12-12T09:00")
        db.close()
        app = self.open_page("modules/incidents.py", org=self.org, inc_open_next=incident)
        captions = " ".join(c.value for c in app.caption)
        self.assertIn("laptops and phones are encrypted: yes", captions)
        self.assertTrue(any("Breach readiness" in i.value for i in app.info))

    def test_privacy_notice_reads_security(self):
        db = storage.connect()
        storage.save_security_answer(db, self.org, "demo", "D1", answer="yes", owner="Ana")
        db.close()
        app = AppTest.from_file(APP, default_timeout=30).run()  # register the pages first
        app.session_state["org"] = self.org
        app.switch_page("modules/privacy_notices.py")  # the URL differs from the file name
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        page = " ".join(m.value for m in app.markdown)
        self.assertIn("backups", page)


if __name__ == "__main__":
    unittest.main()
