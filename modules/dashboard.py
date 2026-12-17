"""Castrum DPO, dashboard: where the organisation stands, what is urgent and what comes next.

Screen only: statuses and the next step are computed in dashboard.py, the onboarding steps,
urgent deadlines and recent activity in progress.py, the compliance report in audit_report.py.
"""
import html
from datetime import date

import streamlit as st

import accounts
import audit_report
import dashboard
import progress
import registre_check
import storage
import ui
import ui_lang
from ui_lang import _

BADGES = {dashboard.TODO: "red", dashboard.CHECK: "orange", dashboard.DONE: "green",
          dashboard.SOON: "gray"}
ICONS = {"profile": "fact_check", "ropa": "menu_book", "processors": "hub",
         "privacy_notice": "article", "cookie_notice": "cookie", "requests": "mail",
         "incidents": "warning", "security": "shield", "dpia": "query_stats",
         "consent": "draw", "library": "folder_open", "flows": "account_tree"}
PER_ROW = 4

db = storage.connect()
if not ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    st.stop()
org_id = ui.current_org()
data = dashboard.collect(db, org_id)
areas = ui_lang.tr(dashboard.areas(data))
step = ui_lang.tr(dashboard.next_step(data))
urgent = ui_lang.tr(progress.urgent_items(data))
counts = progress.status_counts(areas)
in_order, counted = dashboard.score(areas)
steps = ui_lang.tr(progress.onboarding_steps(data))

# 1. Status: how far, the next step, counts
with st.container(border=True, key="dash_status"):
    st.markdown(_('<div class="casebar">Where you stand</div>'), unsafe_allow_html=True)
    ring, right = st.columns([1.2, 5], vertical_alignment="center")
    with ring:
        ui.ring(progress.percent_in_order(areas), _("{done} of {total} areas").format(done=in_order, total=counted))
    with right:
        st.markdown(_('**Next step:** {text}').format(text=_(step.text)))
        if step.reason:
            st.caption(_(step.reason))
        if ui.can_open(step.page):
            st.page_link(step.page, label=_("Open"), icon=":material/arrow_forward:")
        ui.stat_tiles([(len(urgent), _("Urgent"), "red" if urgent else "gray"),
                       (counts[dashboard.TODO] + counts[dashboard.CHECK], _("To do or to check"),
                        "orange"),
                       (counts[dashboard.DONE], _("In order"), "green")])

# 2. Urgent: legal deadlines running
if urgent:
    with st.container(border=True, key="dash_urgent"):
        st.markdown(_('<div class="casebar">Urgent</div>'), unsafe_allow_html=True)
        for number, item in enumerate(urgent):
            text, when, link = st.columns([6, 2, 1.3], vertical_alignment="center")
            text.markdown(f"**{_(item.text)}**")
            when.markdown(f":red-badge[{item.countdown}]")
            if ui.can_open(item.page):
                link.page_link(item.page, label=_("Open"), icon=":material/arrow_forward:")

# 3. Your first steps, until every required step is done
if not progress.onboarding_complete(steps):
    ui.onboarding_box(steps, progress, "dash_start")

# 3b. Drafts from the sector template, to keep, change or remove
review = ui_lang.tr(progress.template_review(data["template_items"]))
if review:
    with st.container(border=True, key="dash_template"):
        st.markdown(_('<div class="casebar">Review the template drafts<span class="casebar-note">'
                      '{count} to review</span></div>').format(count=len(review)),
                    unsafe_allow_html=True)
        st.caption(_("Keep what fits your association, change what is different, and remove "
                     "what you do not do. Nothing is final until you confirm it in its page."))
        user = ui.current_user()
        for row in review:
            text, keep, change, drop = st.columns([5, 1.2, 1.2, 1.5], vertical_alignment="center")
            text.markdown(f":gray-badge[{_(row.kind_label)}] **{html.escape(row.name)}**")
            if row.hint:
                text.caption(_(row.hint))
            if keep.button(_("Keep"), key=f"tpl_keep_{row.id}", icon=":material/check:"):
                try:
                    storage.review_template_item(db, org_id, row.id, user, "kept")
                except ValueError as error:
                    st.error(_('Not done: {error}').format(error=ui_lang.err(error)),
                             icon=":material/error:")
                else:
                    st.rerun()
            if ui.can_open(row.page):
                change.page_link(row.page, label=_("Change"), icon=":material/edit:")
            if drop.button(_("Not for us"), key=f"tpl_drop_{row.id}", icon=":material/close:"):
                try:
                    storage.review_template_item(db, org_id, row.id, user, "dismissed")
                except ValueError as error:
                    st.error(_('Not done: {error}').format(error=ui_lang.err(error)),
                             icon=":material/error:")
                else:
                    st.rerun()

# 4. One card per area, open items first, done ones muted
st.markdown(_("**Your modules**"))
for number, area in enumerate(areas):
    if number % PER_ROW == 0:
        columns = st.columns(PER_ROW)
    muted = area.status in (dashboard.DONE, dashboard.SOON)
    with columns[number % PER_ROW].container(border=True, key=f"dash_card_{number}",
                                             height="stretch"):
        icon = f":material/{ICONS.get(area.key, 'chevron_right')}:"
        if ui.can_open(area.page):
            st.page_link(area.page, label=_(area.title), icon=icon)
        else:
            st.markdown(f"**{_(area.title)}**")
        st.markdown(_(':{value}-badge[{value2}]').format(value=BADGES[area.status], value2=_(dashboard.STATUS_LABELS[area.status])))
        if muted:
            st.caption(_(area.detail))
        else:
            st.markdown(_(area.detail))

# 5. Recent activity, from the audit log
recent = ui_lang.tr(progress.recent_activity(db, org_id, accounts.who))
if recent:
    with st.container(border=True, key="dash_recent"):
        st.markdown(_('<div class="casebar">Recent activity</div>'), unsafe_allow_html=True)
        for when, what, who in recent:
            st.markdown(_(':gray[{escape}] &nbsp; {what}').format(escape=html.escape(when), what=what)
                        + (f" :gray[({who})]" if who else ""))

# 6. Help and report
ask, report, _spare = st.columns([1.2, 1.8, 3])
if ui.may_ask_dpo(db, storage) and ask.button(_("Ask your DPO"), key="dash_ask",
                                               icon=":material/support_agent:"):
    ui.open_dpo_dialog(storage)


@st.dialog(_("Compliance report"), width="large")
def _report_dialog(org_id: str) -> None:
    """Draft, approve and download the audit-ready PDF report (audit_report.py)."""
    conn = storage.connect()  # a dialog reruns on its own thread: its own connection
    user = ui.current_user()
    if audit_report.may_generate(conn, org_id, user):
        st.markdown(_("A PDF that shows where your organisation stands: for your board, an "
                    "auditor, a donor or the FDPIC. Requests and incidents appear as numbers "
                    "only, without names."))
        default_start, default_end = audit_report.default_period()
        left, right = st.columns(2)
        start = left.date_input(_("From"), default_start, max_value=date.today(),
                                key="rep_start", format="YYYY-MM-DD")
        end = right.date_input(_("To"), default_end, max_value=date.today(), key="rep_end",
                               format="YYYY-MM-DD")
        st.caption(_("The period applies to requests, incidents and the activity log; the other "
                   "sections show the state of today."))
        fiches = st.checkbox(_("Add the full RoPA record as an appendix"), key="rep_fiches")
        if st.button(_("Create draft"), key="rep_draft", icon=":material/description:"):
            try:
                report_, pdf = audit_report.draft(conn, org_id, user, start, end, fiches)
                st.session_state["rep_draft_pdf"] = (pdf, audit_report.file_name(report_))
            except ValueError as error:
                st.error(_('Not created: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        if st.session_state.get("rep_draft_pdf"):
            pdf, name = st.session_state["rep_draft_pdf"]
            st.download_button(_("Download draft"), pdf, file_name=name, mime="application/pdf",
                               key="rep_draft_dl", icon=":material/download:",
                               on_click=ui.log_export, args=("compliance report (draft)",))
            with st.container(border=True, key="rep_approve_box"):
                st.markdown(_("**Approve**"))
                st.caption(_("Read the draft first. Approving saves this report with your name "
                           "and a SHA-256 fingerprint; it can no longer be changed."))
                agree = st.checkbox(_("I have read the draft and approve the report"),
                                    key="rep_agree")
                if st.button(_("Approve and save"), key="rep_approve", type="primary",
                             disabled=not agree, icon=":material/verified:"):
                    try:
                        saved = audit_report.approve(conn, org_id, user, start, end, fiches)
                        st.session_state.pop("rep_draft_pdf", None)
                        st.success(_('Report {number} approved and saved.').format(number=saved['number']),
                                   icon=":material/check_circle:")
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    reports = storage.list_audit_reports(conn, org_id)
    st.markdown(_("**Approved reports**"))
    if not reports:
        st.caption(_("No approved report yet."))
    for item in reports:
        text, button = st.columns([4, 1.4], vertical_alignment="center")
        text.markdown(_('**{number}** · {period_start} to {period_end}  \n:gray[Approved by {escape} on {value} · SHA-256 {value2}...]').format(number=item['number'], period_start=item['period_start'], period_end=item['period_end'], escape=html.escape(item['approved_by']), value=item['approved_at'][:10], value2=item['sha256'][:16]))
        stored = storage.get_audit_report(conn, org_id, item["id"])
        button.download_button(_("Download"), stored["pdf"], mime="application/pdf",
                               file_name=f"compliance_report_{item['period_end']}_"
                                         f"{item['number']}.pdf",
                               key=f"rep_dl_{item['id']}", icon=":material/download:",
                               on_click=ui.log_export,
                               args=(f"compliance report {item['number']}",))
    conn.close()


if audit_report.may_download(db, org_id, ui.current_user()):
    if report.button(_("Compliance report (PDF)"), key="dash_pdf",
                     icon=":material/picture_as_pdf:"):
        _report_dialog(org_id)
