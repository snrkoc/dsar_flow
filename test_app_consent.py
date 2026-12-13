"""Streamlit app tests for the Consent forms page (temporary folder, fresh dsar.db)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import consent_forms as cf  # noqa: E402
import apptest_login  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class ConsentPageTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"
        db = storage.connect()
        self.org = storage.add_organisation(db, "demo", "Asso Jeunes", "association")
        storage.update_organisation(db, self.org, "demo", address="Rue du Lac 3",
                                    postcode="1003", town="Lausanne",
                                    contact_email="info@asso.ch")
        self.act = storage.add_activity(
            db, self.org, "demo", "Holiday camps", "Organise summer camps",
            data_subjects=["minors"], sub_purposes=["Register participants"],
            data_categories=[{"category": "identity", "description": "Name, age",
                              "retention": "1 year"}], sensitive=["health"], consent="yes")
        storage.add_activity(db, self.org, "demo", "Accounting", "Keep the books")
        db.close()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def run_page(self, app=None):
        app = app or apptest_login.app(APP)
        app.run()  # the page has its own url_path: switch after a first run
        app.switch_page("modules/consent_forms.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def key(self, name):
        return f"{name}__{self.org}"

    def texts(self, app):
        return " ".join(m.value for m in app.markdown)

    def test_overview_create_and_approve(self):
        app = self.run_page()
        texts = self.texts(app)
        self.assertIn("0 of 1 ready", texts)
        self.assertIn("Your next steps", texts)
        self.assertTrue(any("sensitive data on the basis of consent" in e.value
                            for e in app.error))
        self.assertTrue(any("Who signs for a child?" in e.label for e in app.expander))
        # the next-step button creates a form from the RoPA and opens it
        app.button(key=self.key(f"cf_go_next_{self.act}")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Forms", app.session_state[self.key("cf_tab")])
        db = storage.connect()
        forms = storage.list_consent_forms(db, self.org)
        self.assertEqual(len(forms), 1)
        form_id = forms[0]["id"]
        self.assertEqual(app.session_state[self.key("cf_pick")], form_id)
        texts = self.texts(app)
        self.assertIn("I expressly agree", texts)
        self.assertIn("parent or legal representative", texts)
        # approval is blocked: withdrawal method and the voluntary question are missing
        self.assertTrue(app.button(key=self.key("cf_approve")).disabled)
        app.radio(key=self.key(f"cf_vol_{form_id}")).set_value("yes")
        app.button(key=f"FormSubmitter:{self.key(f'cf_settings_{form_id}')}-Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertEqual(storage.get_consent_form(db, self.org, form_id)["settings"]["voluntary"],
                         "yes")
        storage.update_activity(db, self.org, self.act, "demo",
                                consent_withdraw="e-mail to info@asso.ch")
        db.close()
        app.run()
        self.assertFalse(app.button(key=self.key("cf_approve")).disabled)
        app.button(key=self.key("cf_approve")).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        form = storage.get_consent_form(db, self.org, form_id)
        self.assertEqual((form["status"], form["version"], form["approved_by"]),
                         (cf.APPROVED, 1, "Demo (Org Admin)"))
        self.assertEqual(storage.consent_overview(db, self.org)[0]["state"], cf.READY)
        db.close()
        self.assertIn("Ready to use", self.texts(app))

    def test_no_consent_activity(self):
        db = storage.connect()
        storage.update_activity(db, self.org, self.act, "demo", consent="no")
        db.close()
        app = self.run_page()
        self.assertTrue(any("No activity in your RoPA is based on consent" in i.value
                            for i in app.info))

    def test_dashboard_shows_consent_area(self):
        app = apptest_login.app(APP)
        app.switch_page("modules/dashboard.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        page = self.texts(app) + " ".join(c.value for c in app.caption) + " ".join(
            link.label for link in app.get("page_link"))  # area cards link by their title
        self.assertIn("Consent forms", page)


if __name__ == "__main__":
    unittest.main()
