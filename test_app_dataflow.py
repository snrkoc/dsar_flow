"""Streamlit app tests for the Data flow map page (temporary folder, fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")
PAGE = "modules/data_flow.py"


class DataFlowPageTest(unittest.TestCase):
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

    def key(self, name):
        return f"{name}__{self.org}"

    def fill(self):
        """Two activities, one with sensitive data, and a processor in the United States
        without a safeguard."""
        db = storage.connect()
        support = storage.add_activity(
            db, self.org, "demo", "Social support", "Support people in need",
            data_subjects=["beneficiaries"], sensitive=["health"],
            data_categories=[{"category": "identity", "description": "Name",
                              "retention": ""}],
            recipients=[{"type": "processors", "detail": "Bexio"}])
        news = storage.add_activity(
            db, self.org, "demo", "Newsletter", "Send the newsletter",
            data_subjects=["subscribers"],
            data_categories=[{"category": "identity", "description": "E-mail",
                              "retention": "Until unsubscription"}])
        storage.add_processor(db, self.org, "demo", "Mailchimp", service_type="newsletter",
                              hosting_country="India", activity_ids=[news],
                              data_categories=["identity"])
        db.close()
        return support, news

    def run_page(self, app=None):
        app = apptest_login.app(APP) if app is None else app
        app.run()
        app.switch_page(PAGE)
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def texts(self, app):
        return " ".join(m.value for m in app.markdown) + " ".join(c.value for c in app.caption)

    def test_empty_organisation_points_to_the_ropa(self):
        app = self.run_page()
        self.assertIn("Nothing to draw yet", " ".join(i.value for i in app.info))

    def test_map_counts_fixes_and_details(self):
        self.fill()
        app = self.run_page()
        text = self.texts(app)
        self.assertIn("flow(s) abroad without a safeguard", text)
        self.assertIn("Mailchimp (India): no safeguard recorded", text)
        self.assertIn("is named as a recipient in REF-001 but is not in your processor list", text)
        self.assertIn("no retention period", text)
        selected = app.selectbox(key=self.key("dfm_selected"))
        self.assertEqual(selected.value, "processor:1")  # the most urgent item first
        selected.set_value("activity:1").run()
        self.assertIn("Social support", self.texts(app))

    def test_filters(self):
        self.fill()
        app = self.run_page()
        app.toggle(key=self.key("dfm_abroad")).set_value(True).run()
        options = app.selectbox(key=self.key("dfm_selected")).options
        self.assertTrue(any("Mailchimp" in o for o in options))
        self.assertFalse(any("Social support" in o for o in options))
        app.toggle(key=self.key("dfm_abroad")).set_value(False).run()
        app.toggle(key=self.key("dfm_sensitive")).set_value(True).run()
        options = app.selectbox(key=self.key("dfm_selected")).options
        self.assertTrue(any("Social support" in o for o in options))
        self.assertFalse(any("Newsletter" in o for o in options))

    def test_open_record_from_the_details(self):
        self.fill()
        app = self.run_page()
        app.button(key=self.key("dfm_open")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertEqual(app.session_state[self.key("dp_open")], 1)

    def test_french(self):
        self.fill()
        app = apptest_login.app(APP)
        app.session_state["lang"] = "fr"
        app = self.run_page(app)
        self.assertIn("Carte des flux", self.texts(app))


if __name__ == "__main__":
    unittest.main()
