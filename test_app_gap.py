"""Streamlit app tests for the Gap analysis page (temporary folder, fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import auth  # noqa: E402
import gap_catalogue as gc  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class GapPageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        self.org = storage.add_organisation(db, "demo", "Asso Lac", "association")
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_page(self, app=None):
        app = apptest_login.app(APP) if app is None else app
        app.run()
        app.switch_page("modules/gap_analysis.py")
        app.run()
        self.ok(app)
        return app

    def ok(self, app):
        self.assertFalse(app.exception, [e.value for e in app.exception])

    def key(self, name):
        return f"{name}__{self.org}"

    def texts(self, app):
        return " ".join(m.value for m in app.markdown if not m.value.startswith("<style>")) + " ".join(c.value for c in app.caption)

    def answer_all(self, answer=gc.YES):
        db = storage.connect()
        check = storage.gap_draft(db, self.org) or storage.get_gap_check(
            db, self.org, storage.start_gap_check(db, self.org, "demo"))
        for item in gc.QUESTIONS:
            storage.save_gap_answer(db, self.org, check["id"], "demo", item.key, answer)
        db.close()
        return check

    def test_start_answer_and_autosave(self):
        app = self.run_page()
        self.assertIn("Your first gap analysis", self.texts(app))
        app.button(key="gap_start").click().run()
        self.ok(app)
        self.assertIn("Already known from your tool", self.texts(app))
        self.assertIn("Governance and staff", self.texts(app))
        control = app.get("button_group")
        self.assertTrue(control)
        app.button_group(key=self.key("gap_a_gov_responsible")).set_value(gc.NO).run()
        self.ok(app)
        db = storage.connect()
        draft = storage.gap_draft(db, self.org)
        db.close()
        self.assertEqual(draft["answers"]["gov_responsible"]["answer"], gc.NO)
        app.button(key="gap_next").click().run()
        self.ok(app)
        self.assertIn("Records and retention", self.texts(app))

    def test_results_and_approval(self):
        self.answer_all(gc.UNSURE)
        db = storage.connect()
        apptest_login.ensure_user(db, "ada")  # an Org Admin, not DPO staff: may ask the DPO
        storage.add_member(db, self.org, "ada", "admin", "demo")
        db.close()
        app = self.run_page(apptest_login.app(APP, "ada"))
        texts = self.texts(app)
        self.assertIn("not approved yet", texts)
        self.assertIn("Action plan", texts)
        ask = app.button(key=self.key("gap_ask_gov_responsible"))
        ask.click().run()
        self.ok(app)
        self.assertIn("Sent to your DPO", self.texts(app))
        app.checkbox(key=self.key("gap_confirm")).check().run()
        app.button(key="gap_approve_btn").click().run()
        self.ok(app)
        self.assertIn("approved", self.texts(app))
        db = storage.connect()
        self.assertEqual(len(storage.list_gap_checks(db, self.org)), 1)
        self.assertIsNone(storage.gap_draft(db, self.org))
        db.close()
        self.assertIn("Start a new check", [b.label for b in app.button])
        labels = [d.proto.label for d in app.get("download_button")]
        self.assertIn("Report (PDF)", labels)
        self.assertIn("Report (Word)", labels)

    def test_discard_draft(self):
        self.answer_all()
        app = self.run_page()
        app.button(key="gap_discard").click().run()
        app.button(key="gap_discard_yes").click().run()
        self.ok(app)
        db = storage.connect()
        self.assertIsNone(storage.gap_draft(db, self.org))
        db.close()

    def test_viewer_reads_only(self):
        self.answer_all()
        db = storage.connect()
        apptest_login.ensure_user(db, "vic")
        storage.add_member(db, self.org, "vic", "viewer", "demo")
        db.close()
        app = self.run_page(apptest_login.app(APP, "vic"))
        keys = [b.key for b in app.button]
        self.assertIn("Action plan", self.texts(app))
        for key in ("gap_continue", "gap_discard", "gap_approve_btn", "gap_start"):
            self.assertNotIn(key, keys)

    def test_french(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "demo")
        auth.set_language(db, "demo", "fr")
        db.close()
        self.answer_all(gc.NO)
        app = self.run_page()
        texts = self.texts(app)
        self.assertIn("Analyse des écarts", texts)
        self.assertIn("Plan d'action", texts)


if __name__ == "__main__":
    unittest.main()
