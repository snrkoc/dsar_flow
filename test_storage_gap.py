"""Tests for the gap analysis in storage.py: drafts, answers, approval snapshot, roles, audit."""
import tempfile
import unittest
from pathlib import Path

import access
import audit
import auth
import gap
import gap_catalogue as gc
import storage

PW = "Correct-Horse-9-Battery"


def answer_all(db, org, check_id, user, value=gc.YES):
    for item in gc.QUESTIONS:
        storage.save_gap_answer(db, org, check_id, user, item.key, value)


class GapStorageTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()

    def test_draft_answer_approve(self):
        db, org = self.db, self.org
        check_id = storage.start_gap_check(db, org, "demo")
        draft = storage.gap_draft(db, org)
        self.assertEqual(draft["id"], check_id)
        self.assertRegex(draft["ref"], r"^GA-\d{4}-01$")
        with self.assertRaises(ValueError):  # one draft at a time
            storage.start_gap_check(db, org, "demo")
        storage.save_gap_answer(db, org, check_id, "demo", "rt_find", gc.UNSURE)
        storage.save_gap_answer(db, org, check_id, "demo", "rt_find", gc.NO)  # changed
        self.assertEqual(storage.gap_draft(db, org)["answers"]["rt_find"]["answer"], gc.NO)
        with self.assertRaises(ValueError):  # not every question answered
            storage.approve_gap_check(db, org, check_id, "demo")
        answer_all(db, org, check_id, "demo")
        score = storage.approve_gap_check(db, org, check_id, "demo")
        latest = storage.latest_gap_check(db, org)
        self.assertEqual((latest["status"], latest["score"]), ("approved", score))
        self.assertEqual(latest["approved_by"], "demo")
        self.assertEqual(len(latest["snapshot"]), len(gc.ITEMS))
        self.assertIn("critical", latest["counts"])
        self.assertIsNone(storage.gap_draft(db, org))
        results = storage.gap_results(db, org, latest)
        self.assertEqual(gap.score(results), score)
        with self.assertRaises(ValueError):  # approved checks are frozen
            storage.save_gap_answer(db, org, check_id, "demo", "rt_find", gc.NO)
        with self.assertRaises(ValueError):
            storage.discard_gap_draft(db, org, check_id, "demo")

    def test_snapshot_is_frozen(self):
        db, org = self.db, self.org
        check_id = storage.start_gap_check(db, org, "demo")
        answer_all(db, org, check_id, "demo")
        storage.approve_gap_check(db, org, check_id, "demo")
        before = storage.gap_results(db, org, storage.latest_gap_check(db, org))
        storage.add_processor(db, org, "demo", "Mailchimp")
        after = storage.gap_results(db, org, storage.latest_gap_check(db, org))
        self.assertEqual([r.result for r in before], [r.result for r in after])
        live = storage.gap_results(db, org)
        self.assertEqual(next(r for r in live if r.key == "pr_dpa").result, gap.GAP)

    def test_discard_and_history(self):
        db, org = self.db, self.org
        first = storage.start_gap_check(db, org, "demo")
        storage.save_gap_answer(db, org, first, "demo", "rt_find", gc.YES)
        storage.discard_gap_draft(db, org, first, "demo")
        self.assertIsNone(storage.gap_draft(db, org))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM gap_answers").fetchone()[0], 0)
        for _ in range(2):
            check_id = storage.start_gap_check(db, org, "demo")
            answer_all(db, org, check_id, "demo")
            storage.approve_gap_check(db, org, check_id, "demo")
        checks = storage.list_gap_checks(db, org)
        self.assertEqual(len(checks), 2)
        self.assertEqual(checks[0]["id"], storage.latest_gap_check(db, org)["id"])

    def test_bad_input_and_other_org(self):
        db, org = self.db, self.org
        other = storage.add_organisation(db, "demo", "Other", "association")
        check_id = storage.start_gap_check(db, org, "demo")
        with self.assertRaises(ValueError):
            storage.save_gap_answer(db, org, check_id, "demo", "pr_dpa", gc.YES)
        with self.assertRaises(ValueError):
            storage.save_gap_answer(db, other, check_id, "demo", "rt_find", gc.YES)
        with self.assertRaises(ValueError):
            storage.save_gap_answer(db, org, check_id, "", "rt_find", gc.YES)

    def test_deleting_the_organisation_removes_checks(self):
        db, org = self.db, self.org
        check_id = storage.start_gap_check(db, org, "demo")
        storage.save_gap_answer(db, org, check_id, "demo", "rt_find", gc.YES)
        storage.delete_organisation(db, org, "demo", "Asso Test")
        for table in ("gap_checks", "gap_answers"):
            self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)


class GapAccessTest(unittest.TestCase):
    """With accounts: roles and the audit log."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        for name in ("ada", "eve", "rex", "vic"):
            auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner="ada")
        storage.add_member(db, self.org, "eve", "editor", "ada")
        storage.add_member(db, self.org, "rex", "reporter", "ada")
        storage.add_member(db, self.org, "vic", "viewer", "ada")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_roles(self):
        db, org = self.db, self.org
        for user in ("ada", "eve"):
            self.assertTrue(storage.gap_may_edit(db, org, user))
        for user in ("vic", "rex"):
            self.assertFalse(storage.gap_may_edit(db, org, user))
        for user in ("vic", "rex", self.root):
            with self.assertRaises(access.AccessDenied):
                storage.start_gap_check(db, org, user)
        check_id = storage.start_gap_check(db, org, "eve")
        for user in ("vic", "rex", self.root):
            with self.assertRaises(access.AccessDenied):
                storage.save_gap_answer(db, org, check_id, user, "rt_find", gc.YES)
            with self.assertRaises(access.AccessDenied):
                storage.approve_gap_check(db, org, check_id, user)
        answer_all(db, org, check_id, "eve")
        storage.approve_gap_check(db, org, check_id, "ada")
        self.assertEqual(storage.latest_gap_check(db, org)["approved_by"], "Ada (Org Admin)")
        actions = [e["action"] for e in audit.entries(db, org_id=org, limit=2)]
        self.assertIn("approved (score", actions[0])
        self.assertIsNone(audit.verify_chain(db))


class GapLinksTest(unittest.TestCase):
    """Dashboard card, compliance report section and reminders digest."""

    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "demo", "Asso Test", "association")

    def tearDown(self):
        self.db.close()

    def approve(self, value=gc.NO):
        check_id = storage.start_gap_check(self.db, self.org, "demo")
        answer_all(self.db, self.org, check_id, "demo", value)
        storage.approve_gap_check(self.db, self.org, check_id, "demo")
        return storage.latest_gap_check(self.db, self.org)

    def test_dashboard_card_not_counted(self):
        import dashboard
        import progress
        data = dashboard.collect(self.db, self.org)
        areas = dashboard.areas(data)
        card = next(a for a in areas if a.key == "gap")
        self.assertEqual(card.status, dashboard.CHECK)
        self.assertEqual(card.page, "modules/gap_analysis.py")
        without = [a for a in areas if a.key != "gap"]
        self.assertEqual(dashboard.score(areas), dashboard.score(without))
        self.assertEqual(progress.status_counts(areas), progress.status_counts(without))
        self.approve()
        card = next(a for a in dashboard.areas(dashboard.collect(self.db, self.org))
                    if a.key == "gap")
        self.assertEqual(card.status, dashboard.TODO)  # critical gaps open
        self.assertIn("critical", str(card.detail))

    def test_report_section(self):
        import audit_report
        from datetime import date
        start, end = audit_report.default_period(date.today())
        data = audit_report.collect(self.db, self.org, start, end)
        report = audit_report.build(data, "Demo")
        section = next(s for s in report.sections if s.key == "gap")
        self.assertEqual(section.empty, "No gap analysis approved yet.")
        self.approve()
        report = audit_report.build(audit_report.collect(self.db, self.org, start, end), "Demo")
        section = next(s for s in report.sections if s.key == "gap")
        labels = [label for label, _value in section.facts]
        self.assertIn("Gap score", labels)
        self.assertTrue(any(str(b).startswith("Critical: ") for b in section.bullets))
        audit_report.to_pdf(report)  # renders

    def test_reminders(self):
        import reminders
        from datetime import date, timedelta
        self.assertEqual(reminders.gap_due(self.db), [])  # never run: the dashboard asks
        latest = self.approve(gc.YES)
        due = gap.next_due(latest["approved_at"])
        self.assertEqual(reminders.gap_due(self.db, due - timedelta(days=31)), [])
        items = reminders.gap_due(self.db, due - timedelta(days=10))
        self.assertEqual([i["org_id"] for i in items], [self.org])
        self.assertIn("gap analysis is due", str(items[0]["text"]))


if __name__ == "__main__":
    unittest.main()
