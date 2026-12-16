"""AppTest tests of the compliance report dialog on the Dashboard (fresh database per test)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class ReportAppTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self._auto = os.environ.get("DSAR_AUTO_INBOX")
        os.environ["DSAR_AUTO_INBOX"] = "0"
        self.db = storage.connect()
        apptest_login.ensure_user(self.db, "demo")
        self.org = storage.add_organisation(self.db, "demo", "Asso Report", "association")

    def tearDown(self):
        self.db.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()
        if self._auto is None:
            os.environ.pop("DSAR_AUTO_INBOX", None)
        else:
            os.environ["DSAR_AUTO_INBOX"] = self._auto

    def ok(self, app):
        self.assertFalse(app.exception, [e.value for e in app.exception])

    def page(self, user="demo"):
        app = apptest_login.app(APP, user)
        app.switch_page("modules/dashboard.py")
        app.run()
        self.ok(app)
        return app

    def button(self, app, key):
        return next((b for b in app.button if b.key == key), None)

    def click(self, app, key):
        self.button(app, key).click().run()
        self.ok(app)

    def test_draft_then_approve(self):
        app = self.page()
        self.click(app, "dash_pdf")
        self.assertIsNotNone(self.button(app, "rep_draft"))
        self.click(app, "rep_draft")
        self.assertTrue(app.session_state["rep_draft_pdf"][0].startswith(b"%PDF"))
        self.assertTrue(self.button(app, "rep_approve").disabled)  # read and tick first
        next(c for c in app.checkbox if c.key == "rep_agree").check().run()
        self.click(app, "rep_approve")
        self.assertTrue(any("approved and saved" in s.value for s in app.success))
        reports = storage.list_audit_reports(self.db, self.org)
        self.assertEqual(len(reports), 1)
        self.assertTrue(reports[0]["number"].startswith("CR-"))

    def test_viewer_sees_only_approved_reports(self):
        apptest_login.ensure_user(self.db, "vic")
        storage.add_member(self.db, self.org, "vic", "viewer", "demo")
        app = self.page("vic")
        self.click(app, "dash_pdf")
        self.assertIsNone(self.button(app, "rep_draft"))
        self.assertIn("No approved report yet.", " ".join(c.value for c in app.caption))


if __name__ == "__main__":
    unittest.main()
