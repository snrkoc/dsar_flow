import unittest
from datetime import date

import registre_check as rc
import storage


class DeleteOrganisationTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "ana", "Gone Client", "association",
                                            owner="ana")
        self.keep = storage.add_organisation(self.db, "ana", "Kept Client", "association",
                                             owner="ana")
        for org in (self.org, self.keep):
            example = rc.example_activity("association")
            storage.add_activity(self.db, org, "ana", example.pop("name"),
                                 example.pop("purpose"), **example)
            storage.add_case(self.db, "Person", date(2026, 12, 1), "nLPD", org_id=org)

    def tearDown(self):
        self.db.close()

    def test_admin_deletes_organisation_and_its_data_only(self):
        removed = storage.delete_organisation(self.db, self.org, "ana", "Gone Client")
        self.assertEqual(removed["processing_activities"], 1)
        self.assertEqual(removed["cases"], 1)
        self.assertEqual([o["name"] for o in storage.list_organisations(self.db, owner="ana")],
                         ["Kept Client"])
        self.assertEqual(storage.list_activities(self.db, self.org), [])
        self.assertEqual(storage.list_cases(self.db, self.org), [])
        self.assertEqual(len(storage.list_activities(self.db, self.keep)), 1)
        self.assertEqual(len(storage.list_cases(self.db, self.keep)), 1)
        orphans = self.db.execute("SELECT COUNT(*) FROM events WHERE case_id NOT IN "
                                  "(SELECT id FROM cases)").fetchone()[0]
        self.assertEqual(orphans, 0)
        last = storage.list_registre_events(self.db, self.org)[-1]
        self.assertEqual(last["actor"], "ana")
        self.assertIn("organisation deleted: Gone Client", last["action"])

    def test_wrong_name_or_not_admin_deletes_nothing(self):
        with self.assertRaises(ValueError):
            storage.delete_organisation(self.db, self.org, "ana", "gone client")
        storage.add_member(self.db, self.org, "ben", "editor", "ana")
        with self.assertRaises(ValueError):
            storage.delete_organisation(self.db, self.org, "ben", "Gone Client")
        with self.assertRaises(ValueError):
            storage.delete_organisation(self.db, self.org, "eve", "Gone Client")
        self.assertEqual(len(storage.list_organisations(self.db, owner="ana")), 2)


if __name__ == "__main__":
    unittest.main()
