"""Castrum DPO, Pass on a request: a staff member or volunteer tells the data protection
contact that a person asked about their data (access, correction, deletion...). The request
lands in Requests as "to confirm"; the person who passed it on sees only its status.

Screen only: the rules are in storage.submit_request.
"""
from datetime import date

import pandas as pd
import streamlit as st

import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_

STATUS_WORDS = {"new": "Received", "in_review": _("Being handled"), "approved": _("Being handled"),
                "sent": "Answered", "closed": "Closed"}

db = storage.connect()
user = ui.current_user()
org_id = ui.current_org()

with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Pass on a request</div>'), unsafe_allow_html=True)
    if org_id is None:
        st.info(_("You are not a member of any organisation yet."), icon=":material/info:")
        st.stop()
    org = storage.get_organisation(db, org_id)
    st.markdown(_('Someone asked **{name}** about their personal data: what you hold on them, to correct it, to delete it, or to stop using it? Pass it on here the same day. The law gives 30 days to answer, counted from the day the request arrived.').format(name=org['name']))
    with st.form("rr_form", border=True, clear_on_submit=True):
        requester = st.text_input(_("Who asked (name)"), key="rr_name", max_chars=200)
        contact = st.text_input(_("How to reach them (e-mail, phone or address)"),
                                key="rr_contact", max_chars=200)
        received = st.date_input(_("Date the request arrived"), value=date.today(),
                                 max_value=date.today(), key="rr_date", format="DD.MM.YYYY")
        channel = st.selectbox(_("How it came in"), list(storage.CHANNELS),
                               format_func=ui_lang.labels(storage.CHANNELS), key="rr_channel")
        message = st.text_area(_("What they ask for, in their own words"), key="rr_message",
                               max_chars=4000)
        if st.form_submit_button(_("Pass it on"), type="primary"):
            try:
                case_id = storage.submit_request(db, org_id, user, requester, contact,
                                                 received, channel, message)
                st.success(_('Thank you. Request {case_id} was passed on to the data protection contact.').format(case_id=case_id), icon=":material/check_circle:")
            except ValueError as error:
                st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    st.caption(_("Do not answer the person yourself and do not send them any data: the data "
               "protection contact first checks who they are."))
    mine = storage.list_submitted_requests(db, org_id, user)
    if mine:
        st.markdown(_("**Requests you passed on**"))
        ui.dataframe(pd.DataFrame([{N_("Number"): r["id"], N_("Person"): r["requester"],
                                    N_("Received"): r["received"],
                                    N_("Status"): STATUS_WORDS.get(r["status"], r["status"])}
                                   for r in mine]), hide_index=True, width="stretch")
