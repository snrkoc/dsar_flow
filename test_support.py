"""Human DPO support: message checks, contact links and the stored conversations."""
import unittest

import storage
import support


class SupportLogicTests(unittest.TestCase):
    def test_contact_details_come_from_one_place(self):
        self.assertEqual(support.SUPPORT_EMAIL, "info@alpinelegalcyber.ch")
        self.assertEqual(support.mailto_link(), "mailto:info@alpinelegalcyber.ch?subject="
                         "Question%20for%20my%20DPO%20%28Castrum%20DPO%29")
        self.assertEqual(support.tel_link(), "tel:+410000000")
        self.assertEqual(support.phone_display(), support.SUPPORT_PHONE)

    def test_clean_message(self):
        self.assertEqual(support.clean_message("  Hello\r\nDPO\x07 "), "Hello\nDPO")
        with self.assertRaises(ValueError):
            support.clean_message("   ")
        with self.assertRaises(ValueError):
            support.clean_message("x" * (support.MAX_LENGTH + 1))

    def test_personal_data_hints(self):
        self.assertEqual(support.personal_data_hints("Do we need a RoPA for our club?"), [])
        self.assertEqual(support.personal_data_hints("Her number is 756.1234.5678.97"),
                         ["an AVS number"])
        self.assertIn("a bank account number (IBAN)",
                      support.personal_data_hints("IBAN CH93 0076 2011 6238 5295 7"))
        self.assertIn("a payment card number",
                      support.personal_data_hints("card 4111 1111 1111 1111"))
        self.assertIn("an e-mail address", support.personal_data_hints("write to ana@example.ch"))
        self.assertEqual(support.personal_data_hints("I also wrote to info@alpinelegalcyber.ch"),
                         [])

    def test_dpo_staff(self):
        self.assertTrue(support.is_dpo_staff("DPO "))
        self.assertFalse(support.is_dpo_staff("demo"))


class SupportStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "ana", "Club Vaud", "association",
                                            owner="ana")
        self.other = storage.add_organisation(self.db, "ben", "Other SA", "sa", owner="ben")

    def tearDown(self):
        self.db.close()

    def test_conversation_between_member_and_dpo(self):
        storage.add_support_message(self.db, self.org, "ana", "Do we need a RoPA?")
        self.assertEqual(storage.unseen_support_count(self.db, self.org, by_dpo=True), 1)
        inbox = storage.support_inbox(self.db)
        self.assertEqual([(i["org_name"], i["waiting"], i["unseen"]) for i in inbox],
                         [("Club Vaud", True, 1)])
        storage.mark_support_seen(self.db, self.org, by_dpo=True)
        storage.add_support_message(self.db, self.org, "dpo", "Yes, see FADP art. 12.")
        messages = storage.list_support_messages(self.db, self.org)
        self.assertEqual([(m["author"], m["from_dpo"]) for m in messages],
                         [("ana", 0), ("dpo", 1)])
        self.assertIsNotNone(messages[0]["seen_at"])
        self.assertEqual(storage.unseen_support_count(self.db, self.org, by_dpo=False), 1)
        self.assertFalse(storage.support_inbox(self.db)[0]["waiting"])
        storage.mark_support_seen(self.db, self.org, by_dpo=False)
        self.assertEqual(storage.unseen_support_count(self.db, self.org, by_dpo=False), 0)

    def test_messages_stay_in_their_organisation(self):
        storage.add_support_message(self.db, self.org, "ana", "Question of Club Vaud")
        self.assertEqual(storage.list_support_messages(self.db, self.other), [])
        with self.assertRaises(ValueError):  # ben is not a member of Club Vaud
            storage.add_support_message(self.db, self.org, "ben", "Hello")
        with self.assertRaises(ValueError):
            storage.add_support_message(self.db, "no-such-org", "dpo", "Hello")
        with self.assertRaises(ValueError):
            storage.add_support_message(self.db, self.org, "ana", "  ")

    def test_deleting_the_organisation_deletes_its_messages(self):
        storage.add_support_message(self.db, self.org, "ana", "Question")
        removed = storage.delete_organisation(self.db, self.org, "ana", "Club Vaud")
        self.assertEqual(removed["support_messages"], 1)
        self.assertEqual(storage.support_inbox(self.db), [])


if __name__ == "__main__":
    unittest.main()
