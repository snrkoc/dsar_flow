"""Smoke test of the Streamlit app: every page of the top menu loads without an error.

Runs in a temporary working folder, so the test uses a fresh dsar.db and never the demo one.
"""
import os
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parent
APP = str(ROOT / "app.py")
PLACEHOLDERS = {
    "modules/registre.py": "Registre des activités de traitement",
    "modules/policy.py": "Policy",
    "modules/dpia.py": "DPIA",
    "modules/incidents.py": "Incidents",
}


class AppSmokeTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self._auto = os.environ.get("DSAR_AUTO_INBOX")
        os.environ["DSAR_AUTO_INBOX"] = "0"  # no mailbox access during tests

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()
        if self._auto is None:
            os.environ.pop("DSAR_AUTO_INBOX", None)
        else:
            os.environ["DSAR_AUTO_INBOX"] = self._auto

    def run_app(self, page=None):
        app = AppTest.from_file(APP, default_timeout=30)
        if page:
            app.switch_page(page)
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def casebars(self, app):
        return " ".join(m.value for m in app.markdown if 'class="casebar"' in m.value)

    def test_acces_is_default_page(self):
        app = self.run_app()
        self.assertTrue(any("Castrum DPO" in m.value for m in app.markdown))
        self.assertIn("＋ New request", [b.label for b in app.button])
        self.assertIn("Requests", self.casebars(app))

    def test_new_request_form_opens(self):
        app = self.run_app()
        next(b for b in app.button if b.label == "＋ New request").click().run()
        self.assertFalse(app.exception)

    def test_placeholder_pages_load(self):
        for page, title in PLACEHOLDERS.items():
            with self.subTest(page=page):
                self.assertIn(title, self.casebars(self.run_app(page)))

    def test_data_maps_page_runs(self):
        # AppTest resolves this page to the default one; the real server serves it at /data-maps.
        self.run_app("modules/data_maps.py")


if __name__ == "__main__":
    unittest.main()
