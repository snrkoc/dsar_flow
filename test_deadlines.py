import unittest
from datetime import date

from deadlines import due_date, is_weekend, latest_extension


class DueDateTests(unittest.TestCase):
    def test_nlpd_is_30_days(self):
        self.assertEqual(due_date(date(2026, 12, 3), "nLPD"), date(2027, 1, 2))

    def test_gdpr_is_one_month(self):
        self.assertEqual(due_date(date(2026, 12, 3), "GDPR"), date(2027, 1, 3))

    def test_gdpr_month_end(self):
        self.assertEqual(due_date(date(2027, 1, 31), "GDPR"), date(2027, 2, 28))

    def test_both_takes_earlier_date(self):
        self.assertEqual(due_date(date(2027, 1, 31), "both"), date(2027, 2, 28))
        self.assertEqual(due_date(date(2026, 12, 3), "both"), date(2027, 1, 2))

    def test_weekend(self):
        self.assertTrue(is_weekend(date(2027, 1, 2)))    # Saturday
        self.assertFalse(is_weekend(date(2027, 1, 4)))   # Monday

    def test_extension_limit(self):
        self.assertEqual(latest_extension(date(2026, 12, 3), "GDPR"), date(2027, 3, 3))
        self.assertIsNone(latest_extension(date(2026, 12, 3), "nLPD"))

    def test_unknown_law(self):
        with self.assertRaises(ValueError):
            due_date(date(2026, 12, 3), "KVKK")


if __name__ == "__main__":
    unittest.main()
