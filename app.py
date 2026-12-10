"""Castrum DPO: toolbox for data protection advisers (learning prototype, synthetic data only).

Each module is a page in modules/. The menu at the top switches between them.
Run with: streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Castrum DPO", page_icon=":material/shield:", layout="wide",
                   initial_sidebar_state="collapsed")

st.markdown("""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 4.5rem; max-width: 1400px;}  /* room for the top menu */
.topbar {display:flex; justify-content:space-between; align-items:center; background:linear-gradient(90deg,#1e3a8a,#1d4ed8); color:#fff;
         border:0; border-radius:10px; padding:.7rem 1.2rem; margin-bottom:1rem;}
.st-key-soon_box, .st-key-reg_box, .st-key-reg_entry, .st-key-case_box, .st-key-req_box, .st-key-today_box, .st-key-rem_box {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
.casebar {background:#e0e7ff; color:#1e3a8a; font-weight:600; font-size:1.05rem;
          padding:.6rem 1rem; margin:0 -1rem .9rem; border-bottom:1px solid #c7d2fe;}
.st-key-tile_all button, .st-key-tile_overdue button, .st-key-tile_soon button {
    height:auto; min-height:4.2rem; border:1px solid #e5e7eb; }
.st-key-tile_all button > div, .st-key-tile_overdue button > div, .st-key-tile_soon button > div {
    width:100%; justify-content:flex-start; text-align:left; }
.st-key-tile_all button p, .st-key-tile_overdue button p, .st-key-tile_soon button p {
    text-align:left; font-size:.8rem; line-height:1.3; margin:0; }
.st-key-tile_all button strong, .st-key-tile_overdue button strong, .st-key-tile_soon button strong {
    font-size:1.7rem; font-weight:500; }
.topbar b {font-size:1.25rem; color:#fff; letter-spacing:.02em;}
.topbar span {color:#dbeafe; font-size:.9rem;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e5e7eb; border-radius:10px;
                          padding:.4rem .7rem;}
[data-testid="stMetricLabel"] p {font-size:.74rem; color:#6b7280;}
[data-testid="stMetricValue"] {font-size:1.5rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:10px; background:#fff;}
</style>""", unsafe_allow_html=True)


st.markdown('<div class="topbar"><b>Castrum DPO</b><span>Entreprise Fictive SA · fictional data · '
            'prototype, not legal advice</span></div>', unsafe_allow_html=True)

navigation = st.navigation([
    st.Page("modules/acces.py", title="Accès", icon=":material/inbox:", url_path="acces",
            default=True),
    st.Page("modules/ropa.py", title="RoPA", icon=":material/list_alt:",
            url_path="ropa"),
    st.Page("modules/policy.py", title="Policy", icon=":material/policy:", url_path="policy"),
    st.Page("modules/data_maps.py", title="Data maps", icon=":material/account_tree:",
            url_path="data-maps"),
    st.Page("modules/dpia.py", title="DPIA", icon=":material/rule:", url_path="dpia"),
    st.Page("modules/incidents.py", title="Incidents", icon=":material/crisis_alert:",
            url_path="incidents"),
], position="top")
navigation.run()
