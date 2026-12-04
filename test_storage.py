import unittest
from datetime import date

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
        for status in ("in_review", "approved", "sent"):
            storage.set_status(self.db, case_id, status, "DPO Test")
        events = storage.list_events(self.db, case_id)
        self.assertEqual(len(events), 5)
        self.assertEqual(events[3]["action"], "in_review -> approved")
        self.assertEqual(events[3]["actor"], "DPO Test")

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
        storage.set_status(self.db, case_id, "approved", "DPO Test")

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
