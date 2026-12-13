"""Castrum DPO, dashboard: where the organisation stands and the next step.

Screen only: the statuses and the next step are computed in dashboard.py.
"""
import streamlit as st

import dashboard
import registre_check
import storage
import ui

BADGES = {dashboard.TODO: "red", dashboard.CHECK: "orange", dashboard.DONE: "green",
          dashboard.SOON: "gray"}

db = storage.connect()
if not ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    st.stop()
data = dashboard.collect(db, ui.current_org())
areas = dashboard.areas(data)
step = dashboard.next_step(data)
in_order, counted = dashboard.score(areas)

with st.container(border=True, key="dash_next"):
    st.markdown(f'<div class="casebar">Next step<span class="casebar-note">{in_order} of '
                f'{counted} areas in order</span></div>', unsafe_allow_html=True)
    st.markdown(f"**{step.text}**")
    if step.reason:
        st.caption(step.reason)
    if ui.can_open(step.page):
        st.page_link(step.page, label="Open", icon=":material/arrow_forward:")

with st.container(border=True, key="dash_areas"):
    st.markdown('<div class="casebar">Where you stand</div>', unsafe_allow_html=True)
    for number, area in enumerate(areas):
        muted = area.status in (dashboard.DONE, dashboard.SOON)
        title, status, detail, link = st.columns([3, 1.3, 6, 1.2], vertical_alignment="center")
        title.markdown(f":gray[{area.title}]" if muted else f"**{area.title}**")
        status.markdown(f":{BADGES[area.status]}-badge[{dashboard.STATUS_LABELS[area.status]}]")
        detail.markdown(f":gray[{area.detail}]" if muted else area.detail)
        if ui.can_open(area.page):
            link.page_link(area.page, label="Open", icon=":material/chevron_right:")
