"""Castrum DPO, My account: name, password and two-step verification of the signed-in person.

Screen only: the rules are in auth.py.
"""
import streamlit as st

import auth
import auth_ui
import storage
import ui

db = storage.connect()
user_id = ui.current_user()
user = auth.get_user(db, user_id)

with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">My account</div>', unsafe_allow_html=True)
    if user is None:
        st.info("No account.", icon=":material/info:")
        st.stop()
    st.markdown(f"**{user['name']}** · {user['email']}")
    flags = [label for flag, label in (("platform_admin", "Platform administrator"),
                                       ("castrum_dpo", "Castrum DPO")) if user[flag]]
    if flags:
        st.caption(" · ".join(flags))

    name_tab, password_tab, twofa_tab = st.tabs([":material/badge: Name",
                                                 ":material/password: Password",
                                                 ":material/verified_user: Two-step verification"])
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
