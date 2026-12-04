import tempfile
import unittest
from pathlib import Path

import intake
import storage


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.inbox = Path(self.folder.name)
        self.db = storage.connect(":memory:")

    def tearDown(self):
        self.db.close()
        self.folder.cleanup()

    def drop(self, content):
        (self.inbox / "m.txt").write_text(content, encoding="utf-8")

    def run_intake(self, classify=lambda text: "access"):
        return intake.process_inbox(self.db, self.inbox, classify)

    def test_message_becomes_case_once(self):
        self.drop("From: Anna Test\nDate: 2026-12-01\n\nSend me my data.")
        self.run_intake()
        self.run_intake()
        cases = storage.list_cases(self.db)
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["needs_review"], 1)
        self.assertEqual(cases[0]["law"], "both")

    def test_message_is_stored_with_case(self):
        self.drop("From: Anna Test\nDate: 2026-12-01\n\nSend me my data.")
        self.run_intake()
        self.assertEqual(storage.list_cases(self.db)[0]["message"], "Send me my data.")

    def test_old_message_needs_matching_sender(self):
        self.drop("From: Anna Test\nDate: 2026-12-01\n\nSend me my data.")
        self.run_intake()
        find = intake.find_processed_message
        self.assertEqual(find(1, "Anna Test", "2026-12-01", self.inbox), "Send me my data.")
        self.assertIsNone(find(1, "Someone Else", "2026-12-01", self.inbox))

    def test_identity_filled_only_when_proven(self):
        customers = [{"customer_id": "C1", "name": "Anna Test", "email": "a@example.com"}]
        text = "From: Anna Test\nEmail: a@example.com\n{}Date: 2026-12-01\n\nMy data please."
        for name, mail in (("a.txt", "Mail-Check: dmarc=pass\n"), ("b.txt", "")):
            (self.inbox / name).write_text(text.format(mail), encoding="utf-8")
        intake.process_inbox(self.db, self.inbox, lambda t: "access", customers)
        found = {case["id"]: case["identity"] for case in storage.list_cases(self.db)}
        self.assertIn("C1", found[1])
        self.assertIsNone(found[2])

    def test_case_opens_even_if_model_fails(self):
        def broken(text):
            raise ConnectionError
        self.drop("From: Anna Test\nDate: 2026-12-01\n\nHello")
        self.run_intake(broken)
        self.assertEqual(storage.list_cases(self.db)[0]["request_type"], "unclear")

    def test_bad_file_is_kept_aside(self):
        self.drop("no header here")
        self.run_intake()
        self.assertEqual(storage.list_cases(self.db), [])
        self.assertEqual(len(list((self.inbox / "failed").iterdir())), 1)

    def test_must_be_confirmed_before_review(self):
        self.drop("From: Anna Test\nDate: 2026-12-01\n\nSend me my data.")
        self.run_intake()
        with self.assertRaises(ValueError):
            storage.set_status(self.db, 1, "in_review", "DPO Test")
        storage.confirm_case(self.db, 1, "access", "nLPD", "DPO Test")
        storage.set_status(self.db, 1, "in_review", "DPO Test")
        case = storage.list_cases(self.db)[0]
        self.assertEqual((case["law"], case["due"]), ("nLPD", "2026-12-31"))


if __name__ == "__main__":
    unittest.main()
