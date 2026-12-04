import unittest

import identity

CUSTOMERS = [{"customer_id": "C001", "name": "Anna Test", "email": "anna@example.com"}]


class IdentityTests(unittest.TestCase):
    def check(self, name="Anna Test", email="anna@example.com", mail="dmarc=pass"):
        return identity.check(name, email, mail, CUSTOMERS)[0]

    def test_registered_authenticated_address(self):
        self.assertTrue(self.check(email="Anna@Example.com"))

    def test_doubtful_cases_are_not_verified(self):
        self.assertFalse(self.check(email=""))
        self.assertFalse(self.check(email="other@example.com"))
        self.assertFalse(self.check(name="Someone Else"))
        self.assertFalse(self.check(mail=""))
        self.assertFalse(self.check(mail="dmarc=fail"))


if __name__ == "__main__":
    unittest.main()
