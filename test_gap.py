"""Tests for the gap analysis rules (gap.py) and catalogue (gap_catalogue.py)."""
import re
import unittest
from datetime import date, datetime

import gap
import gap_catalogue as gc
import i18n
import security_catalogue as sc


def base_data(**overrides) -> dict:
    """The shape of dashboard.collect, for an organisation with nothing recorded."""
    data = {"org": {"gdpr_applies": "unsure"}, "wizard": None, "check": None, "activities": [],
            "processors": [], "privacy_versions": [], "cookie_versions": [],
            "cookie_settings": None, "cases": [], "incidents": [], "incident_notices": {},
            "security": None, "dpia": None, "consent": None, "members": [], "library": None,
            "template_items": []}
    data.update(overrides)
    return data


def answers(value: str) -> dict:
    return {item.key: {"answer": value} for item in gc.QUESTIONS}


NOW = datetime(2026, 12, 17, 10, 0)
REF = re.compile(r"^(FADP|OPDo|GDPR) art\. \d+[a-z]?( |$)|^Good practice under the FADP$")


class CatalogueTest(unittest.TestCase):
    def test_every_item_is_complete(self):
        keys = [item.key for item in gc.ITEMS]
        self.assertEqual(len(keys), len(set(keys)))
        for item in gc.ITEMS:
            self.assertIn(item.theme, gc.THEME_KEYS, item.key)
            self.assertIn(item.priority, gc.PRIORITY_LABELS, item.key)
            self.assertTrue(item.title and item.why and item.fadp, item.key)
            for ref in item.fadp + item.gdpr:
                self.assertRegex(ref, REF, item.key)
                self.assertNotIn("nLPD", ref)
            if item.kind == gc.QUESTION:
                self.assertTrue(item.question.endswith("?") and item.hint, item.key)
            if item.module:
                self.assertIn(item.module, gc.PAGES)
                self.assertTrue(item.action, item.key)

    def test_every_theme_has_items(self):
        for theme in gc.THEMES:
            self.assertTrue([i for i in gc.ITEMS if i.theme == theme.key], theme.key)

    def test_critical_items_cite_the_criminal_provision(self):
        """Rule G-PR: a Critical item cites FADP art. 60 or art. 61."""
        for item in gc.ITEMS:
            if item.priority == gc.CRITICAL:
                self.assertTrue(any("art. 60" in r or "art. 61" in r for r in item.fadp),
                                item.key)


class FactsTest(unittest.TestCase):
    def test_empty_organisation(self):
        found = gap.facts(base_data(), NOW)
        self.assertEqual(found["rec_ropa"][0], gap.GAP)
        self.assertEqual(found["rec_retention"][0], gap.NOT_RELEVANT)
        self.assertEqual(found["tr_notice"][0], gap.GAP)
        self.assertEqual(found["pr_dpa"][0], gap.NOT_RELEVANT)
        self.assertEqual(found["rt_on_time"][0], gap.OK)
        self.assertEqual(found["sec_essential"][0], gap.GAP)
        self.assertEqual(found["pj_dpia"][0], gap.NOT_RELEVANT)
        auto = {i.key for i in gc.ITEMS if i.kind == gc.AUTO}
        self.assertEqual(set(found), auto)

    def test_activities_and_retention(self):
        activities = [
            {"name": "Members", "status": "active",
             "data_categories": [{"category": "x", "retention": "5 years"}]},
            {"name": "Donors", "status": "draft", "data_categories": [{"category": "y"}]}]
        found = gap.facts(base_data(activities=activities), NOW)
        self.assertEqual(found["rec_ropa"][0], gap.PARTLY)
        result, detail = found["rec_retention"]
        self.assertEqual(result, gap.PARTLY)
        self.assertIn("Donors", detail)
        self.assertIsInstance(detail, i18n.LazyText)

    def test_processors(self):
        processors = [
            {"id": 1, "name": "Infomaniak", "contract_status": "signed",
             "security_checked": "yes", "hosting_country": "Switzerland"},
            {"id": 2, "name": "Mailchimp", "contract_status": "missing",
             "security_checked": "no", "hosting_country": "India", "safeguard": ""}]
        found = gap.facts(base_data(processors=processors), NOW)
        self.assertEqual(found["pr_dpa"][0], gap.GAP)
        self.assertIn("Mailchimp", found["pr_dpa"][1])
        self.assertNotIn("Infomaniak", found["pr_dpa"][1])
        self.assertEqual(found["pr_security"][0], gap.GAP)
        self.assertEqual(found["pr_abroad"][0], gap.GAP)
        processors[1].update(contract_status="online_terms", security_checked="yes",
                             safeguard="standard_clauses")
        found = gap.facts(base_data(processors=processors), NOW)
        self.assertEqual([found[k][0] for k in ("pr_dpa", "pr_security", "pr_abroad")],
                         [gap.OK] * 3)

    def test_overdue_request(self):
        cases = [{"status": "new", "due": "2026-12-01"}, {"status": "closed", "due": "2026-01-01"}]
        self.assertEqual(gap.facts(base_data(cases=cases), NOW)["rt_on_time"][0], gap.GAP)

    def test_security_measures(self):
        rows = [{"key": "D3", "status": "done", "answer": "yes", "computed": False,
                 "level": sc.ESSENTIAL},
                {"key": "F2", "status": "partly", "answer": "partly", "computed": False,
                 "level": sc.ESSENTIAL},
                {"key": "G6", "status": "open", "answer": "", "computed": False,
                 "level": sc.ESSENTIAL}]
        found = gap.facts(base_data(security=rows), NOW)
        self.assertEqual(found["sec_backup"][0], gap.OK)
        self.assertEqual(found["br_staff"][0], gap.PARTLY)
        self.assertEqual(found["pj_default"][0], gap.GAP)
        self.assertEqual(found["gov_confidentiality"][0], gap.GAP)  # G1 not in the rows


class RulesTest(unittest.TestCase):
    def test_answers_and_results(self):
        results = gap.evaluate(base_data(), answers(gc.YES), NOW)
        self.assertEqual(len(results), len(gc.ITEMS))
        for r in results:
            if r.kind == gc.QUESTION:
                self.assertEqual(r.result, gap.OK)
        unsure = gap.evaluate(base_data(), answers(gc.UNSURE), NOW)
        self.assertTrue(all(r.result == gap.TO_CHECK for r in unsure if r.kind == gc.QUESTION))
        empty = gap.evaluate(base_data(), {}, NOW)
        self.assertFalse(gap.ready_to_approve(empty))
        self.assertTrue(gap.ready_to_approve(unsure))
        self.assertEqual(gap.counts(empty)["open_questions"], len(gc.QUESTIONS))

    def test_check_answer(self):
        self.assertEqual(gap.check_answer("rt_find", "yes", "ignored"), ("rt_find", "yes", ""))
        with self.assertRaises(ValueError):
            gap.check_answer("pr_dpa", "yes")  # automatic, never answered
        with self.assertRaises(ValueError):
            gap.check_answer("rt_find", "maybe")
        with self.assertRaises(ValueError):
            gap.check_answer("rt_find", gc.NOT_RELEVANT, "  ")
        key, answer, reason = gap.check_answer("rt_find", gc.NOT_RELEVANT, "x" * 500)
        self.assertEqual(len(reason), gap.MAX_REASON)

    def test_score_weights(self):
        """Rule G-SC: Critical 3, Important 2, Good 1; Partly half; Not relevant left out."""
        r = gap.Result
        results = [r("a", "records", gc.AUTO, gc.CRITICAL, gap.OK),
                   r("b", "records", gc.AUTO, gc.IMPORTANT, gap.PARTLY),
                   r("c", "records", gc.AUTO, gc.GOOD, gap.GAP),
                   r("d", "records", gc.AUTO, gc.CRITICAL, gap.NOT_RELEVANT)]
        self.assertEqual(gap.score(results), round(100 * 4 / 6))
        self.assertEqual(gap.score([]), 100)

    def test_priority_upgrade_and_exemption(self):
        sensitive = base_data(activities=[{"name": "Care", "status": "active",
                                           "sensitive": ["health"]}])
        item = gc.BY_KEY["rec_delete"]
        self.assertEqual(gap.priority(item, base_data()), gc.IMPORTANT)
        self.assertEqual(gap.priority(item, sensitive), gc.CRITICAL)
        exempt = base_data(check={"decision": "exempt"})
        self.assertEqual(gap.priority(gc.BY_KEY["rec_ropa"], exempt), gc.GOOD)

    def test_gdpr_refs_left_out_when_gdpr_does_not_apply(self):
        no = gap.evaluate(base_data(org={"gdpr_applies": "no"}), {}, NOW)
        self.assertFalse(any(ref.startswith("GDPR") for r in no for ref in r.refs))
        unsure = gap.evaluate(base_data(), {}, NOW)
        self.assertTrue(any(ref.startswith("GDPR") for r in unsure for ref in r.refs))

    def test_action_plan_order(self):
        given = answers(gc.YES)
        given["rt_find"] = {"answer": gc.UNSURE}
        given["gov_review"] = {"answer": gc.NO}
        plan = gap.action_plan(gap.evaluate(base_data(), given, NOW))
        ranks = [gc.PRIORITY_ORDER[r.priority] for r in plan]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(plan[0].priority, gc.CRITICAL)
        self.assertEqual(plan[-1].key, "gov_review")  # good practice last
        important = [r for r in plan if r.priority == gc.IMPORTANT]
        self.assertEqual(important[-1].key, "rt_find")  # "to check" after real gaps
        self.assertNotIn("rt_who", [r.key for r in plan])

    def test_themes_and_counts(self):
        results = gap.evaluate(base_data(), answers(gc.YES), NOW)
        summaries = gap.themes(results)
        self.assertEqual([s.key for s in summaries], list(gc.THEME_KEYS))
        counts = gap.counts(results)
        self.assertEqual(counts["questions"], len(gc.QUESTIONS))
        self.assertEqual(counts["in_place_answered"], len(gc.QUESTIONS))
        self.assertEqual(counts["in_place"], counts["in_place_auto"] + len(gc.QUESTIONS))
        self.assertEqual(gap.first_open_theme(gap.evaluate(base_data(), {}, NOW)), "governance")

    def test_snapshot_round_trip(self):
        data = base_data(activities=[{"name": "Members", "status": "draft"}])
        results = gap.evaluate(data, answers(gc.PARTLY), NOW)
        restored = gap.from_snapshot(gap.to_snapshot(results))
        self.assertEqual([(r.key, r.result, str(r.detail)) for r in restored],
                         [(r.key, r.result, str(r.detail)) for r in results])
        ropa = next(r for r in restored if r.key == "rec_ropa")
        self.assertIsInstance(ropa.detail, i18n.LazyText)
        self.assertEqual(gap.from_snapshot([{"key": "gone", "theme": "x"}]), [])

    def test_repeat_and_dashboard(self):
        self.assertEqual(gap.next_due("2026-12-17T10:00:00+01:00"), date(2027, 12, 17))
        self.assertEqual(gap.dashboard_status(None, date(2026, 12, 17))[0], "check")
        latest = {"approved_at": "2026-12-17T10:00:00+01:00", "score": 80,
                  "counts": {"critical": 1}}
        self.assertEqual(gap.dashboard_status(latest, date(2027, 1, 1))[0], "todo")
        latest["counts"] = {"critical": 0}
        self.assertEqual(gap.dashboard_status(latest, date(2027, 1, 1))[0], "done")
        self.assertEqual(gap.dashboard_status(latest, date(2027, 12, 17))[0], "check")
        self.assertFalse(gap.due_soon(latest, date(2027, 1, 1)))
        self.assertTrue(gap.due_soon(latest, date(2027, 11, 20)))

    def test_dpo_question(self):
        result = gap.evaluate(base_data(), {}, NOW)[0]
        self.assertIn("Gap analysis", gap.dpo_question(result))


if __name__ == "__main__":
    unittest.main()
