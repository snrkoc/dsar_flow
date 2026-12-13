"""Castrum DPO, Platform: for the tool owner only. Customer organisations, licences, first
Org Admin, Castrum DPO staff and accounts. No customer content is shown here.

Screen only: the rules are in platform_admin.py, access.py and auth.py.
"""
import pandas as pd
import streamlit as st

import access
import accounts
import audit
import auth
import mailer
import platform_admin
import registre_check
import storage
import ui

db = storage.connect()
user = ui.current_user()


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Platform</div>', unsafe_allow_html=True)
    if not access.is_platform_admin(db, user):
        st.info("This page is for the platform administrator.", icon=":material/info:")
        st.stop()
    st.caption("You manage customers and licences here. You do not see their data: a "
               "customer's Org Admin can open time-limited support access in Members.")

    orgs_tab, new_tab, staff_tab, accounts_tab, log_tab = st.tabs([
        ":material/apartment: Organisations", ":material/add_business: New customer",
        ":material/support_agent: Castrum DPO staff", ":material/person: Accounts",
        ":material/history: Platform log"])

    lines = platform_admin.overview(db, user)
    with orgs_tab:
        st.dataframe(pd.DataFrame([{
            "Organisation": line["name"], "Licence": access.LICENCE_STATUS[line["status"]],
            "Members": line["members"], "Org Admins": line["admins"],
            "Open invitations": line["invited"], "Last sign-in": show_time(line["last_sign_in"]),
            "Support access": "open" if line["support_open"] else ""} for line in lines]),
            hide_index=True, width="stretch")
        if lines:
            names = {line["org_id"]: line["name"] for line in lines}
            with st.form("plat_licence", border=True):
                st.markdown("**Licence and first Org Admin**")
                org_id = st.selectbox("Organisation", list(names), format_func=names.get,
                                      key="plat_org")
                status = st.selectbox("Licence", list(access.LICENCE_STATUS),
                                      format_func=access.LICENCE_STATUS.get, key="plat_status")
                email = st.text_input("Invite an Org Admin (optional e-mail)", key="plat_admin")
                if st.form_submit_button("Save", type="primary"):
                    try:
                        access.set_licence(db, org_id, status, user)
                        if email.strip():
                            token = platform_admin.invite_first_admin(db, user, org_id, email)
                            url = mailer.invitation_mail(email.strip().lower(), names[org_id],
                                                         access.ROLES["admin"],
                                                         auth.display_name(db, user), token,
                                                         auth.INVITE_DAYS)
                            st.caption(f"Test mode: invitation link {url}")
                        st.toast("Saved.", icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")

    with new_tab:
        with st.form("plat_new", border=False, clear_on_submit=True):
            name = st.text_input("Name of the organisation", key="plat_new_name")
            form = st.selectbox("Legal form", list(registre_check.LEGAL_FORMS),
                                format_func=registre_check.LEGAL_FORMS.get, key="plat_new_form")
            email = st.text_input("E-mail of its first Org Admin", key="plat_new_email")
            status = st.selectbox("Licence", list(access.LICENCE_STATUS),
                                  format_func=access.LICENCE_STATUS.get, key="plat_new_status")
            if st.form_submit_button("Create and invite", type="primary"):
                try:
                    org_id, token = platform_admin.create_customer(db, user, name, form, email,
                                                                   status)
                    url = mailer.invitation_mail(email.strip().lower(), name.strip(),
                                                 access.ROLES["admin"],
                                                 auth.display_name(db, user), token,
                                                 auth.INVITE_DAYS)
                    st.success(f"{name.strip()} created; invitation sent to {email.strip()}.",
                               icon=":material/check_circle:")
                    st.caption(f"Test mode (no e-mail provider yet): invitation link {url}")
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")

    users = auth.list_users(db)
    with staff_tab:
        staff = [u for u in users if u["castrum_dpo"] and u["status"] != "closed"]
        st.dataframe(pd.DataFrame([{"Name": u["name"], "E-mail": u["email"],
                                    "2FA": "On" if u["totp_secret"] else "Not yet",
                                    "Active": "yes" if u["active"] else "no"} for u in staff]),
                     hide_index=True, width="stretch")
        with st.form("plat_staff", border=True, clear_on_submit=True):
            st.markdown("**New Castrum DPO account**")
            st.caption("Only after the person has signed the confidentiality agreement "
                       "(GDPR art. 28 para. 3 let. b). They receive a link to choose a "
                       "password; 2FA is required.")
            staff_name = st.text_input("Name", key="plat_staff_name")
            staff_email = st.text_input("E-mail", key="plat_staff_email")
            if st.form_submit_button("Create", type="primary"):
                try:
                    platform_admin.create_staff(db, user, staff_email, staff_name)
                    token = auth.request_reset(db, staff_email)
                    url = mailer.reset_mail(staff_email.strip().lower(), token,
                                            auth.RESET_MINUTES)
                    st.caption(f"Test mode: link to choose a password {url}")
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")
        if staff and lines:
            with st.form("plat_link", border=True):
                st.markdown("**Link a Castrum DPO to a customer** (the customer bought DPO "
                            "support)")
                staff_names = {u["id"]: f"{u['name']} ({u['email']})" for u in staff}
                dpo = st.selectbox("Castrum DPO", list(staff_names), format_func=staff_names.get,
                                   key="plat_link_dpo")
                org_names = {line["org_id"]: line["name"] for line in lines}
                org_id = st.selectbox("Customer", list(org_names), format_func=org_names.get,
                                      key="plat_link_org")
                if st.form_submit_button("Link", type="primary"):
                    try:
                        platform_admin.link_castrum_dpo(db, user, org_id, dpo)
                        st.toast("Linked as DPO / Editor.", icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")

    with accounts_tab:
        member_of = platform_admin.memberships(db, user)
        everyone = accounts.accounts_overview(db)
        st.dataframe(pd.DataFrame([{"Name": u["name"], "E-mail": u["email"] or "",
                                    "Organisations": member_of.get(u["id"], ""),
                                    "Platform admin": "yes" if u["platform_admin"] else "",
                                    "Castrum DPO": "yes" if u["castrum_dpo"] else "",
                                    "2FA": "On" if u["totp_secret"] else "Off",
                                    "Last sign-in": show_time(u["last_login_at"]),
                                    "State": accounts.STATUS[u["status"]] + (
                                        "" if u["status"] != "active" or u["active"]
                                        else " (disabled)"),
                                    "Next step": (f"closed on {u['closes_at'][:10]}"
                                                  if u["status"] == "pending" else
                                                  f"name deleted on {u['purge_after'][:10]}"
                                                  if u["status"] == "closed" else "")}
                                   for u in everyone]),
                     hide_index=True, width="stretch")
        others = {u["id"]: f"{u['name']} ({u['email']})" for u in users
                  if u["id"] != user and u["status"] == "active"}
        if others:
            with st.form("plat_account", border=True):
                picked = st.selectbox("Account", list(others), format_func=others.get,
                                      key="plat_acc")
                active = st.radio("Account is", ["enabled", "disabled"], horizontal=True,
                                  key="plat_acc_state")
                if st.form_submit_button("Save", type="primary"):
                    try:
                        auth.set_active(db, picked, active == "enabled", user)
                        st.toast("Saved.", icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")
            with st.form("plat_delete", border=True, clear_on_submit=True):
                st.markdown("**Delete an account**")
                st.caption(f"Sign-in stops at once and the person leaves every organisation. "
                           f"After {accounts.GRACE_DAYS} days the sign-in data is deleted; the "
                           f"name is kept {accounts.RETENTION_DAYS // 365} years for the logs, "
                           "then deleted. Only for a request of the person or a closed "
                           "contract. You can cancel during the first "
                           f"{accounts.GRACE_DAYS} days.")
                victim = st.selectbox("Account", list(others), format_func=others.get,
                                      key="plat_del_pick")
                typed = st.text_input("Type DELETE to confirm", key="plat_del_typed")
                if st.form_submit_button("Delete the account", type="primary"):
                    if typed.strip() != "DELETE":
                        st.error("Type DELETE to confirm.", icon=":material/error:")
                    else:
                        try:
                            closes = accounts.request_deletion(db, victim, user)
                            st.success(f"Deletion started; the account closes on {closes}.",
                                       icon=":material/check_circle:")
                        except ValueError as error:
                            st.error(f"Not deleted: {error}", icon=":material/error:")
        pending = {u["id"]: f"{u['name']} (closes on {u['closes_at'][:10]})"
                   for u in everyone if u["status"] == "pending"}
        if pending:
            with st.form("plat_cancel", border=True):
                st.markdown("**Cancel a deletion**")
                back = st.selectbox("Account", list(pending), format_func=pending.get,
                                    key="plat_cancel_pick")
                if st.form_submit_button("Keep this account"):
                    try:
                        accounts.cancel_deletion(db, back, user)
                        st.toast("Deletion cancelled.", icon=":material/check_circle:")
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not done: {error}", icon=":material/error:")

    with log_tab:
        st.caption("Sign-ins, accounts and licences. Actions inside an organisation are in that "
                   "organisation's Members page.")
        st.dataframe(pd.DataFrame([{"When": show_time(e["at"]),
                                    "Who": auth.display_name(db, e["user_id"]),
                                    "What": accounts.humanize(db, e["action"]),
                                    "Object": accounts.humanize(db, e["object"] or "")}
                                   for e in audit.entries(db, platform_only=True, limit=300)]),
                     hide_index=True, width="stretch")
