"""Accounts and sign-in (auth.py) and the audit log (audit.py)."""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import pyotp

import audit
import auth
import storage

PW = "correct horse battery"


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = storage.connect(str(Path(self.tmp.name) / "t.db"))
        self.uid = auth.create_user(self.db, "Anna@Example.ch", "Anna Muster", PW)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    # passwords
    def test_password_is_stored_as_salted_argon2id_hash(self):
        row = auth.get_user(self.db, self.uid)
        self.assertTrue(row["password_hash"].startswith("$argon2id$"))
        self.assertNotIn(PW, row["password_hash"])
        other = auth.create_user(self.db, "b@example.ch", "Ben", PW)
        self.assertNotEqual(row["password_hash"], auth.get_user(self.db, other)["password_hash"])

    def test_password_rules(self):
        self.assertIn("12", auth.password_problem("short"))
        self.assertIsNotNone(auth.password_problem("password1234"))
        self.assertIsNotNone(auth.password_problem("aaaaaaaaaaaaaaa"))
        self.assertIsNotNone(auth.password_problem("anna-is-great-2026", "anna@x.ch"))
        self.assertIsNone(auth.password_problem("purple lake under snow"))
        with self.assertRaises(auth.AuthError):
            auth.create_user(self.db, "c@example.ch", "Carl", "short")

    def test_email_is_unique_and_case_insensitive(self):
        self.assertRegex(self.uid, r"^a_[0-9a-f]{16}$")  # opaque id, not the e-mail
        self.assertEqual(auth.get_user(self.db, self.uid)["email"], "anna@example.ch")
        with self.assertRaises(auth.AuthError):
            auth.create_user(self.db, "anna@EXAMPLE.ch", "Other", PW)

    # sign-in
    def test_sign_in_and_same_message_for_unknown_email(self):
        self.assertEqual(auth.check_password_step(self.db, "anna@example.ch", PW), self.uid)
        with self.assertRaises(auth.AuthError) as wrong:
            auth.check_password_step(self.db, "anna@example.ch", "wrong password!!")
        with self.assertRaises(auth.AuthError) as unknown:
            auth.check_password_step(self.db, "nobody@example.ch", PW)
        self.assertEqual(str(wrong.exception), str(unknown.exception))

    def test_five_failures_lock_for_15_minutes(self):
        for _ in range(auth.MAX_FAILURES):
            with self.assertRaises(auth.AuthError):
                auth.check_password_step(self.db, "anna@example.ch", "wrong password!!")
        with self.assertRaises(auth.AuthError) as locked:
            auth.check_password_step(self.db, "anna@example.ch", PW)
        self.assertIn("Too many attempts", str(locked.exception))
        later = datetime.now().astimezone() + timedelta(minutes=16)
        self.assertEqual(auth.check_password_step(self.db, "anna@example.ch", PW, now=later),
                         self.uid)

    def test_disabled_account_cannot_sign_in_and_loses_sessions(self):
        admin = auth.create_user(self.db, "root@example.ch", "Root", PW, platform_admin=True)
        token = auth.start_session(self.db, self.uid)
        auth.set_active(self.db, self.uid, False, admin)
        self.assertIsNone(auth.session_user(self.db, token))
        with self.assertRaises(auth.AuthError):
            auth.check_password_step(self.db, "anna@example.ch", PW)

    # sessions
    def test_session_idle_and_absolute_limits(self):
        start = datetime.now().astimezone()
        token = auth.start_session(self.db, self.uid, now=start)
        self.assertEqual(auth.session_user(self.db, token, start + timedelta(minutes=29))["id"],
                         self.uid)
        self.assertIsNone(auth.session_user(self.db, token, start + timedelta(minutes=60)))
        token = auth.start_session(self.db, self.uid, now=start)
        moment = start
        for _ in range(26):  # active every 28 minutes, but more than 12 hours in all
            moment += timedelta(minutes=28)
            result = auth.session_user(self.db, token, moment)
        self.assertIsNone(result)

    def test_sign_out_ends_session(self):
        token = auth.start_session(self.db, self.uid)
        auth.end_session(self.db, token)
        self.assertIsNone(auth.session_user(self.db, token))
        self.assertIsNone(auth.session_user(self.db, "made-up-token"))

    def test_password_change_ends_all_sessions(self):
        token = auth.start_session(self.db, self.uid)
        with self.assertRaises(auth.AuthError):
            auth.change_password(self.db, self.uid, "not my password", "new long password 1")
        auth.change_password(self.db, self.uid, PW, "new long password 1")
        self.assertIsNone(auth.session_user(self.db, token))
        self.assertEqual(auth.check_password_step(self.db, "anna@example.ch",
                                                  "new long password 1"), self.uid)

    # reset
    def test_reset_link_single_use_and_expiry(self):
        self.assertIsNone(auth.request_reset(self.db, "nobody@example.ch"))
        token = auth.request_reset(self.db, "anna@example.ch")
        stored = self.db.execute("SELECT token_hash FROM auth_tokens").fetchone()[0]
        self.assertNotEqual(stored, token)  # only the hash is kept
        auth.reset_password(self.db, token, "brand new password 7")
        with self.assertRaises(auth.AuthError):
            auth.reset_password(self.db, token, "another new password 8")
        token = auth.request_reset(self.db, "anna@example.ch")
        late = datetime.now().astimezone() + timedelta(minutes=61)
        with self.assertRaises(auth.AuthError):
            auth.reset_password(self.db, token, "another new password 8", now=late)

    def test_new_reset_link_cancels_the_old_one(self):
        first = auth.request_reset(self.db, "anna@example.ch")
        auth.request_reset(self.db, "anna@example.ch")
        with self.assertRaises(auth.AuthError):
            auth.reset_password(self.db, first, "brand new password 7")

    # 2FA
    def test_totp_and_recovery_codes(self):
        secret, uri = auth.begin_totp(self.db, self.uid)
        self.assertIn("Castrum", uri)
        with self.assertRaises(auth.AuthError):
            auth.confirm_totp(self.db, self.uid, "000000")
        codes = auth.confirm_totp(self.db, self.uid, pyotp.TOTP(secret).now())
        self.assertEqual(len(codes), 10)
        user = auth.get_user(self.db, self.uid)
        self.assertTrue(auth.needs_second_factor(self.db, user))
        self.assertTrue(auth.check_second_factor(self.db, self.uid, pyotp.TOTP(secret).now()))
        self.assertFalse(auth.check_second_factor(self.db, self.uid, "123456"))
        self.assertTrue(auth.check_second_factor(self.db, self.uid, codes[0]))
        self.assertFalse(auth.check_second_factor(self.db, self.uid, codes[0]))  # used once
        self.assertEqual(auth.recovery_codes_left(self.db, self.uid), 9)
        with self.assertRaises(auth.AuthError):
            auth.disable_totp(self.db, self.uid, "wrong password!!")
        auth.disable_totp(self.db, self.uid, PW)
        self.assertFalse(auth.needs_second_factor(self.db, auth.get_user(self.db, self.uid)))

    def test_2fa_required_for_platform_admin_and_castrum_dpo(self):
        admin = auth.create_user(self.db, "root@example.ch", "Root", PW, platform_admin=True)
        dpo = auth.create_user(self.db, "dpo@example.ch", "Dora", PW, castrum_dpo=True)
        self.assertTrue(auth.must_set_up_2fa(self.db, auth.get_user(self.db, admin)))
        self.assertTrue(auth.must_set_up_2fa(self.db, auth.get_user(self.db, dpo)))
        self.assertFalse(auth.must_set_up_2fa(self.db, auth.get_user(self.db, self.uid)))
        secret, _ = auth.begin_totp(self.db, admin)
        auth.confirm_totp(self.db, admin, pyotp.TOTP(secret).now())
        with self.assertRaises(auth.AuthError):
            auth.disable_totp(self.db, admin, PW)

    def test_locked_account_refuses_even_a_right_2fa_code(self):
        secret, _ = auth.begin_totp(self.db, self.uid)
        auth.confirm_totp(self.db, self.uid, pyotp.TOTP(secret).now())
        for _ in range(auth.MAX_FAILURES):
            self.assertFalse(auth.check_second_factor(self.db, self.uid, "000000"))
        self.assertFalse(auth.check_second_factor(self.db, self.uid, pyotp.TOTP(secret).now()))
        later = datetime.now().astimezone() + timedelta(minutes=auth.LOCK_MINUTES + 1)
        self.assertTrue(auth.check_second_factor(self.db, self.uid,
                                                 pyotp.TOTP(secret).at(later), now=later))

    def test_pending_step_token(self):
        token = auth.start_pending(self.db, self.uid, "signin_code")
        self.assertEqual(auth.pending_user(self.db, token, "signin_code")["id"], self.uid)
        newer = auth.start_pending(self.db, self.uid, "signin_setup")
        self.assertIsNone(auth.pending_user(self.db, token, "signin_code"))  # revoked
        self.assertEqual(auth.pending_user(self.db, newer, "signin_setup")["id"], self.uid)
        with self.assertRaises(ValueError):
            auth.start_pending(self.db, self.uid, "reset")

    def test_messages_have_french(self):
        import i18n
        self.assertNotEqual(i18n.gettext(auth.SIGN_IN_FAILED, "fr"), auth.SIGN_IN_FAILED)
        problem = auth.password_problem("short", "a@b.ch")
        self.assertIn(str(auth.MIN_PASSWORD), i18n.gettext(problem, "fr"))
        self.assertNotEqual(i18n.gettext(problem, "fr"), problem)

    # invitations
    def test_invitation_creates_account_once(self):
        token = auth.create_invitation(self.db, "new@example.ch", None, "editor", self.uid)
        self.assertEqual(auth.invitation(self.db, token)["role"], "editor")
        joined = auth.accept_invitation(self.db, token, "New Person", "a long new password")
        self.assertEqual(joined["user_id"], auth.find_by_email(self.db, "new@example.ch")["id"])
        with self.assertRaises(auth.AuthError):
            auth.accept_invitation(self.db, token, "New Person", "a long new password")

    def test_invitation_expires_after_7_days(self):
        token = auth.create_invitation(self.db, "new@example.ch", None, "viewer", self.uid)
        self.assertIsNone(auth.invitation(self.db, token, datetime.now().astimezone()
                                          + timedelta(days=8)))

    def test_existing_account_confirms_with_password(self):
        token = auth.create_invitation(self.db, "anna@example.ch", None, "viewer", self.uid)
        with self.assertRaises(auth.AuthError):
            auth.accept_invitation(self.db, token, None, "wrong password!!")
        self.assertEqual(auth.accept_invitation(self.db, token, None, PW)["user_id"], self.uid)


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "t.db")
        self.db = storage.connect(self.path)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_separate_file_and_chain(self):
        auth.create_user(self.db, "a@example.ch", "A", PW)
        auth.start_session(self.db, "a@example.ch")
        self.assertTrue(Path(audit.audit_path(self.path)).exists())
        self.assertNotEqual(audit.audit_path(self.path), self.path)
        self.assertEqual([e["action"] for e in audit.entries(self.db)][:2],
                         ["signed in", "account created"])
        self.assertIsNone(audit.verify_chain(self.db))

    def test_changed_or_removed_entry_is_detected(self):
        for number in range(4):
            audit.record(self.db, f"action {number}", user_id="a")
        with self.db:
            self.db.execute("UPDATE audit.audit_log SET action = 'edited' WHERE id = 2")
        self.assertEqual(audit.verify_chain(self.db), 2)
        with self.db:
            self.db.execute("UPDATE audit.audit_log SET action = 'action 1' WHERE id = 2")
            self.db.execute("DELETE FROM audit.audit_log WHERE id = 3")
        self.assertEqual(audit.verify_chain(self.db), 4)

    def test_no_function_to_change_or_delete(self):
        names = [name for name in dir(audit) if not name.startswith("_")]
        self.assertFalse([n for n in names if any(w in n for w in ("delete", "update",
                                                                    "remove", "edit"))])

    def test_failed_sign_ins_are_logged(self):
        with self.assertRaises(auth.AuthError):
            auth.check_password_step(self.db, "who@example.ch", "whatever password")
        self.assertIn("sign-in failed", audit.entries(self.db)[0]["action"])


if __name__ == "__main__":
    unittest.main()
