import unittest
from datetime import date, timedelta

import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")  # temporary database for each test

    def tearDown(self):
        self.db.close()

    def test_add_case_sets_due_date_and_status(self):
        storage.add_case(self.db, "Anna Test", date(2026, 12, 3), "nLPD")
        case = storage.list_cases(self.db)[0]
        self.assertEqual(case["due"], "2027-01-02")
        self.assertEqual(case["status"], "new")

    def test_most_urgent_first(self):
        storage.add_case(self.db, "Later", date(2026, 12, 3), "nLPD")
        storage.add_case(self.db, "Sooner", date(2026, 11, 1), "nLPD")
        self.assertEqual(storage.list_cases(self.db)[0]["requester"], "Sooner")

    def new_case(self):
        return storage.add_case(self.db, "Anna Test", date(2026, 12, 3), "nLPD")

    def test_full_path_is_logged(self):
        case_id = self.new_case()
        storage.verify_identity(self.db, case_id, "portal", "DPO Test")
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        storage.set_status(self.db, case_id, "approved", "DPO Test")
        storage.record_delivery(self.db, case_id, "registered_post", "RR123", "DPO Test")
        for status in ("sent", "closed"):
            storage.set_status(self.db, case_id, status, "DPO Test")
        events = storage.list_events(self.db, case_id)
        self.assertEqual(len(events), 9)  # includes the closing summary
        self.assertEqual(events[4]["action"], "in_review -> approved")
        self.assertEqual(events[4]["actor"], "DPO Test")

    def test_cannot_skip_approval(self):
        case_id = self.new_case()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "sent", "DPO Test")
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "sent", "DPO Test")

    def test_no_approval_without_identity(self):
        case_id = self.new_case()
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "approved", "DPO Test")
        storage.verify_identity(self.db, case_id, "portal", "DPO Test")
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        storage.set_status(self.db, case_id, "approved", "DPO Test")

    def in_review_case(self):
        case_id = self.new_case()
        storage.verify_identity(self.db, case_id, "portal", "DPO Test")
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        return case_id

    def test_no_approval_without_decision(self):
        case_id = self.in_review_case()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "approved", "DPO Test")

    def test_partial_and_refusal_need_ground_and_reason(self):
        case_id = self.in_review_case()
        for decision in ("partial", "refused", "deferred"):
            for ground, note in ((None, "Reason"), ("third_party", " "), ("made_up", "Reason")):
                with self.assertRaises(ValueError):
                    storage.record_decision(self.db, case_id, decision, ground, note, "DPO Test", checklist=True)
        storage.record_decision(self.db, case_id, "partial", "third_party", "Names a colleague",
                                "DPO Test", checklist=True)
        case = storage.list_cases(self.db)[0]
        self.assertEqual((case["decision"], case["decision_ground"]), ("partial", "third_party"))
        self.assertIn("Names a colleague", storage.list_events(self.db, case_id)[-1]["action"])

    def test_full_and_partial_need_the_pre_approval_checks(self):
        case_id = self.in_review_case()
        for decision, ground, note in (("full", None, None),
                                       ("partial", "third_party", "Names a colleague")):
            with self.assertRaises(ValueError):
                storage.record_decision(self.db, case_id, decision, ground, note, "DPO Test")
        storage.record_decision(self.db, case_id, "refused", "unfounded", "Abusive", "DPO Test")
        self.assertEqual(self.db.execute("SELECT decision FROM cases").fetchone()[0], "refused")

    def test_channel_is_stored_and_checked(self):
        case_id = storage.add_case(self.db, "Anna Example", date(2026, 12, 1), "both",
                                   channel="phone")
        self.assertEqual(self.db.execute("SELECT channel FROM cases").fetchone()[0], "phone")
        self.assertIn("phone call", storage.list_events(self.db, case_id)[0]["action"])
        with self.assertRaises(ValueError):
            storage.add_case(self.db, "Anna Example", date(2026, 12, 1), "both", channel="fax")

    def test_include_internal_only_for_full_answers(self):
        case_id = self.in_review_case()
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True,
                                include_internal=True)
        self.assertEqual(storage.list_cases(self.db)[0]["include_internal"], 1)
        self.assertIn("internal notes", storage.list_events(self.db, case_id)[-1]["action"])
        storage.record_decision(self.db, case_id, "partial", "third_party", "Names a colleague",
                                "DPO Test", include_internal=True, checklist=True)
        self.assertEqual(storage.list_cases(self.db)[0]["include_internal"], 0)

    def test_decision_can_change_only_in_review(self):
        case_id = self.in_review_case()
        storage.record_decision(self.db, case_id, "refused", "unfounded", "Abusive", "DPO Test", checklist=True)
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        self.assertIsNone(storage.list_cases(self.db)[0]["decision_ground"])
        storage.set_status(self.db, case_id, "approved", "DPO Test")
        with self.assertRaises(ValueError):
            storage.record_decision(self.db, case_id, "refused", "unfounded", "x", "DPO Test", checklist=True)

    def test_decision_needs_identity_and_name(self):
        case_id = self.new_case()
        with self.assertRaises(ValueError):
            storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        case_id = self.in_review_case()
        with self.assertRaises(ValueError):
            storage.record_decision(self.db, case_id, "full", None, None, " ")

    def test_meta_values_are_saved_and_replaced(self):
        self.assertIsNone(storage.get_meta(self.db, "x"))
        storage.set_meta(self.db, "x", "1")
        storage.set_meta(self.db, "x", "2")
        self.assertEqual(storage.get_meta(self.db, "x"), "2")

    def test_stage_follows_the_five_steps(self):
        case_id = self.new_case()
        get = lambda: storage.list_cases(self.db)[0]
        self.assertEqual(storage.stage(get()), 1)
        storage.verify_identity(self.db, case_id, "portal", "DPO Test")
        self.assertEqual(storage.stage(get()), 2)
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        self.db.execute("UPDATE cases SET customer_id = 'C001'")
        self.assertEqual(storage.stage(get()), 3)
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        self.assertEqual(storage.stage(get()), 4)
        storage.set_status(self.db, case_id, "approved", "DPO Test")
        storage.record_delivery(self.db, case_id, "usb_in_person", "Receipt 1", "DPO Test")
        storage.set_status(self.db, case_id, "sent", "DPO Test")
        self.assertEqual(storage.stage(get()), 5)
        storage.set_status(self.db, case_id, "closed", "DPO Test")
        self.assertEqual(storage.stage(get()), 6)

    def finish(self, received):
        case_id = storage.add_case(self.db, "Anna Test", received, "nLPD")
        storage.verify_identity(self.db, case_id, "portal", "DPO Test")
        storage.set_status(self.db, case_id, "in_review", "DPO Test")
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        storage.set_status(self.db, case_id, "approved", "DPO Test")
        storage.record_delivery(self.db, case_id, "registered_post", "RR1", "DPO Test")
        for status in ("sent", "closed"):
            storage.set_status(self.db, case_id, status, "DPO Test")
        return case_id

    def test_closing_summary_on_time_and_late(self):
        on_time = self.finish(date.today() - timedelta(days=5))
        late = self.finish(date.today() - timedelta(days=40))
        self.assertEqual(storage.answer_summary(self.db, on_time)["days"], 5)
        self.assertTrue(storage.answer_summary(self.db, on_time)["on_time"])
        self.assertFalse(storage.answer_summary(self.db, late)["on_time"])
        self.assertIn("after the deadline", storage.list_events(self.db, late)[-1]["action"])
        self.assertEqual(storage.stats(self.db)["average_days"], 22.5)

    def approved_case(self):
        case_id = self.in_review_case()
        storage.record_decision(self.db, case_id, "full", None, None, "DPO Test", checklist=True)
        storage.set_status(self.db, case_id, "approved", "DPO Test")
        return case_id

    def test_cannot_send_without_delivery_record(self):
        case_id = self.approved_case()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "sent", "DPO Test")

    def test_delivery_rules(self):
        case_id = self.approved_case()
        bad = [("fax", "x"), ("registered_post", " "), ("encrypted_email", "same email"),
               ("encrypted_email", "")]
        for method, detail in bad:
            with self.assertRaises(ValueError):
                storage.record_delivery(self.db, case_id, method, detail, "DPO Test")
        storage.record_delivery(self.db, case_id, "encrypted_email", "phone call", "DPO Test")
        self.assertIn("phone call", storage.list_events(self.db, case_id)[-1]["action"])
        storage.set_status(self.db, case_id, "sent", "DPO Test")

    def test_delivery_only_after_approval(self):
        case_id = self.in_review_case()
        with self.assertRaises(ValueError):
            storage.record_delivery(self.db, case_id, "registered_post", "RR1", "DPO Test")

    def test_cannot_close_before_sending(self):
        case_id = self.in_review_case()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "closed", "DPO Test")

    def test_stats_count_open_overdue_and_soon(self):
        storage.add_case(self.db, "Late", date(2026, 10, 1), "nLPD")    # due 2026-10-31
        storage.add_case(self.db, "Soon", date(2026, 11, 10), "nLPD")   # due 2026-12-10
        storage.add_case(self.db, "Fine", date(2026, 12, 1), "nLPD")    # due 2026-12-31
        result = storage.stats(self.db, today=date(2026, 12, 8))
        self.assertEqual((result["open"], result["overdue"], result["soon"]), (3, 1, 1))

    def test_name_is_required(self):
        case_id = self.new_case()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, case_id, "in_review", "  ")
        self.assertEqual(len(storage.list_events(self.db, case_id)), 1)

    def test_extension_is_saved_and_logged_once(self):
        case_id = self.new_case()  # due 2027-01-02
        args = (self.db, case_id, date(2027, 2, 1), "Many systems", "DPO Test")
        storage.extend_case(*args, today=date(2026, 12, 20))
        self.assertEqual(storage.list_cases(self.db)[0]["due"], "2027-02-01")
        self.assertIn("Many systems", storage.list_events(self.db, case_id)[-1]["action"])
        with self.assertRaises(ValueError):
            storage.extend_case(*args, today=date(2026, 12, 21))

    def test_extension_refused(self):
        case_id = storage.add_case(self.db, "Anna Test", date(2026, 12, 3), "GDPR")
        bad = [
            (date(2027, 2, 1), "Reason", date(2027, 1, 10)),  # notice too late
            (date(2027, 4, 1), "Reason", date(2026, 12, 20)),  # beyond GDPR maximum
            (date(2027, 1, 1), "Reason", date(2026, 12, 20)),  # not later
            (date(2027, 2, 1), " ", date(2026, 12, 20)),       # no reason
        ]
        for new_due, reason, today in bad:
            with self.assertRaises(ValueError):
                storage.extend_case(self.db, case_id, new_due, reason, "DPO Test", today=today)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            storage.add_case(self.db, "  ", date(2026, 12, 3), "nLPD")
        with self.assertRaises(ValueError):
            storage.set_status(self.db, 99, "in_review", "DPO Test")


if __name__ == "__main__":
    unittest.main()


class OrganisationCaseTests(unittest.TestCase):
    def test_old_cases_move_to_the_demo_organisation(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            db = storage.connect(path)
            storage.add_case(db, "Old Case", date(2026, 12, 3), "nLPD")
            with db:
                db.execute("UPDATE cases SET org_id = NULL")  # as in a database made before
            db.close()
            db = storage.connect(path)  # the upgrade runs here
            demo = storage.demo_org_id(db)
            self.assertEqual([c["requester"] for c in storage.list_cases(db, demo)], ["Old Case"])
            self.assertEqual(len(storage.list_organisations(db)), 1)  # demo created once
            db.close()

    def test_cases_and_numbers_are_per_organisation(self):
        db = storage.connect(":memory:")
        other = storage.add_organisation(db, "Adviser", "Other Client", "association")
        storage.add_case(db, "Demo Case", date(2026, 12, 3), "nLPD")
        storage.add_case(db, "Client Case", date(2026, 12, 3), "nLPD", org_id=other)
        self.assertEqual([c["requester"] for c in storage.list_cases(db, other)], ["Client Case"])
        self.assertEqual(storage.stats(db, org_id=other)["open"], 1)
        self.assertEqual(len(storage.list_cases(db)), 2)
        db.close()

    def test_controller_line_from_organisation(self):
        db = storage.connect(":memory:")
        org = storage.get_organisation(db, storage.demo_org_id(db))
        self.assertEqual(storage.controller_line(org), "Entreprise Fictive SA (demo), Rue de "
                         "l'Exemple 10, 1003 Lausanne, privacy@example.com")
        db.close()


class UserTests(unittest.TestCase):
    def test_each_user_sees_only_own_organisations(self):
        db = storage.connect(":memory:")
        storage.demo_org_id(db)
        mine = storage.add_organisation(db, "Ana", "Ana Client", "association", owner="ana")
        self.assertEqual([o["id"] for o in storage.list_organisations(db, owner="ana")], [mine])
        self.assertEqual([o["name"] for o in storage.list_organisations(db, owner="demo")],
                         [storage.DEMO_ORG])
        self.assertEqual(storage.list_organisations(db, owner="ben"), [])
        db.close()

    def test_existing_organisations_belong_to_demo(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            db = storage.connect(path)
            storage.add_organisation(db, "Ana", "Old Client", "association")
            with db:
                db.execute("UPDATE organisations SET owner = NULL")  # before users existed
            db.close()
            db = storage.connect(path)
            self.assertEqual([o["name"] for o in storage.list_organisations(db, owner="demo")],
                             ["Old Client"])
            db.close()


class MemberTests(unittest.TestCase):
    def test_several_users_share_one_organisation(self):
        db = storage.connect(":memory:")
        org = storage.add_organisation(db, "ana", "Shared Client", "association", owner="ana")
        self.assertEqual([o["name"] for o in storage.list_organisations(db, owner="ben")], [])
        storage.add_member(db, org, "ben", "editor", "ana")
        self.assertEqual([o["name"] for o in storage.list_organisations(db, owner="ben")],
                         ["Shared Client"])
        self.assertEqual([(m["user"], m["role"]) for m in storage.list_members(db, org)],
                         [("ana", "admin"), ("ben", "editor")])
        with self.assertRaises(ValueError):
            storage.add_member(db, org, "cleo", "boss", "ana")
        db.close()
