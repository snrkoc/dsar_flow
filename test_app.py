"""Streamlit app tests: every page of the top menu loads, and the RoPA flow works.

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
    "modules/dashboard.py": "Dashboard",
    "modules/diagnostic.py": "Diagnostic",
    "modules/vendors.py": "Vendors and transfers",
    "modules/information.py": "Information",
    "modules/incidents.py": "Incidents",
    "modules/security.py": "Security",
    "modules/dpia.py": "DPIA",
    "modules/documents.py": "Documents",
}
MENU = ["Dashboard", "Diagnostic", "RoPA", "Vendors and transfers", "Information", "Requests",
        "Incidents", "Security", "DPIA", "Documents"]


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

    def registre(self):
        app = AppTest.from_file(APP, default_timeout=30)
        app.switch_page("modules/ropa.py")
        return app.run()

    def click(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])

    def test_registre_creates_organisation_then_checks_and_records(self):
        app = self.registre()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Record of Processing Activities (RoPA)", self.casebars(app))
        app.text_input(key="new_name").input("Association Exemple")
        app.text_input(key="new_org_actor").input("Adviser Test")
        self.click(app, "Create organisation")
        self.assertEqual(app.selectbox(key="reg_org").format_func(app.selectbox(key="reg_org").value),
                         "Association Exemple")

        # Step 1: 2 part-time staff and 180 volunteers, large-scale health data -> required
        app.text_input(key="reg_actor").input("Adviser Test")
        app.number_input(key="reg_count_part_time").set_value(2)
        app.number_input(key="reg_count_volunteers").set_value(180).run()
        self.assertTrue(any("**182**" in m.value for m in app.markdown))
        app.radio(key="reg_sensitive").set_value("yes").run()
        self.assertEqual(next(s for s in app.selectbox if s.label == "Your decision (Swiss law)").value, "required")
        self.click(app, "Confirm and save")
        self.assertTrue(any("Check saved: record required (" in m.value for m in app.success))
        self.assertTrue(any("Last confirmed check" in c.value for c in app.caption))
        self.assertEqual(app.metric[0].value, "Record required")

        # Step 2: a first processing activity gets REF-001
        app.text_input(key="reg_actor").input("Adviser Test").run()
        form_inputs = [t for t in app.text_input if t.label == "Name of the activity"]
        form_inputs[0].input("Member management")
        next(t for t in app.text_input if t.label.startswith("Main purpose")).input(
            "Manage memberships and fees")
        self.click(app, "Save activity")
        self.assertIn("REF-001", app.dataframe[0].value["Ref"].tolist())
        self.assertTrue(any("Activity saved as REF-001" in m.value for m in app.success))
        self.click(app, "Save activity")  # saved again without changes
        self.assertTrue(any("Nothing changed" in m.value for m in app.success))

    def test_registre_save_without_name_says_not_saved(self):
        app = self.start_org()
        app.text_input(key="reg_actor").input("").run()
        self.click(app, "Confirm and save")
        self.assertTrue(any("Not saved: Enter your name first" in e.value for e in app.error))

    def test_registre_example_and_exports(self):
        app = self.registre()
        app.text_input(key="new_name").input("Exemple SA")
        app.selectbox(key="new_form").set_value("sa")
        app.text_input(key="new_org_actor").input("Adviser Test")
        self.click(app, "Create organisation")
        self.assertTrue(any("Companies and other private-law bodies" in m.value
                            for m in app.markdown))  # company wording
        app.text_input(key="reg_actor").input("Adviser Test").run()
        self.click(app, "Add an example")
        self.assertIn("Customer management (example)", app.dataframe[0].value["Activity"].tolist())
        labels = [b.label for b in app.get("download_button")]
        self.assertIn("Export Excel", labels)
        self.assertIn("Export PDF", labels)

    def start_org(self, legal_form="association"):
        app = self.registre()
        app.text_input(key="new_name").input("Association Exemple")
        app.selectbox(key="new_form").set_value(legal_form)
        app.text_input(key="new_org_actor").input("Adviser Test")
        self.click(app, "Create organisation")
        app.text_input(key="reg_actor").input("Adviser Test").run()
        return app

    def test_registre_draft_from_description_without_model(self):
        import registre_ai

        def unavailable(*args, **kwargs):
            raise registre_ai.AIUnavailable("Local model not available (ConnectionError)")
        original = registre_ai.suggest_activities
        registre_ai.suggest_activities = unavailable
        try:
            app = self.start_org()
            app.text_area(key="reg_draft_text").input(
                "Aide sociale aux migrants à Lausanne, 40 bénévoles, dons et newsletter.")
            self.click(app, "Suggest activities")
            self.assertTrue(any("keyword rules only" in w.value for w in app.warning))
            ticked = [c.label for c in app.checkbox if c.key.startswith("reg_draft_") and c.value]
            self.assertEqual(sorted(ticked), ["Beneficiary support", "Donor management",
                                              "Newsletter", "Volunteer management"])
            self.click(app, "Add selected as draft entries")
            self.assertEqual(app.dataframe[0].value["Ref"].tolist(),
                             ["REF-001", "REF-002", "REF-003", "REF-004"])
            box = next(c for c in app.checkbox if c.label == "Volunteer management")
            self.assertTrue(box.disabled)  # already in the register
        finally:
            registre_ai.suggest_activities = original

    def test_registre_draft_uses_model_suggestions(self):
        import registre_ai
        original = registre_ai.suggest_activities
        registre_ai.suggest_activities = lambda text, form: ["staff", "accounting"]
        try:
            app = self.start_org("sarl")
            app.text_area(key="reg_draft_text").input("Une petite entreprise.")
            self.click(app, "Suggest activities")
            ticked = [c.label for c in app.checkbox if c.key.startswith("reg_draft_") and c.value]
            self.assertEqual(sorted(ticked), ["Accounting", "Staff management"])
            self.assertTrue(any("Suggested by AI" in c.value for c in app.caption))
        finally:
            registre_ai.suggest_activities = original

    def test_registre_sensitive_flag_feeds_obligation(self):
        app = self.start_org()
        next(t for t in app.text_input if t.label == "Name of the activity").input("Camp d'été")
        next(t for t in app.text_input if t.label.startswith("Main purpose")).input(
            "Organiser le camp et recueillir les certificats médicaux")
        self.click(app, "Save activity")
        self.assertEqual(app.dataframe[0].value["Sensitive"].tolist(), ["to check"])
        self.assertTrue(any("probably contains sensitive data" in w.value for w in app.warning))
        self.assertTrue(any("not yet reviewed in REF-001" in w.value for w in app.warning))
        self.click(app, "Mark as sensitive")
        self.assertEqual(app.dataframe[0].value["Sensitive"].tolist(), ["yes"])
        hint = next(m for m in app.multiselect if m.key.startswith("reg_hint_cat"))
        self.assertEqual(hint.value, ["health"])
        self.assertTrue(any("Entries with sensitive data" in m.value for m in app.markdown))

    def test_registre_shows_error_without_name(self):
        app = self.registre()
        app.text_input(key="new_name").input("Association Exemple")
        self.click(app, "Create organisation")
        self.assertTrue(app.error)

    def test_registre_postcode_picker_uses_official_list(self):
        import localities
        rows = (("1003", "Lausanne", "VD"), ("1700", "Fribourg", "FR"))
        original = localities.load
        localities.load = lambda path=None: rows
        try:
            app = self.registre()
            picker = app.selectbox(key="new_place")
            self.assertEqual(picker.options, ["1003 Lausanne (VD)", "1700 Fribourg (FR)"])
            app.text_input(key="new_name").input("Association Exemple")
            app.text_input(key="new_org_actor").input("Adviser Test")
            picker.set_value(rows[1])
            self.click(app, "Create organisation")
            app.tabs  # page now shows the organisation
            self.assertEqual(app.selectbox(key="edit_place").value, rows[1])
        finally:
            localities.load = original

    def test_top_bar_has_brand_and_ten_modules(self):
        app = self.run_app()
        self.assertTrue(any('class="brand">Castrum DPO' in m.value for m in app.markdown))
        links = [link.label for link in app.get("page_link")]
        self.assertEqual(links, [name for name in MENU if name != "Requests"])  # current page
        self.assertTrue(any('class="current">Requests' in m.value for m in app.markdown))
        self.assertFalse(any("Entreprise Fictive SA" in m.value for m in app.markdown))


if __name__ == "__main__":
    unittest.main()
