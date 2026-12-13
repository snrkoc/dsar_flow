"""Sign-in screens and role-based menus, run through Streamlit's AppTest."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

import pyotp
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parent))
import access  # noqa: E402
import apptest_login  # noqa: E402
import auth  # noqa: E402
import platform_admin  # noqa: E402
import storage  # noqa: E402

APP = str(Path(__file__).parent / "app.py")
PW = apptest_login.PASSWORD


class AuthAppTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        os.environ["DSAR_AUTO_INBOX"] = "0"

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def casebars(self, app):
        return " ".join(m.value for m in app.markdown if 'class="casebar"' in m.value)

    def links(self, app):
        current = [re.sub(r"<[^>]+>", "", m.value) for m in app.markdown
                   if 'class="current"' in m.value]
        return [link.label for link in app.get("page_link")] + current

    def ok(self, app):
        self.assertFalse(app.exception, [e.value for e in app.exception])
        return app

    def org_with_members(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "demo")
        org = storage.add_organisation(db, "demo", "Club", "association", owner="demo")
        for user_id, role in (("rex", "reporter"), ("vic", "viewer"), ("eve", "editor")):
            apptest_login.ensure_user(db, user_id)
            storage.add_member(db, org, user_id, role, "demo")
        db.close()
        return org

    def sign_in_form(self, app, email, password):
        app.text_input(key="signin_email").input(email)
        app.text_input(key="signin_password").input(password)
        return self.ok(next(b for b in app.button if b.label == "Sign in").click().run())

    def test_no_account_yet_explains_how_to_start(self):
        app = self.ok(AppTest.from_file(APP, default_timeout=30).run())
        self.assertTrue(any("tools.create_admin" in c.value for c in app.code))
        self.assertFalse(self.links(app))

    def test_sign_in_with_password(self):
        self.org_with_members()
        app = self.ok(AppTest.from_file(APP, default_timeout=30).run())
        self.assertIn("Sign in to Castrum DPO", self.casebars(app))
        app = self.sign_in_form(app, "eve@example.ch", "wrong password!!")
        self.assertTrue(any("not correct" in e.value for e in app.error))
        app = self.sign_in_form(app, "EVE@example.ch", PW)
        self.assertIn("Welcome to Castrum DPO", self.casebars(app))
        self.assertIn("Setup wizard", self.links(app))
        # Sign out ends the session
        next(b for b in app.button if b.key == "menu_logout").click().run()
        self.assertIn("Sign in to Castrum DPO", self.casebars(self.ok(app)))

    def test_platform_admin_must_set_up_2fa_then_uses_codes(self):
        db = storage.connect()
        auth.create_user(db, "root@castrum.ch", "Root", PW, platform_admin=True)
        db.close()
        app = self.ok(AppTest.from_file(APP, default_timeout=30).run())
        app = self.sign_in_form(app, "root@castrum.ch", PW)
        self.assertIn("Set up two-step verification", self.casebars(app))
        secret = app.session_state["setup2fa_secret"]
        app.text_input(key="setup2fa_code").input(pyotp.TOTP(secret).now())
        app = self.ok(next(b for b in app.button if b.label == "Turn on").click().run())
        self.assertIn("Recovery codes", self.casebars(app))
        app = self.ok(next(b for b in app.button if b.key == "codes_saved").click().run())
        self.assertIn("Welcome to Castrum DPO", self.casebars(app))
        # Next time: password, then the code
        app = self.ok(AppTest.from_file(APP, default_timeout=30).run())
        app = self.sign_in_form(app, "root@castrum.ch", PW)
        self.assertIn("Two-step verification", self.casebars(app))
        app.text_input(key="signin_code_value").input(pyotp.TOTP(secret).now())
        app = self.ok(next(b for b in app.button if b.label == "Continue").click().run())
        self.assertIn("Welcome to Castrum DPO", self.casebars(app))

    def test_reporter_menu_and_request_form(self):
        org = self.org_with_members()
        app = self.ok(apptest_login.app(APP, "rex").run())
        self.assertEqual(sorted(self.links(app)), ["Castrum DPO", "Pass on a request",
                                                   "Report an incident"])
        self.assertFalse([b for b in app.button if b.key == "dpo_help_open"])
        app = self.ok(app.switch_page("modules/report_request.py").run())
        app.text_input(key="rr_name").input("Paul Muster")
        app.text_area(key="rr_message").input("I want a copy of my data.")
        app = self.ok(next(b for b in app.button if b.label == "Pass it on").click().run())
        self.assertTrue(any("passed on" in s.value for s in app.success))
        db = storage.connect()
        [case] = storage.list_cases(db, org)
        self.assertEqual((case["requester"], case["submitted_by"]), ("Paul Muster", "rex"))
        db.close()

    def test_viewer_reads_only(self):
        self.org_with_members()
        app = self.ok(apptest_login.app(APP, "vic").run())
        self.assertNotIn("Setup wizard", self.links(app))
        self.assertIn("Requests", self.links(app))
        self.assertTrue(any("read-only" in i.value for i in app.info))
        self.assertFalse([b for b in app.button if b.key == "dpo_help_open"])
        self.assertFalse([b for b in app.button if b.key == "menu_members"])

    def test_invitation_link(self):
        org = self.org_with_members()
        db = storage.connect()
        token = storage.invite_member(db, org, "new@example.ch", "viewer", "demo")
        db.close()
        app = AppTest.from_file(APP, default_timeout=30)
        app.query_params["invite"] = token
        app = self.ok(app.run())
        self.assertIn("Invitation", self.casebars(app))
        app.text_input(key="invite_name").input("New Person")
        app.text_input(key="invite_pw").input("a long new password")
        app.text_input(key="invite_pw2").input("a long new password")
        app = self.ok(next(b for b in app.button if b.label == "Accept the invitation")
                      .click().run())
        self.assertTrue(any("Welcome" in s.value for s in app.success))
        db = storage.connect()
        new_id = auth.find_by_email(db, "new@example.ch")["id"]
        self.assertEqual(storage.member_role(db, org, new_id), "viewer")
        db.close()

    def test_members_account_and_platform_pages(self):
        org = self.org_with_members()
        app = self.ok(apptest_login.app(APP, "root").run())
        app = self.ok(app.switch_page("modules/platform.py").run())
        self.assertIn("Platform", self.casebars(app))
        app = self.ok(apptest_login.app(APP, "demo").run())
        for page, title in (("modules/members.py", "Members"),
                            ("modules/account.py", "My account")):
            app = self.ok(app.switch_page(page).run())
            self.assertIn(title, self.casebars(app))
        # grant support access from Members
        app = self.ok(app.switch_page("modules/members.py").run())
        app.text_input(key="sup_reason").input("Help with the RoPA")
        app = self.ok(next(b for b in app.button if b.label == "Grant support access")
                      .click().run())
        db = storage.connect()
        self.assertIsNotNone(access.active_grant(db, org))
        db.close()
        self.assertTrue(any("Castrum support has access" in w.value for w in app.warning))

    def test_delete_my_account_signs_out_and_blocks_sign_in(self):
        org = self.org_with_members()
        app = self.ok(apptest_login.app(APP, "eve").run())
        app = self.ok(app.switch_page("modules/account.py").run())
        app.text_input(key="acc_del_pw").input(PW)
        app.checkbox(key="acc_del_sure").check()
        app = self.ok(next(b for b in app.button if b.label == "Delete my account")
                      .click().run())
        self.assertIn("Sign in to Castrum DPO", self.casebars(app))
        self.assertTrue(any("will be deleted on" in i.value for i in app.info))
        db = storage.connect()
        self.assertEqual(auth.get_user(db, "eve")["status"], "pending")
        self.assertIsNone(storage.member_role(db, org, "eve"))
        db.close()
        app = self.sign_in_form(app, "eve@example.ch", PW)
        self.assertTrue(any("being deleted" in e.value for e in app.error))

    def test_last_org_admin_cannot_delete_but_member_can_leave(self):
        org = self.org_with_members()
        app = self.ok(apptest_login.app(APP, "demo").run())
        app = self.ok(app.switch_page("modules/account.py").run())
        self.assertTrue(any("Last Org Admin of Club" in w.value for w in app.warning))
        app = self.ok(apptest_login.app(APP, "vic").run())
        app = self.ok(app.switch_page("modules/account.py").run())
        app = self.ok(next(b for b in app.button if b.key == f"acc_leave_{org}")
                      .click().run())
        db = storage.connect()
        self.assertIsNone(storage.member_role(db, org, "vic"))
        db.close()

    def test_accounts_tab_shows_organisations_and_roles(self):
        self.org_with_members()
        db = storage.connect()
        apptest_login.ensure_user(db, "root")
        self.assertEqual(platform_admin.memberships(db, "root")["rex"],
                         f"Club ({access.ROLES['reporter']})")
        with self.assertRaises(access.AccessDenied):
            platform_admin.memberships(db, "eve")
        db.close()
        app = self.ok(apptest_login.app(APP, "root").run())
        app = self.ok(app.switch_page("modules/platform.py").run())
        table = next(d for d in app.dataframe if "Organisations" in d.value.columns)
        self.assertIn(f"Club ({access.ROLES['admin']})", list(table.value["Organisations"]))

    def test_platform_admin_deletes_and_cancels(self):
        org = self.org_with_members()
        app = self.ok(apptest_login.app(APP, "root").run())
        app = self.ok(app.switch_page("modules/platform.py").run())
        app.selectbox(key="plat_del_pick").select("rex")
        app.text_input(key="plat_del_typed").input("DELETE")
        app = self.ok(next(b for b in app.button if b.label == "Delete the account")
                      .click().run())
        self.assertTrue(any("Deletion started" in s.value for s in app.success))
        app = self.ok(app.run())
        app = self.ok(next(b for b in app.button if b.label == "Keep this account")
                      .click().run())
        db = storage.connect()
        self.assertEqual(auth.get_user(db, "rex")["status"], "active")
        self.assertEqual(storage.member_role(db, org, "rex"), "reporter")
        db.close()

    def test_platform_admin_never_joins_a_customer(self):
        db = storage.connect()
        apptest_login.ensure_user(db, "root")
        with self.assertRaises(ValueError):
            storage.add_organisation(db, "root", "Club", "association", owner="root")
        org, _ = platform_admin.create_customer(db, "root", "Demo Association", "association",
                                                "admin@demo.ch")
        self.assertIsNone(storage.member_role(db, org, "root"))
        db.close()
        app = self.ok(apptest_login.app(APP, "root").run())
        db = storage.connect()  # a new connection must not add the creator as a member
        self.assertIsNone(storage.member_role(db, org, "root"))
        db.close()
        self.assertFalse([b for b in app.button if b.key == "menu_org_new"])
        self.assertTrue([b for b in app.button if b.key == "start_platform"])
        self.assertFalse(any("Demo Association" in str(getattr(b, "label", ""))
                             for b in app.button))

    def test_editor_cannot_open_platform_page(self):
        self.org_with_members()
        app = self.ok(apptest_login.app(APP, "eve").run())
        self.assertFalse([b for b in app.button if b.key == "menu_platform"])
        self.assertFalse([b for b in app.button if b.key == "menu_org_new"])


if __name__ == "__main__":
    unittest.main()
