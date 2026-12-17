"""Web API sign-in: password step, 2FA, set-up, sign-out, CSRF, reset links, invitations."""
import unittest
from datetime import datetime, timedelta

import pyotp

import audit
import auth
import storage
from api import deps
from test_api_base import PW, ApiTestCase


class AuthApiTestCase(ApiTestCase):
    def db(self):
        return storage.connect(self.path)

    def sign_in(self, email: str, password: str = PW):
        return self.send("POST", "/api/auth/sign-in", json={"email": email, "password": password})

    def turn_on_2fa(self, user_id: str) -> str:
        db = self.db()
        secret, _uri = auth.begin_totp(db, user_id)
        auth.confirm_totp(db, user_id, pyotp.TOTP(secret).now())
        db.close()
        return secret


class CsrfTest(AuthApiTestCase):
    def test_change_without_csrf_header_is_refused(self):
        self.client.get("/api/health")
        answer = self.client.post("/api/auth/sign-in",
                                  json={"email": "ada@example.ch", "password": PW})
        self.assertEqual(answer.status_code, 403)
        self.assertEqual(answer.json()["error"]["code"], "csrf")

    def test_wrong_header_or_foreign_origin_is_refused(self):
        self.client.get("/api/health")
        answer = self.client.post("/api/auth/sign-in", json={},
                                  headers={deps.CSRF_HEADER: "guess"})
        self.assertEqual(answer.status_code, 403)
        answer = self.send("POST", "/api/auth/sign-in",
                           json={"email": "ada@example.ch", "password": PW},
                           headers={"Origin": "https://evil.example"})
        self.assertEqual(answer.status_code, 403)
        self.assertNotIn(deps.SESSION_COOKIE, self.client.cookies)

    def test_reads_need_no_csrf_and_cookie_is_handed_out(self):
        answer = self.client.get("/api/health")
        self.assertIn(deps.CSRF_COOKIE, answer.cookies)
        self.assertIn("samesite=strict", answer.headers["set-cookie"].lower())


class SignInTest(AuthApiTestCase):
    def test_password_only_account_signs_in_and_out(self):
        answer = self.sign_in("ada@example.ch")
        self.assertEqual(answer.json(), {"next": "done"})
        cookie = answer.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("secure", cookie)
        self.assertIn("samesite=strict", cookie)
        self.assertEqual(self.client.get("/api/me").json()["id"], "ada")
        self.assertEqual(self.send("POST", "/api/auth/sign-out").status_code, 204)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_wrong_password_same_message_as_unknown_email(self):
        wrong = self.sign_in("ada@example.ch", "not the password")
        unknown = self.sign_in("nobody@example.ch")
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json(), unknown.json())
        self.assertNotIn(deps.SESSION_COOKIE, self.client.cookies)

    def test_lock_after_five_failures(self):
        for _ in range(auth.MAX_FAILURES):
            self.sign_in("ada@example.ch", "not the password")
        answer = self.sign_in("ada@example.ch")
        self.assertEqual(answer.status_code, 400)
        self.assertIn("Too many attempts", answer.json()["error"]["message"])

    def test_status(self):
        self.assertEqual(self.client.get("/api/auth/status").json(),
                         {"accounts_exist": True, "signed_in": False})
        self.sign_in("ada@example.ch")
        self.assertTrue(self.client.get("/api/auth/status").json()["signed_in"])

    def test_french_message(self):
        answer = self.send("POST", "/api/auth/sign-in",
                           json={"email": "ada@example.ch", "password": "nope"},
                           headers={"Accept-Language": "fr-CH"})
        self.assertNotEqual(answer.json()["error"]["message"], auth.SIGN_IN_FAILED)


class SecondFactorTest(AuthApiTestCase):
    def test_code_step_gives_no_session_until_code(self):
        secret = self.turn_on_2fa("eve")
        answer = self.sign_in("eve@example.ch")
        self.assertEqual(answer.json(), {"next": "code"})
        self.assertNotIn(deps.SESSION_COOKIE, self.client.cookies)
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        wrong = self.send("POST", "/api/auth/code", json={"code": "000000"})
        self.assertEqual(wrong.json()["error"]["code"], "wrong_code")
        right = self.send("POST", "/api/auth/code", json={"code": pyotp.TOTP(secret).now()})
        self.assertEqual(right.json(), {"next": "done"})
        self.assertEqual(self.client.get("/api/me").json()["id"], "eve")
        again = self.send("POST", "/api/auth/code", json={"code": pyotp.TOTP(secret).now()})
        self.assertEqual(again.json()["error"]["code"], "sign_in_again")  # token used

    def test_code_without_password_step(self):
        answer = self.send("POST", "/api/auth/code", json={"code": "123456"})
        self.assertEqual(answer.status_code, 401)

    def test_recovery_code_once(self):
        db = self.db()
        secret, _uri = auth.begin_totp(db, "eve")
        codes = auth.confirm_totp(db, "eve", pyotp.TOTP(secret).now())
        db.close()
        self.sign_in("eve@example.ch")
        self.assertEqual(self.send("POST", "/api/auth/code", json={"code": codes[0]}
                                   ).json(), {"next": "done"})
        self.send("POST", "/api/auth/sign-out")
        self.sign_in("eve@example.ch")
        self.assertEqual(self.send("POST", "/api/auth/code", json={"code": codes[0]}
                                   ).status_code, 400)

    def test_locked_account_cannot_keep_guessing_codes(self):
        secret = self.turn_on_2fa("eve")
        self.sign_in("eve@example.ch")
        for _ in range(auth.MAX_FAILURES):
            self.send("POST", "/api/auth/code", json={"code": "000000"})
        answer = self.send("POST", "/api/auth/code", json={"code": pyotp.TOTP(secret).now()})
        self.assertEqual(answer.status_code, 400)  # locked: even the right code is refused
        self.assertNotIn(deps.SESSION_COOKIE, self.client.cookies)

    def test_pending_token_expires(self):
        db = self.db()
        token = auth.start_pending(db, "eve", "signin_code",
                                   now=datetime.now().astimezone() - timedelta(minutes=11))
        self.assertIsNone(auth.pending_user(db, token, "signin_code"))
        token = auth.start_pending(db, "eve", "signin_code")
        self.assertEqual(auth.pending_user(db, token, "signin_code")["id"], "eve")
        self.assertIsNone(auth.pending_user(db, token, "signin_setup"))  # other step
        auth.end_pending(db, token)
        self.assertIsNone(auth.pending_user(db, token, "signin_code"))
        db.close()

    def test_platform_admin_must_set_up_2fa_before_session(self):
        answer = self.sign_in("root@castrum.ch")
        self.assertEqual(answer.json(), {"next": "setup"})
        self.assertNotIn(deps.SESSION_COOKIE, self.client.cookies)
        setup = self.send("POST", "/api/auth/2fa/begin").json()
        self.assertTrue(setup["qr"].startswith("data:image/svg+xml"))
        wrong = self.send("POST", "/api/auth/2fa/confirm", json={"code": "000000"})
        self.assertEqual(wrong.status_code, 400)
        done = self.send("POST", "/api/auth/2fa/confirm",
                         json={"code": pyotp.TOTP(setup["secret"]).now()})
        self.assertEqual(len(done.json()["recovery_codes"]), auth.RECOVERY_CODES)
        me = self.client.get("/api/me").json()
        self.assertTrue(me["platform_admin"])
        self.assertTrue(me["has_2fa"])
        self.assertFalse(me["must_set_up_2fa"])

    def test_signed_in_user_cannot_replace_existing_2fa(self):
        self.turn_on_2fa("eve")
        self.sign_in_as("eve")
        answer = self.send("POST", "/api/auth/2fa/begin")
        self.assertEqual(answer.status_code, 409)

    def test_signed_in_user_without_2fa_can_turn_it_on(self):
        self.sign_in_as("ada")
        setup = self.send("POST", "/api/auth/2fa/begin").json()
        done = self.send("POST", "/api/auth/2fa/confirm",
                         json={"code": pyotp.TOTP(setup["secret"]).now()})
        self.assertEqual(done.status_code, 200)
        self.assertTrue(self.client.get("/api/me").json()["has_2fa"])


class ResetAndInvitationTest(AuthApiTestCase):
    def test_forgot_answers_the_same_for_unknown_email(self):
        known = self.send("POST", "/api/auth/forgot", json={"email": "ada@example.ch"})
        unknown = self.send("POST", "/api/auth/forgot", json={"email": "nobody@example.ch"})
        self.assertEqual((known.status_code, known.json()),
                         (unknown.status_code, unknown.json()))

    def test_reset_link_sets_new_password_once(self):
        db = self.db()
        token = auth.request_reset(db, "ada@example.ch")
        db.close()
        new = "a much longer new passphrase"
        self.assertEqual(self.send("POST", "/api/auth/reset",
                                   json={"token": token, "password": new}).status_code, 204)
        self.assertEqual(self.sign_in("ada@example.ch", new).json(), {"next": "done"})
        again = self.send("POST", "/api/auth/reset", json={"token": token, "password": new})
        self.assertEqual(again.status_code, 400)

    def test_invitation_new_account(self):
        db = self.db()
        token = auth.create_invitation(db, "new@example.ch", self.org, "viewer", "ada")
        db.close()
        info = self.send("POST", "/api/auth/invitation", json={"token": token}).json()
        self.assertEqual(info["organisation"], "Club")
        self.assertEqual(info["role"], "viewer")
        self.assertTrue(info["needs_password"])
        accepted = self.send("POST", "/api/auth/invitation/accept",
                             json={"token": token, "name": "Neo",
                                   "password": "a long enough passphrase"})
        self.assertEqual(accepted.status_code, 204)
        self.assertEqual(self.sign_in("new@example.ch", "a long enough passphrase").json(),
                         {"next": "done"})
        orgs = self.client.get("/api/me").json()["organisations"]
        self.assertEqual([(o["name"], o["role"]) for o in orgs], [("Club", "viewer")])
        gone = self.send("POST", "/api/auth/invitation", json={"token": token})
        self.assertEqual(gone.json()["error"]["code"], "invitation_gone")

    def test_sign_in_events_in_audit_log(self):
        self.sign_in("ada@example.ch")
        db = self.db()
        actions = [row["action"] for row in audit.entries(db)]
        self.assertIn("signed in", actions)
        self.assertIsNone(audit.verify_chain(db))
        db.close()


if __name__ == "__main__":
    unittest.main()
