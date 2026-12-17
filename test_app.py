"""Streamlit app tests: every page of the top menu loads, and the RoPA flow works.

Runs in a temporary working folder, so the test uses a fresh dsar.db and never the demo one.
"""
import os
import tempfile
import sys
import unittest
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import apptest_login  # noqa: E402
import auth  # noqa: E402
import storage  # noqa: E402
import support  # noqa: E402

ROOT = Path(__file__).parent
APP = str(ROOT / "app.py")
PLACEHOLDERS = {
    "modules/dpia.py": "DPIA",
    "modules/documents.py": "Document library",
}
MENU = ["Dashboard", "Setup wizard", "RoPA", "Processors and transfers", "DPIA", "Privacy notices",
        "Consent forms", "Document library", "Requests", "Incidents", "Security"]  # home cards
SECTIONS = ["Overview", "Records", "Documents", "Requests and incidents", "Security"]


def widget(elements, name):
    """RoPA widgets are keyed per organisation: <name>__<organisation id>."""
    return next(e for e in elements if str(e.key).startswith(name + "__"))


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
        app = apptest_login.app(APP)
        if page:
            app.switch_page(page)
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def casebars(self, app):
        return " ".join(m.value for m in app.markdown if 'class="casebar"' in m.value)

    def test_requests_without_organisation_asks_to_create_one(self):
        app = self.run_app("modules/requests.py")
        self.assertIn("Get started", self.casebars(app))
        self.assertFalse([b for b in app.button if b.key and b.key.startswith("switch_org_")])

    def test_home_says_ai_assisted_and_starts_with_the_organisation(self):
        app = self.run_app()
        self.assertTrue(any("AI-assisted" in m.value for m in app.markdown))
        self.assertIn("Get started", self.casebars(app))
        self.create_org(app, "First Client")
        self.assertNotIn("Get started", self.casebars(app))
        self.assertEqual(self.active_org(app),
                         "First Client")

    def test_requests_show_only_cases_of_the_chosen_organisation(self):
        db = storage.connect()
        demo = storage.demo_org_id(db)
        other = storage.add_organisation(db, "Adviser Test", "Other Client", "association")
        storage.add_case(db, "Demo Person", date.today(), "nLPD")             # demo by default
        storage.add_case(db, "Client Person", date.today(), "GDPR", org_id=other)
        db.close()
        app = self.run_app("modules/requests.py")  # first organisation by name: Entreprise Fictive SA (demo)
        self.assertEqual(app.session_state["org"], demo)
        shown = app.dataframe[0].value.to_string()
        self.assertIn("Demo Person", shown)
        self.assertNotIn("Client Person", shown)

    def test_other_user_does_not_see_demo_data(self):
        db = storage.connect()
        storage.add_case(db, "Demo Person", date.today(), "nLPD")  # demo organisation
        db.close()
        app = self.run_app("modules/requests.py")
        self.assertTrue(any("Demo Person" in str(d.value) for d in app.dataframe))
        # Another person, member of nothing: no data, no modules, asked to wait for an invitation
        app = apptest_login.app(APP, "ana")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Get started", self.casebars(app))
        self.assertTrue(any("invite you" in m.value for m in app.markdown))
        self.assertFalse(any("Demo Person" in str(d.value) for d in app.dataframe))
        self.assertEqual([m.value for m in app.markdown if 'class="current"' in m.value], [])
        self.assertFalse([b for b in app.button if (b.key or "").startswith("switch_org_")])

    def test_home_is_default_page_with_a_card_per_module(self):
        app = self.run_app()
        self.assertIn("Welcome to Castrum DPO", self.casebars(app))
        cards = [link.label for link in app.get("page_link")][-len(MENU):]
        self.assertEqual(cards, MENU)

    def test_requests_page(self):
        storage.demo_org_id(storage.connect())
        app = self.run_app("modules/requests.py")
        self.assertIn("＋ New request", [b.label for b in app.button])
        self.assertIn("Requests", self.casebars(app))

    def test_new_request_form_opens(self):
        storage.demo_org_id(storage.connect())
        app = self.run_app("modules/requests.py")
        next(b for b in app.button if b.label == "＋ New request").click().run()
        self.assertFalse(app.exception)
        law = next(box for box in app.selectbox if box.label == "Applicable law")
        self.assertEqual(law.options, ["FADP", "GDPR", "FADP and GDPR"])

    def test_placeholder_pages_load(self):
        for page, title in PLACEHOLDERS.items():
            with self.subTest(page=page):
                self.assertIn(title, self.casebars(self.run_app(page)))

    def registre(self):
        app = apptest_login.app(APP)
        app.switch_page("modules/ropa.py")
        return app.run()

    def test_ask_your_dpo_on_every_page_and_message_reaches_the_dpo_inbox(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "demo")
        apptest_login.ensure_user(db, "ana")  # a client's Org Admin, not DPO staff
        org = storage.add_organisation(db, "demo", "Club Vaud", "association", owner="ana")
        db.close()
        for page in (None, "modules/ropa.py", "modules/incidents.py", "modules/dpia.py"):
            app = apptest_login.app(APP, "ana")
            if page:
                app.switch_page(page)
            app = app.run()
            self.assertTrue([b for b in app.button if b.key == "dpo_help_open"], page)
        app = apptest_login.app(APP, "ana").run()
        self.click(app, "Ask your DPO")
        self.assertTrue(any(support.PRIVACY_NOTE == w.value for w in app.warning))
        self.assertEqual([t.label for t in app.tabs][:3], [":material/chat: Message",
                         ":material/mail: E-mail", ":material/call: Phone"])
        box = next(t for t in app.text_area if t.label == "Your question")
        box.input("Her AVS number is 756.1234.5678.97, may we keep it?")
        self.click(app, "Send")
        self.assertTrue(any("an AVS number" in w.value for w in app.warning))
        db = storage.connect()
        self.assertEqual(storage.list_support_messages(db, org), [])  # not sent yet
        self.click(app, "Send")  # second press sends it as it is
        self.assertEqual([m["author"] for m in storage.list_support_messages(db, org)], ["ana"])
        next(t for t in app.text_area if t.label == "Your question").input("Do we need a RoPA?")
        self.click(app, "Send")
        self.assertEqual(len(storage.list_support_messages(db, org)), 2)
        db.close()

        db = storage.connect()
        apptest_login.ensure_user(db, "dpo")
        storage.add_member(db, org, "dpo", "editor", "ana")  # Castrum DPO linked to the client
        db.close()
        app = apptest_login.app(APP, "dpo")
        app.run()
        self.assertFalse([b for b in app.button if b.key == "dpo_help_open"])
        app.switch_page("modules/dpo_inbox.py").run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("DPO inbox", self.casebars(app))
        next(t for t in app.text_area if t.label == "Your answer").input(
            "Yes: FADP art. 12 para. 1.")
        self.click(app, "Send")
        db = storage.connect()
        messages = storage.list_support_messages(db, org)
        self.assertEqual([(m["author"], m["from_dpo"]) for m in messages][-1], ("dpo", 1))
        self.assertTrue(all(m["seen_at"] for m in messages if not m["from_dpo"]))
        self.assertEqual(storage.unseen_support_count(db, org, by_dpo=False), 1)
        db.close()

    def test_dpo_inbox_is_closed_to_clients(self):
        app = self.run_app("modules/dpo_inbox.py")
        self.assertFalse(any(t.label == "Your answer" for t in app.text_area))

    def active_org(self, app):
        db = storage.connect()
        name = storage.get_organisation(db, app.session_state["org"])["name"]
        db.close()
        return name

    def create_org(self, app, name, legal_form="association"):
        """New organisation: the Get started form, or the user menu once one exists."""
        if not any(t.label == "Name of the organisation" for t in app.text_input):
            self.click(app, "New organisation")
        next(t for t in app.text_input if t.label == "Name of the organisation").input(name)
        next(b for b in app.selectbox if b.label == "Legal form" and b.key is None).set_value(
            legal_form)
        next(b for b in app.button if b.label == "Create").click().run()

    def click(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])

    def test_user_menu_members_and_delete(self):
        app = self.run_app()
        self.create_org(app, "Menu Client")
        self.click(app, "Members")
        self.assertIn("Members", self.casebars(app))
        next(t for t in app.text_input if t.label == "E-mail").input("ben@example.ch")
        next(b for b in app.button if b.label == "Send the invitation").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        menu = next(o["id"] for o in storage.list_organisations(db, owner="demo")
                    if o["name"] == "Menu Client")
        [invite] = auth.pending_invitations(db, menu)
        self.assertEqual((invite["email"], invite["role"]), ("ben@example.ch", "editor"))
        db.close()
        self.click(app, "Delete organisation")
        next(t for t in app.text_input if t.label.startswith("Type")).input("Menu Client")
        next(t for t in app.text_input if t.label == "Your password").input(
            apptest_login.PASSWORD)
        next(b for b in app.button if b.label == "Delete organisation"
             and b.key != "menu_org_delete").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual([o["name"] for o in storage.list_organisations(db, owner="demo")], [])
        db.close()
        self.assertIn("Get started", self.casebars(app))

    def test_new_organisation_from_top_bar_starts_empty(self):
        app = self.registre()
        self.create_org(app, "First Client")
        widget(app.number_input, "reg_count_volunteers").set_value(300).run()
        widget(app.radio, "reg_sensitive").set_value("yes").run()

        self.create_org(app, "Second Client")
        self.assertEqual(self.active_org(app), "Second Client")
        self.assertEqual(widget(app.number_input, "reg_count_volunteers").value, 0)
        self.assertNotEqual(widget(app.radio, "reg_sensitive").value, "yes")


    def test_registre_creates_organisation_then_checks_and_records(self):
        app = self.registre()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Record of Processing Activities (RoPA)", self.casebars(app))
        self.create_org(app, "Association Exemple")
        self.assertEqual(self.active_org(app),
                         "Association Exemple")

        # Step 1: 2 part-time staff and 180 volunteers, large-scale health data -> required
        widget(app.number_input, "reg_count_part_time").set_value(2)
        widget(app.number_input, "reg_count_volunteers").set_value(180).run()
        self.assertTrue(any("**182**" in m.value for m in app.markdown))
        widget(app.radio, "reg_sensitive").set_value("yes").run()
        self.assertEqual(next(s for s in app.selectbox if s.label == "Your decision (Swiss law)").value, "required")
        self.click(app, "Confirm and save")
        self.assertTrue(any("Check saved: record required (" in m.value for m in app.success))
        self.assertTrue(any("Last confirmed check" in c.value for c in app.caption))
        self.assertEqual(app.metric[0].value, "Record required")

        # Step 2: a first processing activity gets REF-001
        app.run()
        form_inputs = [t for t in app.text_input if t.label == "Name of the activity"]
        form_inputs[0].input("Member management")
        next(t for t in app.text_input if t.label.startswith("Main purpose")).input(
            "Manage memberships and fees")
        self.click(app, "Save activity")
        self.assertIn("REF-001", app.dataframe[0].value["Ref"].tolist())
        self.assertTrue(any("Activity saved as REF-001" in m.value for m in app.success))
        self.click(app, "Save activity")  # saved again without changes
        self.assertTrue(any("Nothing changed" in m.value for m in app.success))

    def test_journal_uses_the_signed_in_user(self):
        app = self.start_org()
        self.click(app, "Confirm and save")
        self.assertTrue(any("as **demo**" in c.value for c in app.caption))
        db = storage.connect()
        org = storage.list_organisations(db, owner="demo")[0]
        self.assertEqual({e["actor"] for e in storage.list_registre_events(db, org["id"])},
                         {"demo"})
        db.close()

    def test_registre_example_and_exports(self):
        app = self.registre()
        self.create_org(app, "Exemple SA", "sa")
        self.assertTrue(any("Companies and other private-law bodies" in m.value
                            for m in app.markdown))  # company wording
        app.run()
        self.click(app, "Add an example")
        self.assertIn("Customer management (example)", app.dataframe[0].value["Activity"].tolist())
        labels = [b.label for b in app.get("download_button")]
        self.assertIn("Export Excel", labels)
        self.assertIn("Export PDF", labels)

    def start_org(self, legal_form="association"):
        app = self.registre()
        self.create_org(app, "Association Exemple", legal_form)
        app.run()
        return app

    def test_registre_draft_from_description_without_model(self):
        import registre_ai

        def unavailable(*args, **kwargs):
            raise registre_ai.AIUnavailable("Local model not available (ConnectionError)")
        original = registre_ai.suggest_activities
        registre_ai.suggest_activities = unavailable
        try:
            app = self.start_org()
            widget(app.text_area, "reg_draft_text").input(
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

    def test_registre_consent_section_flags_what_is_missing(self):
        app = self.start_org()
        next(t for t in app.text_input if t.label == "Name of the activity").input("Newsletter")
        next(t for t in app.text_input if t.label.startswith("Main purpose")).input(
            "Send the newsletter")
        next(s for s in app.selectbox if s.label == "Is this activity based on consent?"
             ).set_value("yes")
        next(t for t in app.text_input if t.label == "Where are the consents kept?").input(
            "Newsletter tool")
        self.click(app, "Save activity")
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(any("based on consent. Still to record: how people withdraw" in w.value
                            for w in app.warning))

    def test_registre_draft_uses_model_suggestions(self):
        import registre_ai
        original = registre_ai.suggest_activities
        registre_ai.suggest_activities = lambda text, form: ["staff", "accounting"]
        try:
            app = self.start_org("sarl")
            widget(app.text_area, "reg_draft_text").input("Une petite entreprise.")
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
        self.create_org(app, "  ")  # no name
        self.assertTrue(any("Not saved" in e.value for e in app.error))

    def test_registre_postcode_picker_uses_official_list(self):
        import localities
        rows = (("1003", "Lausanne", "VD"), ("1700", "Fribourg", "FR"))
        original = localities.load
        localities.load = lambda path=None: rows
        try:
            app = self.registre()
            self.create_org(app, "Association Exemple")
            app.run()
            picker = next(s for s in app.selectbox if str(s.key).startswith("edit__") and s.key.endswith("_place"))  # Organisation tab
            self.assertEqual(picker.options, ["1003 Lausanne (VD)", "1700 Fribourg (FR)"])
            picker.set_value(rows[1])
            self.click(app, "Save organisation")
            self.assertEqual(next(s for s in app.selectbox if str(s.key).startswith("edit__") and s.key.endswith("_place")).value, rows[1])
        finally:
            localities.load = original

    def current(self, app):
        return [m.value for m in app.markdown if 'class="current"' in m.value]

    def test_top_bar_has_brand_and_five_sections_and_a_section_bar(self):
        app = self.run_app("modules/requests.py")
        links = [link.label for link in app.get("page_link")]
        self.assertEqual(links, ["Castrum DPO", "Overview", "Records", "Documents", "Security",
                                 "Incidents",  # section bar: the other page of the section
                                 "DPO inbox"])  # "demo" is a Castrum DPO (apptest_login.FLAGS)
        self.assertEqual(self.current(app), ['<span class="current">Requests and incidents</span>',
                                             '<span class="current">Requests</span>'])
        self.assertFalse(any("Entreprise Fictive SA" in m.value for m in app.markdown))

    def test_section_with_one_page_has_no_section_bar(self):
        app = self.run_app("modules/security.py")
        self.assertEqual(self.current(app), ['<span class="current">Security</span>'])
        self.assertNotIn("Incidents", [link.label for link in app.get("page_link")])

    def test_home_has_no_current_section_and_no_section_bar(self):
        app = self.run_app()
        self.assertEqual(self.current(app), [])
        top = [link.label for link in app.get("page_link")][:6]
        self.assertEqual(top, ["Castrum DPO"] + SECTIONS)

    def test_section_link_opens_the_page_last_used_in_it(self):
        app = self.run_app("modules/security.py")
        records = next(link for link in app.get("page_link") if link.label == "Records")
        self.assertEqual(records.proto.page, "ropa")
        app.switch_page("modules/dpia.py").run()
        app.switch_page("modules/security.py").run()
        records = next(link for link in app.get("page_link") if link.label == "Records")
        self.assertEqual(records.proto.page, "dpia")
        overview = next(link for link in app.get("page_link") if link.label == "Overview")
        self.assertEqual(overview.proto.page, "dashboard")


    def test_processors_add_from_ropa_then_complete(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Asso Cloud", "association")
        activity = storage.add_activity(
            db, org, "demo", "Members", "Manage members",
            recipients=[{"type": "processors", "detail": "Infomaniak"}],
            transfers=[{"recipient": "Mailer Inc", "country": "India",
                        "safeguard": "derogation", "note": ""}])
        db.close()
        app = apptest_login.app(APP)
        app.switch_page("modules/processors.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Processors and transfers", self.casebars(app))
        self.assertTrue(any("Data controller: **Asso Cloud**" in m.value for m in app.markdown))
        # both names from the RoPA are offered; India from the RoPA shows in the abroad tab
        self.assertTrue(any("**Infomaniak**" in m.value for m in app.markdown))
        self.assertTrue(any("India" in str(d.value) for d in app.dataframe))
        widget(app.button, "dp_add_0").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.list_processors(db, org)
        self.assertEqual([(p["ref"], p["name"], p["activity_ids"]) for p in saved],
                         [("DP-001", "Infomaniak", [activity])])
        self.assertTrue(any("Infomaniak added" in m.value for m in app.toast))
        # the new entry is open: no contract yet, so action is needed
        self.assertTrue(any("No data processing agreement yet" in m.value for m in app.markdown))
        next(s for s in app.selectbox if s.label == "Data processing agreement").set_value(
            "signed")
        next(r for r in app.radio if r.label.startswith("Have you checked")).set_value("yes")
        next(b for b in app.button if b.label == "Save data processor").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertEqual(storage.list_processors(db, org)[0]["contract_status"], "signed")
        self.assertTrue(any("DP-001 saved" in m.value for m in app.success))
        self.assertFalse(any("No data processing agreement yet" in m.value
                             for m in app.markdown))
        db.close()

    def test_processors_new_entry_abroad_needs_safeguard(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Asso Abroad", "association")
        db.close()
        app = apptest_login.app(APP)
        app.switch_page("modules/processors.py")
        app.run()
        next(t for t in app.text_input if t.label == "Name of the data processor").input(
            "Far Cloud")
        next(s for s in app.selectbox if s.label == "Country where the data is stored"
             ).set_value("Japan")
        next(b for b in app.button if b.label == "Save data processor").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.list_processors(db, org)[0]["hosting_country"], "Japan")
        db.close()
        self.assertTrue(any("Japan: not in OPDo annex 1" in m.value for m in app.markdown))
        questions = [e.label for e in app.expander]
        self.assertIn("Is storing data in the cloud a disclosure abroad?", questions)
        self.assertIn("Who is not a data processor?", questions)
        self.assertEqual(app.metric[2].value, "1")  # data abroad


    def test_ropa_activity_links_to_processors_and_back(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Asso Link", "association")
        activity = storage.add_activity(
            db, org, "demo", "Newsletter", "Send the newsletter",
            recipients=[{"type": "processors", "detail": "MailBox AG"}])
        db.close()
        app = self.registre()
        widget(app.selectbox, "reg_activity").set_value(activity).run()
        self.assertTrue(any("not in Processors and transfers yet" in m.value
                            for m in app.markdown))
        widget(app.button, f"reg_dp_add_{activity}_0").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.list_processors(db, org)
        self.assertEqual([(p["name"], p["activity_ids"]) for p in saved],
                         [("MailBox AG", [activity])])
        # the processor page offers the way back to the activity
        page = apptest_login.app(APP)
        page.session_state["dp_open_next"] = saved[0]["id"]
        page.switch_page("modules/processors.py")
        page.run()
        self.assertFalse(page.exception, [e.value for e in page.exception])
        self.assertIn("Open in RoPA", [b.label for b in page.button])
        # and the activity now lists it as linked, with an Open button
        app = self.registre()
        widget(app.selectbox, "reg_activity").set_value(activity).run()
        self.assertTrue(any(str(b.key).startswith(f"reg_dp_open_{saved[0]['id']}__")
                            for b in app.button))
        db.close()


    def test_processor_organisation_sees_its_data_controllers(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "IT Service Sàrl", "sarl", role="both")
        storage.add_activity(db, org, "demo", "Hosting for clients", "Host client files",
                             role="processor", controller_name="Asso Client")
        storage.add_activity(db, org, "demo", "Staff", "Manage our staff")
        db.close()
        app = apptest_login.app(APP)
        app.switch_page("modules/processors.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(any(t.label.endswith("Data controllers we work for") for t in app.tabs))
        shown = " ".join(str(d.value) for d in app.dataframe)
        self.assertIn("Asso Client", shown)
        self.assertNotIn("Manage our staff", shown)
        self.assertTrue(any("Both data controller and data processor: **IT Service" in m.value
                            for m in app.markdown))

    def test_privacy_notice_from_record_then_approve(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Asso Notice", "association",
                                       address="Rue du Lac 1", postcode="1003",
                                       town="Lausanne", contact_email="info@asso.ch",
                                       gdpr_applies="yes")
        activity = storage.add_activity(
            db, org, "demo", "Members", "Manage members",
            data_categories=[{"category": "identity", "description": "Name, e-mail",
                              "retention": "2 years"}])
        storage.add_processor(db, org, "demo", "Mailer", hosting_country="India",
                              activity_ids=[activity])
        db.close()
        app = apptest_login.app(APP).run()  # register the pages first:
        app.switch_page("modules/privacy_notices.py")  # the URL differs from the file name
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertIn("Privacy notices", self.casebars(app))
        markdown = [m.value for m in app.markdown]
        self.assertTrue(any("Privacy notice of Asso Notice" in m for m in markdown))
        self.assertTrue(any("choose the legal basis" in m for m in markdown))  # GDPR applies
        self.assertTrue(any("India" in m and "To complete" in m for m in markdown))
        basis = widget(app.selectbox, f"nt_basis_{activity}")
        basis.set_value("contract")
        next(r for r in app.radio if r.label.startswith("Do you also receive")).set_value("no")
        next(r for r in app.radio if r.label.startswith("Is any decision")).set_value("no")
        next(b for b in app.button if b.label == "Save settings").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.get_notice_settings(db, org, "privacy")
        self.assertEqual(saved["legal_bases"][str(activity)]["basis"], "contract")
        self.assertEqual((saved["other_sources"], saved["automated"]), ("no", "no"))
        self.assertTrue(any("Settings saved" in m.value for m in app.success))
        self.assertFalse(any("choose the legal basis" in m.value for m in app.markdown))
        widget(app.button, "nt_approve_privacy").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        versions = storage.list_notice_versions(db, org, "privacy")
        self.assertEqual([(v["version"], v["approved_by"]) for v in versions],
                         [(1, "Demo (Org Admin)")])
        self.assertIn("a contract with you", versions[0]["body"])
        # the cookie tab explains opt-out and opt-in
        self.assertTrue(any("Opt-out or opt-in?" in i.value for i in app.info))
        self.assertTrue(any("What is a cookie banner" in m.value for m in app.markdown))
        # GDPR applies: opt-in preselected; opt-out only with a reason, kept in the journal
        model = next(r for r in app.radio if r.label == "Non-essential cookies")
        self.assertEqual(model.value, "opt_in")
        model.set_value("opt_out")
        save = [b for b in app.button if b.label == "Save settings"][1]
        save.click().run()
        self.assertTrue(any("give the reason" in e.value for e in app.error))
        self.assertEqual(storage.get_notice_settings(db, org, "cookies"), {})
        next(t for t in app.text_input if t.label.startswith("Reason for opt-out")).set_value(
            "No EU visitors")
        [b for b in app.button if b.label == "Save settings"][1].click().run()
        self.assertEqual(storage.get_notice_settings(db, org, "cookies")["opt_out_reason"],
                         "No EU visitors")
        self.assertTrue(any("reason: No EU visitors" in e["action"]
                            for e in storage.list_registre_events(db, org)))
        self.assertTrue(any("Approved, v1" in m.value for m in app.markdown))
        # a change makes a second version; the first stays in the history
        next(t for t in app.text_input if t.label == "Who is this notice for?").set_value(
            "members")
        next(b for b in app.button if b.label == "Save settings").click().run()
        widget(app.button, "nt_approve_privacy").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        versions = storage.list_notice_versions(db, org, "privacy")
        self.assertEqual([v["version"] for v in versions], [2, 1])
        self.assertIn("It is meant for: members.", versions[0]["body"])
        history = next(d.value for d in app.dataframe if "Approved by" in d.value.columns)
        self.assertEqual(list(history["Status"]), ["Current", "Replaced by version 2"])
        db.close()

    def test_privacy_notice_consent_popup(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Consent Asso", "association",
                                       gdpr_applies="yes")
        activity = storage.add_activity(  # complete, so the only RoPA point is consent
            db, org, "demo", "Newsletter", "Send the newsletter", security=["backup"],
            data_categories=[{"category": "identity", "description": "E-mail",
                              "retention": "Until unsubscribed"}])
        storage.save_notice_settings(db, org, "privacy", "demo",
                                     {"legal_bases": {str(activity): {"basis": "consent"}}})
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        self.assertTrue(any("based on consent" in m.value for m in app.markdown))
        next(b for b in app.button if b.key and "nt_go" in b.key
             and "RoPA, tab Activities" in str(b.help)).click().run()
        inputs = {t.label: t for t in app.text_input if "nt_fix" in (t.key or "")}
        self.assertIn("Where are the consents kept?", inputs)
        inputs["Where are the consents kept?"].set_value("Newsletter tool")
        inputs["How can people withdraw their consent?"].set_value("Link in each newsletter")
        inputs["How can you show that a person consented?"].set_value("Sign-up date")
        next(b for b in app.button if b.label == "Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.get_activity(db, org, activity)
        self.assertEqual((saved["consent"], saved["consent_where"]), ("yes", "Newsletter tool"))
        db.close()

    def test_privacy_notice_text_edited_by_hand(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Edit Asso", "association")
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        next(t for t in app.toggle if t.label == "Edit the text").set_value(True).run()
        area = next(t for t in app.text_area if t.label == "Text of the notice")
        area.set_value(area.value + "\nOur own closing sentence.\n")
        widget(app.button, "nt_save_text_privacy").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.get_notice_settings(db, org, "privacy")["edited"]
        self.assertIn("Our own closing sentence.", saved["body"])
        self.assertTrue(any("Our own closing sentence" in m.value for m in app.markdown))
        self.assertTrue(any("edited by hand" in c.value for c in app.caption))
        # approval keeps the edited text
        widget(app.button, "nt_approve_privacy").click().run()
        self.assertIn("Our own closing sentence.",
                      storage.list_notice_versions(db, org, "privacy")[0]["body"])
        # the data changes: warning, then back to the generated text
        next(t for t in app.text_input if t.label == "Who is this notice for?").set_value(
            "members")
        next(b for b in app.button if b.label == "Save settings").click().run()
        self.assertTrue(any("does not show these changes" in w.value for w in app.warning))
        next(b for b in app.button if b.label == "Use the new generated text").click().run()
        self.assertEqual(storage.get_notice_settings(db, org, "privacy")["edited"], {})
        self.assertFalse(any("Our own closing sentence" in m.value for m in app.markdown))
        db.close()

    def test_privacy_notice_short_activity_entry_without_ropa(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Small Asso", "association")
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        next(t for t in app.text_input if t.label == "Activity").set_value("Members")
        next(t for t in app.text_input if t.label.startswith("Purpose")).set_value(
            "Manage memberships")
        next(m for m in app.multiselect if m.label == "People concerned").set_value(["members"])
        next(m for m in app.multiselect if m.label == "Data").set_value(["identity"])
        next(t for t in app.text_input if t.label == "How long you keep it").set_value(
            "2 years")
        next(b for b in app.button if b.label == "Add activity").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.list_activities(db, org)
        self.assertEqual([(a["ref"], a["name"], a["status"]) for a in saved],
                         [("REF-001", "Members", "draft")])
        self.assertEqual(saved[0]["data_categories"][0]["retention"], "2 years")
        self.assertTrue(any("saved in the RoPA as REF-001" in m.value for m in app.success))
        self.assertTrue(any("Manage memberships" in m.value for m in app.markdown))
        db.close()

    def test_privacy_notice_in_french_with_wording_for_typed_text(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Asso Lac", "association")
        storage.add_activity(db, org, "demo", "Members", "Manage the members of the association",
                             data_subjects=["members"])
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        next(s for s in app.selectbox if s.label == "Language of the notice"
             and s.key.startswith("nt_lang_privacy")).set_value("fr")
        next(b for b in app.button if b.label == "Save settings").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(any("Politique de confidentialité d" in m.value
                            for m in app.markdown))
        self.assertTrue(any("Le responsable du traitement est" in m.value for m in app.markdown))
        db = storage.connect()
        settings = storage.get_notice_settings(db, org, "privacy")
        self.assertEqual(settings["language"], "fr")
        # the person gives the French wording; it is kept with the notice, not in the RoPA
        settings["text_overrides"] = {"fr": [{"original": "Manage the members of the association",
                                              "text": "Gérer les membres de l'association"}]}
        storage.save_notice_settings(db, org, "privacy", "demo", settings)
        self.assertEqual(storage.list_activities(db, org)[0]["purpose"],
                         "Manage the members of the association")
        db.close()
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(any("Gérer les membres de l" in m.value for m in app.markdown))
        self.assertFalse(any("Manage the members" in m.value for m in app.markdown
                             if "Finalité" in m.value))

    def test_privacy_notice_where_links_open_a_popup_or_the_page(self):
        db = storage.connect()
        org = storage.add_organisation(db, "demo", "Link Asso", "association")
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        # the GDPR answer is changed from the header, in a pop-up
        widget(app.button, "nt_gdpr").click().run()
        next(r for r in app.radio if r.label.startswith("Does the GDPR apply")).set_value("no")
        next(b for b in app.button if b.label == "Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual(storage.get_organisation(db, org)["gdpr_applies"], "no")
        db.close()
        app = apptest_login.app(APP).run()
        app.switch_page("modules/privacy_notices.py")
        app.run()
        # a point with fields to fill opens a pop-up; the data is saved where it lives
        next(b for b in app.button if "RoPA, tab Organisation" in str(b.help)).click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        next(t for t in app.text_input if t.label == "Street and number").set_value("Rue 1")
        next(t for t in app.text_input if t.label == "Postcode").set_value("1003")
        next(t for t in app.text_input if t.label == "Town").set_value("Lausanne")
        next(b for b in app.button if b.label == "Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        saved = storage.get_organisation(db, org)
        self.assertEqual((saved["address"], saved["postcode"], saved["town"]),
                         ("Rue 1", "1003", "Lausanne"))
        db.close()
        self.assertTrue(any("Saved. The notice" in m.value for m in app.success))
        # the question about the activities opens the short activity entry
        next(b for b in app.button
             if "RoPA, or this page, Add a processing activity" in str(b.help)).click().run()
        next(t for t in app.text_input if t.label == "Activity" and "nt_fix" in str(t.key)
             ).set_value("Members")
        next(t for t in app.text_input if t.label.startswith("Purpose") and "nt_fix" in
             str(t.key)).set_value("Manage the members")
        next(b for b in app.button if b.label == "Save").click().run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        db = storage.connect()
        self.assertEqual([a["name"] for a in storage.list_activities(db, org)], ["Members"])
        db.close()
        # the button in the pop-up still opens the full page
        next(b for b in app.button if "RoPA, tab Activities" in str(b.help)).click().run()
        next(b for b in app.button if b.label == "Open RoPA, tab Activities instead").click()
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertTrue(any("Record of Processing Activities" in m.value for m in app.markdown))

    def test_new_organisation_asks_its_role(self):
        app = self.registre()
        next(r for r in app.radio if r.label.startswith("For personal data")).set_value(
            "processor")
        self.create_org(app, "Processor Org")
        db = storage.connect()
        self.assertEqual(storage.list_organisations(db, owner="demo")[0]["role"], "processor")
        db.close()

    def incident_page(self, org_name="Incident Club"):
        app = self.run_app()
        self.create_org(app, org_name)
        app.switch_page("modules/incidents.py").run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def test_incidents_record_assess_notify_and_close(self):
        app = self.incident_page()
        self.assertIn("Incidents", self.casebars(app))
        next(t for t in app.text_input if t.label == "Short title").input("Lost laptop")
        self.click(app, "Record incident")
        db = storage.connect()
        org = app.session_state["org"]
        [incident] = storage.list_incidents(db, org)
        self.assertEqual(incident["ref"], "INC-001")
        # Step 2: personal data, health data, people in France; GDPR applies.
        storage.update_organisation(db, org, "demo", gdpr_applies="yes")
        storage.update_incident(db, org, incident["id"], "demo", personal_data="yes",
                                sensitive=["health"], countries=[{"country": "France",
                                                                  "people": 4}])
        app.run()
        texts = " ".join(m.value for m in app.markdown)
        self.assertIn("High risk", texts)
        # Step 3: confirm the risk level.
        reason = next(t for t in app.text_area if t.label == "Why this level?")
        reason.input("Health data of members")
        self.click(app, "Confirm risk level")
        incident = storage.get_incident(db, org, incident["id"])
        self.assertEqual(incident["risk_confirmed"], "high")
        # Step 4: the FDPIC, the French authority and the people are listed.
        cards = " ".join(m.value for m in app.markdown)
        for title in ("**Notify the FDPIC**", "**Notify the authority in France**",
                      "**Inform the people affected**"):
            self.assertIn(title, cards)
        self.assertIn("HIGH RISK", cards)  # the coloured banner
        drafts = [t.value for t in app.text_area if t.label.startswith("Draft")]
        self.assertTrue(any("g. Contact person" in d for d in drafts))
        # Closing is refused while notices are missing.
        self.click(app, "Close incident")
        self.assertTrue(any("Not closed" in e.value for e in app.error))
        buttons = [b for b in app.button if b.label == "Record as sent"]
        self.assertEqual(len(buttons), 3)
        for number in range(3):
            [b for b in app.button if b.label == "Record as sent"][number].click().run()
            self.assertFalse(app.exception, [e.value for e in app.exception])
        self.assertEqual(len(storage.list_notices(db, org, incident["id"])), 3)
        next(t for t in app.text_area if t.label.startswith("Measures taken")).input(
            "Laptop wiped remotely")
        self.click(app, "Save step 5")
        self.click(app, "Close incident")
        self.assertFalse(app.error, [e.value for e in app.error])
        self.assertEqual(storage.get_incident(db, org, incident["id"])["status"], "closed")
        register = " ".join(str(df.value) for df in app.dataframe)
        self.assertIn("INC-001", register)
        db.close()

    def test_incidents_processor_sees_only_controller_notice(self):
        app = self.incident_page("Hosting Coop")
        db = storage.connect()
        org = app.session_state["org"]
        storage.add_incident(db, org, "demo", "Server breach", "2026-12-01T09:00",
                             role="processor", controller_name="Federation X",
                             personal_data="yes")
        app.run()
        next(b for b in app.selectbox if str(b.key).startswith("inc_open__")).set_value(
            storage.list_incidents(db, org)[0]["id"]).run()
        cards = " ".join(m.value for m in app.markdown)
        self.assertIn("**Tell the data controller\\: Federation X**", cards)
        self.assertNotIn("**Notify the FDPIC**", cards)
        db.close()

    def test_incidents_are_not_shared_between_organisations(self):
        app = self.incident_page("Club One")
        db = storage.connect()
        storage.add_incident(db, app.session_state["org"], "demo", "Secret one",
                             "2026-12-01T09:00")
        self.create_org(app, "Club Two")
        app.switch_page("modules/incidents.py").run()
        shown = " ".join(str(df.value) for df in app.dataframe)
        self.assertNotIn("Secret one", shown)
        db.close()

    def test_reporter_sees_only_the_form_and_dpo_triages(self):
        app = self.incident_page("Report Club")
        org = app.session_state["org"]
        db = storage.connect()
        apptest_login.ensure_user(db, "rita")
        storage.add_member(db, org, "rita", "reporter", "demo")
        apptest_login.sign_in(app, "rita")
        app.run()
        self.assertFalse(app.exception, [e.value for e in app.exception])
        links = [m.value for m in app.markdown if 'class="current"' in m.value]
        self.assertTrue(any("Report an incident" in v for v in links))
        self.assertFalse(any(t.label == "Short title" for t in app.text_input))  # no DPO steps
        next(t for t in app.text_area if t.label == "What happened?").input(
            "Laptop stolen with the member list")
        self.click(app, "Send report")
        [report] = storage.list_reports(db, org)
        self.assertEqual((report["reporter"], report["ref"]), ("rita", "RPT-001"))
        self.assertEqual(report["alert"], "no e-mail alert: not configured")
        self.assertIn("RPT-001", " ".join(str(df.value) for df in app.dataframe))
        # The data protection contact sees the new report and creates an incident from it.
        apptest_login.sign_in(app, "demo")
        app.run()
        self.assertTrue(any("1 new incident report" in w.value for w in app.warning))
        self.click(app, "Create incident")
        [incident] = storage.list_incidents(db, org)
        self.assertEqual(incident["discovered_at"], report["noticed_at"])
        self.assertEqual(storage.get_report(db, org, report["id"])["status"], "incident")
        db.close()


if __name__ == "__main__":
    unittest.main()
