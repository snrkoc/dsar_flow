"""Tests of the setup wizard: questions, rules, drafts, saved answers and the dashboard."""
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

import dashboard
import registre_catalogue as cat
import registre_check as rc
import storage
import tools_catalogue as tc
import wizard_apply as wa
import wizard_flow as wf
import wizard_rules as wr


def complete(**overrides) -> dict:
    """A small Vaud association that answered every question."""
    answers = {
        "legal_form": "association", "use_template": "no", "sector": "social_health",
        "canton": "VD", "public_task": "no",
        "headcount": {"full_time": 2, "part_time": 3, "volunteers": 30},
        "sens_health": "yes", "sens_health_groups": ["beneficiaries"], "sens_beliefs": "no",
        "sens_social_aid": "no", "sens_prosecution": "no", "sens_biometric": "no",
        "sens_large_scale": "no", "profiling": "no",
        "tools_office": ["infomaniak"], "tools_newsletter": ["mailchimp"], "tools_payment": [],
        "tools_admin": ["fiduciary"], "tools_online": [], "tools_other": "",
        "web_host": "Hostpoint", "it_support": "no",
        "eu_office": "no", "eu_target": "no", "eu_tracking": "no", "partners_abroad": "no",
        "website_url": "https://asso.example.ch", "site_features": ["statistics"],
        "privacy_contact": "info@asso.example.ch", "notice_language": "fr",
        "responsible_name": "Ana Muster", "acts_as_processor": "no", "castrum_adviser": "yes",
    }
    for key in wf.GROUP_QUESTIONS:
        if wf.group_shown(answers, key):
            answers[f"group_{key}"] = "yes" if key in (
                "members", "volunteers", "staff", "beneficiaries", "newsletter",
                "website") else "no"
    answers.update(overrides)
    return answers


class FlowTest(unittest.TestCase):
    def test_complete_answers_leave_nothing_missing(self):
        self.assertEqual(wf.missing(complete()), [])
        done, total = wf.progress(complete())
        self.assertEqual(done, total)
        self.assertEqual(wf.first_open_step(complete()), wf.LAST_QUESTION_STEP + 1)

    def test_questions_show_only_when_they_apply(self):
        answers = {"legal_form": "association"}
        ids = {q.id for q in wf.visible(answers)}
        self.assertIn("group_donors", ids)
        self.assertNotIn("group_customers", ids)  # companies only
        self.assertNotIn("sens_health", ids)  # no group of people yet
        self.assertNotIn("website_url", ids)
        answers = {"legal_form": "sa", "group_customers": "yes", "group_website": "yes"}
        ids = {q.id for q in wf.visible(answers)}
        self.assertIn("group_customers", ids)
        self.assertNotIn("group_donors", ids)
        self.assertIn("sens_health", ids)
        self.assertIn("website_url", ids)
        self.assertNotIn("sens_large_scale", ids)  # only once sensitive data is reported

    def test_dont_know_counts_as_an_answer(self):
        answers = complete(eu_target="unsure")
        self.assertEqual(wf.missing(answers), [])

    def test_clean_answers_refuses_unknown_ids_and_values(self):
        with self.assertRaises(ValueError):
            wf.clean_answers({"nonsense": "yes"})
        with self.assertRaises(ValueError):
            wf.clean_answers({"eu_office": "maybe"})
        with self.assertRaises(ValueError):
            wf.clean_answers({"tools_office": ["unknown_tool"]})
        with self.assertRaises(ValueError):
            wf.clean_answers({"headcount": {"full_time": -1}})
        with self.assertRaises(ValueError):
            wf.clean_answers({"web_host": "a\x00b"})
        self.assertEqual(wf.clean_answers({"web_host": "  Hostpoint "})["web_host"], "Hostpoint")

    def test_suggestions_from_earlier_answers(self):
        answers = {"headcount": {"volunteers": 5}, "sector": "religious"}
        self.assertEqual(wf.suggested(wf.BY_ID["group_volunteers"], answers), "yes")
        self.assertEqual(wf.suggested(wf.BY_ID["sens_beliefs"], answers), "yes")
        self.assertIsNone(wf.suggested(wf.BY_ID["group_staff"], answers))

    def test_defaults_come_from_the_organisation(self):
        answers = wf.defaults({"legal_form": "foundation", "contact_email": "a@b.ch",
                               "responsible_name": "Ana"})
        self.assertEqual(answers, {"legal_form": "foundation", "privacy_contact": "a@b.ch",
                                   "responsible_name": "Ana"})

    def test_every_catalogue_entry_has_a_question_and_valid_fields(self):
        self.assertEqual(set(wf.GROUP_QUESTIONS), set(cat.CATALOGUE))
        for key in cat.CATALOGUE:
            fiche = cat.draft_fiche(key)
            self.assertTrue(set(fiche["data_subjects"]) <= set(rc.DATA_SUBJECTS), key)

    def test_tool_catalogue_uses_known_service_types(self):
        import processors as pr
        for name, group, service_type, _country in tc.TOOLS.values():
            self.assertIn(group, tc.GROUPS, name)
            self.assertIn(service_type, pr.SERVICE_TYPES, name)


class RulesTest(unittest.TestCase):
    def results(self, **overrides):
        return wr.by_key(wr.evaluate(complete(**overrides)))

    def test_small_association_without_large_scale_is_exempt(self):
        found = self.results()
        self.assertEqual(found["fadp"].status, wr.APPLIES)
        self.assertEqual(found["ropa_fadp"].status, rc.EXEMPT)
        self.assertEqual(found["gdpr"].status, wr.NOT_APPLICABLE)
        self.assertEqual(found["eu_rep"].status, wr.NOT_APPLICABLE)
        self.assertEqual(found["dpia"].status, wr.NOT_REQUIRED)
        self.assertEqual(found["canton"].status, wr.NOT_APPLICABLE)

    def test_large_scale_sensitive_data_requires_record_and_dpia(self):
        found = self.results(sens_large_scale="yes")
        self.assertEqual(found["ropa_fadp"].status, rc.REQUIRED)
        self.assertIn("OPDo art. 24 let. a", str(found["ropa_fadp"].reasons))
        self.assertEqual(found["dpia"].status, wr.REQUIRED)
        self.assertIn("FADP art. 22 para. 1 and para. 2 let. a", str(found["dpia"].reasons))

    def test_250_people_require_a_record(self):
        found = self.results(headcount={"full_time": 10, "volunteers": 240})
        self.assertEqual(found["ropa_fadp"].status, rc.REQUIRED)

    def test_gdpr_targeting_the_eu(self):
        found = self.results(eu_target="yes")
        self.assertEqual(found["gdpr"].status, wr.APPLIES)
        self.assertIn("GDPR art. 3 para. 2 let. a", str(found["gdpr"].reasons))
        self.assertEqual(found["eu_rep"].status, wr.TO_REVIEW)  # art. 27 para. 2 exception
        self.assertEqual(found["ropa_gdpr"].status, rc.REQUIRED)  # lists kept all year

    def test_gdpr_with_eu_office_needs_no_representative(self):
        found = self.results(eu_office="yes")
        self.assertEqual(found["gdpr"].status, wr.APPLIES)
        self.assertEqual(found["eu_rep"].status, wr.NOT_APPLICABLE)

    def test_unsure_answers_go_to_the_dpo(self):
        answers = complete(eu_tracking="unsure", public_task="unsure")
        findings = wr.evaluate(answers)
        found = wr.by_key(findings)
        self.assertEqual(found["gdpr"].status, wr.TO_REVIEW)
        self.assertEqual(found["canton"].status, wr.TO_REVIEW)
        questions = wr.dpo_questions(answers, findings)
        self.assertTrue(any("EU data protection law" in q for q in questions))
        self.assertTrue(any("follow what visitors do" in q for q in questions))
        self.assertEqual(len(questions), len(set(questions)))

    def test_vaud_law_only_for_public_tasks(self):
        found = self.results(public_task="yes")
        self.assertEqual(found["canton"].status, wr.TO_REVIEW)
        self.assertIn("LPrD (VD) art. 3 para. 2 let. e", str(found["canton"].reasons))

    def test_membership_of_a_church_is_sensitive(self):
        answers = complete(sector="religious", sens_beliefs="yes")
        by_group = wr.sensitive_by_group(answers)
        self.assertIn("beliefs", by_group["members"])
        self.assertIn("health", by_group["beneficiaries"])
        self.assertNotIn("beliefs", by_group["beneficiaries"])

    def test_foreign_providers_are_flagged_not_judged(self):
        found = self.results()
        reasons = str(found["processors"].reasons)
        self.assertIn("Mailchimp", reasons)
        self.assertIn("possible disclosure abroad", reasons)
        self.assertNotIn("Infomaniak", reasons.split("Provider based abroad")[1].split(".")[0])
        self.assertIn("Hostpoint", reasons)  # country unknown

    def test_cookie_notice(self):
        self.assertEqual(self.results()["cookie_notice"].status, wr.REQUIRED)
        self.assertEqual(self.results(site_features=["none"])["cookie_notice"].status,
                         wr.RECOMMENDED)
        self.assertEqual(self.results(group_website="no")["cookie_notice"].status,
                         wr.NOT_APPLICABLE)

    def test_dpo_required_check_under_gdpr_with_large_scale(self):
        self.assertEqual(self.results()["dpo"].status, wr.RECOMMENDED)
        self.assertEqual(self.results(eu_target="yes", sens_large_scale="yes")["dpo"].status,
                         wr.TO_REVIEW)

    def test_every_reference_is_written_in_full(self):
        for finding in wr.evaluate(complete(eu_target="yes", sens_large_scale="yes",
                                            group_youth_activities="yes")):
            for _text, reference in finding.reasons:
                if reference:
                    self.assertRegex(reference, r"(FADP|GDPR|OPDo|LTC|LPrD).*art\.", finding.key)
                    self.assertNotIn("nLPD", reference)


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self.tmp.name, "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_save_and_resume(self):
        storage.save_wizard(self.db, self.org, "demo", {"legal_form": "association"}, 2)
        session = storage.get_wizard(self.db, self.org)
        self.assertEqual(session["answers"], {"legal_form": "association"})
        self.assertEqual(session["step"], 2)
        self.assertEqual(session["status"], "in_progress")
        with self.assertRaises(ValueError):
            storage.save_wizard(self.db, self.org, "demo", {"nonsense": 1}, 2)

    def test_apply_creates_drafts_once(self):
        answers = complete()
        storage.save_wizard(self.db, self.org, "demo", answers, 9)
        created = wa.apply(self.db, self.org, "demo", answers, today=date(2027, 1, 10))
        self.assertEqual(len(created["activities"]), 6)
        self.assertEqual(created["processors"], ["Infomaniak", "Mailchimp",
                                                 "Fiduciary or external accountant",
                                                 "Hostpoint"])
        activities = storage.list_activities(self.db, self.org)
        self.assertTrue(all(a["status"] == "draft" for a in activities))
        support = next(a for a in activities if a["name"] == "Beneficiary support")
        self.assertEqual(support["sensitive"], ["health"])
        mailchimp = next(p for p in storage.list_processors(self.db, self.org)
                         if p["name"] == "Mailchimp")
        self.assertEqual(mailchimp["provider_country"], "United States")
        self.assertFalse(mailchimp["hosting_country"])
        self.assertEqual(mailchimp["contract_status"], "missing")
        newsletter = next(a for a in activities if a["name"] == "Newsletter")
        self.assertEqual(mailchimp["activity_ids"], [newsletter["id"]])
        org = storage.get_organisation(self.db, self.org)
        self.assertEqual(org["gdpr_applies"], "no")
        self.assertEqual(org["adviser_name"], "Castrum DPO")
        self.assertEqual(org["responsible_name"], "Ana Muster")
        check = storage.latest_register_check(self.db, self.org)
        self.assertEqual(check["result_nlpd"], rc.EXEMPT)
        self.assertEqual(check["reference_year"], 2027)
        privacy = storage.get_notice_settings(self.db, self.org, "privacy")
        self.assertEqual(privacy["website"], "https://asso.example.ch")
        self.assertEqual(privacy["contact"], "info@asso.example.ch")
        session = storage.get_wizard(self.db, self.org)
        self.assertEqual(session["status"], "confirmed")
        self.assertEqual(session["rule_version"], wr.RULE_VERSION)

        again = wa.apply(self.db, self.org, "demo", answers)
        self.assertEqual((again["activities"], again["processors"]), ([], []))
        self.assertEqual(len(storage.list_activities(self.db, self.org)), 6)

    def test_apply_writes_drafts_in_the_documents_language(self):
        storage.update_organisation(self.db, self.org, "demo", canton="VD")  # French by default
        answers = complete()
        created = wa.apply(self.db, self.org, "demo", answers, today=date(2027, 1, 10))
        self.assertIn("Soutien aux bénéficiaires", created["activities"])
        activities = storage.list_activities(self.db, self.org)
        support = next(a for a in activities if a["name"] == "Soutien aux bénéficiaires")
        self.assertEqual(support["purpose"],
                         "Soutenir les personnes qui bénéficient des services")
        self.assertEqual(support["data_subjects"], ["beneficiaries"])  # keys stay codes
        mailchimp = next(p for p in storage.list_processors(self.db, self.org)
                         if p["name"] == "Mailchimp")
        self.assertTrue(mailchimp["activity_ids"])
        self.assertTrue(mailchimp["note"].startswith("Ajouté par l'assistant"))
        again = wa.apply(self.db, self.org, "demo", answers)
        self.assertEqual(again["activities"], [])

    def test_apply_keeps_what_a_person_already_wrote(self):
        storage.add_activity(self.db, self.org, "demo", "Newsletter", "Our own purpose",
                             status="active")
        storage.save_notice_settings(self.db, self.org, "privacy", "demo",
                                     {"website": "https://own.ch"})
        answers = complete()
        wa.apply(self.db, self.org, "demo", answers)
        newsletter = [a for a in storage.list_activities(self.db, self.org)
                      if a["name"] == "Newsletter"]
        self.assertEqual(len(newsletter), 1)
        self.assertEqual(newsletter[0]["purpose"], "Our own purpose")
        self.assertEqual(storage.get_notice_settings(self.db, self.org, "privacy")["website"],
                         "https://own.ch")

    def test_apply_refuses_unfinished_answers(self):
        with self.assertRaises(ValueError):
            wa.apply(self.db, self.org, "demo", {"legal_form": "association"})

    def test_changing_answers_reopens_the_wizard(self):
        answers = complete()
        wa.apply(self.db, self.org, "demo", answers)
        storage.save_wizard(self.db, self.org, "demo", answers, 9)
        self.assertEqual(storage.get_wizard(self.db, self.org)["status"], "confirmed")
        storage.save_wizard(self.db, self.org, "demo", complete(eu_target="yes"), 9)
        self.assertEqual(storage.get_wizard(self.db, self.org)["status"], "in_progress")


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self.tmp.name, "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def data(self):
        return dashboard.collect(self.db, self.org)

    def test_first_step_is_the_wizard(self):
        step = dashboard.next_step(self.data())
        self.assertEqual(step.page, "modules/wizard.py")
        statuses = {a.key: a.status for a in dashboard.areas(self.data())}
        self.assertEqual(statuses["profile"], dashboard.TODO)

    def test_after_the_wizard_sensitive_drafts_come_first(self):
        wa.apply(self.db, self.org, "demo", complete())
        step = dashboard.next_step(self.data())
        self.assertIn("Beneficiary support", step.text)
        areas = dashboard.areas(self.data())
        self.assertEqual([a.status for a in areas],
                         sorted((a.status for a in areas), key=dashboard.STATUS_ORDER.get))

    def test_dpo_question_comes_before_the_drafts(self):
        wa.apply(self.db, self.org, "demo", complete(eu_target="unsure"))
        step = dashboard.next_step(self.data())
        self.assertIn("Ask your DPO", step.text)

    def test_request_due_soon_comes_first(self):
        wa.apply(self.db, self.org, "demo", complete())
        storage.add_case(self.db, "Jean Test", date.today() - timedelta(days=27), "GDPR",
                         org_id=self.org)
        step = dashboard.next_step(self.data())
        self.assertIn("Jean Test", step.text)

    def test_processors_then_notice_once_drafts_are_active(self):
        wa.apply(self.db, self.org, "demo", complete())
        for activity in storage.list_activities(self.db, self.org):
            storage.update_activity(self.db, self.org, activity["id"], "demo", status="active")
        step = dashboard.next_step(self.data())
        self.assertEqual(step.page, "modules/processors.py")
        done, counted = dashboard.score(dashboard.areas(self.data(), datetime.now()))
        self.assertLess(done, counted)


if __name__ == "__main__":
    unittest.main()
