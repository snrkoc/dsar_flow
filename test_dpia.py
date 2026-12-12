"""Tests for the DPIA rules (dpia.py), catalogue and storage."""
import os
import tempfile
import unittest
from datetime import date

import dashboard
import dpia as dp
import dpia_catalogue as dc
import dpia_export
import storage

NO_NOTABLE = {q.key: dc.NO for q in dc.NOTABLE}
CLEAN = {"sens_large": dc.NO, "public_monitoring": dc.NO, "overall": dc.NO, **NO_NOTABLE}


class CheckRulesTest(unittest.TestCase):
    def test_d1_absolute_factor_requires(self):
        for key in ("sens_large", "public_monitoring"):
            check = dp.evaluate({**CLEAN, key: dc.YES}, gdpr=False)
            self.assertEqual(check.result, dp.REQUIRED)
            self.assertIn("FADP art. 22 para. 2 let.", str(check.reasons))

    def test_gdpr_only_question(self):
        answers = {**CLEAN, "gdpr_evaluation": dc.YES}
        self.assertEqual(dp.evaluate(answers, gdpr=False).result, dp.NOT_NEEDED)
        check = dp.evaluate(answers, gdpr=True)
        self.assertEqual(check.result, dp.REQUIRED)
        self.assertIn("GDPR art. 35 para. 3 let. a", str(check.reasons))
        self.assertIn("GDPR art. 35 para. 4", check.gdpr_note)

    def test_d2_notable_factor_recommends(self):
        check = dp.evaluate({**CLEAN, "new_technology": dc.YES}, gdpr=False)
        self.assertEqual(check.result, dp.RECOMMENDED)
        self.assertIn("step 2", str(check.reasons))

    def test_d3_overall_requires(self):
        check = dp.evaluate({**CLEAN, "overall": dc.YES}, gdpr=False)
        self.assertEqual(check.result, dp.REQUIRED)
        self.assertIn("FADP art. 22 para. 1", str(check.reasons))

    def test_d4_nothing_found(self):
        self.assertEqual(dp.evaluate(CLEAN, gdpr=False).result, dp.NOT_NEEDED)

    def test_d5_unsure_or_unanswered(self):
        self.assertEqual(dp.evaluate({}, gdpr=False).result, dp.TO_REVIEW)
        self.assertEqual(dp.evaluate({**CLEAN, "matching": dc.UNSURE}, False).result,
                         dp.TO_REVIEW)
        # a yes wins over a don't know
        self.assertEqual(dp.evaluate({"sens_large": dc.YES}, False).result, dp.REQUIRED)

    def test_exemption_goes_to_dpo(self):
        check = dp.evaluate({**CLEAN, "sens_large": dc.YES, "legal_obligation": dc.YES}, False)
        self.assertEqual(check.result, dp.TO_REVIEW)
        self.assertIn("FADP art. 22 para. 4", str(check.reasons))

    def test_decision_rules(self):
        required = dp.evaluate({**CLEAN, "sens_large": dc.YES}, False)
        with self.assertRaises(ValueError):
            dp.clean_decision(required, dp.DONT, "too much work")
        recommended = dp.evaluate({**CLEAN, "matching": dc.YES}, False)
        with self.assertRaises(ValueError):
            dp.clean_decision(recommended, dp.DONT, "")
        self.assertEqual(dp.clean_decision(recommended, dp.DONT, "only two lists, no risk"),
                         (dp.DONT, "only two lists, no risk"))
        self.assertEqual(dp.clean_decision(dp.evaluate(CLEAN, False), dp.DONT, ""),
                         (dp.DONT, ""))


class RiskRulesTest(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(dp.level(1, 1), dc.LOW)
        self.assertEqual(dp.level(4, 1), dc.MEDIUM)
        self.assertEqual(dp.level(2, 4), dc.HIGH)
        self.assertEqual(dp.level(4, 4), dc.VERY_HIGH)
        self.assertEqual(dp.level(None, 3), "")
        for severity in dc.SEVERITY:  # never lower when likelihood or severity grows
            for likelihood in (1, 2, 3):
                order = dc.LEVEL_ORDER.index
                self.assertLessEqual(order(dp.level(likelihood, severity)),
                                     order(dp.level(likelihood + 1, severity)))
                if severity < 4:
                    self.assertLessEqual(order(dp.level(likelihood, severity)),
                                         order(dp.level(likelihood, severity + 1)))

    def test_residual(self):
        def risk(after):
            return {"before": dc.HIGH, "after": after}
        self.assertEqual(dp.residual([]), dp.INCOMPLETE)
        self.assertEqual(dp.residual([risk(dc.LOW), risk("")]), dp.INCOMPLETE)
        self.assertEqual(dp.residual([risk(dc.LOW), risk(dc.MEDIUM)]), dp.RESIDUAL_REDUCED)
        self.assertEqual(dp.residual([risk(dc.LOW), risk(dc.HIGH)]), dp.RESIDUAL_HIGH)

    def test_risk_rows_and_warnings(self):
        security_rows = [{"key": "B3", "question": "Encrypted?", "status": "open",
                          "status_label": "Open"},
                         {"key": "A1", "question": "Own login?", "status": "done",
                          "status_label": "In place"}]
        rows = dp.risk_rows([
            {"id": 1, "title": "Leak", "likelihood": 3, "severity": 3, "measures": ["A1", "B3"],
             "other_measures": "", "res_likelihood": 1, "res_severity": 3},
            {"id": 2, "title": "Misuse", "likelihood": 3, "severity": 2, "measures": [],
             "other_measures": "", "res_likelihood": 1, "res_severity": 1}], security_rows)
        leak = next(r for r in rows if r["id"] == 1)
        self.assertEqual(leak["before"], dc.HIGH)
        self.assertEqual(leak["after"], dc.MEDIUM)
        self.assertEqual([m["key"] for m in leak["weak_measures"]], ["B3"])
        text = " ".join(dp.warnings(rows))
        self.assertIn("B3 (open)", text)
        self.assertIn("\"Misuse\" is rated lower", text)

    def test_suggest_risks(self):
        activities = [{"id": 1, "transfers": [], "recipients": []}]
        processors = [{"name": "Cloud", "activity_ids": [1], "hosting_country": "United States"}]
        keys = dp.suggest_risks(activities, processors, {"monitoring": dc.YES})
        self.assertIn("foreign_access", keys)
        self.assertIn("provider_failure", keys)
        self.assertIn("surveillance", keys)
        self.assertNotIn("discrimination", keys)

    def test_matrix_cells(self):
        risks = [{"likelihood": 3, "severity": 4, "res_likelihood": 1, "res_severity": 4},
                 {"likelihood": 3, "severity": 4, "res_likelihood": None, "res_severity": 2},
                 {"likelihood": None, "severity": None}]
        self.assertEqual(dp.matrix_cells(risks), {(4, 3): [1, 2]})
        self.assertEqual(dp.matrix_cells(risks, after=True), {(4, 1): [1]})

    def test_consultation_and_deadlines(self):
        org = {"adviser_name": "", "gdpr_applies": "yes"}
        self.assertEqual(dp.consultation(dp.RESIDUAL_REDUCED, org, {}), [])
        keys = [d[0] for d in dp.consultation(dp.RESIDUAL_HIGH, org, {})]
        self.assertEqual(keys, ["fdpic", "eu"])
        org["adviser_name"] = "Ana DPO"
        duties = dp.consultation(dp.RESIDUAL_HIGH, org, {})
        self.assertEqual([d[0] for d in duties], ["dpo_gdpr", "adviser_hint", "fdpic", "eu"])
        self.assertIn("Ana DPO", duties[1][1])
        self.assertIn("FADP art. 10 para. 3 let. a to d", duties[1][2])
        self.assertTrue(duties[2][1].startswith("Otherwise consult the FDPIC"))
        keys = [d[0] for d in dp.consultation(dp.RESIDUAL_HIGH, org,
                                              {"adviser_consulted": True})]
        self.assertEqual(keys, ["dpo_gdpr", "adviser", "eu"])
        self.assertEqual([d[0] for d in dp.consultation(dp.RESIDUAL_REDUCED, org, {})],
                         ["dpo_gdpr"])
        org["gdpr_applies"] = "no"
        self.assertEqual(dp.consultation(dp.RESIDUAL_REDUCED, org, {}), [])
        self.assertEqual(dp.answer_due("fdpic", "2026-12-31"), "2027-02-28")
        self.assertEqual(dp.answer_due("fdpic", "2026-12-31", extended=True), "2027-03-31")
        self.assertEqual(dp.answer_due("eu", "2026-01-01"), "2026-02-26")
        self.assertEqual(dp.answer_due("eu", "2026-01-01", extended=True), "2026-04-09")

    def test_result_advice(self):
        swiss = {"adviser_name": "", "gdpr_applies": "no"}
        self.assertEqual(dp.result_advice(dp.RESIDUAL_REDUCED, swiss)["level"], "done")
        self.assertEqual(dp.result_advice(dp.INCOMPLETE, swiss)["level"], "info")
        advice = dp.result_advice(dp.RESIDUAL_HIGH, swiss)
        self.assertTrue(advice["appoint"])
        self.assertIn("FDPIC", advice["title"])
        advice = dp.result_advice(dp.RESIDUAL_HIGH, dict(swiss, adviser_name="Ana"))
        self.assertFalse(advice["appoint"])
        self.assertIn("consult your DPO", advice["title"])
        self.assertIn("FADP art. 23 para. 4", advice["ref"])
        advice = dp.result_advice(dp.RESIDUAL_HIGH, {"adviser_name": "Ana",
                                                     "gdpr_applies": "yes"})
        self.assertIn("does not replace it", advice["text"])
        self.assertIn("GDPR art. 36 para. 1", advice["ref"])

    def test_keeping(self):
        today = date(2027, 1, 1)
        self.assertEqual(dp.can_delete({"approved_at": ""}, today), (True, ""))
        self.assertFalse(dp.can_delete({"approved_at": "2026-01-01"}, today)[0])
        ended = {"approved_at": "2026-01-01", "ended_at": "2026-06-30"}
        self.assertEqual(dp.retain_until(ended), "2028-06-30")
        self.assertFalse(dp.can_delete(ended, today)[0])
        self.assertTrue(dp.can_delete(ended, date(2028, 7, 1))[0])


class OverviewRulesTest(unittest.TestCase):
    def row(self, check=None, item=None, status=""):
        return {"activity": {"id": 1, "ref": "REF-001", "name": "Camp"}, "check": check,
                "dpia": item, "status": status}

    def test_explain_and_score(self):
        self.assertEqual(dp.explain(self.row())[0], dp.NOT_CHECKED)
        check = {"result": dp.NOT_NEEDED, "decision": dp.DONT, "decision_reason": "",
                 "confirmed_by": "Ana", "confirmed_at": "2026-12-12T10:00"}
        state, sentence, action, target = dp.explain(self.row(check))
        self.assertEqual((state, target), (dp.NO_DPIA, "check"))
        self.assertIn("Ana on 2026-12-12", sentence)
        item = {"ref": "DPIA-001", "version": 1}
        state, sentence, _, target = dp.explain(self.row(item=item, status=dp.DRAFT), 3)
        self.assertEqual((state, target), (dp.IN_PROGRESS, "dpia"))
        self.assertIn("3 item(s) still missing", sentence)
        self.assertEqual(dp.score([dp.NO_DPIA, dp.NOT_CHECKED]), 50)
        self.assertEqual(dp.score([]), 100)

    def test_next_steps_gap_and_tiles(self):
        required = {"result": dp.REQUIRED, "decision": dp.DO}
        lines = [(dict(self.row(), activity={"id": 2, "ref": "REF-002", "name": "A"}),
                  dp.NOT_CHECKED, "", "", "check"),
                 (dict(self.row(required), activity={"id": 3, "ref": "REF-003", "name": "B"}),
                  dp.TO_START, "", "", "check"),
                 (self.row(), dp.REVIEW_STATE, "", "", "dpia")]
        self.assertEqual([line[1] for line in dp.next_steps(lines)],
                         [dp.REVIEW_STATE, dp.TO_START, dp.NOT_CHECKED])
        gap = dp.serious_gap(lines)
        self.assertIn("\"B\"", gap)
        self.assertIn("\"Camp\"", gap)
        self.assertNotIn("\"A\"", gap)
        tiles = {t["key"]: t for t in dp.tiles([line[1] for line in lines])}
        self.assertEqual(tiles["todo"]["count"], 1)
        self.assertEqual(tiles["in_order"]["state"], "done")
        self.assertEqual(tiles["review"]["state"], "open")


class StorageFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(os.path.join(self._tmp.name, "t.db"))
        self.org = storage.add_organisation(self.db, "demo", "Asso Aide", "association")
        self.act = storage.add_activity(
            self.db, self.org, "demo", "Social counselling", "Advise people in need",
            data_subjects=["beneficiaries"], sensitive=["social_aid"],
            data_categories=[{"category": "identity"}],
            recipients=[{"type": "partners", "detail": "Social services"}])
        storage.add_processor(self.db, self.org, "demo", "US Cloud",
                              hosting_country="United States", activity_ids=[self.act])

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def test_prefill_and_hints(self):
        context = storage.dpia_context(self.db, self.org)
        acts = context["activities"]
        found = dp.prefill(acts, context["processors"], context)
        self.assertEqual(found["third_parties"][0], dc.YES)
        self.assertEqual(found["long_or_wide"][0], dc.YES)
        self.assertIn("sens_large", found)
        self.assertIn("beneficiaries", " ".join(dp.hints(acts, context["needs"])))

    def test_full_flow(self):
        answers = {**CLEAN, "sens_large": dc.YES}
        with self.assertRaises(ValueError):
            storage.save_dpia_check(self.db, self.org, "demo", [self.act], answers, dp.DONT)
        check_id = storage.save_dpia_check(self.db, self.org, "demo", [self.act], answers, dp.DO)
        check = storage.list_dpia_checks(self.db, self.org)[0]
        self.assertEqual(check["result"], dp.REQUIRED)
        self.assertEqual(check["rule_version"], dp.VERSION)

        dpia_id = storage.start_dpia(self.db, self.org, "demo", "Counselling DPIA", [self.act],
                                     check_id)
        item = storage.get_dpia(self.db, self.org, dpia_id)
        self.assertEqual(item["ref"], "DPIA-001")
        self.assertIn("Advise people in need", item["sections"]["processing"]["purpose"])
        self.assertIn("United States", item["sections"]["processing"]["countries"])
        self.assertIn("US Cloud", item["sections"]["responsible"]["processors"])
        risks = storage.list_dpia_risks(self.db, self.org, dpia_id)
        self.assertIn("foreign_access", {r["risk_key"] for r in risks})

        org = dict(storage.get_organisation(self.db, self.org))
        with self.assertRaises(ValueError):  # gaps first
            storage.approve_dpia(self.db, self.org, dpia_id, "demo", "acceptable", "ok")
        for section, fields in dc.FIELDS.items():
            storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", section,
                                       {k: f"text {k}" for k, _, _ in fields})
        storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", "principles",
                                   {k: "yes" for k, _, _ in dc.PRINCIPLES})
        with self.assertRaises(ValueError):
            storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", "principles",
                                       {"lawful": "maybe"})
        with self.assertRaises(ValueError):
            storage.update_dpia_risk(self.db, self.org, dpia_id, risks[0]["id"], "demo",
                                     measures=["Z9"])
        for risk in risks:
            storage.update_dpia_risk(self.db, self.org, dpia_id, risk["id"], "demo",
                                     likelihood=3, severity=3, measures=["A1"],
                                     res_likelihood=1, res_severity=2)
        key = storage.plan_security_measure(self.db, self.org, dpia_id, risks[0]["id"], "demo",
                                            "Encrypt the folder", "B", "Anna", "2027-03-01")
        self.assertEqual(storage.security_answers(self.db, self.org)[key]["answer"], "no")
        self.assertIn(key, storage.list_dpia_risks(self.db, self.org, dpia_id)[0]["measures"])
        rows = storage.dpia_risk_rows(self.db, self.org, dpia_id)
        self.assertEqual(dp.residual(rows), dp.RESIDUAL_REDUCED)
        self.assertEqual(dp.missing(storage.get_dpia(self.db, self.org, dpia_id), rows, org), [])
        done = dp.progress(storage.get_dpia(self.db, self.org, dpia_id), rows, org)
        self.assertEqual((done["percent"], done["by_section"]), (100, {}))
        fresh = dp.progress({"sections": {}}, [], org)
        self.assertEqual(fresh["done"], 0)
        self.assertIn("processing", fresh["by_section"])

        storage.approve_dpia(self.db, self.org, dpia_id, "demo", "acceptable", "Measures fit",
                             today=date(2026, 12, 12))
        item = storage.get_dpia(self.db, self.org, dpia_id)
        self.assertEqual(item["status"], dp.APPROVED)
        self.assertEqual(item["review_date"], "2027-12-12")
        self.assertEqual(item["result"], dp.RESIDUAL_REDUCED)
        with self.assertRaises(ValueError):  # locked
            storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", "context",
                                       {"current": "changed"})
        with self.assertRaises(ValueError):  # kept (OPDo art. 14)
            storage.delete_dpia(self.db, self.org, dpia_id, "demo")
        with self.assertRaises(ValueError):
            storage.delete_organisation(self.db, self.org, "demo", "Asso Aide")
        self.assertEqual(len(storage.list_dpia_versions(self.db, self.org, dpia_id)), 1)

        # a RoPA change after approval makes the review due
        storage.update_activity(self.db, self.org, self.act, "demo", purpose="Advise and house")
        acts = storage.list_activities(self.db, self.org)
        item["approved_at"] = "2026-01-01T00:00:00+01:00"  # timestamps have second precision
        self.assertEqual(dp.status(item, acts, date(2026, 12, 13)), dp.REVIEW_DUE)
        self.assertEqual(dp.status(dict(item, approved_at="9999"), acts, date(2028, 1, 1)),
                         dp.REVIEW_DUE)  # review date passed
        self.assertEqual(storage.new_dpia_version(self.db, self.org, dpia_id, "demo"), 2)
        self.assertEqual(storage.get_dpia(self.db, self.org, dpia_id)["status"], dp.DRAFT)

        overview = storage.dpia_overview(self.db, self.org)
        self.assertEqual(overview[0]["step"], "Complete DPIA-001")
        status, _ = dp.dashboard_status(overview)
        self.assertEqual(status, "todo")
        data = dashboard.collect(self.db, self.org)
        area = next(a for a in dashboard.areas(data) if a.key == "dpia")
        self.assertEqual(area.status, dashboard.TODO)

        text = dpia_export.to_markdown(storage.get_dpia(self.db, self.org, dpia_id),
                                       storage.dpia_risk_rows(self.db, self.org, dpia_id),
                                       org, acts)
        self.assertIn("# DPIA-001: Counselling DPIA", text)
        self.assertIn("8. Consultation of the authority", text)

    def test_high_residual_needs_consultation(self):
        dpia_id = storage.start_dpia(self.db, self.org, "demo", "High", [self.act])
        for section, fields in dc.FIELDS.items():
            storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", section,
                                       {k: "x" for k, _, _ in fields})
        storage.save_dpia_sections(self.db, self.org, dpia_id, "demo", "principles",
                                   {k: "partly" for k, _, _ in dc.PRINCIPLES})
        for risk in storage.list_dpia_risks(self.db, self.org, dpia_id):
            storage.update_dpia_risk(self.db, self.org, dpia_id, risk["id"], "demo",
                                     likelihood=4, severity=4, other_measures="contract",
                                     res_likelihood=3, res_severity=3)
        org = dict(storage.get_organisation(self.db, self.org))
        rows = storage.dpia_risk_rows(self.db, self.org, dpia_id)
        gaps = dp.missing(storage.get_dpia(self.db, self.org, dpia_id), rows, org)
        self.assertEqual([g[0] for g in gaps], ["consultation"])
        with self.assertRaises(ValueError):  # no adviser recorded
            storage.save_dpia_consultation(self.db, self.org, dpia_id, "demo",
                                           adviser_consulted=True)
        storage.save_dpia_consultation(self.db, self.org, dpia_id, "demo",
                                       fdpic_sent="2026-12-20")
        storage.approve_dpia(self.db, self.org, dpia_id, "demo", "not_acceptable",
                             "Wait for the FDPIC")
        self.assertEqual(storage.get_dpia(self.db, self.org, dpia_id)["result"],
                         dp.RESIDUAL_HIGH)

    def test_not_needed_check_and_other_org(self):
        storage.save_dpia_check(self.db, self.org, "demo", [self.act], CLEAN, dp.DONT)
        other = storage.add_organisation(self.db, "demo", "Other", "association")
        with self.assertRaises(ValueError):
            storage.save_dpia_check(self.db, other, "demo", [self.act], CLEAN, dp.DONT)
        with self.assertRaises(ValueError):
            storage.start_dpia(self.db, other, "demo", "x", [self.act])
        dpia_id = storage.start_dpia(self.db, self.org, "demo", "Draft", [self.act])
        with self.assertRaises(ValueError):
            storage.get_dpia(self.db, other, dpia_id)
        storage.delete_dpia(self.db, self.org, dpia_id, "demo")  # a draft can go
        self.assertEqual(storage.list_dpias(self.db, self.org), [])
        planned = storage.add_planned_activity(self.db, self.org, "demo", "Cameras", "Safety")
        self.assertEqual(storage.get_activity(self.db, self.org, planned)["status"], "draft")


if __name__ == "__main__":
    unittest.main()
