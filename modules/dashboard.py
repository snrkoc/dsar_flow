"""Castrum DPO, dashboard: where the organisation stands, what is urgent and what comes next.

Screen only: statuses and the next step are computed in dashboard.py, the onboarding steps,
urgent deadlines and recent activity in progress.py.
"""
import html

import streamlit as st

import accounts
import dashboard
import progress
import registre_check
import storage
import ui

BADGES = {dashboard.TODO: "red", dashboard.CHECK: "orange", dashboard.DONE: "green",
          dashboard.SOON: "gray"}
ICONS = {"profile": "fact_check", "ropa": "menu_book", "processors": "hub",
         "privacy_notice": "article", "cookie_notice": "cookie", "requests": "mail",
         "incidents": "warning", "security": "shield", "dpia": "query_stats",
         "consent": "draw"}
PER_ROW = 4

db = storage.connect()
if not ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    st.stop()
org_id = ui.current_org()
data = dashboard.collect(db, org_id)
areas = dashboard.areas(data)
step = dashboard.next_step(data)
urgent = progress.urgent_items(data)
counts = progress.status_counts(areas)
in_order, counted = dashboard.score(areas)
steps = progress.onboarding_steps(data)

# 1. Status: how far, the next step, counts
with st.container(border=True, key="dash_status"):
    st.markdown('<div class="casebar">Where you stand</div>', unsafe_allow_html=True)
    ring, right = st.columns([1.2, 5], vertical_alignment="center")
    with ring:
        ui.ring(progress.percent_in_order(areas), f"{in_order} of {counted} areas")
    with right:
        st.markdown(f"**Next step:** {step.text}")
        if step.reason:
            st.caption(step.reason)
        if ui.can_open(step.page):
            st.page_link(step.page, label="Open", icon=":material/arrow_forward:")
        ui.stat_tiles([(len(urgent), "Urgent", "red" if urgent else "gray"),
                       (counts[dashboard.TODO] + counts[dashboard.CHECK], "To do or to check",
                        "orange"),
                       (counts[dashboard.DONE], "In order", "green")])

# 2. Urgent: legal deadlines running
if urgent:
    with st.container(border=True, key="dash_urgent"):
        st.markdown('<div class="casebar">Urgent</div>', unsafe_allow_html=True)
        for number, item in enumerate(urgent):
            text, when, link = st.columns([6, 2, 1.3], vertical_alignment="center")
            text.markdown(f"**{item.text}**")
            when.markdown(f":red-badge[{item.countdown}]")
            if ui.can_open(item.page):
                link.page_link(item.page, label="Open", icon=":material/arrow_forward:")

# 3. Your first steps, until every required step is done
if not progress.onboarding_complete(steps):
    ui.onboarding_box(steps, progress, "dash_start")

# 4. One card per area, open items first, done ones muted
st.markdown("**Your modules**")
for number, area in enumerate(areas):
    if number % PER_ROW == 0:
        columns = st.columns(PER_ROW)
    muted = area.status in (dashboard.DONE, dashboard.SOON)
    with columns[number % PER_ROW].container(border=True, key=f"dash_card_{number}",
                                             height="stretch"):
        icon = f":material/{ICONS.get(area.key, 'chevron_right')}:"
        if ui.can_open(area.page):
            st.page_link(area.page, label=area.title, icon=icon)
        else:
            st.markdown(f"**{area.title}**")
        st.markdown(f":{BADGES[area.status]}-badge[{dashboard.STATUS_LABELS[area.status]}]")
        if muted:
            st.caption(area.detail)
        else:
            st.markdown(area.detail)

# 5. Recent activity, from the audit log
recent = progress.recent_activity(db, org_id, accounts.who)
if recent:
    with st.container(border=True, key="dash_recent"):
        st.markdown('<div class="casebar">Recent activity</div>', unsafe_allow_html=True)
        for when, what, who in recent:
            st.markdown(f":gray[{html.escape(when)}] &nbsp; {what}"
                        + (f" :gray[({who})]" if who else ""))

# 6. Help and report
ask, report, _ = st.columns([1.2, 1.8, 3])
if ui.may_ask_dpo(db, storage) and ask.button("Ask your DPO", key="dash_ask",
                                               icon=":material/support_agent:"):
    ui.open_dpo_dialog(storage)
report.button("Download audit PDF (coming soon)", key="dash_pdf", disabled=True,
              icon=":material/picture_as_pdf:")
