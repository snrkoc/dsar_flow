"""Web API foundation (api/): error format, security headers, sign-in check, role checks."""
import tempfile
import threading
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import audit
import auth
import storage
from api import deps, settings
from api.main import create_app

PW = "correct horse battery"


class ApiTestCase(unittest.TestCase):
    """A fresh database with an organisation and one member per role, and an API client."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "t.db")
        db = storage.connect(self.path)
        self.root = auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        for name in ("ada", "eve", "rex", "vic", "out"):
            auth.create_user(db, f"{name}@example.ch", name.capitalize(), PW, user_id=name)
        self.org = storage.add_organisation(db, self.root, "Club", "association", owner="ada")
        storage.add_member(db, self.org, "eve", "editor", "ada")
        storage.add_member(db, self.org, "rex", "reporter", "ada")
        storage.add_member(db, self.org, "vic", "viewer", "ada")
        db.close()
        self.client = TestClient(create_app(settings.Settings(db_path=self.path)),
                                 base_url="https://testserver")  # Secure cookies need https

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def send(self, method: str, path: str, **kwargs):
        """A change request as our page sends it: with the CSRF header from the cookie."""
        if deps.CSRF_COOKIE not in self.client.cookies:
            self.client.get("/api/health")
        headers = {deps.CSRF_HEADER: self.client.cookies[deps.CSRF_COOKIE],
                   **kwargs.pop("headers", {})}
        return self.client.request(method, path, headers=headers, **kwargs)

    def sign_in_as(self, user_id: str) -> None:
        """Give the client a session cookie for `user_id` (sign-in screens come in step 2)."""
        db = storage.connect(self.path)
        token = auth.start_session(db, user_id)
        db.close()
        self.client.cookies.set(deps.SESSION_COOKIE, token)


class FoundationTest(ApiTestCase):
    def test_health_and_headers(self):
        answer = self.client.get("/api/health")
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json(), {"status": "ok"})
        self.assertEqual(answer.headers["x-content-type-options"], "nosniff")
        self.assertEqual(answer.headers["x-frame-options"], "DENY")
        self.assertEqual(answer.headers["cache-control"], "no-store")

    def test_no_cdn_docs_but_schema(self):
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/redoc").status_code, 404)
        schema = self.client.get("/api/openapi.json").json()
        self.assertIn("/api/me", schema["paths"])

    def test_not_signed_in(self):
        answer = self.client.get("/api/me")
        self.assertEqual(answer.status_code, 401)
        self.assertEqual(answer.json()["error"]["code"], "not_signed_in")
        self.client.cookies.set(deps.SESSION_COOKIE, "made-up-token")
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_error_message_in_browser_language(self):
        answer = self.client.get("/api/me", headers={"Accept-Language": "fr-CH,fr;q=0.9"})
        self.assertEqual(answer.status_code, 401)
        self.assertNotEqual(answer.json()["error"]["message"], "Please sign in")

    def test_unknown_route_uses_error_format(self):
        answer = self.client.get("/api/nothing-here")
        self.assertEqual(answer.status_code, 404)
        self.assertEqual(answer.json()["error"]["code"], "not_found")

    def test_me_lists_own_organisations_without_secrets(self):
        self.sign_in_as("eve")
        body = self.client.get("/api/me").json()
        self.assertEqual(body["id"], "eve")
        self.assertEqual([(o["name"], o["role"]) for o in body["organisations"]],
                         [("Club", "editor")])
        self.assertNotIn("password_hash", body)
        self.assertNotIn("totp_secret", body)

    def test_platform_admin_sees_no_customer_organisation(self):
        self.sign_in_as(self.root)
        body = self.client.get("/api/me").json()
        self.assertTrue(body["platform_admin"])
        self.assertTrue(body["must_set_up_2fa"])  # required for the platform admin
        answer = self.client.get(f"/api/orgs/{self.org}/access")
        self.assertEqual(answer.status_code, 403)
        self.assertEqual(answer.json()["error"]["code"], "setup_2fa_required")
        db = storage.connect(self.path)
        with db:
            db.execute("UPDATE users SET totp_secret = 'JBSWY3DPEHPK3PXP' WHERE id = ?",
                       (self.root,))
        db.close()
        self.assertEqual(self.client.get("/api/me").json()["organisations"], [])
        self.assertEqual(self.client.get(f"/api/orgs/{self.org}/access").status_code, 404)

    def test_session_ended_after_sign_out(self):
        db = storage.connect(self.path)
        token = auth.start_session(db, "ada")
        auth.end_session(db, token)
        db.close()
        self.client.cookies.set(deps.SESSION_COOKIE, token)
        self.assertEqual(self.client.get("/api/me").status_code, 401)


class OrgAccessTest(ApiTestCase):
    def test_pages_and_menu_per_role(self):
        expected = {"ada": "admin", "eve": "editor", "vic": "viewer", "rex": "reporter"}
        for user, role in expected.items():
            self.sign_in_as(user)
            answer = self.client.get(f"/api/orgs/{self.org}/access")
            self.assertEqual(answer.status_code, 200, user)
            body = answer.json()
            self.assertEqual(body["role"], role)
            self.assertIn("account", body["pages"])
        self.sign_in_as("rex")
        body = self.client.get(f"/api/orgs/{self.org}/access").json()
        self.assertNotIn("ropa", body["pages"])
        self.assertEqual(body["menu"], {"events": ["incidents"]})

    def test_outsider_and_unknown_org_get_404(self):
        self.sign_in_as("out")
        self.assertEqual(self.client.get(f"/api/orgs/{self.org}/access").status_code, 404)
        self.sign_in_as("ada")
        self.assertEqual(self.client.get("/api/orgs/no-such-org/access").status_code, 404)

    def test_org_access_dependency_by_need(self):
        app = self.client.app
        from fastapi import Depends

        @app.get("/api/test/{org_id}/edit")
        def edit_only(org_id: str, role: str = Depends(deps.org_access("edit"))):
            return {"role": role}

        expected = {"ada": 200, "eve": 200, "vic": 403, "rex": 403, "out": 404}
        for user, status in expected.items():
            self.sign_in_as(user)
            answer = self.client.get(f"/api/test/{self.org}/edit")
            self.assertEqual(answer.status_code, status, user)
            if status == 403:
                self.assertEqual(answer.json()["error"]["code"], "forbidden")

    def test_unknown_need_is_a_programming_error(self):
        with self.assertRaises(ValueError):
            deps.org_access("everything")


class AuditChainTest(unittest.TestCase):
    """Several API workers write to the audit log at once: the hash chain must stay intact."""

    def test_parallel_writers_keep_the_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "t.db")
            deps.init_db(path)
            failures = []

            def work(n):
                try:
                    conn = deps.connect(path)
                    for i in range(40):
                        audit.record(conn, f"entry {n}-{i}", user_id="x")
                    conn.close()
                except Exception as error:  # noqa: BLE001 - reported below
                    failures.append(error)

            threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(failures, [])
            conn = storage.connect(path)
            self.assertIsNone(audit.verify_chain(conn))
            ours = [e for e in audit.entries(conn, limit=1000) if e["action"].startswith("entry")]
            self.assertEqual(len(ours), 160)
            conn.close()


if __name__ == "__main__":
    unittest.main()
