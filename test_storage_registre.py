import unittest

import registre_check as rc
import storage


class RegistreStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "Adviser Test", "Association Exemple",
                                            "association", town="Lausanne", canton="VD",
                                            gdpr_applies="no")

    def tearDown(self):
        self.db.close()

    def activity(self, org=None, **extra):
        fields = {"data_subjects": ["members"], "recipients": [{"type": "internal", "detail": "Committee"}],
                  "data_categories": [{"category": "identity", "description": "Name, address",
                                       "retention": "Membership plus 2 years"}]}
        fields.update(extra)
        return storage.add_activity(self.db, org or self.org, "Adviser Test",
                                    "Member management", "Manage memberships and fees", **fields)

    # organisations
    def test_organisation_is_stored_and_logged(self):
        org = storage.get_organisation(self.db, self.org)
        self.assertEqual((org["name"], org["canton"], org["role"]),
                         ("Association Exemple", "VD", "controller"))
        self.assertIn("organisation created", storage.list_registre_events(self.db, self.org)[0]["action"])

    def test_organisation_validation(self):
        with self.assertRaises(ValueError):
            storage.add_organisation(self.db, "A", " ", "association")
        with self.assertRaises(ValueError):
            storage.add_organisation(self.db, "A", "Club", "club")
        with self.assertRaises(ValueError):
            storage.add_organisation(self.db, "", "Club", "association")
        with self.assertRaises(ValueError):
            storage.add_organisation(self.db, "A", "Club", "association", password="x")

    def test_update_organisation(self):
        storage.update_organisation(self.db, self.org, "Adviser Test", gdpr_applies="yes")
        self.assertEqual(storage.get_organisation(self.db, self.org)["gdpr_applies"], "yes")
        with self.assertRaises(ValueError):
            storage.update_organisation(self.db, "missing", "Adviser Test", town="Bern")

    # register check
    def test_check_stores_suggestion_and_decision(self):
        storage.save_register_check(self.db, self.org, "Adviser Test", 2027,
                                    {"part_time": 2, "volunteers": 30}, rc.NO, rc.NO)
        check = storage.latest_register_check(self.db, self.org)
        self.assertEqual(check["collaborators"], 32)
        self.assertEqual((check["result_nlpd"], check["decision"]), (rc.EXEMPT, rc.EXEMPT))
        self.assertEqual(check["result_gdpr"], rc.NOT_APPLICABLE)
        self.assertEqual(check["rule_version"], rc.RULE_VERSION)

    def test_large_scale_gives_risky_only_scope(self):
        storage.save_register_check(self.db, self.org, "Adviser Test", 2027,
                                    {"volunteers": 180}, rc.YES, rc.NO)
        check = storage.latest_register_check(self.db, self.org)
        self.assertEqual((check["result_nlpd"], check["scope_nlpd"]), (rc.REQUIRED, "risky_only"))

    def test_different_decision_needs_a_note(self):
        with self.assertRaises(ValueError):
            storage.save_register_check(self.db, self.org, "Adviser Test", 2027, {"full_time": 1},
                                        rc.NO, rc.NO, decision=rc.REQUIRED)
        storage.save_register_check(self.db, self.org, "Adviser Test", 2027, {"full_time": 1},
                                    rc.NO, rc.NO, decision=rc.REQUIRED, note="Keep one anyway")
        self.assertEqual(storage.latest_register_check(self.db, self.org)["decision"], rc.REQUIRED)

    def test_no_check_yet(self):
        self.assertIsNone(storage.latest_register_check(self.db, self.org))

    # processing activities
    def test_activity_gets_reference_and_lists(self):
        self.activity()
        self.activity()
        refs = [a["ref"] for a in storage.list_activities(self.db, self.org)]
        self.assertEqual(refs, ["REF-001", "REF-002"])
        first = storage.list_activities(self.db, self.org)[0]
        self.assertEqual(first["data_categories"][0]["retention"], "Membership plus 2 years")

    def test_activity_requires_purpose_and_known_values(self):
        with self.assertRaises(ValueError):
            storage.add_activity(self.db, self.org, "A", "Newsletter", " ")
        with self.assertRaises(ValueError):
            self.activity(sensitive=["religion"])
        with self.assertRaises(ValueError):
            self.activity(transfers=[{"country": "États-Unis", "safeguard": "privacy_shield"}])
        with self.assertRaises(ValueError):
            self.activity(transfers=[{"country": " ", "safeguard": "adequacy"}])

    def test_processor_entry_names_controller(self):
        with self.assertRaises(ValueError):
            self.activity(role="processor")
        self.activity(role="processor", controller_name="Fédération Exemple")

    def test_activities_are_separated_by_organisation(self):
        other = storage.add_organisation(self.db, "A", "Autre association", "association")
        activity_id = self.activity()
        self.activity(org=other)
        self.assertEqual(len(storage.list_activities(self.db, self.org)), 1)
        self.assertEqual(storage.list_activities(self.db, other)[0]["ref"], "REF-001")
        with self.assertRaises(ValueError):
            storage.get_activity(self.db, other, activity_id)
        with self.assertRaises(ValueError):
            storage.update_activity(self.db, other, activity_id, "A", status="active")

    def test_update_activity_is_logged(self):
        activity_id = self.activity()
        storage.update_activity(self.db, self.org, activity_id, "Adviser Test", status="active",
                                security=["backup", "access_control"])
        activity = storage.get_activity(self.db, self.org, activity_id)
        self.assertEqual((activity["status"], activity["security"]),
                         ("active", ["backup", "access_control"]))
        self.assertIn("REF-001 updated", storage.list_registre_events(self.db, self.org)[-1]["action"])


    def test_consent_tracking_keeps_where_not_who(self):
        activity_id = self.activity(consent="yes", consent_where="Newsletter tool")
        activity = storage.get_activity(self.db, self.org, activity_id)
        self.assertEqual(rc.consent_gaps(activity), ["consent_withdraw", "consent_proof"])
        storage.update_activity(self.db, self.org, activity_id, "Adviser Test",
                                consent_withdraw="Link in each newsletter",
                                consent_proof="Sign-up date kept by the tool")
        self.assertEqual(rc.consent_gaps(storage.get_activity(self.db, self.org, activity_id)), [])
        with self.assertRaises(ValueError):
            storage.update_activity(self.db, self.org, activity_id, "Adviser Test",
                                    consent="maybe")
        self.assertEqual(rc.consent_gaps({"consent": "no"}), [])
        self.assertEqual(len(rc.consent_gaps({"consent": ""}, based_on_consent=True)), 3)


class RecipientRowsTest(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect(":memory:")
        self.org = storage.add_organisation(self.db, "T", "Org", "association")

    def tearDown(self):
        self.db.close()

    def test_recipients_are_rows_with_a_description(self):
        rows = [{"type": "internal", "detail": "Comité"},
                {"type": "processors", "detail": "Newsletter provider (Suisse)"}]
        activity_id = storage.add_activity(self.db, self.org, "T", "Newsletter", "Inform members",
                                           recipients=rows)
        self.assertEqual(storage.get_activity(self.db, self.org, activity_id)["recipients"], rows)

    def test_old_type_list_is_refused(self):
        with self.assertRaises(ValueError):
            storage.add_activity(self.db, self.org, "T", "Newsletter", "Inform", recipients=["internal"])
        with self.assertRaises(ValueError):
            storage.add_activity(self.db, self.org, "T", "Newsletter", "Inform",
                                 recipients=[{"type": "friends", "detail": ""}])

    def test_old_records_are_migrated_without_loss(self):
        now = "2026-12-10T00:00:00+01:00"
        for ref, types, note in (("REF-001", '["processors"]', "Newsletter provider"),
                                 ("REF-002", '["internal", "partners"]', "Comité; Fédération")):
            self.db.execute("INSERT INTO processing_activities (org_id, ref, name, purpose, "
                            "recipients, recipients_note, created_at, updated_at, updated_by) "
                            "VALUES (?, ?, 'x', 'y', ?, ?, ?, ?, 'T')",
                            (self.org, ref, types, note, now, now))
        storage._migrate_recipients(self.db)
        single, several = storage.list_activities(self.db, self.org)
        self.assertEqual(single["recipients"], [{"type": "processors", "detail": "Newsletter provider"}])
        self.assertEqual(single["recipients_note"], "")
        self.assertEqual([r["type"] for r in several["recipients"]], ["internal", "partners"])
        self.assertEqual(several["recipients_note"], "Comité; Fédération")


class MigrationTest(unittest.TestCase):
    def test_old_organisation_table_gets_new_columns(self):
        import os
        import sqlite3
        import tempfile
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "old.db")
        old = sqlite3.connect(path)
        old.execute("CREATE TABLE organisations (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                    "legal_form TEXT NOT NULL, uid_number TEXT, address TEXT, postcode TEXT, "
                    "town TEXT, canton TEXT, country TEXT, contact_email TEXT, contact_phone TEXT, "
                    "adviser_name TEXT, adviser_email TEXT, role TEXT NOT NULL DEFAULT 'controller', "
                    "gdpr_applies TEXT NOT NULL DEFAULT 'unsure', eu_representative TEXT, "
                    "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
        old.commit()
        old.close()
        db = storage.connect(path)
        org = storage.add_organisation(db, "T", "Org", "association", responsible_name="Anna")
        self.assertEqual(storage.get_organisation(db, org)["responsible_name"], "Anna")
        db.close()


    def test_old_activity_table_gets_dismissed_flags(self):
        import os
        import sqlite3
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        old = sqlite3.connect(path)
        old.execute("CREATE TABLE processing_activities (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "org_id TEXT NOT NULL, ref TEXT NOT NULL, name TEXT NOT NULL, "
                    "role TEXT NOT NULL DEFAULT 'controller', controller_name TEXT, "
                    "purpose TEXT NOT NULL, sub_purposes TEXT NOT NULL DEFAULT '[]', "
                    "data_subjects TEXT NOT NULL DEFAULT '[]', data_subjects_note TEXT, "
                    "data_categories TEXT NOT NULL DEFAULT '[]', sensitive TEXT NOT NULL DEFAULT '[]', "
                    "recipients TEXT NOT NULL DEFAULT '[]', recipients_note TEXT, "
                    "security TEXT NOT NULL DEFAULT '[]', security_note TEXT, "
                    "transfers TEXT NOT NULL DEFAULT '[]', joint_controllers TEXT NOT NULL DEFAULT '[]', "
                    "status TEXT NOT NULL DEFAULT 'draft', owner TEXT, created_at TEXT NOT NULL, "
                    "updated_at TEXT NOT NULL, updated_by TEXT NOT NULL, UNIQUE (org_id, ref))")
        old.execute("INSERT INTO processing_activities (org_id, ref, name, purpose, created_at, "
                    "updated_at, updated_by) VALUES ('o', 'REF-001', 'x', 'y', 'n', 'n', 'T')")
        old.commit()
        old.close()
        db = storage.connect(path)
        self.assertEqual(storage.list_activities(db, "o")[0]["sensitive_dismissed"], [])
        db.close()


class SensitiveDecisionTest(unittest.TestCase):
    def test_dismissed_flags_are_stored_checked_and_logged(self):
        db = storage.connect(":memory:")
        org = storage.add_organisation(db, "T", "Org", "association")
        activity_id = storage.add_activity(db, org, "T", "Camp", "Recueillir les certificats médicaux")
        storage.update_activity(db, org, activity_id, "T", sensitive_dismissed=["health"])
        self.assertEqual(storage.get_activity(db, org, activity_id)["sensitive_dismissed"], ["health"])
        self.assertIn("sensitive_dismissed", storage.list_registre_events(db, org)[-1]["action"])
        with self.assertRaises(ValueError):
            storage.update_activity(db, org, activity_id, "T", sensitive_dismissed=["gossip"])
        db.close()


class EmptyCellTest(unittest.TestCase):
    def test_empty_table_cells_are_stored_as_empty_text(self):
        db = storage.connect(":memory:")
        org = storage.add_organisation(db, "T", "Org", "association")
        rows = [{"category": "other", "description": "x", "retention": float("nan")}]
        activity_id = storage.add_activity(db, org, "T", "Camp", "Organiser", data_categories=rows)
        stored = storage.get_activity(db, org, activity_id)["data_categories"]
        self.assertEqual(stored[0]["retention"], "")
        events = len(storage.list_registre_events(db, org))
        storage.update_activity(db, org, activity_id, "T", data_categories=rows)
        self.assertEqual(len(storage.list_registre_events(db, org)), events)  # no change logged
        db.execute("UPDATE processing_activities SET data_categories = "
                   "'[{\"category\": \"other\", \"retention\": NaN}]'")  # saved before the fix
        self.assertEqual(storage.get_activity(db, org, activity_id)["data_categories"][0]["retention"], "")
        db.close()


if __name__ == "__main__":
    unittest.main()
