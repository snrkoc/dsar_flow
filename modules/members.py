"""Castrum DPO, Members: who has access to the organisation, invitations, roles, 2FA rule,
support access and the activity log. Org Admins change things; DPO / Editors can read.

Screen only: the rules are in access.py, auth.py and storage.py.
"""
import pandas as pd
import streamlit as st

import access
import accounts
import audit
import auth
import mailer
import storage
import ui
import ui_lang
from ui_lang import _
import i18n
from i18n import N_, pgettext

# Why an access was closed: stored in English, shown in the session language.
END_REASONS = {"account deletion": pgettext("access end", "account deletion"),
               "removed by Org Admin": pgettext("access end", "removed by Org Admin"),
               "left": pgettext("access end", "left")}

db = storage.connect()
user = ui.current_user()
org_id = ui.current_org()


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Members</div>'), unsafe_allow_html=True)
    if org_id is None:
        st.info(_("Choose an organisation first."), icon=":material/info:")
        st.stop()
    role = access.role(db, org_id, user)
    if role not in ("admin", "editor"):
        st.info(_("This page is for the Org Admin and the DPO / Editor."), icon=":material/info:")
        st.stop()
    is_admin = role == "admin"
    org = storage.get_organisation(db, org_id)
    st.markdown(_('People with access to **{name}**.').format(name=org['name']) + (
        "" if is_admin else _(" Only an Org Admin can change this page.")))

    people, invite_tab, security_tab, log_tab = st.tabs([
        _(":material/group: People"), _(":material/mail: Invitations"),
        _(":material/shield_lock: Sign-in and support"), _(":material/history: Activity log")])

    with people:
        members = storage.list_members(db, org_id, include_closed=True)
        ui.dataframe(pd.DataFrame([{
            N_("Name"): m["name"] or accounts.who(db, m["user"]), N_("E-mail"): m["email"] or "",
            N_("Role"): access.ROLES[m["role"]] + (" (Castrum DPO)" if m["castrum_dpo"] else ""),
            N_("2FA"): N_("On") if m["has_2fa"] else N_("Off"),
            N_("Last sign-in"): show_time(m["last_login_at"]) or _("never"),
            N_("Access"): pgettext("status", "Open") if m["active"] else
            i18n.fmt(N_("Closed ({reason})"), reason=END_REASONS.get(m["end_reason"], m["end_reason"])
                     or N_("by Org Admin"))} for m in members]),
            hide_index=True, width="stretch")
        st.caption(" · ".join(f"**{label}**: {access.ROLE_HELP[key]}"
                              for key, label in access.ROLES.items()))
        if is_admin and members:
            with st.form("member_change", border=True):
                st.markdown(_("**Change a member**"))
                labels = {m["user"]: f"{m['name'] or m['user']} ({m['email'] or m['user']})"
                          for m in members if m["user"] != user}
                if not labels:
                    st.caption(_("You are the only member."))
                chosen = st.selectbox(_("Member"), list(labels), format_func=ui_lang.labels(labels),
                                      key="mem_pick") if labels else None
                new_role = st.selectbox(_("Role"), list(access.ROLES), format_func=ui_lang.labels(access.ROLES),
                                        key="mem_role")
                action = st.radio(_("Access"), ["keep", "close", "reopen"], horizontal=True,
                                  format_func=ui_lang.labels({"keep": _("Keep as it is"), "close": _("Close access"),
                                               "reopen": _("Reopen access")}), key="mem_act")
                if st.form_submit_button(_("Save"), type="primary", disabled=not labels):
                    try:
                        if action == "close":
                            storage.set_member_active(db, org_id, chosen, False, user)
                        else:
                            if action == "reopen":
                                storage.set_member_active(db, org_id, chosen, True, user)
                            storage.set_member_role(db, org_id, chosen, new_role, user)
                        st.toast(_("Saved."), icon=":material/check_circle:")
                        st.rerun()
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
            st.caption(_("Closing access keeps the person's name in the journals. An organisation "
                       "always keeps at least one Org Admin."))

    with invite_tab:
        pending = auth.pending_invitations(db, org_id)
        if pending:
            ui.dataframe(pd.DataFrame([{N_("E-mail"): p["email"], N_("Role"): access.ROLES[p["role"]],
                                        N_("Sent by"): auth.display_name(db, p["created_by"]),
                                        N_("Valid until"): show_time(p["expires_at"])}
                                       for p in pending]), hide_index=True, width="stretch")
        else:
            st.caption(_("No open invitations."))
        if is_admin:
            with st.form("invite_form", border=True, clear_on_submit=True):
                st.markdown(_("**Invite a person**"))
                email = st.text_input(_("E-mail"), key="inv_email")
                new_role = st.selectbox(_("Role"), list(access.ROLES), index=1,
                                        format_func=ui_lang.labels(access.ROLES), key="inv_role")
                if st.form_submit_button(_("Send the invitation"), type="primary"):
                    try:
                        token = storage.invite_member(db, org_id, email, new_role, user)
                        url = mailer.invitation_mail(
                            email.strip().lower(), org["name"], access.ROLES[new_role],
                            auth.display_name(db, user), token, auth.INVITE_DAYS,
                            storage.document_language(org))
                        st.success(_('Invitation sent to {strip}. The link works for {invite_days} days.').format(strip=email.strip(), invite_days=auth.INVITE_DAYS), icon=":material/mail:")
                        st.caption(_('Test mode (no e-mail provider yet): the mail is in the outbox folder. Invitation link: {url}').format(url=url))
                    except ValueError as error:
                        st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
            if pending:
                labels = {p["token_hash"]: f"{p['email']} ({access.ROLES[p['role']]})"
                          for p in pending}
                withdraw = st.selectbox(_("Withdraw an invitation"), list(labels),
                                        format_func=ui_lang.labels(labels), key="inv_withdraw")
                if st.button(_("Withdraw"), key="inv_withdraw_btn"):
                    auth.revoke_invitation(db, withdraw, user)
                    st.rerun()

    with security_tab:
        st.markdown(_("**Two-step verification**"))
        required = access.requires_2fa(db, org_id)
        if is_admin:
            choice = st.toggle(_("Require two-step verification for all members"), value=required,
                               key="mem_2fa")
            if choice != required:
                try:
                    access.set_requires_2fa(db, org_id, user, choice)
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        else:
            st.caption(_("Required for all members.") if required else _("Optional for members."))
        st.caption(_("Recommended for everyone who can see requests and incidents. Members "
                   "without it are asked to set it up at their next sign-in."))

        st.markdown(_("**Support access by Castrum**"))
        st.caption(_("Castrum staff see your data only if you allow it here, for a limited "
                   "time. Every action they take is logged (FADP art. 9 para. 1 let. a)."))
        grant = access.active_grant(db, org_id)
        if grant:
            st.warning(_('Open until {show_time} ({lower}). Reason: {reason}').format(show_time=show_time(grant['ends_at']), lower=access.SUPPORT_MODES[grant['mode']].lower(), reason=grant['reason']), icon=":material/support_agent:")
            if is_admin and st.button(_("End support access now"), key="sup_end"):
                access.end_support(db, org_id, user)
                st.rerun()
        elif is_admin:
            with st.form("support_form", border=True, clear_on_submit=True):
                mode = st.radio(_("Access"), list(access.SUPPORT_MODES), horizontal=True,
                                format_func=ui_lang.labels(access.SUPPORT_MODES), key="sup_mode")
                hours = st.radio(_("For"), list(access.SUPPORT_HOURS), horizontal=True,
                                 format_func=ui_lang.labels(access.SUPPORT_HOURS), key="sup_hours")
                reason = st.text_input(_("Why support needs access"), key="sup_reason",
                                       max_chars=500)
                if st.form_submit_button(_("Grant support access"), type="primary"):
                    try:
                        access.grant_support(db, org_id, user, mode, hours, reason)
                        st.rerun()
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        else:
            st.caption(_("No support access is open."))
        history = access.list_grants(db, org_id)
        if history:
            with st.expander(_("Earlier support access")):
                ui.dataframe(pd.DataFrame([{
                    N_("From"): show_time(g["starts_at"]), N_("Until"): show_time(g["ended_at"]
                                                                          or g["ends_at"]),
                    N_("Access"): access.SUPPORT_MODES[g["mode"]], N_("Reason"): g["reason"],
                    N_("Granted by"): auth.display_name(db, g["granted_by"])} for g in history]),
                    hide_index=True, width="stretch")

    with log_tab:
        broken = audit.verify_chain(db)
        if broken:
            st.error(_('The activity log has been altered (entry {broken}). Contact Castrum.').format(broken=broken),
                     icon=":material/gpp_bad:")
        else:
            st.caption(_("Who did what, newest first. The log cannot be changed: each line is "
                       "chained to the one before. Kept at least one year."))
        lines = audit.entries(db, org_id=org_id, limit=300)
        ui.dataframe(pd.DataFrame([{
            N_("When"): show_time(e["at"]),
            N_("Who"): auth.display_name(db, e["user_id"]) + (" (support)" if e["support"] else ""),
            N_("What"): accounts.humanize(db, e["action"])} for e in lines]),
            hide_index=True, width="stretch")
