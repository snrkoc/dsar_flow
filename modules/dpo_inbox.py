"""Castrum DPO, DPO inbox: the human DPO team reads and answers the clients' messages.

Only for Castrum DPO accounts (before accounts existed: support.DPO_STAFF). The messages stay in our own database;
the logic is in support.py and storage.py, this file is only the screen.
"""
import streamlit as st

import storage
import ui
from i18n import pgettext
from ui_lang import _

db = storage.connect()
user = ui.current_user()

with st.container(border=True, key="dpo_inbox_box"):
    st.markdown(_('<div class="casebar">DPO inbox</div>'), unsafe_allow_html=True)
    if not storage.is_dpo_staff(db, user):
        st.info(_("This page is for the DPO team. To ask your DPO a question, use the "
                "**Ask your DPO** button at the bottom of the page."), icon=":material/info:")
        st.stop()
    inbox = storage.support_inbox(db, user)  # only the clients this DPO is linked to
    if not inbox:
        st.caption(_("No messages yet. When a client writes with the Ask your DPO button, the "
                   "conversation appears here."))
        st.stop()

    waiting = sum(1 for line in inbox if line["waiting"])
    st.caption(_('{inbox} organisation(s) have written; {waiting} wait for an answer. Answer in plain language and give the legal source.').format(inbox=len(inbox), waiting=waiting))

    ids = [line["org_id"] for line in inbox]
    if st.session_state.get("dpo_inbox_org") not in ids:
        st.session_state["dpo_inbox_org"] = ids[0]
    if storage.mark_support_seen(db, st.session_state["dpo_inbox_org"], by_dpo=True):
        inbox = storage.support_inbox(db, user)  # the open conversation no longer counts as new
    left, right = st.columns([1, 2], gap="medium")
    with left:
        for line in inbox:
            chosen = line["org_id"] == st.session_state["dpo_inbox_org"]
            status = (_("{count} new").format(count=line["unseen"]) if line["unseen"]
                      else _("waits for an answer") if line["waiting"] else _(pgettext("inbox", "answered")))
            if st.button(f"**{line['org_name']}** · {status}", key=f"dpo_inbox_pick_"
                         f"{line['org_id']}", width="stretch",
                         type="primary" if chosen else "secondary",
                         icon=":material/mark_chat_unread:" if line["waiting"]
                         else ":material/chat:"):
                st.session_state["dpo_inbox_org"] = line["org_id"]
                st.rerun()
    with right:
        org_id = st.session_state["dpo_inbox_org"]
        org = storage.get_organisation(db, org_id)
        st.markdown(f"**{org['name']}**")
        ui.conversation(storage.list_support_messages(db, org_id), viewer_is_dpo=True,
                        height=420)
        ui.message_form(db, storage, org_id, user, f"dpo_reply_{org_id}", _("Your answer"),
                        _("Answer in plain language, with the legal source."), in_dialog=False)
