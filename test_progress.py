"""Tests of progress.py: onboarding checklist, urgent deadlines, wizard result summary and
recent activity."""
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

import audit
import dashboard
import progress
import storage
import wizard_apply as wa
import wizard_rules as wr
from test_wizard import complete


class OnboardingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self.tmp.name, "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def steps(self):
        return progress.onboarding_steps(dashboard.collect(self.db, self.org))

    def test_new_account_starts_with_the_organisation_details(self):
        steps = self.steps()
        self.assertEqual([s.key for s in steps][:5],
                         ["org", "wizard", "ropa", "processors", "notice"])
        self.assertEqual(progress.current_step(steps).key, "org")
        self.assertEqual(progress.onboarding_progress(steps)[0], 0)
        self.assertFalse(progress.onboarding_complete(steps))
        self.assertTrue(steps[-1].optional)  # invite the team

    def test_steps_follow_the_data(self):
        storage.update_organisation(self.db, self.org, "demo", address="Rue 1", town="Lausanne")
        self.assertEqual(progress.current_step(self.steps()).key, "wizard")
        storage.save_wizard(self.db, self.org, "demo", complete(), 9)
        wa.apply(self.db, self.org, "demo", complete())
        steps = self.steps()
        self.assertEqual(progress.current_step(steps).key, "ropa")  # drafts to review
        for activity in storage.list_activities(self.db, self.org):
            storage.update_activity(self.db, self.org, activity["id"], "demo", status="active")
        self.assertEqual(progress.current_step(self.steps()).key, "processors")

    def test_optional_step_does_not_block_completion(self):
        steps = [progress.OnboardingStep("a", "A", "", "", True),
                 progress.OnboardingStep("b", "B", "", "", False, optional=True)]
        self.assertEqual(progress.onboarding_progress(steps), (1, 1))
        self.assertTrue(progress.onboarding_complete(steps))
        self.assertIsNone(progress.current_step(steps))

    def test_urgent_request_with_countdown(self):
        storage.add_case(self.db, "Jean Test", date.today() - timedelta(days=27), "GDPR",
                         org_id=self.org)
        storage.add_case(self.db, "Far Away", date.today(), "GDPR", org_id=self.org)
        items = progress.urgent_items(dashboard.collect(self.db, self.org))
        self.assertEqual(len(items), 1)
        self.assertIn("Jean Test", items[0].text)
        self.assertRegex(items[0].countdown, r"left|due today")

    def test_percent_and_counts(self):
        areas = [dashboard.Area("a", "A", dashboard.DONE, "", ""),
                 dashboard.Area("b", "B", dashboard.TODO, "", ""),
                 dashboard.Area("c", "C", dashboard.CHECK, "", ""),
                 dashboard.Area("d", "D", dashboard.SOON, "", "")]
        self.assertEqual(progress.percent_in_order(areas), 33)
        self.assertEqual(progress.status_counts(areas),
                         {dashboard.TODO: 1, dashboard.CHECK: 1, dashboard.DONE: 1})
        self.assertEqual(progress.percent_in_order([]), 0)

    def test_recent_activity_newest_first(self):
        audit.record(self.db, "privacy notice approved", user_id="u1", org_id=self.org)
        audit.record(self.db, "setup wizard confirmed", user_id="u1", org_id=self.org)
        rows = progress.recent_activity(self.db, self.org, lambda conn, uid: "Ana")
        self.assertEqual(rows[0][1], "Setup wizard confirmed")
        self.assertEqual(rows[0][0], "just now")
        self.assertEqual(rows[0][2], "Ana")


class AgoTest(unittest.TestCase):
    def test_texts(self):
        now = datetime(2026, 12, 13, 12, 0)
        self.assertEqual(progress.ago("2026-12-13T11:30:00", now), "30 min ago")
        self.assertEqual(progress.ago("2026-12-13T09:00:00", now), "3 h ago")
        self.assertEqual(progress.ago("2026-12-12T09:00:00", now), "yesterday")
        self.assertEqual(progress.ago("2026-12-09T09:00:00", now), "4 days ago")
        self.assertEqual(progress.ago("2026-11-01T09:00:00", now), "2026-11-01")
        self.assertEqual(progress.ago("not a date", now), "not a date")


class WizardSummaryTest(unittest.TestCase):
    def test_groups_badges_and_actions(self):
        findings = wr.evaluate(complete(eu_target="unsure"))
        badges = dict(progress.law_badges(findings))
        self.assertEqual(badges["FADP"], wr.APPLIES)
        self.assertEqual(badges["GDPR"], wr.TO_REVIEW)
        rows = progress.result_rows(findings)
        self.assertEqual(list(rows), [key for key, _ in progress.GROUPS])
        to_check = {row.key for row in rows[progress.TO_CHECK]}
        self.assertIn("gdpr", to_check)  # a law to check is listed so the DPO can be asked
        self.assertTrue(all(row.ask_dpo for row in rows[progress.TO_CHECK]))
        self.assertNotIn("fadp", {r.key for group in rows.values() for r in group})
        notice = next(r for r in rows[progress.REQUIRED] if r.key == "privacy_notice")
        self.assertEqual(notice.action_page, "modules/privacy_notices.py")
        self.assertTrue(all(not r.action_label for r in rows[progress.NOT_NEEDED]))
        counts = progress.summary_counts(findings)
        self.assertEqual(sum(counts.values()),
                         len(findings) - sum(1 for f in findings if f.key in progress.LAW_KEYS
                                              and f.status != wr.TO_REVIEW))

    def test_unsure_questions_exclude_results_to_check(self):
        answers = complete(eu_target="unsure")
        findings = wr.evaluate(answers)
        rows = progress.result_rows(findings)
        from_rows = {progress.dpo_question(r) for r in rows[progress.TO_CHECK]}
        rest = progress.unsure_questions(answers, findings)
        self.assertFalse(from_rows & set(rest))
        self.assertTrue(all(q.startswith("I don't know") for q in rest))
        self.assertEqual(set(wr.dpo_questions(answers, findings)), from_rows | set(rest))


if __name__ == "__main__":
    unittest.main()
