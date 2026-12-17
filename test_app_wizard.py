"""AppTest tests of the setup wizard and the dashboard pages (fresh database per test)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import storage  # noqa: E402
from test_sector_templates import template_answers  # noqa: E402
from test_wizard import complete  # noqa: E402

APP = str(Path(__file__).parent / "app.py")


class WizardAppTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self._auto = os.environ.get("DSAR_AUTO_INBOX")
        os.environ["DSAR_AUTO_INBOX"] = "0"
        self.db = storage.connect()
        self.org = storage.add_organisation(self.db, "demo", "Asso Wizard", "association")

    def tearDown(self):
        self.db.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()
        if self._auto is None:
            os.environ.pop("DSAR_AUTO_INBOX", None)
        else:
            os.environ["DSAR_AUTO_INBOX"] = self._auto

    def run_page(self, page):
        app = apptest_login.app(APP)
        app.switch_page(page)
        app.run()
        self.ok(app)
        return app

    def ok(self, app):
        self.assertFalse(app.exception, [e.value for e in app.exception])

    def click(self, app, key):
        next(b for b in app.button if b.key == key).click().run()
        self.ok(app)

    def text(self, app):
        return " ".join(m.value for m in app.markdown)

    def test_start_then_answer_step_one_and_resume(self):
        app = self.run_page("modules/wizard.py")
        self.assertIn("about one hour", self.text(app))
        self.click(app, "wiz_start")
        self.assertIn("Step 1 of 9", app.get("progress")[0].proto.text)
        self.click(app, "wiz_next")  # nothing answered yet
        self.assertTrue(any("Please answer" in w.value for w in app.warning))
        next(r for r in app.radio if r.key == "wiz_q_public_task").set_value("no")
        next(s for s in app.selectbox if s.key == "wiz_q_sector").set_value("youth")
        next(s for s in app.selectbox if s.key == "wiz_q_canton").set_value("GE")
        app.run()
        self.ok(app)
        self.assertTrue(any(r.key == "wiz_q_public_funding" for r in app.radio))  # Geneva only
        self.click(app, "wiz_next")
        self.assertTrue(any("Please answer" in w.value for w in app.warning))
        next(r for r in app.radio if r.key == "wiz_q_public_funding").set_value("no")
        app.run()
        self.click(app, "wiz_next")
        self.assertIn("Step 2 of 9", app.get("progress")[0].proto.text)
        saved = storage.get_wizard(self.db, self.org)
        self.assertEqual(saved["step"], 2)
        self.assertEqual(saved["answers"]["sector"], "youth")
        self.assertEqual(saved["answers"]["legal_form"], "association")  # from the organisation
        self.assertEqual(saved["answers"]["use_template"], "yes")  # template offered by default
        # a new visit resumes at the saved step
        again = self.run_page("modules/wizard.py")
        self.assertIn("Step 2 of 9", again.get("progress")[0].proto.text)

    def test_suggested_answer_is_preselected(self):
        storage.save_wizard(self.db, self.org, "demo",
                            {"legal_form": "association", "sector": "religious",
                             "public_task": "no", "headcount": {"volunteers": 3},
                             "group_members": "yes"}, 4)
        app = self.run_page("modules/wizard.py")
        self.assertEqual(next(r for r in app.radio if r.key == "wiz_q_sens_beliefs").value,
                         "yes")

    def test_template_drafts_reviewed_on_the_dashboard(self):
        import wizard_apply
        storage.save_wizard(self.db, self.org, "demo", template_answers(), 9)
        app = self.run_page("modules/wizard.py")
        self.assertIn("Swiss association template: suggested legal bases", self.text(app))
        wizard_apply.apply(self.db, self.org, "demo", template_answers())
        app = self.run_page("modules/dashboard.py")
        page = self.text(app)
        self.assertIn("Review the template drafts", page)
        self.assertIn("Board and general assembly", page)
        first = storage.list_template_items(self.db, self.org)[0]
        self.click(app, f"tpl_drop_{first['id']}")
        activity = storage.get_activity(self.db, self.org, first["record_id"])
        self.assertEqual(activity["status"], "retired")
        second = storage.list_template_items(self.db, self.org)[1]
        self.click(app, f"tpl_keep_{second['id']}")
        statuses = [i["status"] for i in storage.list_template_items(self.db, self.org)][:2]
        self.assertEqual(statuses, ["dismissed", "kept"])

    def test_check_confirm_and_create_drafts(self):
        storage.save_wizard(self.db, self.org, "demo", complete(eu_target="unsure"), 9)
        app = self.run_page("modules/wizard.py")
        page = self.text(app)
        self.assertIn("Record of processing activities (FADP)", page)
        self.assertIn("OPDo art. 24", page)
        self.assertIn("To check with your DPO", page)
        self.assertIn("GDPR: To check", page)  # law badges
        self.assertIn("I don't know", page)
        self.assertTrue(next(b for b in app.button if b.key == "wiz_create").disabled)
        self.click(app, "wiz_ask_eu_rep")  # a result to check, sent to the DPO by a click
        self.assertEqual(len(storage.list_support_messages(self.db, self.org)), 1)
        self.assertIn("Sent to your DPO", self.text(app))
        self.click(app, "wiz_send_0")  # an "I don't know" answer, sent the same way
        self.assertEqual(len(storage.list_support_messages(self.db, self.org)), 2)
        self.assertIn("Open Privacy notices", [link.label for link in app.get("page_link")])
        next(c for c in app.checkbox if c.key == "wiz_agree").check().run()
        self.click(app, "wiz_create")
        self.assertTrue(any("Done: 6 draft activity(ies)" in s.value for s in app.success))
        self.assertEqual(len(storage.list_activities(self.db, self.org)), 6)
        self.assertEqual(storage.get_wizard(self.db, self.org)["status"], "confirmed")

    def test_dashboard_shows_the_next_step(self):
        app = self.run_page("modules/dashboard.py")
        self.assertIn("Answer the setup wizard", self.text(app))
        storage.save_wizard(self.db, self.org, "demo", complete(), 9)
        import wizard_apply
        wizard_apply.apply(self.db, self.org, "demo", complete())
        app = self.run_page("modules/dashboard.py")
        page = self.text(app)
        self.assertIn("Beneficiary support", page)
        self.assertIn("Where you stand", page)
        self.assertIn("% in order", page)  # progress ring
        self.assertIn("Your first steps", page)  # onboarding checklist, not complete yet
        self.assertIn("Review your record (RoPA)", page)
        self.assertNotIn("casebar\">Urgent<", page)
        self.assertFalse(next(b for b in app.button if b.key == "dash_pdf").disabled)

    def test_dashboard_shows_urgent_deadlines(self):
        from datetime import date, timedelta
        storage.add_case(self.db, "Jean Test", date.today() - timedelta(days=27), "GDPR",
                         org_id=self.org)
        page = self.text(self.run_page("modules/dashboard.py"))
        self.assertIn("casebar\">Urgent<", page)
        self.assertIn("Request from Jean Test", page)

    def test_home_offers_the_wizard_until_confirmed(self):
        app = apptest_login.app(APP)
        app.run()
        self.ok(app)
        self.assertIn("Your first steps", self.text(app))  # the onboarding checklist
        self.assertIn("Enter your organisation's details", self.text(app))


if __name__ == "__main__":
    unittest.main()
