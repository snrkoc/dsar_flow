import unittest
from datetime import date

import reminders
import storage


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.addCleanup(self.db.close)

    def levels(self, today):
        return [(i["case_id"], i["level"]) for i in reminders.collect(self.db, today)]

    def test_overdue_soon_and_quiet(self):
        late = storage.add_case(self.db, "Late", date(2026, 10, 1), "nLPD")   # due 2026-10-31
        soon = storage.add_case(self.db, "Soon", date(2026, 11, 10), "nLPD")  # due 2026-12-10
        storage.add_case(self.db, "Fine", date(2026, 12, 1), "nLPD")          # due 2026-12-31
        result = self.levels(date(2026, 12, 8))
        self.assertIn((late, "overdue"), result)
        self.assertIn((soon, "soon"), result)
        self.assertFalse([r for r in result if r[0] == 3 and r[1] in ("overdue", "soon")])

    def test_due_today_and_tomorrow(self):
        today = storage.add_case(self.db, "T", date(2026, 11, 8), "nLPD")      # due 2026-12-08
        tomorrow = storage.add_case(self.db, "M", date(2026, 11, 9), "nLPD")   # due 2026-12-09
        result = reminders.collect(self.db, date(2026, 12, 8))
        self.assertEqual(result[0]["level"], "today")
        self.assertIn("DUE TODAY", result[0]["text"])
        self.assertTrue(any(i["case_id"] == tomorrow and "TOMORROW" in i["text"] for i in result))
        self.assertEqual(result[0]["case_id"], today)

    def test_weekend_due_date(self):
        saturday = storage.add_case(self.db, "Sat", date(2026, 12, 3), "nLPD")  # due Sat 2027-01-02
        self.assertIn((saturday, "soon"), self.levels(date(2026, 12, 31)))

    def test_waiting_for_confirmation_and_identity(self):
        flagged = storage.add_case(self.db, "A", date(2026, 12, 1), "nLPD", needs_review=True)
        plain = storage.add_case(self.db, "B", date(2026, 12, 1), "nLPD")
        result = self.levels(date(2026, 12, 5))
        self.assertIn((flagged, "action"), result)
        self.assertIn((plain, "action"), result)
        self.assertEqual(self.levels(date(2026, 12, 2)), [])

    def test_digest_text(self):
        storage.add_case(self.db, "Late", date(2026, 10, 1), "nLPD")
        text = reminders.digest(reminders.collect(self.db, date(2026, 12, 8)))
        self.assertTrue(text.startswith("[OVERDUE] case 1 (Late)"))
        self.assertEqual(reminders.digest([]), "No reminders.")


if __name__ == "__main__":
    unittest.main()
