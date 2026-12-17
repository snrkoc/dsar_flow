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
import ui_lang
from ui_lang import _
from i18n import N_, pgettext

db = storage.connect()
user = ui.current_user()


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Platform</div>'), unsafe_allow_html=True)
    if not access.is_platform_admin(db, user):
        st.info(_("This page is for the platform administrator."), icon=":material/info:")
        st.stop()
    st.caption(_("You manage customers and licences here. You do not see their data: a "
               "customer's Org Admin can open time-limited support access in Members."))

    orgs_tab, new_tab, staff_tab, accounts_tab, log_tab = st.tabs([
        _(":material/apartment: Organisations"), _(":material/add_business: New customer"),
        _(":material/support_agent: Castrum DPO staff"), _(":material/person: Accounts"),
        _(":material/history: Platform log")])

    lines = platform_admin.overview(db, user)
    with orgs_tab:
        ui.dataframe(pd.DataFrame([{
            N_("Organisation"): line["name"], N_("Licence"): access.LICENCE_STATUS[line["status"]],
            N_("Members"): line["members"], N_("Org Admins"): line["admins"],
            N_("Open invitations"): line["invited"], N_("Last sign-in"): show_time(line["last_sign_in"]),
            N_("Support access"): pgettext("access", "open") if line["support_open"] else ""} for line in lines]),
            hide_index=True, width="stretch")
        if lines:
            names = {line["org_id"]: line["name"] for line in lines}
            with st.form("plat_licence", border=True):
                st.markdown(_("**Licence and first Org Admin**"))
                org_id = st.selectbox(_("Organisation"), list(names), format_func=ui_lang.labels(names),
                                      key="plat_org")
                status = st.selectbox(_("Licence"), list(access.LICENCE_STATUS),
                                      format_func=ui_lang.labels(access.LICENCE_STATUS), key="plat_status")
                email = st.text_input(_("Invite an Org Admin (optional e-mail)"), key="plat_admin")
                if st.form_submit_button(_("Save"), type="primary"):
                    try:
                        access.set_licence(db, org_id, status, user)
                        if email.strip():
                            token = platform_admin.invite_first_admin(db, user, org_id, email)
                            url = mailer.invitation_mail(
                                email.strip().lower(), names[org_id], access.ROLES["admin"],
                                auth.display_name(db, user), token, auth.INVITE_DAYS,
                                storage.document_language(storage.get_organisation(db, org_id)))
                            st.caption(_('Test mode: invitation link {url}').format(url=url))
                        st.toast(_("Saved."), icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

    with new_tab:
        with st.form("plat_new", border=False, clear_on_submit=True):
            name = st.text_input(_("Name of the organisation"), key="plat_new_name")
            form = st.selectbox(_("Legal form"), list(registre_check.LEGAL_FORMS),
                                format_func=ui_lang.labels(registre_check.LEGAL_FORMS), key="plat_new_form")
            email = st.text_input(_("E-mail of its first Org Admin"), key="plat_new_email")
            status = st.selectbox(_("Licence"), list(access.LICENCE_STATUS),
                                  format_func=ui_lang.labels(access.LICENCE_STATUS), key="plat_new_status")
            if st.form_submit_button(_("Create and invite"), type="primary"):
                try:
                    org_id, token = platform_admin.create_customer(db, user, name, form, email,
                                                                   status)
                    url = mailer.invitation_mail(
                        email.strip().lower(), name.strip(), access.ROLES["admin"],
                        auth.display_name(db, user), token, auth.INVITE_DAYS,
                        storage.document_language(storage.get_organisation(db, org_id)))
                    st.success(_('{strip} created; invitation sent to {strip2}.').format(strip=name.strip(), strip2=email.strip()),
                               icon=":material/check_circle:")
                    st.caption(_('Test mode (no e-mail provider yet): invitation link {url}').format(url=url))
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

    users = auth.list_users(db)
    with staff_tab:
        staff = [u for u in users if u["castrum_dpo"] and u["status"] != "closed"]
        ui.dataframe(pd.DataFrame([{N_("Name"): u["name"], N_("E-mail"): u["email"],
                                    N_("2FA"): N_("On") if u["totp_secret"] else N_("Not yet"),
                                    N_("Active"): N_("yes") if u["active"] else N_("no")} for u in staff]),
                     hide_index=True, width="stretch")
        with st.form("plat_staff", border=True, clear_on_submit=True):
            st.markdown(_("**New Castrum DPO account**"))
            st.caption(_("Only after the person has signed the confidentiality agreement "
                       "(GDPR art. 28 para. 3 let. b). They receive a link to choose a "
                       "password; 2FA is required."))
            staff_name = st.text_input(_("Name"), key="plat_staff_name")
            staff_email = st.text_input(_("E-mail"), key="plat_staff_email")
            if st.form_submit_button(_("Create"), type="primary"):
                try:
                    platform_admin.create_staff(db, user, staff_email, staff_name)
                    token = auth.request_reset(db, staff_email)
                    url = mailer.reset_mail(staff_email.strip().lower(), token,
                                            auth.RESET_MINUTES, ui_lang.lang())
                    st.caption(_('Test mode: link to choose a password {url}').format(url=url))
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        if staff and lines:
            with st.form("plat_link", border=True):
                st.markdown(_("**Link a Castrum DPO to a customer** (the customer bought DPO "
                            "support)"))
                staff_names = {u["id"]: f"{u['name']} ({u['email']})" for u in staff}
                dpo = st.selectbox(_("Castrum DPO"), list(staff_names), format_func=ui_lang.labels(staff_names),
                                   key="plat_link_dpo")
                org_names = {line["org_id"]: line["name"] for line in lines}
                org_id = st.selectbox(_("Customer"), list(org_names), format_func=ui_lang.labels(org_names),
                                      key="plat_link_org")
                if st.form_submit_button(_("Link"), type="primary"):
                    try:
                        platform_admin.link_castrum_dpo(db, user, org_id, dpo)
                        st.toast(_("Linked as DPO / Editor."), icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

    with accounts_tab:
        member_of = platform_admin.memberships(db, user)
        everyone = accounts.accounts_overview(db)
        ui.dataframe(pd.DataFrame([{N_("Name"): u["name"], N_("E-mail"): u["email"] or "",
                                    N_("Organisations"): member_of.get(u["id"], ""),
                                    N_("Platform admin"): N_("yes") if u["platform_admin"] else "",
                                    N_("Castrum DPO"): N_("yes") if u["castrum_dpo"] else "",
                                    N_("2FA"): N_("On") if u["totp_secret"] else N_("Off"),
                                    N_("Last sign-in"): show_time(u["last_login_at"]),
                                    N_("State"): _(accounts.STATUS[u["status"]]) + (
                                        "" if u["status"] != "active" or u["active"]
                                        else _(" (disabled)")),
                                    N_("Next step"): (_("closed on {date}").format(date=u["closes_at"][:10])
                                                  if u["status"] == "pending" else
                                                  _("name deleted on {date}").format(date=u["purge_after"][:10])
                                                  if u["status"] == "closed" else "")}
                                   for u in everyone]),
                     hide_index=True, width="stretch")
        others = {u["id"]: f"{u['name']} ({u['email']})" for u in users
                  if u["id"] != user and u["status"] == "active"}
        if others:
            with st.form("plat_account", border=True):
                picked = st.selectbox(_("Account"), list(others), format_func=ui_lang.labels(others),
                                      key="plat_acc")
                active = st.radio(_("Account is"), ["enabled", "disabled"], horizontal=True,
                                  key="plat_acc_state", format_func=_)
                if st.form_submit_button(_("Save"), type="primary"):
                    try:
                        auth.set_active(db, picked, active == "enabled", user)
                        st.toast(_("Saved."), icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
            with st.form("plat_delete", border=True, clear_on_submit=True):
                st.markdown(_("**Delete an account**"))
                st.caption(_('Sign-in stops at once and the person leaves every organisation. After {grace_days} days the sign-in data is deleted; the name is kept {value} years for the logs, then deleted. Only for a request of the person or a closed contract. You can cancel during the first {grace_days} days.').format(grace_days=accounts.GRACE_DAYS, value=accounts.RETENTION_DAYS // 365))
                victim = st.selectbox(_("Account"), list(others), format_func=ui_lang.labels(others),
                                      key="plat_del_pick")
                typed = st.text_input(_("Type DELETE to confirm"), key="plat_del_typed")
                if st.form_submit_button(_("Delete the account"), type="primary"):
                    if typed.strip() != "DELETE":
                        st.error(_("Type DELETE to confirm."), icon=":material/error:")
                    else:
                        try:
                            closes = accounts.request_deletion(db, victim, user)
                            st.success(_('Deletion started; the account closes on {closes}.').format(closes=closes),
                                       icon=":material/check_circle:")
                        except ValueError as error:
                            st.error(_('Not deleted: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        pending = {u["id"]: _("{name} (closes on {date})").format(name=u["name"], date=u["closes_at"][:10])
                   for u in everyone if u["status"] == "pending"}
        if pending:
            with st.form("plat_cancel", border=True):
                st.markdown(_("**Cancel a deletion**"))
                back = st.selectbox(_("Account"), list(pending), format_func=ui_lang.labels(pending),
                                    key="plat_cancel_pick")
                if st.form_submit_button(_("Keep this account")):
                    try:
                        accounts.cancel_deletion(db, back, user)
                        st.toast(_("Deletion cancelled."), icon=":material/check_circle:")
                        st.rerun()
                    except ValueError as error:
                        st.error(_('Not done: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

    with log_tab:
        st.caption(_("Sign-ins, accounts and licences. Actions inside an organisation are in that "
                   "organisation's Members page."))
        ui.dataframe(pd.DataFrame([{N_("When"): show_time(e["at"]),
                                    N_("Who"): auth.display_name(db, e["user_id"]),
                                    N_("What"): accounts.humanize(db, e["action"]),
                                    N_("Object"): accounts.humanize(db, e["object"] or "")}
                                   for e in audit.entries(db, platform_only=True, limit=300)]),
                     hide_index=True, width="stretch")
