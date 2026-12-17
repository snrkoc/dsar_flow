"""Castrum DPO, My account: name, password and two-step verification of the signed-in person.

Screen only: the rules are in auth.py.
"""
import streamlit as st

import access
import accounts
import auth
import auth_ui
import storage
import ui
import ui_lang
from ui_lang import _

db = storage.connect()
user_id = ui.current_user()
user = auth.get_user(db, user_id)

with st.container(border=True, key="reg_box"):
    st.markdown(f'<div class="casebar">{_("My account")}</div>', unsafe_allow_html=True)
    if user is None:
        st.info("No account.", icon=":material/info:")
        st.stop()
    st.markdown(f"**{user['name']}** · {user['email']}")
    flags = [label for flag, label in (("platform_admin", "Platform administrator"),
                                       ("castrum_dpo", "Castrum DPO")) if user[flag]]
    if flags:
        st.caption(" · ".join(flags))

    name_tab, lang_tab, password_tab, twofa_tab, orgs_tab, delete_tab = st.tabs([
        ":material/badge: Name", ":material/translate: " + _("Language"),
        ":material/password: Password",
        ":material/verified_user: Two-step verification",
        ":material/apartment: My organisations", ":material/person_remove: Delete my account"])
    with name_tab:
        with st.form("acc_name", border=False):
            name = st.text_input("Your name", value=user["name"], key="acc_name_value")
            if st.form_submit_button("Save", type="primary"):
                try:
                    auth.rename(db, user_id, name)
                    st.toast("Saved.", icon=":material/check_circle:")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")

    with lang_tab:
        st.markdown(_("Language of the screens and of the e-mails Castrum DPO sends you."))
        ui_lang.switch("acc_lang")
        st.caption(_("Documents such as privacy notices and consent forms have their own "
                     "language, chosen in each document."))

    with password_tab:
        st.caption(f"At least {auth.MIN_PASSWORD} characters. After the change, you sign in "
                   "again everywhere.")
        with st.form("acc_password", border=False, clear_on_submit=True):
            current = st.text_input("Current password", type="password", key="acc_pw_old")
            new = st.text_input("New password", type="password", key="acc_pw_new")
            again = st.text_input("Repeat the new password", type="password", key="acc_pw_again")
            if st.form_submit_button("Change the password", type="primary"):
                if new != again:
                    st.error("The two new passwords are not the same.", icon=":material/error:")
                else:
                    try:
                        auth.change_password(db, user_id, current, new)
                        auth_ui.sign_out(db)
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not changed: {error}", icon=":material/error:")

    with twofa_tab:
        if st.session_state.get("auth_codes"):
            if auth_ui.recovery_codes_box():
                st.rerun()
        elif user["totp_secret"]:
            st.success("Two-step verification is on. Recovery codes left: "
                       f"{auth.recovery_codes_left(db, user_id)}.",
                       icon=":material/verified_user:")
            required = auth.must_set_up_2fa(db, {**dict(user), "totp_secret": None})
            if required:
                st.caption("It is required for your account and cannot be turned off.")
            else:
                with st.form("acc_2fa_off", border=False, clear_on_submit=True):
                    password = st.text_input("Your password, to turn it off", type="password",
                                             key="acc_2fa_pw")
                    if st.form_submit_button("Turn off"):
                        try:
                            auth.disable_totp(db, user_id, password)
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error), icon=":material/error:")
        else:
            st.markdown("A code from an app on your phone, on top of the password, protects the "
                        "organisation's data if your password is stolen.")
            auth_ui.totp_panel(db, user_id, key="acc2fa")

    with orgs_tab:
        mine = [org for org in storage.list_organisations(db, user_id)
                if storage.member_role(db, org["id"], user_id)]
        if not mine:
            st.caption("You are not a member of any organisation.")
        for org in mine:
            role = storage.member_role(db, org["id"], user_id)
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(f"**{org['name']}** · {access.ROLES[role]}")
            with right.popover("Leave", icon=":material/logout:"):
                st.markdown(f"You will no longer see **{org['name']}**. Your name stays in its "
                            "journals. An Org Admin can invite you again.")
                if st.button("Leave this organisation", key=f"acc_leave_{org['id']}",
                             type="primary"):
                    try:
                        storage.leave_organisation(db, org["id"], user_id)
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not done: {error}", icon=":material/error:")

    with delete_tab:
        st.markdown(
            "**What happens**\n\n"
            f"- At once: you can no longer sign in and you leave every organisation.\n"
            f"- After {accounts.GRACE_DAYS} days: your password, two-step verification and "
            "sign-in history are deleted, and your e-mail address is freed. Until then you "
            "can keep your account by writing to info@alpinelegalcyber.ch.\n"
            f"- Your name is kept {accounts.RETENTION_DAYS // 365} more years, only to show "
            "who did what in the logs (proof and security), then deleted. After that the logs "
            "show \"Former user\".\n"
            "- Approvals you signed for an organisation (DPIA, notices, consent forms) keep "
            "your name: they belong to that organisation's records.")
        problems = accounts.blockers(db, user_id)
        for problem in problems:
            st.warning(problem, icon=":material/warning:")
        with st.form("acc_delete", border=True, clear_on_submit=True):
            password = st.text_input("Your password", type="password", key="acc_del_pw")
            code = st.text_input("Code from your authenticator app", key="acc_del_code") \
                if user["totp_secret"] else None
            sure = st.checkbox("I understand that my account will be deleted",
                               key="acc_del_sure")
            if st.form_submit_button("Delete my account", type="primary",
                                     disabled=bool(problems)):
                if not sure:
                    st.error("Tick the box to confirm.", icon=":material/error:")
                else:
                    try:
                        closes = accounts.request_deletion(db, user_id, user_id, password, code)
                        auth_ui.sign_out(db)
                        st.session_state["auth_flash"] = (
                            f"Your account will be deleted on {closes}. You are signed out.")
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not deleted: {error}", icon=":material/error:")
