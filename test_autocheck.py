import unittest
from datetime import date, datetime

import autocheck
import storage


class AutocheckTests(unittest.TestCase):
    def test_due_from_ten_thirty_once_per_day(self):
        day = "2026-12-10"
        self.assertFalse(autocheck.inbox_check_due(datetime(2026, 12, 10, 10, 29), None))
        self.assertTrue(autocheck.inbox_check_due(datetime(2026, 12, 10, 10, 30), None))
        self.assertTrue(autocheck.inbox_check_due(datetime(2026, 12, 10, 15, 0), "2026-12-09"))
        self.assertFalse(autocheck.inbox_check_due(datetime(2026, 12, 10, 15, 0), day))

    def test_check_time_is_configurable(self):
        db = storage.connect(":memory:")
        self.addCleanup(db.close)
        self.assertEqual(autocheck.get_check_time(db), autocheck.CHECK_TIME)
        autocheck.set_check_time(db, datetime(2026, 1, 1, 8, 15).time())
        chosen = autocheck.get_check_time(db)
        self.assertEqual(chosen.strftime("%H:%M"), "08:15")
        self.assertTrue(autocheck.inbox_check_due(datetime(2026, 12, 10, 8, 15), None, chosen))
        self.assertFalse(autocheck.inbox_check_due(datetime(2026, 12, 10, 8, 14), None, chosen))

    def test_check_reports_new_cases_and_remembers_the_day(self):
        db = storage.connect(":memory:")
        self.addCleanup(db.close)
        now = datetime(2026, 12, 10, 10, 31)

        def fake_inbox(connection):
            storage.add_case(connection, "Anna Example", date(2026, 12, 10), "both", "access")
            return ["anna.txt: case 1 opened"]

        result = autocheck.run_inbox_check(db, now, process=fake_inbox)
        self.assertEqual(result["new_ids"], [1])
        self.assertIn("Anna Example", result["lines"][0])
        self.assertIsNone(result["error"])
        self.assertEqual(storage.get_meta(db, "last_inbox_check"), "2026-12-10")
        self.assertFalse(autocheck.inbox_check_due(now, storage.get_meta(db, "last_inbox_check")))
        empty = autocheck.run_inbox_check(db, now, process=lambda connection: [])
        self.assertEqual(empty["new_ids"], [])

    def test_a_failing_check_is_reported_and_not_repeated(self):
        db = storage.connect(":memory:")
        self.addCleanup(db.close)
        now = datetime(2026, 12, 10, 11, 0)

        def broken(connection):
            raise RuntimeError("inbox folder unreadable")

        result = autocheck.run_inbox_check(db, now, process=broken)
        self.assertEqual(result["error"], "inbox folder unreadable")
        self.assertEqual(storage.get_meta(db, "last_inbox_check"), "2026-12-10")


if __name__ == "__main__":
    unittest.main()
