"""Castrum DPO: toolbox for data protection advisers (learning prototype, synthetic data only).

Each module is a page in modules/. The menu at the top switches between them.
Run with: streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Castrum DPO", page_icon=":material/shield:", layout="wide",
                   initial_sidebar_state="collapsed")

st.markdown("""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 2.5rem; max-width: 1400px;}
.st-key-soon_box, .st-key-reg_box, .st-key-case_box, .st-key-req_box, .st-key-today_box, .st-key-rem_box {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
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
/* RoPA boxes: an expander whose title bar looks like the Accès bars */
[class*="st-key-reg_card"] details, [class*="st-key-reg_entry"] details {background:#fff;
    border-radius:10px; overflow:hidden;}
[class*="st-key-reg_card"] summary, [class*="st-key-reg_entry"] summary {background:#e0e7ff;
    color:#1e3a8a; border-bottom:1px solid #c7d2fe; padding:.55rem 1rem;}
[class*="st-key-reg_card"] summary p, [class*="st-key-reg_entry"] summary p {font-size:1.02rem;}
[class*="st-key-reg_card"] summary span[data-testid="stIconMaterial"],
[class*="st-key-reg_entry"] summary span[data-testid="stIconMaterial"] {color:#1e3a8a;}
.casebar-note {font-weight:400; font-size:.85rem; color:#4f5fa8; margin-left:.4rem;}
.st-key-reg_help p, .st-key-reg_help li {font-size:.88rem;}
.st-key-topnav {background:linear-gradient(90deg,#1e3a8a,#1d4ed8); border-radius:10px;
                padding:.65rem 1.2rem; margin-bottom:1rem; flex-wrap:wrap; row-gap:.3rem;}
.st-key-topnav .brand {color:#fff; font-weight:700; font-size:1.25rem; letter-spacing:.02em;
                       margin-right:1.2rem; white-space:nowrap; display:block; line-height:1.7rem;}
.st-key-topnav .current {color:#fff; font-weight:600; font-size:.92rem; white-space:nowrap;
                         display:block; line-height:1.7rem; text-decoration:underline;
                         text-decoration-thickness:2px; text-underline-offset:.35rem;}
.st-key-topnav [data-testid="stMarkdownContainer"] p {margin:0;}
.st-key-topnav [data-testid="stMarkdownContainer"] {margin-bottom:0 !important;}
.st-key-topnav [data-testid="stPageLink"] a {background:none !important; padding:0;
    border-radius:0; min-height:0; height:1.7rem; display:flex; align-items:center;}
.st-key-topnav [data-testid="stPageLink"] a p, .st-key-topnav [data-testid="stPageLink"] a span {
    color:#dbeafe !important; font-size:.92rem; white-space:nowrap;}
.st-key-topnav [data-testid="stPageLink"] a:hover p {color:#fff !important; text-decoration:underline;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e5e7eb; border-radius:10px;
                          padding:.4rem .7rem;}
[data-testid="stMetricLabel"] p {font-size:.74rem; color:#6b7280;}
[data-testid="stMetricValue"] {font-size:1.5rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:10px; background:#fff;}
</style>""", unsafe_allow_html=True)


# Top bar: the brand on the left, then one plain link per module (no buttons).
PAGES = [
    st.Page("modules/dashboard.py", title="Dashboard", url_path="dashboard"),
    st.Page("modules/diagnostic.py", title="Diagnostic", url_path="diagnostic"),
    st.Page("modules/ropa.py", title="RoPA", url_path="ropa"),
    st.Page("modules/vendors.py", title="Vendors and transfers", url_path="vendors"),
    st.Page("modules/information.py", title="Information", url_path="information"),
    st.Page("modules/acces.py", title="Requests", url_path="requests", default=True),
    st.Page("modules/incidents.py", title="Incidents", url_path="incidents"),
    st.Page("modules/security.py", title="Security", url_path="security"),
    st.Page("modules/dpia.py", title="DPIA", url_path="dpia"),
    st.Page("modules/documents.py", title="Documents", url_path="documents"),
]
navigation = st.navigation(PAGES, position="hidden")
with st.container(key="topnav", horizontal=True, vertical_alignment="center", gap="medium"):
    st.markdown('<span class="brand">Castrum DPO</span>', unsafe_allow_html=True)
    for page in PAGES:
        if page.url_path == navigation.url_path:  # current page: plain text, marked
            st.markdown(f'<span class="current">{page.title}</span>', unsafe_allow_html=True)
        else:
            st.page_link(page, label=page.title)
navigation.run()
