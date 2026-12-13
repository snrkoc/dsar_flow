"""Roles and permissions (access.py) and their checks inside storage.py."""
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import access
import audit
import auth
import platform_admin
import storage
from tools import migrate_users

PW = "correct horse battery"


class AccessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        db = self.db
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        for name in ("ada", "eve", "rex", "vic", "out"):
            auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner="ada")
        storage.add_member(db, self.org, "eve", "editor", "ada")
        storage.add_member(db, self.org, "rex", "reporter", "ada")
        storage.add_member(db, self.org, "vic", "viewer", "ada")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def add_activity(self, actor):
        return storage.add_activity(self.db, self.org, actor, "Members", "Manage members")

    def test_matrix_for_edits(self):
        self.add_activity("ada")
        self.add_activity("eve")
        for actor in ("rex", "vic", "out", self.root):
            with self.assertRaises(access.AccessDenied, msg=actor):
                self.add_activity(actor)
        self.assertEqual(len(storage.list_activities(self.db, self.org)), 2)  # rolled back

    def test_admin_only_actions(self):
        for actor in ("eve", "rex", "vic"):
            with self.assertRaises(ValueError, msg=actor):
                storage.update_organisation(self.db, self.org, actor, town="Lausanne")
            with self.assertRaises(ValueError, msg=actor):
                storage.set_member_role(self.db, self.org, "vic", "editor", actor)
            with self.assertRaises(ValueError, msg=actor):
                storage.invite_member(self.db, self.org, "x@example.ch", "viewer", actor)
        storage.update_organisation(self.db, self.org, "ada", town="Lausanne")
        storage.set_member_role(self.db, self.org, "vic", "editor", "ada")
        self.assertEqual(storage.member_role(self.db, self.org, "vic"), "editor")

    def test_reporter_can_report_and_pass_on_requests_only(self):
        storage.add_report(self.db, self.org, "rex", datetime.now() - timedelta(hours=1),
                           "Laptop lost")
        case = storage.submit_request(self.db, self.org, "rex", "Paul Muster", "p@x.ch",
                                      date.today(), "email", "What do you hold on me?")
        [mine] = storage.list_submitted_requests(self.db, self.org, "rex")
        self.assertEqual((mine["id"], mine["status"]), (case, "new"))
        row = self.db.execute("SELECT needs_review FROM cases WHERE id = ?", (case,)).fetchone()
        self.assertEqual(row[0], 1)
        with self.assertRaises(access.AccessDenied):
            storage.submit_request(self.db, self.org, "vic", "P", "", date.today(), "email", "x")
        with self.assertRaises(ValueError):
            storage.submit_request(self.db, self.org, "rex", "P", "", date.today()
                                   + timedelta(days=2), "email", "x")

    def test_last_org_admin_stays(self):
        with self.assertRaises(ValueError):
            storage.set_member_role(self.db, self.org, "ada", "editor", "ada")
        with self.assertRaises(ValueError):
            storage.set_member_active(self.db, self.org, "ada", False, "ada")
        storage.set_member_role(self.db, self.org, "eve", "admin", "ada")
        storage.set_member_active(self.db, self.org, "ada", False, "eve")
        self.assertIsNone(access.role(self.db, self.org, "ada"))
        self.assertEqual([m["user"] for m in storage.list_members(self.db, self.org)],
                         ["eve", "rex", "vic"])

    def test_closed_member_loses_access(self):
        storage.set_member_active(self.db, self.org, "eve", False, "ada")
        with self.assertRaises(access.AccessDenied):
            self.add_activity("eve")
        self.assertEqual(storage.list_organisations(self.db, owner="eve"), [])

    def test_platform_admin_sees_no_data_without_grant(self):
        self.assertEqual(storage.list_organisations(self.db, owner=self.root), [])
        self.assertIsNone(access.role(self.db, self.org, self.root))
        line = platform_admin.overview(self.db, self.root)[0]
        self.assertEqual((line["name"], line["members"], line["admins"]), ("Club", 4, 1))
        with self.assertRaises(access.AccessDenied):
            platform_admin.overview(self.db, "ada")

    def test_support_grant_is_limited_and_logged(self):
        with self.assertRaises(access.AccessDenied):
            access.grant_support(self.db, self.org, "eve", "read", 1, "help")
        with self.assertRaises(ValueError):
            access.grant_support(self.db, self.org, "ada", "read", 1, " ")
        access.grant_support(self.db, self.org, "ada", "read", 1, "Question about RoPA")
        self.assertEqual(access.role(self.db, self.org, self.root), "viewer")
        self.assertEqual([o["id"] for o in storage.list_organisations(self.db, self.root)],
                         [self.org])
        with self.assertRaises(access.AccessDenied):  # read only
            self.add_activity(self.root)
        later = datetime.now().astimezone() + timedelta(hours=2)
        self.assertIsNone(access.role(self.db, self.org, self.root, now=later))
        access.grant_support(self.db, self.org, "ada", "edit", 24, "Fix the RoPA")
        self.add_activity(self.root)
        entry = audit.entries(self.db, org_id=self.org)[0]
        self.assertEqual((entry["user_id"], entry["support"]), (self.root, 1))
        access.end_support(self.db, self.org, "ada")
        self.assertIsNone(access.role(self.db, self.org, self.root))
        self.assertIn("support access ended", audit.entries(self.db, org_id=self.org)[0]["action"])

    def test_suspended_licence_is_read_only_and_closed_has_no_access(self):
        access.set_licence(self.db, self.org, "suspended", self.root)
        self.assertEqual(access.role(self.db, self.org, "ada"), "viewer")
        with self.assertRaises(access.AccessDenied):
            self.add_activity("ada")
        access.set_licence(self.db, self.org, "closed", self.root)
        self.assertEqual(storage.list_organisations(self.db, owner="ada"), [])
        with self.assertRaises(access.AccessDenied):
            access.set_licence(self.db, self.org, "active", "ada")

    def test_pages_per_role(self):
        self.assertTrue(access.may_open(self.db, self.org, "vic", "requests"))
        self.assertFalse(access.may_open(self.db, self.org, "vic", "wizard"))
        self.assertFalse(access.may_open(self.db, self.org, "rex", "ropa"))
        self.assertTrue(access.may_open(self.db, self.org, "rex", "report-request"))
        self.assertFalse(access.may_open(self.db, self.org, "out", "home"))

    def test_only_platform_staff_create_organisations(self):
        with self.assertRaises(access.AccessDenied):
            storage.add_organisation(self.db, "ada", "Other", "association", owner="ada")
        org, token = platform_admin.create_customer(self.db, self.root, "New NGO", "association",
                                                    "boss@ngo.ch")
        self.assertEqual(storage.list_members(self.db, org), [])
        joined = storage.accept_invitation(self.db, token, "Boss", "a long new password")
        self.assertEqual(storage.member_role(self.db, org, joined["user_id"]), "admin")
        self.assertEqual(access.licence(self.db, org), "trial")

    def test_castrum_dpo_link_and_inbox(self):
        dpo = platform_admin.create_staff(self.db, self.root, "dora@castrum.ch", "Dora")
        platform_admin.link_castrum_dpo(self.db, self.root, self.org, dpo)
        self.assertEqual(storage.member_role(self.db, self.org, dpo), "editor")
        storage.add_support_message(self.db, self.org, "ada", "Do we need a DPIA?")
        self.assertEqual([line["org_id"] for line in storage.support_inbox(self.db, dpo)],
                         [self.org])
        storage.add_support_message(self.db, self.org, dpo, "Yes: FADP art. 22 para. 1.")
        self.assertTrue(storage.list_support_messages(self.db, self.org)[-1]["from_dpo"])
        with self.assertRaises(ValueError):  # reporters do not use the chat
            storage.add_support_message(self.db, self.org, "rex", "Hello")
        other = platform_admin.create_staff(self.db, self.root, "otto@castrum.ch", "Otto")
        self.assertEqual(storage.support_inbox(self.db, other), [])

    def test_every_change_is_in_the_audit_log(self):
        self.add_activity("eve")
        entry = audit.entries(self.db, org_id=self.org)[0]
        self.assertEqual((entry["user_id"], entry["role"]), ("eve", "editor"))
        self.assertIn("activity", entry["action"])
        self.assertIsNone(audit.verify_chain(self.db))


class LegacyAndMigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "old.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_database_without_accounts_stays_open_then_migrates(self):
        db = storage.connect(self.path)
        org = storage.demo_org_id(db)
        storage.add_member(db, org, "ana", "editor", "demo")
        storage.add_activity(db, org, "Anyone", "Members", "Manage")  # no accounts: no checks
        self.assertFalse(access.enforced(db))
        self.assertEqual(migrate_users.legacy_users(db), ["ana", "demo", "dpo"])
        migrate_users.migrate_one(db, "demo", "me@example.ch", "Me", PW, platform_admin=True)
        migrate_users.migrate_one(db, "dpo", "dpo@example.ch", "Dora")
        self.assertTrue(access.enforced(db))
        self.assertEqual(access.role(db, org, "demo"), "admin")  # memberships kept
        self.assertTrue(access.is_castrum_dpo(db, "dpo"))
        self.assertEqual(migrate_users.legacy_users(db), ["ana"])
        with self.assertRaises(access.AccessDenied):  # now checked
            storage.add_activity(db, org, "Anyone", "Other", "Purpose")
        self.assertEqual(len(storage.list_activities(db, org)), 1)
        db.close()


if __name__ == "__main__":
    unittest.main()
