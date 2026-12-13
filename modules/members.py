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

db = storage.connect()
user = ui.current_user()
org_id = ui.current_org()


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Members</div>', unsafe_allow_html=True)
    if org_id is None:
        st.info("Choose an organisation first.", icon=":material/info:")
        st.stop()
    role = access.role(db, org_id, user)
    if role not in ("admin", "editor"):
        st.info("This page is for the Org Admin and the DPO / Editor.", icon=":material/info:")
        st.stop()
    is_admin = role == "admin"
    org = storage.get_organisation(db, org_id)
    st.markdown(f"People with access to **{org['name']}**." + (
        "" if is_admin else " Only an Org Admin can change this page."))

    people, invite_tab, security_tab, log_tab = st.tabs([
        ":material/group: People", ":material/mail: Invitations",
        ":material/shield_lock: Sign-in and support", ":material/history: Activity log"])

    with people:
        members = storage.list_members(db, org_id, include_closed=True)
        st.dataframe(pd.DataFrame([{
            "Name": m["name"] or accounts.who(db, m["user"]), "E-mail": m["email"] or "",
            "Role": access.ROLES[m["role"]] + (" (Castrum DPO)" if m["castrum_dpo"] else ""),
            "2FA": "On" if m["has_2fa"] else "Off",
            "Last sign-in": show_time(m["last_login_at"]) or "never",
            "Access": "Open" if m["active"] else
            f"Closed ({m['end_reason'] or 'by Org Admin'})"} for m in members]),
            hide_index=True, width="stretch")
        st.caption(" · ".join(f"**{label}**: {access.ROLE_HELP[key]}"
                              for key, label in access.ROLES.items()))
        if is_admin and members:
            with st.form("member_change", border=True):
                st.markdown("**Change a member**")
                labels = {m["user"]: f"{m['name'] or m['user']} ({m['email'] or m['user']})"
                          for m in members if m["user"] != user}
                if not labels:
                    st.caption("You are the only member.")
                chosen = st.selectbox("Member", list(labels), format_func=labels.get,
                                      key="mem_pick") if labels else None
                new_role = st.selectbox("Role", list(access.ROLES), format_func=access.ROLES.get,
                                        key="mem_role")
                action = st.radio("Access", ["keep", "close", "reopen"], horizontal=True,
                                  format_func={"keep": "Keep as it is", "close": "Close access",
                                               "reopen": "Reopen access"}.get, key="mem_act")
                if st.form_submit_button("Save", type="primary", disabled=not labels):
                    try:
                        if action == "close":
                            storage.set_member_active(db, org_id, chosen, False, user)
                        else:
                            if action == "reopen":
                                storage.set_member_active(db, org_id, chosen, True, user)
                            storage.set_member_role(db, org_id, chosen, new_role, user)
                        st.toast("Saved.", icon=":material/check_circle:")
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")
            st.caption("Closing access keeps the person's name in the journals. An organisation "
                       "always keeps at least one Org Admin.")

    with invite_tab:
        pending = auth.pending_invitations(db, org_id)
        if pending:
            st.dataframe(pd.DataFrame([{"E-mail": p["email"], "Role": access.ROLES[p["role"]],
                                        "Sent by": auth.display_name(db, p["created_by"]),
                                        "Valid until": show_time(p["expires_at"])}
                                       for p in pending]), hide_index=True, width="stretch")
        else:
            st.caption("No open invitations.")
        if is_admin:
            with st.form("invite_form", border=True, clear_on_submit=True):
                st.markdown("**Invite a person**")
                email = st.text_input("E-mail", key="inv_email")
                new_role = st.selectbox("Role", list(access.ROLES), index=1,
                                        format_func=access.ROLES.get, key="inv_role")
                if st.form_submit_button("Send the invitation", type="primary"):
                    try:
                        token = storage.invite_member(db, org_id, email, new_role, user)
                        url = mailer.invitation_mail(
                            email.strip().lower(), org["name"], access.ROLES[new_role],
                            auth.display_name(db, user), token, auth.INVITE_DAYS)
                        st.success(f"Invitation sent to {email.strip()}. The link works for "
                                   f"{auth.INVITE_DAYS} days.", icon=":material/mail:")
                        st.caption("Test mode (no e-mail provider yet): the mail is in the "
                                   f"outbox folder. Invitation link: {url}")
                    except ValueError as error:
                        st.error(f"Not sent: {error}", icon=":material/error:")
            if pending:
                labels = {p["token_hash"]: f"{p['email']} ({access.ROLES[p['role']]})"
                          for p in pending}
                withdraw = st.selectbox("Withdraw an invitation", list(labels),
                                        format_func=labels.get, key="inv_withdraw")
                if st.button("Withdraw", key="inv_withdraw_btn"):
                    auth.revoke_invitation(db, withdraw, user)
                    st.rerun()

    with security_tab:
        st.markdown("**Two-step verification**")
        required = access.requires_2fa(db, org_id)
        if is_admin:
            choice = st.toggle("Require two-step verification for all members", value=required,
                               key="mem_2fa")
            if choice != required:
                try:
                    access.set_requires_2fa(db, org_id, user, choice)
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")
        else:
            st.caption("Required for all members." if required else "Optional for members.")
        st.caption("Recommended for everyone who can see requests and incidents. Members "
                   "without it are asked to set it up at their next sign-in.")

        st.markdown("**Support access by Castrum**")
        st.caption("Castrum staff see your data only if you allow it here, for a limited "
                   "time. Every action they take is logged (FADP art. 9 para. 1 let. a).")
        grant = access.active_grant(db, org_id)
        if grant:
            st.warning(f"Open until {show_time(grant['ends_at'])} "
                       f"({access.SUPPORT_MODES[grant['mode']].lower()}). Reason: "
                       f"{grant['reason']}", icon=":material/support_agent:")
            if is_admin and st.button("End support access now", key="sup_end"):
                access.end_support(db, org_id, user)
                st.rerun()
        elif is_admin:
            with st.form("support_form", border=True, clear_on_submit=True):
                mode = st.radio("Access", list(access.SUPPORT_MODES), horizontal=True,
                                format_func=access.SUPPORT_MODES.get, key="sup_mode")
                hours = st.radio("For", list(access.SUPPORT_HOURS), horizontal=True,
                                 format_func=access.SUPPORT_HOURS.get, key="sup_hours")
                reason = st.text_input("Why support needs access", key="sup_reason",
                                       max_chars=500)
                if st.form_submit_button("Grant support access", type="primary"):
                    try:
                        access.grant_support(db, org_id, user, mode, hours, reason)
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")
        else:
            st.caption("No support access is open.")
        history = access.list_grants(db, org_id)
        if history:
            with st.expander("Earlier support access"):
                st.dataframe(pd.DataFrame([{
                    "From": show_time(g["starts_at"]), "Until": show_time(g["ended_at"]
                                                                          or g["ends_at"]),
                    "Access": access.SUPPORT_MODES[g["mode"]], "Reason": g["reason"],
                    "Granted by": auth.display_name(db, g["granted_by"])} for g in history]),
                    hide_index=True, width="stretch")

    with log_tab:
        broken = audit.verify_chain(db)
        if broken:
            st.error(f"The activity log has been altered (entry {broken}). Contact Castrum.",
                     icon=":material/gpp_bad:")
        else:
            st.caption("Who did what, newest first. The log cannot be changed: each line is "
                       "chained to the one before. Kept at least one year.")
        lines = audit.entries(db, org_id=org_id, limit=300)
        st.dataframe(pd.DataFrame([{
            "When": show_time(e["at"]),
            "Who": auth.display_name(db, e["user_id"]) + (" (support)" if e["support"] else ""),
            "What": accounts.humanize(db, e["action"])} for e in lines]),
            hide_index=True, width="stretch")
