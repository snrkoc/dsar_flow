"""Account deletion and member removal (accounts.py, storage.leave_organisation)."""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import pyotp

import access
import accounts
import audit
import auth
import storage
from tools import purge_accounts

PW = "correct horse battery"
T0 = datetime(2027, 1, 4, 9, 0).astimezone()


class AccountDeletionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "t.db")
        self.db = db = storage.connect(self.path)
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        self.ada = auth.create_user(db, "ada@example.ch", "Ada Muster", PW)
        self.eve = auth.create_user(db, "eve@example.ch", "Eve Exemple", PW)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner=self.ada)
        storage.add_member(db, self.org, self.eve, "editor", self.ada)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def user(self, user_id):
        return auth.get_user(self.db, user_id)

    def audit_text(self) -> str:
        rows = self.db.execute(f"SELECT * FROM {audit.SCHEMA}.audit_log").fetchall()
        return "\n".join(" ".join(str(v) for v in tuple(row)) for row in rows)

    # who may delete
    def test_self_deletion_needs_the_password(self):
        with self.assertRaises(auth.AuthError):
            accounts.request_deletion(self.db, self.eve, self.eve, "wrong password!!", now=T0)
        self.assertEqual(self.user(self.eve)["status"], "active")
        closes = accounts.request_deletion(self.db, self.eve, self.eve, PW, now=T0)
        self.assertEqual(closes, (T0 + timedelta(days=30)).date().isoformat())
        self.assertEqual(self.user(self.eve)["status"], "pending")

    def test_self_deletion_needs_the_2fa_code_when_on(self):
        secret = pyotp.random_base32()
        with self.db:
            self.db.execute("UPDATE users SET totp_secret = ? WHERE id = ?", (secret, self.eve))
        with self.assertRaises(auth.AuthError):
            accounts.request_deletion(self.db, self.eve, self.eve, PW, "000000", now=T0)
        accounts.request_deletion(self.db, self.eve, self.eve, PW,
                                  pyotp.TOTP(secret).at(T0), now=T0)
        self.assertEqual(self.user(self.eve)["status"], "pending")

    def test_org_admin_cannot_delete_an_account(self):
        with self.assertRaises(access.AccessDenied):
            accounts.request_deletion(self.db, self.eve, self.ada, now=T0)
        accounts.request_deletion(self.db, self.eve, self.root, now=T0)  # platform admin
        self.assertEqual(self.user(self.eve)["status"], "pending")

    def test_last_org_admin_and_last_platform_admin_are_protected(self):
        problems = accounts.blockers(self.db, self.ada)
        self.assertEqual(len(problems), 1)
        self.assertIn("Last Org Admin of Club", problems[0])
        with self.assertRaises(auth.AuthError):
            accounts.request_deletion(self.db, self.ada, self.root, now=T0)
        storage.set_member_role(self.db, self.org, self.eve, "admin", self.ada)
        self.assertEqual(accounts.blockers(self.db, self.ada), [])
        self.assertIn("last platform administrator", accounts.blockers(self.db, self.root)[0])

    # what happens
    def test_pending_blocks_sign_in_and_closes_memberships(self):
        token = auth.start_session(self.db, self.eve)
        invite = auth.create_invitation(self.db, "eve@example.ch", "other", "viewer", self.root)
        accounts.request_deletion(self.db, self.eve, self.root, now=T0)
        self.assertIsNone(auth.session_user(self.db, token))
        self.assertIsNone(auth.invitation(self.db, invite))
        self.assertIsNone(storage.member_role(self.db, self.org, self.eve))
        row = self.db.execute("SELECT * FROM org_members WHERE user = ?", (self.eve,)).fetchone()
        self.assertEqual(row["end_reason"], "account deletion")
        with self.assertRaisesRegex(auth.AuthError, "being deleted"):
            auth.check_password_step(self.db, "eve@example.ch", PW)
        with self.assertRaises(auth.AuthError):
            auth.set_active(self.db, self.eve, True, self.root)

    def test_cancel_brings_account_and_memberships_back(self):
        accounts.request_deletion(self.db, self.eve, self.root, now=T0)
        with self.assertRaises(access.AccessDenied):
            accounts.cancel_deletion(self.db, self.eve, self.ada)
        accounts.cancel_deletion(self.db, self.eve, self.root)
        self.assertEqual(self.user(self.eve)["status"], "active")
        self.assertEqual(storage.member_role(self.db, self.org, self.eve), "editor")
        self.assertEqual(auth.check_password_step(self.db, "eve@example.ch", PW), self.eve)

    def test_close_after_30_days_removes_sign_in_data(self):
        auth.start_session(self.db, self.eve)
        accounts.request_deletion(self.db, self.eve, self.root, now=T0)
        self.assertEqual(accounts.run_purge(self.db, T0 + timedelta(days=29))["closed"], [])
        summary = accounts.run_purge(self.db, T0 + timedelta(days=30))
        self.assertEqual(summary["closed"], [self.eve])
        user = self.user(self.eve)
        self.assertEqual(user["status"], "closed")
        for column in ("password_hash", "totp_secret", "email", "last_login_at"):
            self.assertIsNone(user[column], column)
        self.assertEqual(user["former_email"], "eve@example.ch")
        self.assertEqual(user["name"], "Eve Exemple")  # identity kept for the logs
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?",
                                         (self.eve,)).fetchone()[0], 0)
        auth.create_user(self.db, "eve@example.ch", "Eve Again", PW)  # e-mail is free again
        self.assertIsNone(audit.verify_chain(self.db))

    def test_purge_after_two_years_keeps_signatures_and_chain(self):
        storage.set_member_role(self.db, self.org, self.eve, "admin", self.ada)
        storage.approve_notice(self.db, self.org, "privacy", self.eve, "Notice text")
        storage.update_organisation(self.db, self.org, self.eve, town="Lausanne")
        accounts.request_deletion(self.db, self.eve, self.eve, PW, now=T0)
        accounts.run_purge(self.db, T0 + timedelta(days=30))
        closed_at = T0 + timedelta(days=30)
        self.assertEqual(accounts.run_purge(self.db, closed_at + timedelta(days=729))["purged"],
                         [])
        summary = accounts.run_purge(self.db, closed_at + timedelta(days=730))
        self.assertEqual(summary["purged"], [self.eve])
        self.assertIsNone(self.user(self.eve))
        label = accounts.who(self.db, self.eve)
        self.assertRegex(label, r"^Former user #[0-9A-F]{4}$")
        version = storage.list_notice_versions(self.db, self.org, "privacy")[0]
        self.assertEqual(version["approved_by"], "Eve Exemple (Org Admin)")  # decision D4
        journal = storage.list_registre_events(self.db, self.org)
        self.assertTrue(any(label in accounts.humanize(self.db, e["action"]) for e in journal))
        self.assertIsNone(audit.verify_chain(self.db))
        text = self.audit_text()
        self.assertNotIn("eve@example.ch", text)
        self.assertNotIn("Eve Exemple", text)
        self.assertIn(self.eve, text)  # only the opaque id stays

    def test_job_is_idempotent_logged_and_dry_run_changes_nothing(self):
        accounts.request_deletion(self.db, self.eve, self.root, now=T0)
        later = T0 + timedelta(days=31)
        before = self.db.execute(f"SELECT COUNT(*) FROM {audit.SCHEMA}.audit_log").fetchone()[0]
        self.assertEqual(accounts.run_purge(self.db, later, dry_run=True)["closed"], [self.eve])
        after = self.db.execute(f"SELECT COUNT(*) FROM {audit.SCHEMA}.audit_log").fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(self.user(self.eve)["status"], "pending")
        accounts.run_purge(self.db, later)
        self.assertEqual(accounts.run_purge(self.db, later), {"closed": [], "purged": [],
                                                              "exports_removed": []})
        runs = [e for e in audit.entries(self.db, platform_only=True)
                if e["action"].startswith("purge run")]
        self.assertEqual(len(runs), 2)

    def test_command_line_dry_run(self):
        self.db.close()
        self.assertEqual(purge_accounts.main(["--db", self.path, "--dry-run"]), 0)
        self.db = storage.connect(self.path)

    # member removal
    def test_leave_organisation(self):
        with self.assertRaisesRegex(ValueError, "last Org Admin"):
            storage.leave_organisation(self.db, self.org, self.ada)
        storage.leave_organisation(self.db, self.org, self.eve)
        self.assertIsNone(storage.member_role(self.db, self.org, self.eve))
        row = self.db.execute("SELECT * FROM org_members WHERE user = ?", (self.eve,)).fetchone()
        self.assertEqual((row["end_reason"], row["ended_by"]), ("left", self.eve))
        storage.leave_organisation(self.db, self.org, self.ada)  # alone now: allowed

    def test_org_admin_closing_access_is_recorded(self):
        storage.set_member_active(self.db, self.org, self.eve, False, self.ada)
        row = self.db.execute("SELECT * FROM org_members WHERE user = ?", (self.eve,)).fetchone()
        self.assertEqual((row["end_reason"], row["ended_by"]), ("removed by Org Admin", self.ada))
        storage.set_member_active(self.db, self.org, self.eve, True, self.ada)
        self.assertEqual(storage.member_role(self.db, self.org, self.eve), "editor")

    def test_invitation_audit_has_no_e_mail(self):
        token = storage.invite_member(self.db, self.org, "new@example.ch", "viewer", self.ada)
        self.assertTrue(token)
        self.assertNotIn("new@example.ch", self.audit_text())


class MigrationTest(unittest.TestCase):
    """Databases from before opaque ids: ids were e-mails or old user names."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "t.db")
        db = self.db = storage.connect(self.path)
        auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True,
                         user_id="root@castrum.ch")
        auth.create_user(db, "demo@example.ch", "Demo Person", PW, user_id="demo")
        auth.create_user(db, "anna@example.ch", "Anna Muster", PW, user_id="anna@example.ch")
        self.org = storage.add_organisation(db, "root@castrum.ch", "Club", "association",
                                            owner="demo")
        storage.add_member(db, self.org, "anna@example.ch", "admin", "demo")
        storage.approve_notice(db, self.org, "privacy", "anna@example.ch", "Text")
        with db:  # approvals made before signatures stored the user id
            db.execute("UPDATE notice_versions SET approved_by = 'anna@example.ch'")
        storage.update_organisation(db, self.org, "anna@example.ch", town="Morges")
        auth.start_session(db, "anna@example.ch")
        self.assertIn("anna@example.ch", self.audit_text())

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def audit_text(self) -> str:
        rows = self.db.execute(f"SELECT * FROM {audit.SCHEMA}.audit_log").fetchall()
        return "\n".join(" ".join(str(v) for v in tuple(row)) for row in rows)

    def test_migration_replaces_ids_and_reseals(self):
        result = accounts.migrate_ids(self.db, main_path=self.path, now=T0)
        mapping = result["mapping"]
        self.assertEqual(set(mapping), {"root@castrum.ch", "demo", "anna@example.ch"})
        self.assertTrue(all(accounts.is_account_id(v) for v in mapping.values()))
        anna, demo = mapping["anna@example.ch"], mapping["demo"]
        self.assertEqual(auth.get_user(self.db, anna)["email"], "anna@example.ch")
        self.assertEqual(storage.member_role(self.db, self.org, anna), "admin")
        self.assertEqual(storage.member_role(self.db, self.org, demo), "admin")
        self.assertEqual(storage.get_organisation(self.db, self.org)["owner"], demo)
        version = storage.list_notice_versions(self.db, self.org, "privacy")[0]
        self.assertEqual(version["approved_by"], "Anna Muster")
        journal = " ".join(e["action"] for e in storage.list_registre_events(self.db, self.org))
        self.assertNotIn("anna@example.ch", journal)
        self.assertIn(anna, journal)
        self.assertIsNone(audit.verify_chain(self.db))
        text = self.audit_text()
        for old in ("anna@example.ch", "root@castrum.ch"):
            self.assertNotIn(old, text)
        self.assertIn("audit log re-sealed", text)
        self.assertTrue(result["export"] and os.path.exists(result["export"]))
        old = sqlite3.connect(result["export"])
        self.assertIn("anna@example.ch", " ".join(str(r) for r in old.execute(
            "SELECT * FROM audit_log")))
        old.close()
        # sign-in still works with the new id; running again does nothing
        self.assertEqual(auth.check_password_step(self.db, "anna@example.ch", PW), anna)
        self.assertEqual(accounts.migrate_ids(self.db, main_path=self.path)["mapping"], {})

    def test_old_export_is_removed_after_one_year(self):
        export = accounts.migrate_ids(self.db, main_path=self.path, now=T0)["export"]
        summary = accounts.run_purge(self.db, T0 + timedelta(days=364), main_path=self.path)
        self.assertEqual(summary["exports_removed"], [])
        summary = accounts.run_purge(self.db, T0 + timedelta(days=366), main_path=self.path)
        self.assertEqual(summary["exports_removed"], [os.path.basename(export)])
        self.assertFalse(os.path.exists(export))


if __name__ == "__main__":
    unittest.main()
