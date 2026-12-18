"""Tests for tools/demo_data.py: synthetic demo data in every module of one organisation."""
import os
import tempfile
import unittest
from pathlib import Path

import apptest_login
import storage
from tools import demo_data

APP = str(Path(__file__).parent / "app.py")
PAGES = ("home", "dashboard", "data_flow", "wizard", "gap_analysis", "ropa", "processors",
         "dpia", "privacy_notices", "consent_forms", "documents", "requests", "incidents",
         "security")


class DemoDataTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self._auto = os.environ.get("DSAR_AUTO_INBOX")
        os.environ["DSAR_AUTO_INBOX"] = "0"
        self.db = storage.connect()
        apptest_login.ensure_user(self.db, "demo")
        self.org = storage.add_organisation(self.db, "demo", "Demo Association", "association")

    def tearDown(self):
        self.db.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()
        if self._auto is None:
            os.environ.pop("DSAR_AUTO_INBOX", None)
        else:
            os.environ["DSAR_AUTO_INBOX"] = self._auto

    def count(self, table: str) -> int:
        return self.db.execute(f"SELECT COUNT(*) FROM {table} WHERE org_id = ?",
                               (self.org,)).fetchone()[0]

    def test_fill_adds_data_to_every_module_once(self):
        created = demo_data.fill(self.db, self.org, "demo")
        self.assertGreaterEqual(len(created["activities"]), 8)
        self.assertIn("Mailchimp", created["processors"])
        statuses = sorted(c["status"] for c in storage.list_cases(self.db, self.org))
        self.assertEqual(statuses, ["approved", "closed", "in_review", "new"])
        self.assertEqual(sorted(i["status"] for i in storage.list_incidents(self.db, self.org)),
                         ["closed", "open"])
        for table in ("dpias", "consent_forms", "library_documents", "gap_checks",
                      "security_answers", "support_messages", "incident_reports",
                      "training_sessions"):
            with self.subTest(table=table):
                self.assertGreater(self.count(table), 0)
        org = storage.get_organisation(self.db, self.org)
        self.assertEqual((org["town"], org["canton"]), ("Lausanne", "VD"))
        with self.assertRaisesRegex(ValueError, "already"):
            demo_data.fill(self.db, self.org, "demo")

    def test_actor_must_be_admin_or_editor(self):
        self.assertEqual(demo_data.find_actor(self.db, self.org), "demo")
        self.assertEqual(demo_data.find_actor(self.db, self.org, "demo@example.ch"), "demo")
        with self.assertRaises(ValueError):
            demo_data.find_actor(self.db, self.org, "nobody@example.ch")
        with self.assertRaises(ValueError):
            demo_data.find_org(self.db, "No such club")

    def test_main_backs_up_and_restores_on_failure(self):
        demo_data.fill(self.db, self.org, "demo")
        before = self.count("cases")
        self.assertEqual(demo_data.main(["--db", "dsar.db"]), 1)  # second run refused
        self.assertEqual(self.count("cases"), before)
        backups = list(Path("demo_backup").glob("*/dsar.db"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(demo_data.main(["--db", "missing.db"]), 1)

    def test_main_fills_the_named_organisation(self):
        self.assertEqual(demo_data.main(["--db", "dsar.db", "--org", "demo association"]), 0)
        self.assertEqual(self.count("cases"), 4)

    def test_every_page_opens_with_the_demo_data(self):
        demo_data.fill(self.db, self.org, "demo")
        for page in PAGES:
            with self.subTest(page=page):
                app = apptest_login.app(APP)
                app.switch_page(f"modules/{page}.py")
                app.run()
                self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])


if __name__ == "__main__":
    unittest.main()
