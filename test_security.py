import unittest
from datetime import date

import registre_check as rc
import security as sec
import security_catalogue as sc
import storage

TODAY = date(2026, 12, 12)


def activity(aid, **extra):
    base = {"id": aid, "ref": f"REF-{aid:03d}", "name": f"Activity {aid}", "status": "active",
            "sensitive": [], "data_subjects": ["members"], "transfers": [], "security": [],
            "security_note": ""}
    base.update(extra)
    return base


def context(activities=(), processors=(), large="no", profiling="no", gdpr="no"):
    return {"org": {"gdpr_applies": gdpr}, "activities": list(activities),
            "processors": list(processors), "large_scale": large, "profiling": profiling}


def by_key(rows):
    return {r["key"]: r for r in rows}


class CatalogueTests(unittest.TestCase):
    def test_thirty_four_measures_in_seven_areas(self):
        self.assertEqual(len(sc.MEASURES), 34)
        self.assertEqual({m.area for m in sc.MEASURES}, set(sc.AREAS))
        self.assertEqual(len(sc.BY_KEY), 34)

    def test_every_measure_has_full_reference_and_tips(self):
        for m in sc.MEASURES:
            self.assertRegex(m.ref, r"^(FADP|OPDo) art\. \d", m.key)
            self.assertTrue(m.question.endswith("?"), m.key)
            self.assertTrue(m.how and m.why, m.key)
            self.assertTrue(set(m.goals) <= set(sc.GOALS), m.key)

    def test_import_mapping_uses_known_keys(self):
        self.assertEqual(set(sc.ROPA_IMPORT) | {"other"}, set(rc.SECURITY_MEASURES))
        for keys in sc.ROPA_IMPORT.values():
            self.assertTrue(set(keys) <= set(sc.BY_KEY))


class RuleTests(unittest.TestCase):
    def test_s1_essential_measures_open_until_answered(self):
        rows = by_key(sec.rows(context(), {}, today=TODAY))
        self.assertEqual(rows["A1"]["status"], sec.OPEN)
        self.assertEqual(rows["A1"]["level"], sc.ESSENTIAL)

    def test_s2_sensitive_data_raises_level(self):
        plain = by_key(sec.rows(context([activity(1)]), {}, today=TODAY))
        self.assertEqual(plain["B3"]["level"], sc.RECOMMENDED)
        rows = by_key(sec.rows(context([activity(1, sensitive=["health"])]), {}, today=TODAY))
        for key in ("A6", "B3", "E1"):
            self.assertEqual(rows[key]["level"], sc.ESSENTIAL)

    def test_s4_minors_raise_level(self):
        rows = by_key(sec.rows(context([activity(1, data_subjects=["minors"])]), {},
                               today=TODAY))
        self.assertEqual(rows["B3"]["level"], sc.ESSENTIAL)

    def test_s3_large_scale_makes_logging_required(self):
        rows = by_key(sec.rows(context(large="yes"), {}, today=TODAY))
        self.assertEqual((rows["F4"]["level"], rows["G4"]["level"]), (sec.REQUIRED, sec.REQUIRED))
        rows = by_key(sec.rows(context(profiling="unsure"), {}, today=TODAY))
        self.assertEqual(rows["F4"]["level"], sec.LAW_CHECK)
        rows = by_key(sec.rows(context(), {}, today=TODAY))
        self.assertEqual(rows["F4"]["status"], sec.NOT_NEEDED)

    def test_s5_gdpr_adds_references_and_restore_test(self):
        rows = by_key(sec.rows(context(gdpr="yes"), {}, today=TODAY))
        self.assertEqual(rows["D3"]["level"], sc.ESSENTIAL)
        self.assertIn("GDPR art. 32", rows["D1"]["reference"])
        self.assertNotIn("GDPR", by_key(sec.rows(context(), {}, today=TODAY))["D1"]["reference"])

    def test_s6_g5_from_processors(self):
        rows = by_key(sec.rows(context(), {}, today=TODAY))
        self.assertEqual(rows["G5"]["status"], sec.NOT_RELEVANT)
        procs = [{"name": "Cloud", "security_checked": "yes"},
                 {"name": "Mailer", "security_checked": "unsure"}]
        rows = by_key(sec.rows(context(processors=procs), {}, today=TODAY))
        self.assertEqual(rows["G5"]["status"], sec.OPEN)
        rows = by_key(sec.rows(context(processors=procs[:1]), {}, today=TODAY))
        self.assertEqual(rows["G5"]["status"], sec.DONE)

    def test_status_rules(self):
        sit = sec.situation(context())
        m = sc.BY_KEY["A1"]
        status = lambda **a: sec.measure_status(m, a, sit, TODAY)  # noqa: E731
        self.assertEqual(status(answer="yes", owner="Ana", review_date="2027-12-01"), sec.DONE)
        self.assertEqual(status(answer="yes", owner="", review_date="2027-12-01"), sec.PARTLY)
        self.assertEqual(status(answer="yes", owner="Ana", review_date="2026-01-01"), sec.REVIEW)
        self.assertEqual(status(answer="unknown"), sec.OPEN)  # S9
        self.assertEqual(status(answer="no"), sec.OPEN)
        self.assertEqual(status(answer="partly", imported=1), sec.CONFIRM)
        self.assertEqual(status(answer="not_relevant", reason="x"), sec.NOT_RELEVANT)

    def test_s10_not_relevant_needs_reason_and_not_for_required(self):
        sit = sec.situation(context())
        with self.assertRaises(ValueError):
            sec.clean_answer("A1", {"answer": "not_relevant"}, sit)
        sec.clean_answer("A1", {"answer": "not_relevant", "reason": "No computers"}, sit)
        law = sec.situation(context(large="yes"))
        with self.assertRaises(ValueError):
            sec.clean_answer("F4", {"answer": "not_relevant", "reason": "x"}, law)

    def test_clean_answer_refuses_bad_input(self):
        sit = sec.situation(context())
        for key, fields in (("Z9", {"answer": "yes"}), ("A1", {"answer": "maybe"}),
                            ("G5", {"answer": "yes"}),
                            ("A1", {"answer": "yes", "evidence_link": "file://x"}),
                            ("A1", {"answer": "yes", "review_date": "soon"}),
                            ("A1", {"answer": "yes", "owner": "x" * 400})):
            with self.assertRaises(ValueError, msg=(key, fields)):
                sec.clean_answer(key, fields, sit, known_activities=[1])
        with self.assertRaises(ValueError):
            sec.clean_answer("A1", {"answer": "yes", "activity_ids": [7]}, sit, [1])

    def test_progress_counts_essential_only(self):
        rows = sec.rows(context(), {"A1": {"answer": "yes", "owner": "Ana",
                                           "review_date": "2027-12-01"}}, today=TODAY)
        counts = sec.progress(rows)
        essential = sum(m.level == sc.ESSENTIAL for m in sc.MEASURES)
        self.assertEqual(counts["total"], essential)
        self.assertEqual(counts["done"], 2)  # A1 and G5 (no processors: not relevant)

    def test_open_items_first(self):
        rows = sec.rows(context(), {"A1": {"answer": "yes", "owner": "Ana",
                                           "review_date": "2027-12-01"}}, today=TODAY)
        self.assertEqual(rows[0]["status"], sec.OPEN)
        self.assertGreater([r["key"] for r in rows].index("A1"), 10)

    def test_warnings_name_sensitive_activities(self):
        ctx = context([activity(1, name="Counselling", sensitive=["health"])], large="yes")
        found = sec.warnings(ctx, sec.rows(ctx, {}, today=TODAY))
        texts = " ".join(text for _, text, _ in found)
        self.assertIn("Counselling", texts)
        self.assertIn("OPDo art. 4", texts)
        self.assertEqual(found[0][0], "action")
        self.assertEqual(sec.warnings(context(), sec.rows(context(), {}, today=TODAY)), [])

    def test_protection_need(self):
        ctx = context(large="yes")
        self.assertEqual(sec.protection_need(activity(1), ctx)[0], sec.NORMAL)
        self.assertEqual(sec.protection_need(activity(1, data_subjects=["minors"]), ctx)[0],
                         sec.HIGH)
        self.assertEqual(sec.protection_need(activity(1, sensitive=["health"]), ctx)[0],
                         sec.VERY_HIGH)
        self.assertEqual(sec.protection_need(activity(1, sensitive=["health"]), context())[0],
                         sec.HIGH)
        rows = sec.needs(context([activity(1), activity(2, sensitive=["health"])]),
                         {1: {"level": "very_high", "reason": "x"}})
        self.assertEqual([r["level"] for r in rows], ["very_high", "high"])

    def test_outputs_for_other_modules(self):
        answers = {"A1": {"answer": "yes", "owner": "Ana", "activity_ids": []},
                   "B3": {"answer": "yes", "owner": "Ana", "activity_ids": [2]},
                   "D1": {"answer": "partly", "imported": 1, "activity_ids": []},
                   "E1": {"answer": "no"}}
        rows = sec.rows(context([activity(1), activity(2)]), answers, today=TODAY)
        self.assertEqual(sorted(r["key"] for r in sec.activity_measures(rows, 1)), ["A1", "D1"])
        self.assertIn("B3", [r["key"] for r in sec.activity_measures(rows, 2)])
        self.assertEqual(sec.notice_areas(rows), ["A", "B"])  # imported D1 not shown
        self.assertIn("encrypted: yes", sec.encryption_hint(rows))
        self.assertIn("sent encrypted: no", sec.encryption_hint(rows))
        self.assertEqual(sec.encryption_hint(sec.rows(context(), {}, today=TODAY)), "")
        self.assertEqual({r["key"] for r in sec.readiness(rows)}, {"F2", "F3"})
        self.assertEqual(sec.dashboard_status(sec.rows(context(), {}, today=TODAY))[0], "todo")

    def test_import_plan(self):
        acts = [activity(1, security=["access_control", "backup"]),
                activity(2, security=["backup", "other"], security_note="Locked cupboard")]
        planned, custom = sec.import_plan(acts)
        self.assertEqual(planned["D1"]["activity_ids"], [])  # both activities: org-wide
        self.assertEqual(planned["A1"]["activity_ids"], [1])
        self.assertEqual(planned["A1"]["answer"], sc.PARTLY)
        self.assertEqual(custom, [{"title": "Locked cupboard", "area": "G", "activity_id": 2}])

    def test_csv_rows(self):
        rows = sec.rows(context([activity(1)]), {"B3": {"answer": "yes", "owner": "Ana",
                                                        "activity_ids": [1]}}, today=TODAY)
        out = {r[0]: r for r in sec.csv_rows(rows, [activity(1)])}
        self.assertEqual(len(out), 34)
        self.assertEqual(out["B3"][10], "REF-001 Activity 1")
        self.assertEqual(out["A1"][10], "Whole organisation")

    def test_overview_summary_actions_and_score(self):
        answers = {k: {"answer": "yes", "owner": "Ana", "review_date": "2027-12-01"}
                   for k in ("A1", "A2", "A3", "A4", "A5")}
        answers["D1"] = {"answer": "partly"}
        ctx = context(large="yes")
        rows = sec.rows(ctx, answers, today=TODAY)
        tiles = {t["area"]: t for t in sec.area_summary(rows)}
        self.assertEqual(len(tiles), 7)
        self.assertEqual((tiles["A"]["done"], tiles["A"]["total"], tiles["A"]["state"]),
                         (5, 5, "done"))
        self.assertEqual(tiles["D"]["state"], "open")  # D2 open
        self.assertTrue(tiles["F"]["law_gap"])
        actions = sec.next_actions(rows)
        self.assertEqual([a["key"] for a in actions[:2]], ["F4", "G4"])  # required by law
        self.assertEqual(len(actions), 3)
        self.assertEqual(sec.score(sec.rows(context(), {}, today=TODAY)),
                         round(100 / sec.progress(sec.rows(context(), {}, today=TODAY))["total"]))


class SecurityStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "ana", "Association Exemple",
                                            "association", gdpr_applies="no")

    def tearDown(self):
        self.db.close()

    def add(self, **extra):
        return storage.add_activity(self.db, self.org, "ana", "Members", "Manage members",
                                    **extra)

    def test_save_answer_sets_review_date_and_logs(self):
        storage.save_security_answer(self.db, self.org, "ana", "A1", today=TODAY,
                                     answer="yes", owner="Ana")
        answer = storage.security_answers(self.db, self.org)["A1"]
        self.assertEqual(answer["review_date"], "2027-12-12")
        self.assertIn("security measure A1: none -> yes",
                      storage.list_registre_events(self.db, self.org)[-1]["action"])
        rows = by_key(storage.security_rows(self.db, self.org, today=TODAY))
        self.assertEqual(rows["A1"]["status"], sec.DONE)

    def test_save_answer_needs_actor_and_valid_scope(self):
        with self.assertRaises(ValueError):
            storage.save_security_answer(self.db, self.org, "", "A1", answer="yes")
        with self.assertRaises(ValueError):
            storage.save_security_answer(self.db, self.org, "ana", "A1", answer="yes",
                                         activity_ids=[99])

    def test_large_scale_from_register_check(self):
        storage.save_register_check(self.db, self.org, "ana", 2026, {"full_time": 3}, "yes",
                                    "no")
        rows = by_key(storage.security_rows(self.db, self.org, today=TODAY))
        self.assertEqual(rows["F4"]["level"], sec.REQUIRED)
        with self.assertRaises(ValueError):
            storage.save_security_answer(self.db, self.org, "ana", "F4",
                                         answer="not_relevant", reason="x")

    def test_import_once_never_overwrites(self):
        a1 = self.add(security=["access_control", "encryption"], security_note="Safe")
        self.add(security=["access_control"])
        storage.save_security_answer(self.db, self.org, "ana", "A2", answer="no")
        created = storage.import_ropa_security(self.db, self.org, "ana")
        self.assertEqual(created["answers"], ["A1", "B3"])  # A2 already answered
        answers = storage.security_answers(self.db, self.org)
        self.assertEqual(answers["A2"]["answer"], "no")
        self.assertEqual((answers["A1"]["answer"], answers["A1"]["imported"]), ("partly", 1))
        self.assertEqual(answers["B3"]["activity_ids"], [a1])
        custom = storage.list_security_custom(self.db, self.org)
        self.assertEqual(custom[0]["title"], "Safe")
        self.assertIsNone(storage.import_ropa_security(self.db, self.org, "ana"))
        rows = by_key(storage.security_rows(self.db, self.org, today=TODAY))
        self.assertEqual(rows["A1"]["status"], sec.CONFIRM)
        self.assertEqual(rows[custom[0]["key"]]["status"], sec.CONFIRM)
        storage.save_security_answer(self.db, self.org, "ana", "A1", answer="yes", owner="Ana")
        self.assertEqual(storage.security_answers(self.db, self.org)["A1"]["imported"], 0)

    def test_custom_measures(self):
        key = storage.add_security_custom(self.db, self.org, "ana", "Alarm system", "B")
        storage.save_security_answer(self.db, self.org, "ana", key, answer="yes", owner="Ana")
        self.assertIn(key, by_key(storage.security_rows(self.db, self.org)))
        with self.assertRaises(ValueError):
            storage.add_security_custom(self.db, self.org, "ana", "", "B")
        with self.assertRaises(ValueError):
            storage.save_security_answer(self.db, self.org, "ana", "X999", answer="yes")
        storage.delete_security_custom(self.db, self.org, "ana", key)
        self.assertNotIn(key, storage.security_answers(self.db, self.org))

    def test_protection_need_override_and_review(self):
        aid = self.add()
        with self.assertRaises(ValueError):
            storage.set_protection_need(self.db, self.org, "ana", aid, "high", "")
        storage.set_protection_need(self.db, self.org, "ana", aid, "high", "Children's camp")
        self.assertEqual(storage.protection_overrides(self.db, self.org)[aid]["level"], "high")
        storage.set_protection_need(self.db, self.org, "ana", aid, None, "")
        self.assertEqual(storage.protection_overrides(self.db, self.org), {})
        with self.assertRaises(ValueError):
            storage.mark_security_review(self.db, self.org, "ana", "A1", "incident")
        storage.save_security_answer(self.db, self.org, "ana", "A1", answer="yes", owner="A")
        storage.mark_security_review(self.db, self.org, "ana", "A1", "lost laptop")
        self.assertEqual(storage.security_answers(self.db, self.org)["A1"]["review_date"],
                         date.today().isoformat())

    def test_data_of_other_organisations_is_separate_and_deleted_with_org(self):
        other = storage.add_organisation(self.db, "ana", "Club", "association")
        storage.save_security_answer(self.db, self.org, "ana", "A1", answer="yes")
        self.assertEqual(storage.security_answers(self.db, other), {})
        storage.delete_organisation(self.db, self.org, "demo", "Association Exemple")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM security_answers").fetchone()[0],
                         0)


class LinkTests(unittest.TestCase):
    """What the privacy notice and the dashboard read from Security."""

    def test_privacy_notice_lists_areas_only(self):
        import notices as nt
        org = {"name": "Club", "legal_form": "association", "gdpr_applies": "no",
               "role": "controller"}
        acts = [activity(1, purpose="Members", data_categories=[], recipients=[],
                         security=["backup"])]
        notice = nt.privacy_notice(org, acts, [], {}, TODAY, security_areas=["A", "D"])
        text = nt.to_markdown(notice)
        self.assertIn("access control", text)
        self.assertIn("backups", text)
        notice = nt.privacy_notice(org, acts, [], {}, TODAY, security_areas=[])
        self.assertTrue(any(f["where"] == nt.WHERE_SECURITY for f in notice["findings"]))
        notice = nt.privacy_notice(org, acts, [], {"language": "fr"}, TODAY,
                                   security_areas=["A"])
        self.assertIn("contrôle des accès", nt.to_markdown(notice))

    def test_dashboard_area_and_next_step(self):
        import dashboard
        db = storage.connect(":memory:")
        org = storage.add_organisation(db, "ana", "Club", "association")
        data = dashboard.collect(db, org)
        area = next(a for a in dashboard.areas(data) if a.key == "security")
        self.assertEqual(area.status, dashboard.TODO)
        storage.save_security_answer(db, org, "ana", "A1", answer="yes", owner="Ana")
        data = dashboard.collect(db, org)
        self.assertIn("essential measures in place",
                      next(a for a in dashboard.areas(data) if a.key == "security").detail)
        db.close()


if __name__ == "__main__":
    unittest.main()
