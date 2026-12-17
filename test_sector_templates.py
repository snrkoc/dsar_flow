"""Tests of the sector templates (Swiss association) and the wizard questions they change."""
import tempfile
import unittest
from pathlib import Path

import access
import auth

import library
import notices
import progress
import registre_catalogue as cat
import sector_templates as stpl
import storage
import wizard_apply as wa
import tools_catalogue as tc
import wizard_flow as wf
import wizard_rules as wr
from test_wizard import complete

T = stpl.ASSOCIATION
PW = "correct horse battery staple 42"


class TemplateContentTest(unittest.TestCase):
    def test_offered_to_associations_only(self):
        self.assertIs(stpl.for_legal_form("association"), T)
        for form in ("sarl", "sa", "foundation", "", None):
            self.assertIsNone(stpl.for_legal_form(form))
        with self.assertRaises(ValueError):
            stpl.get("unknown")

    def test_every_activity_is_in_the_catalogue_for_associations(self):
        open_to_associations = cat.entries_for("association")
        for key in T.activities:
            self.assertIn(key, open_to_associations)
        self.assertEqual(len(T.activities), len(set(T.activities)))
        self.assertEqual(len(T.activities), 15)

    def test_every_activity_has_a_known_legal_basis(self):
        for key in T.activities:
            choice = stpl.legal_basis(T, key, "en")
            self.assertIn(choice["basis"], notices.LEGAL_BASES)
            if choice["basis"] == "legitimate_interests":
                self.assertTrue(choice["interest"])  # the interest must be named

    def test_legal_basis_text_in_the_document_language(self):
        self.assertIn("donateurs", stpl.legal_basis(T, "donors", "fr")["interest"])
        self.assertEqual(stpl.legal_basis(T, "members", "fr"), {"basis": "contract"})

    def test_consent_activities_and_forms(self):
        self.assertEqual(stpl.activity_fields(T, "newsletter"), {"consent": "yes"})
        self.assertEqual(stpl.activity_fields(T, "members"), {})
        for _, key in T.consent_forms:
            self.assertIn(key, T.consent)
            self.assertEqual(T.legal_bases[key][0], "consent")
        forms = stpl.consent_form_drafts(T, {"newsletter": 4, "photos_media": 7})
        self.assertEqual([(key, i) for _, key, i in forms], [("newsletter", 4), ("photos_media", 7)])

    def test_preticked_depends_on_paid_staff(self):
        self.assertNotIn("staff", stpl.preticked(T, 0))
        self.assertIn("staff", stpl.preticked(T, 2))
        self.assertIn("recruitment", stpl.preticked(T, 2))
        for key in T.optional:
            self.assertNotIn(key, stpl.preticked(T, 5))

    def test_criminal_records_only_with_children(self):
        self.assertNotIn("criminal_records", stpl.proposed(T, ["members"]))
        self.assertIn("criminal_records", stpl.proposed(T, ["youth_activities"]))

    def test_sensitive_hints_and_accounting_retention(self):
        self.assertIn("sensitive", stpl.sensitive_hint(T, "events"))
        self.assertEqual(stpl.sensitive_hint(T, "newsletter"), "")
        self.assertIn("CO art. 958f para. 1",
                      cat.CATALOGUE["accounting"]["data_categories"][0]["retention"])

    def test_review_helpers(self):
        items = [{"kind": "library", "status": "to_review", "name": "B"},
                 {"kind": "activity", "status": "kept", "name": "A"},
                 {"kind": "activity", "status": "to_review", "name": "Z"}]
        self.assertEqual(stpl.review_counts(items), {"to_review": 2, "kept": 1, "dismissed": 0})
        self.assertEqual([i["name"] for i in stpl.open_items(items)], ["Z", "B"])
        with self.assertRaises(ValueError):
            stpl.check_review("maybe")
        with self.assertRaises(ValueError):
            stpl.check_kind("processor")

    def test_swiss_member_software_in_the_tool_list(self):
        self.assertIn("webling", tc.tools_in("admin"))
        self.assertIn("clubdesk", tc.tools_in("admin"))
        self.assertEqual(tc.TOOLS["webling"][3], "")  # country checked from the contract
        self.assertIn("board_assembly", tc.activities_for("members", ["board_assembly"]))


class WizardWithTemplateTest(unittest.TestCase):
    def test_template_question_only_for_associations(self):
        question = wf.BY_ID["use_template"]
        self.assertTrue(question.shown({"legal_form": "association"}))
        self.assertFalse(question.shown({"legal_form": "sarl"}))
        self.assertEqual(wf.suggested(question, {}), wf.YES)

    def test_template_ticks_typical_groups_in_advance(self):
        answers = {"legal_form": "association", "use_template": "yes",
                   "headcount": {"part_time": 1}}
        for key in ("members", "board_assembly", "donors", "photos_media", "staff"):
            self.assertEqual(wf.suggested(wf.BY_ID[f"group_{key}"], answers), wf.YES, key)
        self.assertIsNone(wf.suggested(wf.BY_ID["group_grants_reporting"], answers))
        answers["use_template"] = "no"
        self.assertIsNone(wf.suggested(wf.BY_ID["group_board_assembly"], answers))

    def test_no_staff_question_ticked_without_staff(self):
        answers = {"legal_form": "association", "use_template": "yes", "headcount": {}}
        self.assertIsNone(wf.suggested(wf.BY_ID["group_recruitment"], answers))

    def test_criminal_record_question_follows_children(self):
        answers = complete()
        self.assertFalse(wf.group_shown(answers, "criminal_records"))
        answers["group_youth_activities"] = "yes"
        self.assertTrue(wf.group_shown(answers, "criminal_records"))
        answers["group_criminal_records"] = "yes"
        self.assertEqual(wf.suggested(wf.BY_ID["sens_prosecution"], answers), wf.YES)
        self.assertIn("prosecution", wr.sensitive_by_group(answers)["criminal_records"])

    def test_canton_taken_from_the_organisation(self):
        self.assertEqual(wf.defaults({"canton": "GE"})["canton"], "GE")
        self.assertNotIn("canton", wf.defaults({"canton": "XX"}))


class CantonRuleTest(unittest.TestCase):
    def found(self, **overrides):
        return wr.by_key(wr.evaluate(complete(**overrides)))["canton"]

    def test_no_public_task_means_fadp_only(self):
        finding = self.found(canton="FR")
        self.assertEqual(finding.status, wr.NOT_APPLICABLE)
        self.assertIn("FADP art. 2 para. 1 let. a", str(finding.reasons))

    def test_vaud_public_task(self):
        finding = self.found(public_task="yes")
        self.assertEqual(finding.status, wr.TO_REVIEW)
        self.assertIn("LPrD (VD) art. 3 para. 2 let. e", str(finding.reasons))
        self.assertIn("FADP art. 5 let. i", str(finding.reasons))

    def test_geneva_public_task_and_funding(self):
        task = self.found(canton="GE", public_task="yes", public_funding="no")
        self.assertIn("LIPAD (GE) art. 3 para. 2 let. b and para. 4", str(task.reasons))
        funded = self.found(canton="GE", public_task="no", public_funding="yes")
        self.assertEqual(funded.status, wr.TO_REVIEW)
        self.assertIn("LIPAD (GE) art. 3 para. 2 let. a no. 2", str(funded.reasons))
        self.assertEqual(self.found(canton="GE", public_task="no", public_funding="no").status,
                         wr.NOT_APPLICABLE)

    def test_funding_counts_only_in_geneva(self):
        self.assertEqual(self.found(canton="VD", public_funding="yes").status, wr.NOT_APPLICABLE)

    def test_other_canton_public_task_has_no_named_law(self):
        finding = self.found(canton="BE", public_task="unsure")
        self.assertEqual(finding.status, wr.TO_REVIEW)
        self.assertIn("data protection law of your canton", str(finding.reasons))

    def test_funding_question_shown_in_geneva_only(self):
        question = wf.BY_ID["public_funding"]
        self.assertTrue(question.shown({"canton": "GE"}))
        self.assertFalse(question.shown({"canton": "VD"}))


def template_answers(**overrides) -> dict:
    """A Vaud association that starts from the template and does most typical things."""
    answers = complete(use_template="yes")
    for key in ("members", "board_assembly", "donors", "volunteers", "events", "newsletter",
                "website", "photos_media", "youth_activities"):
        answers[f"group_{key}"] = "yes"
    answers["group_criminal_records"] = "no"
    answers.update(overrides)
    return answers


class ApplyTemplateTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "demo", "Asso Lac", "association",
                                            owner="demo")

    def tearDown(self):
        self.db.close()

    def items(self):
        return storage.list_template_items(self.db, self.org)

    def test_apply_creates_every_draft_for_review(self):
        created = wa.apply(self.db, self.org, "demo", template_answers())
        self.assertIn("Board and general assembly", created["activities"])
        self.assertEqual(len(created["consent_forms"]), 3)
        self.assertEqual(len(created["library"]), 2)
        kinds = [i["kind"] for i in self.items()]
        self.assertEqual(kinds.count("library"), 2)
        self.assertTrue(all(i["status"] == stpl.TO_REVIEW for i in self.items()))
        by_name = {a["name"]: a for a in storage.list_activities(self.db, self.org)}
        self.assertEqual(by_name["Newsletter"]["consent"], "yes")
        self.assertEqual(by_name["Board and general assembly"]["status"], "draft")
        bases = storage.get_notice_settings(self.db, self.org, notices.PRIVACY)["legal_bases"]
        self.assertEqual(bases[str(by_name["Newsletter"]["id"])], {"basis": "consent"})
        self.assertTrue(bases[str(by_name["Donor management"]["id"])]["interest"])
        documents = storage.list_library_documents(self.db, self.org)
        self.assertEqual({d["doc_type"] for d in documents}, {"dp_policy", "confidentiality"})
        self.assertTrue(all(d["draft"] and not d["current"] for d in documents))

    def test_without_the_template_nothing_extra(self):
        created = wa.apply(self.db, self.org, "demo", template_answers(use_template="no"))
        self.assertEqual((created["consent_forms"], created["library"]), ([], []))
        self.assertEqual(self.items(), [])

    def test_chosen_legal_basis_is_kept(self):
        wa.apply(self.db, self.org, "demo", template_answers(group_newsletter="no"))
        settings = storage.get_notice_settings(self.db, self.org, notices.PRIVACY)
        storage.save_notice_settings(self.db, self.org, notices.PRIVACY, "demo",
                                     dict(settings, legal_bases={"1": {"basis": "vital_interests"}}))
        wa.apply(self.db, self.org, "demo", template_answers())
        bases = storage.get_notice_settings(self.db, self.org, notices.PRIVACY)["legal_bases"]
        self.assertEqual(bases["1"], {"basis": "vital_interests"})
        self.assertIn("consent", str(bases))  # the newsletter added the second time

    def test_not_for_us_retires_or_deletes_and_is_not_made_again(self):
        wa.apply(self.db, self.org, "demo", template_answers())
        items = {(i["kind"], i["item_key"]): i for i in self.items()}
        for key in (("activity", "donors"), ("consent_form", "photos_media"),
                    ("library", "confidentiality")):
            storage.review_template_item(self.db, self.org, items[key]["id"], "demo",
                                         stpl.DISMISSED)
        donors = next(a for a in storage.list_activities(self.db, self.org)
                      if a["name"] == "Donor management")
        self.assertEqual(donors["status"], "retired")
        self.assertEqual(len(storage.list_consent_forms(self.db, self.org)), 2)
        self.assertEqual(len(storage.list_library_documents(self.db, self.org)), 1)
        self.assertEqual(storage.dismissed_template_keys(self.db, self.org, stpl.SWISS_ASSOCIATION,
                                                         stpl.ACTIVITY), {"donors"})
        storage.update_activity(self.db, self.org, donors["id"], "demo", name="Old donors")
        again = wa.apply(self.db, self.org, "demo", template_answers())
        self.assertNotIn("Donor management", again["activities"])
        self.assertEqual((again["consent_forms"], again["library"]), ([], []))
        self.assertIn("reviewed (dismissed)",
                      str([e["action"] for e in storage.list_registre_events(self.db, self.org)]))

    def test_keep_and_review_rows(self):
        wa.apply(self.db, self.org, "demo", template_answers())
        rows = progress.template_review(self.items())
        self.assertEqual(rows[0].kind, stpl.ACTIVITY)
        self.assertEqual(rows[-1].kind, stpl.LIBRARY)
        events = next(r for r in rows if r.name == "Event organisation")
        self.assertIn("sensitive", events.hint)
        storage.review_template_item(self.db, self.org, rows[0].id, "demo", stpl.KEPT)
        self.assertEqual(len(progress.template_review(self.items())), len(rows) - 1)
        with self.assertRaises(ValueError):
            storage.review_template_item(self.db, self.org, 9999, "demo", stpl.KEPT)

    def test_review_needs_edit_rights(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = storage.connect(str(Path(tmp) / "t.db"))
            root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
            for name in ("ada", "vic"):
                auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
            org = storage.add_organisation(db, root, "Club", "association", owner="ada")
            storage.add_member(db, org, "vic", "viewer", "ada")
            wa.apply(db, org, "ada", template_answers())
            first = storage.list_template_items(db, org)[0]
            with self.assertRaises(access.AccessDenied):
                storage.review_template_item(db, org, first["id"], "vic", stpl.KEPT)
            storage.review_template_item(db, org, first["id"], "ada", stpl.KEPT)
            db.close()

    def test_onboarding_step_follows_the_review(self):
        import dashboard
        wa.apply(self.db, self.org, "demo", template_answers())
        step = next(s for s in progress.onboarding_steps(dashboard.collect(self.db, self.org))
                    if s.key == "template")
        self.assertFalse(step.done)
        for item in self.items():
            storage.review_template_item(self.db, self.org, item["id"], "demo", stpl.KEPT)
        step = next(s for s in progress.onboarding_steps(dashboard.collect(self.db, self.org))
                    if s.key == "template")
        self.assertTrue(step.done)

    def test_preview_names_the_template(self):
        self.assertEqual(wa.preview(self.db, self.org, template_answers())["template"],
                         T.name)
        self.assertEqual(wa.preview(self.db, self.org, complete())["template"], "")

    def test_library_types_exist(self):
        for doc_type in T.library_drafts:
            self.assertIn(doc_type, library.TEMPLATE_TYPES)


if __name__ == "__main__":
    unittest.main()
