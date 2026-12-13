"""Tests for consent forms: rules C1 to C8, the form text, storage, PDF and dashboard."""
import time
import unittest

import consent_export as ce
import consent_forms as cf
import dashboard
import storage


def make_org(db, name="Asso Jeunes", **fields):
    org = storage.add_organisation(db, "demo", name, "association")
    fields = {"address": "Rue du Lac 3", "postcode": "1003", "town": "Lausanne",
              "contact_email": "info@asso.ch", **fields}
    storage.update_organisation(db, org, "demo", **fields)
    return org


def camp(db, org, **fields):
    values = {"data_subjects": ["minors"],
              "sub_purposes": ["Register participants", "Contact parents in an emergency"],
              "data_categories": [{"category": "identity", "description": "Name, age",
                                   "retention": "1 year after the camp"}],
              "sensitive": ["health"], "consent": "yes",
              "consent_withdraw": "e-mail to info@asso.ch", "consent_where": "Office binder",
              "consent_proof": "Signed paper form"}
    values.update(fields)
    return storage.add_activity(db, org, "demo", "Holiday camps", "Organise summer camps",
                                **values)


def rules(found):
    return {(f["level"], f["rule"]) for f in found}


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = make_org(self.db)

    def context(self):
        return storage.consent_context(self.db, self.org)

    def findings(self, form):
        c = self.context()
        return cf.findings(form, c["org"], c["activities"], c["processors"],
                           c["notice_settings"])

    def test_consent_activities(self):
        a = camp(self.db, self.org)
        storage.add_activity(self.db, self.org, "demo", "Accounting", "Keep the books")
        retired = camp(self.db, self.org, status="retired")
        ids = [x["id"] for x in cf.consent_activities(self.context()["activities"])]
        self.assertEqual(ids, [a])
        self.assertNotIn(retired, ids)

    def test_consent_chosen_in_privacy_notice_counts(self):
        a = storage.add_activity(self.db, self.org, "demo", "Newsletter", "Send news",
                                 data_categories=[{"category": "identity",
                                                   "description": "E-mail"}])
        settings = {"legal_bases": {str(a): {"basis": "consent"}}}
        activities = self.context()["activities"]
        self.assertEqual([x["id"] for x in cf.consent_activities(activities, settings)], [a])

    def test_complete_form_has_no_blocking_point(self):
        a = camp(self.db, self.org)
        form = {"activity_ids": [a], "settings": {"voluntary": "yes"}}
        found = self.findings(form)
        self.assertTrue(cf.can_approve(found))
        self.assertIn((cf.INFO, "C5"), rules(found))  # sensitive: express box
        self.assertIn((cf.INFO, "C6"), rules(found))  # minors: parent block

    def test_blocking_points(self):
        a = camp(self.db, self.org, consent_withdraw="", data_categories=[])
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": ""}})
        self.assertFalse(cf.can_approve(found))
        self.assertTrue({(cf.ACTION, "C1"), (cf.ACTION, "C3"), (cf.ACTION, "C8")}
                        <= rules(found))
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": "no"}})
        self.assertTrue(any(f["rule"] == "C8" and "not voluntary" in f["text"] for f in found))

    def test_missing_contact_blocks(self):
        org = storage.add_organisation(self.db, "demo", "No Address", "association")
        a = camp(self.db, org)
        c = storage.consent_context(self.db, org)
        found = cf.findings({"activity_ids": [a], "settings": {"voluntary": "yes"}}, c["org"],
                            c["activities"], c["processors"])
        self.assertIn((cf.ACTION, "C2"), rules(found))

    def test_consent_records_and_gdpr_children(self):
        storage.update_organisation(self.db, self.org, "demo", gdpr_applies="yes")
        a = camp(self.db, self.org, consent_where="", consent_proof="")
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": "yes"}})
        self.assertIn((cf.CHECK, "C4"), rules(found))
        self.assertTrue(any(f["rule"] == "C6" and f["ref"].startswith("GDPR art. 8")
                            for f in found))
        self.assertTrue(any("GDPR art. 9 para. 2 let. a" in f["ref"] for f in found))

    def test_activity_no_longer_on_consent(self):
        a = camp(self.db, self.org)
        storage.update_activity(self.db, self.org, a, "demo", consent="no")
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": "yes"}})
        self.assertIn((cf.ACTION, "C1"), rules(found))

    def test_abroad_without_safeguard_blocks(self):
        a = camp(self.db, self.org, sensitive=[], data_subjects=["members"])
        storage.add_processor(self.db, self.org, "demo", "Cloud X", hosting_country="India",
                              activity_ids=[a])
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": "yes"}})
        self.assertIn((cf.ACTION, "C7"), rules(found))
        storage.add_processor(self.db, self.org, "demo", "Mailer", activity_ids=[a])
        found = self.findings({"activity_ids": [a], "settings": {"voluntary": "yes"}})
        self.assertTrue(any(f["rule"] == "C7" and "Mailer" in f["text"] for f in found))

    def test_check_form_fields(self):
        with self.assertRaises(ValueError):
            cf.check_form_fields("", [1], {})
        with self.assertRaises(ValueError):
            cf.check_form_fields("Form", [], {})
        with self.assertRaises(ValueError):
            cf.check_form_fields("Form", [1], {"voluntary": "maybe"})
        with self.assertRaises(ValueError):
            cf.check_form_fields("Form", [1], {"colour": "red"})
        title, ids, settings = cf.check_form_fields(" Form ", ["2", 1, 1], {"voluntary": "yes"})
        self.assertEqual((title, ids, settings["voluntary"], settings["intro"]),
                         ("Form", [1, 2], "yes", ""))


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = make_org(self.db, adviser_name="Alpine Legal Cyber")
        self.camp = camp(self.db, self.org)
        self.photos = storage.add_activity(
            self.db, self.org, "demo", "Photos", "Show our activities",
            sub_purposes=["Publish photos on our website"],
            data_categories=[{"category": "identity", "description": "Photos"}],
            consent="yes", consent_withdraw="e-mail to info@asso.ch")

    def doc(self, ids, **settings):
        c = storage.consent_context(self.db, self.org)
        return cf.build({"title": "Camp form", "activity_ids": ids, "settings": settings},
                        c["org"], c["activities"], c["processors"])

    def test_one_box_per_purpose_and_express_box(self):
        doc = self.doc([self.camp, self.photos])
        camp_boxes = doc["sections"][0]["boxes"]
        self.assertEqual(len(camp_boxes), 3)
        self.assertEqual([b["explicit"] for b in camp_boxes], [False, False, True])
        self.assertIn("about me or my child", camp_boxes[2]["text"])
        self.assertIn("data on health", camp_boxes[2]["text"])
        self.assertEqual(len(doc["sections"][1]["boxes"]), 1)
        self.assertTrue(doc["minors"])
        self.assertIn("Rue du Lac 3, 1003 Lausanne", doc["who"])
        self.assertTrue(any("Alpine Legal Cyber" in line for line in doc["who"]))
        self.assertIn("e-mail to info@asso.ch", " ".join(doc["choice"]))  # once, not twice
        self.assertEqual(" ".join(doc["choice"]).count("e-mail to info@asso.ch"), 1)
        self.assertEqual(doc["keep_where"], "Office binder")

    def test_no_sub_purpose_uses_purpose(self):
        storage.update_activity(self.db, self.org, self.photos, "demo", sub_purposes=[])
        doc = self.doc([self.photos], notice_where="www.asso.ch/privacy")
        self.assertIn("for this purpose: show our activities", doc["sections"][0]["boxes"][0]
                      ["text"])
        self.assertFalse(doc["minors"])
        self.assertIn("www.asso.ch/privacy", doc["choice"][-1])

    def test_countries_named(self):
        storage.add_processor(self.db, self.org, "demo", "EU host", hosting_country="France",
                              activity_ids=[self.photos])
        storage.add_processor(self.db, self.org, "demo", "Far host", hosting_country="India",
                              safeguard="standard_clauses", activity_ids=[self.photos])
        rows = dict(self.doc([self.photos])["sections"][0]["rows"])
        text = " ".join(rows["Who receives the data"])
        self.assertIn("France (a country with adequate protection", text)
        self.assertIn("India (protected by contract clauses", text)
        self.assertIn("EU host", text)

    def test_markdown_and_pdf(self):
        doc = self.doc([self.camp])
        text = ce.to_markdown(doc, draft=True)
        self.assertIn("☐ **I expressly agree", text)
        self.assertIn("DRAFT", text)
        self.assertIn("Name of the parent or legal representative", text)
        pdf = ce.to_pdf(doc, draft=True)
        self.assertTrue(pdf.startswith(b"%PDF"))
        adult = ce.to_markdown(self.doc([self.photos]))
        self.assertIn("First name and last name", adult)
        self.assertNotIn("parent", adult)


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = make_org(self.db)
        self.camp = camp(self.db, self.org)

    def test_only_consent_activities(self):
        other = storage.add_activity(self.db, self.org, "demo", "Accounting", "Books")
        with self.assertRaises(ValueError):
            storage.add_consent_form(self.db, self.org, "demo", "Form", [other])

    def test_other_organisation_refused(self):
        org2 = make_org(self.db, "Other Asso")
        with self.assertRaises(ValueError):
            storage.add_consent_form(self.db, org2, "demo", "Form", [self.camp])
        form = storage.add_consent_form(self.db, self.org, "demo", "Form", [self.camp])
        with self.assertRaises(ValueError):
            storage.get_consent_form(self.db, org2, form)
        self.assertEqual(storage.list_consent_forms(self.db, org2), [])

    def test_lifecycle(self):
        form = storage.add_consent_form(self.db, self.org, "demo", "Camp form", [self.camp])
        self.assertEqual(storage.get_consent_form(self.db, self.org, form)["ref"], "CF-001")
        with self.assertRaises(ValueError):  # voluntary question not answered
            storage.approve_consent_form(self.db, self.org, form, "Anna")
        self.assertTrue(storage.update_consent_form(self.db, self.org, form, "demo",
                                                    settings={"voluntary": "yes"}))
        self.assertFalse(storage.update_consent_form(self.db, self.org, form, "demo",
                                                     settings={"voluntary": "yes"}))
        self.assertEqual(storage.approve_consent_form(self.db, self.org, form, "Anna"), 1)
        rows = storage.consent_overview(self.db, self.org)
        self.assertEqual([r["state"] for r in rows], [cf.READY])
        versions = storage.list_consent_form_versions(self.db, self.org, form)
        self.assertEqual(versions[0]["body"]["version"], 1)
        self.assertEqual(versions[0]["approved_by"], "Anna")
        # a change in the RoPA after the approval: needs update
        time.sleep(1.1)
        storage.update_activity(self.db, self.org, self.camp, "demo",
                                sub_purposes=["Register participants"])
        self.assertEqual(storage.consent_overview(self.db, self.org)[0]["state"], cf.UPDATE)
        self.assertEqual(storage.approve_consent_form(self.db, self.org, form, "Anna"), 2)
        # editing the form starts a new version in draft; approved ones stay
        storage.update_consent_form(self.db, self.org, form, "demo", title="Camp form 2027")
        self.assertEqual(storage.consent_overview(self.db, self.org)[0]["state"], cf.IN_DRAFT)
        self.assertEqual(len(storage.list_consent_form_versions(self.db, self.org, form)), 2)
        with self.assertRaises(ValueError):  # approved once: retire, do not delete
            storage.delete_consent_form(self.db, self.org, form, "demo")
        storage.retire_consent_form(self.db, self.org, form, "demo")
        self.assertEqual(storage.consent_overview(self.db, self.org)[0]["state"], cf.NO_FORM)
        with self.assertRaises(ValueError):
            storage.update_consent_form(self.db, self.org, form, "demo", title="Again")
        events = [e["action"] for e in storage.list_registre_events(self.db, self.org)]
        self.assertTrue(any("consent form CF-001 version 2 approved" in e for e in events))

    def test_delete_draft_and_ref_numbers(self):
        first = storage.add_consent_form(self.db, self.org, "demo", "A", [self.camp])
        storage.add_consent_form(self.db, self.org, "demo", "B", [self.camp])
        storage.delete_consent_form(self.db, self.org, first, "demo")
        third = storage.add_consent_form(self.db, self.org, "demo", "C", [self.camp])
        self.assertEqual(storage.get_consent_form(self.db, self.org, third)["ref"], "CF-003")

    def test_delete_organisation_removes_forms(self):
        form = storage.add_consent_form(self.db, self.org, "demo", "A", [self.camp],
                                        {"voluntary": "yes"})
        storage.approve_consent_form(self.db, self.org, form, "Anna")
        org = dict(storage.get_organisation(self.db, self.org))
        removed = storage.delete_organisation(self.db, self.org, "demo", org["name"])
        self.assertEqual(removed.get("consent_forms"), 1)
        self.assertEqual(removed.get("consent_form_versions"), 1)


class OverviewTest(unittest.TestCase):
    def row(self, state, sensitive=False, ref="REF-001"):
        return {"activity": {"name": ref, "ref": ref, "sensitive": ["health"] if sensitive
                             else []}, "state": state, "form": {"title": "F", "version": 1}}

    def test_score_tiles_steps(self):
        rows = [self.row(cf.READY), self.row(cf.NO_FORM, ref="REF-002"),
                self.row(cf.UPDATE, ref="REF-003"), self.row(cf.NO_FORM, True, "REF-004")]
        states = [r["state"] for r in rows]
        self.assertEqual(cf.score(states), 25)
        self.assertEqual(cf.score([]), 100)
        self.assertEqual({t["key"]: t["count"] for t in cf.tiles(states)},
                         {"no_form": 2, "in_draft": 0, "update": 1, "ready": 1})
        steps = cf.next_steps(rows)
        self.assertEqual([r["activity"]["ref"] for r in steps], ["REF-003", "REF-004",
                                                                 "REF-002"])
        self.assertIn("REF-004", cf.serious_gap(rows))
        self.assertEqual(cf.serious_gap([self.row(cf.NO_FORM)]), "")
        self.assertEqual(cf.dashboard_status(rows)[0], "todo")
        self.assertEqual(cf.dashboard_status([self.row(cf.READY)])[0], "done")
        self.assertEqual(cf.dashboard_status([self.row(cf.IN_DRAFT)])[0], "check")
        for row in rows:
            sentence, action = cf.explain(row)
            self.assertTrue(sentence and action)

    def test_dashboard_area_only_with_consent(self):
        db = storage.connect(":memory:")
        org = make_org(db)
        storage.add_activity(db, org, "demo", "Accounting", "Books")
        keys = [a.key for a in dashboard.areas(dashboard.collect(db, org))]
        self.assertNotIn("consent", keys)
        camp(db, org)
        areas = dashboard.areas(dashboard.collect(db, org))
        area = next(a for a in areas if a.key == "consent")
        self.assertEqual(area.status, "todo")
        self.assertEqual(area.page, "modules/consent_forms.py")


if __name__ == "__main__":
    unittest.main()
