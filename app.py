"""Castrum DPO: toolbox for data protection advisers (learning prototype, synthetic data only).

Each module is a page in modules/. The menu at the top switches between them. Nothing is
shown before sign-in (auth_ui.py); the menu then depends on the person's role (access.py).
Run with: streamlit run app.py
"""
import streamlit as st

import access
import auth_ui
import menu
import registre_check
import storage
import ui
import ui_lang
from ui_lang import _

st.set_page_config(page_title="Castrum DPO", page_icon=":material/shield:", layout="wide",
                   initial_sidebar_state="collapsed")

st.markdown("""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 2.5rem; max-width: 1400px;}
.st-key-start_box, .st-key-auth_box, .st-key-soon_box, .st-key-reg_box, .st-key-case_box, .st-key-req_box, .st-key-today_box, .st-key-rem_box, .st-key-wiz_box, .st-key-dash_next, .st-key-dash_areas {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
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
[class*="st-key-reg_sec"] details {border-color:#e5e7eb;}
[class*="st-key-reg_sec"] summary {background:#f5f7ff; border-bottom:1px solid #e0e7ff; padding:.4rem .9rem;}
[class*="st-key-reg_sec"] summary p {font-size:.95rem;}
.casebar-note {font-weight:400; font-size:.85rem; color:#4f5fa8; margin-left:.4rem;}
.st-key-reg_help p, .st-key-reg_help li {font-size:.88rem;}
.st-key-topnav {flex-wrap:nowrap !important;}
.st-key-navlinks {flex:1 1 auto !important; min-width:0; flex-wrap:wrap !important; row-gap:.2rem;}
.st-key-account {margin-left:auto; flex:0 0 auto !important;}
.st-key-brand {flex:0 0 auto !important;}
.st-key-usermenu {gap:0 !important; min-width:15rem;}
.st-key-usermenu [data-testid="stButton"] button {min-height:0; padding:.35rem .2rem; justify-content:flex-start;}
.st-key-usermenu [data-testid="stMarkdownContainer"] {margin:0 0 .3rem !important;}
.st-key-usermenu [data-testid="stMarkdownContainer"] p {margin:0;}
.st-key-usermenu [data-testid="stCaptionContainer"] {margin:.6rem 0 .2rem !important; font-size:.72rem; letter-spacing:.05em;}
.st-key-usermenu hr.menu-rule {margin:.35rem 0; border:0; border-top:1px solid #e5e7eb;}
.st-key-account [data-testid="stPopoverButton"], .st-key-account [data-testid="stPopoverButton"] * {color:#fff !important;}
.st-key-activeorg [data-testid="stPopoverButton"] {border:1px solid rgba(255,255,255,.45) !important;
    border-radius:.5rem; padding:.1rem .6rem; max-width:13rem;}
.st-key-activeorg [data-testid="stPopoverButton"] p {white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-size:.85rem;}
.st-key-signin [data-testid="stIconMaterial"] {font-size:1.6rem;}
.st-key-langswitch button {min-height:0; padding:.1rem .45rem; background:transparent;
    border-color:rgba(255,255,255,.45) !important;}
.st-key-langswitch button p {color:#dbeafe !important; font-size:.8rem;}
.st-key-langswitch button[aria-checked="true"] {background:rgba(255,255,255,.2);}
.st-key-langswitch button[aria-checked="true"] p {color:#fff !important; font-weight:600;}
.st-key-auth_lang {margin:-.4rem 0 .2rem auto;}
.st-key-topnav .st-key-brand [data-testid="stPageLink"] a p {color:#fff !important; font-weight:700 !important;
    font-size:1.25rem !important; letter-spacing:.02em; margin-right:1.2rem;}
[class*="st-key-home_card"] {background:#fff;}
[class*="st-key-home_card"] [data-testid="stPageLink"] a p {font-weight:600; color:#1e3a8a;}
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
/* Menu sections: a drop-down list of pages under each section name (navcur: the open one) */
[class*="st-key-navsec_"] [data-testid="stPopoverButton"],
[class*="st-key-navcur_"] [data-testid="stPopoverButton"] {background:none !important;
    border:0 !important; padding:0 .1rem; min-height:0; height:1.7rem;}
[class*="st-key-navsec_"] [data-testid="stPopoverButton"] *,
[class*="st-key-navcur_"] [data-testid="stPopoverButton"] * {color:#dbeafe !important;
    font-size:.92rem; white-space:nowrap;}
[class*="st-key-navsec_"] [data-testid="stPopoverButton"]:hover *,
[class*="st-key-navcur_"] [data-testid="stPopoverButton"]:hover * {color:#fff !important;}
[class*="st-key-navcur_"] [data-testid="stPopoverButton"] p {text-decoration:underline;
    text-decoration-thickness:2px; text-underline-offset:.35rem;}
[class*="st-key-menulist_"] {gap:0 !important;}
[class*="st-key-menulist_"] [data-testid="stElementContainer"] {margin:0 !important;}
[class*="st-key-menulist_"] [data-testid="stPageLink"] a {padding:0 !important; margin:0;
    min-height:0; height:1.6rem; display:flex; align-items:center; justify-content:flex-start;}
[class*="st-key-menulist_"] [data-testid="stPageLink"] a p, .menu-current {font-size:.9rem;
    line-height:1.6rem; text-align:left; margin:0;}
[class*="st-key-menulist_"] [data-testid="stMarkdownContainer"],
[class*="st-key-menulist_"] [data-testid="stMarkdownContainer"] p {margin:0 !important;}
.menu-current {display:block; font-weight:700; color:#1e3a8a; padding:0;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e5e7eb; border-radius:10px;
                          padding:.4rem .7rem;}
[data-testid="stMetricLabel"] p {font-size:.74rem; color:#6b7280;}
[data-testid="stMetricValue"] {font-size:1.5rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:10px; background:#fff;}
/* Ask your DPO: fixed at the bottom right of every page */
.st-key-dpo_help {position:fixed; right:1.5rem; bottom:1.2rem; left:auto; z-index:100;
    width:max-content !important;}
body:has([role="dialog"]) .st-key-dpo_help {display:none;}  /* hidden while a pop-up is open */
.st-key-dpo_help button, .st-key-dpo_help [data-testid="stPageLink"] a {
    border-radius:999px; box-shadow:0 4px 14px rgba(30,58,138,.35); padding:.55rem 1.1rem;}
.st-key-dpo_help [data-testid="stPageLink"] a {background:#1d4ed8;}
.st-key-dpo_help [data-testid="stPageLink"] a p, .st-key-dpo_help [data-testid="stPageLink"] a span {
    color:#fff !important; font-weight:600;}
.block-container {padding-bottom:5rem;}
/* Visual blocks (ui.stat_tiles, ui.ring) */
.stat-row {display:flex; gap:.6rem; flex-wrap:wrap; margin:.2rem 0 .6rem;}
.stat-tile {flex:1 1 8rem; border:1px solid; border-radius:10px; padding:.55rem .9rem;}
.stat-num {font-size:1.7rem; font-weight:700; line-height:1.1;}
.stat-label {font-size:.82rem; color:#374151;}
.ring {display:flex; flex-direction:column; align-items:center;}
.ring-caption {font-size:.8rem; color:#6b7280; margin-top:.1rem;}
.pill {display:inline-block; border:1px solid; border-radius:999px; padding:0 .55rem; font-size:.75rem; font-weight:600; line-height:1.45rem; margin-right:.25rem; white-space:nowrap;}
.bar-grid {display:grid; grid-template-columns:repeat(auto-fill, minmax(12rem, 1fr)); gap:.6rem; margin:.2rem 0 .6rem;}
.bar-tile {border:1px solid #e5e7eb; border-radius:10px; padding:.55rem .8rem; background:#fff;}
.bar-title {font-size:.88rem; font-weight:600; color:#1f2937; margin-bottom:.35rem;}
.bar-track {height:6px; border-radius:3px; background:#e5e7eb; overflow:hidden;}
.bar-fill {height:6px; border-radius:3px;}
.bar-note {font-size:.78rem; color:#6b7280; margin-top:.3rem;}
.hist {display:flex; align-items:flex-end; gap:.7rem; min-height:90px;}
.hist-col {display:flex; flex-direction:column; align-items:center; font-size:.72rem; color:#6b7280;}
.hist-bar {width:1.6rem; border-radius:4px 4px 0 0;}
.hist-val {font-weight:600; color:#374151;}
.stepper {display:flex; flex-wrap:wrap; gap:.35rem .9rem; margin:.2rem 0 .8rem;}
.step {display:flex; align-items:center; gap:.35rem; font-size:.82rem; color:#6b7280;}
.step-dot {display:inline-flex; width:1.45rem; height:1.45rem; border-radius:50%; align-items:center; justify-content:center; font-size:.75rem; font-weight:700; border:1px solid #d1d5db; background:#fff;}
.step-done .step-dot {background:#15803d; border-color:#15803d; color:#fff;}
.step-current .step-dot {background:#1d4ed8; border-color:#1d4ed8; color:#fff;}
.step-current .step-label {color:#1e3a8a; font-weight:600;}
.st-key-dash_status, .st-key-dash_urgent, .st-key-dash_start, .st-key-home_start, .st-key-dash_recent, .st-key-wiz_summary, .st-key-gap_summary, .st-key-gap_plan, .st-key-gap_known, .st-key-gap_side, .st-key-gap_approve {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
.st-key-dash_urgent {border-left:4px solid #b91c1c;}
[class*="st-key-wiz_group"], [class*="st-key-gap_q_"] {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
[class*="st-key-dash_card"] {background:#fff;}
.st-key-dfm_map, .st-key-dfm_side, .st-key-dfm_fix {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
.dfm-k {font-size:.78rem; color:#6b7280; margin-top:.45rem;}
.dfm-v {font-size:.92rem; color:#1f2937;}
.dfm-ref {display:block; font-size:.78rem; color:#6b7280; margin:.1rem 0 .2rem;}
[class*="st-key-dash_card"] [data-testid="stPageLink"] a p {font-weight:600; color:#1e3a8a;}
</style>""", unsafe_allow_html=True)


DB = storage.connect()
ui_lang.settle(DB)  # language of the sign-in screens: browser or the EN / FR switch
USER = auth_ui.gate(DB, storage)  # sign-in screens; stops here until signed in
ui_lang.settle(DB, USER)  # after sign-in: the language saved on the account

# Top bar: the brand on the left, then the five menu sections (menu.py); each opens a drop-down
# list of its pages. Which pages a person gets depends on their role
# in the chosen organisation (access.py); a reporter gets the two report forms as plain links.
HOME = st.Page("modules/home.py", title=_("Home"), url_path="home", default=True)
ALL_PAGES = [
    st.Page("modules/dashboard.py", title=_("Dashboard"), url_path="dashboard"),
    st.Page("modules/wizard.py", title=_("Setup wizard"), url_path="wizard"),
    st.Page("modules/gap_analysis.py", title=_("Gap analysis"), url_path="gap-analysis"),
    st.Page("modules/ropa.py", title=_("RoPA"), url_path="ropa"),
    st.Page("modules/processors.py", title=_("Processors and transfers"), url_path="processors"),
    st.Page("modules/data_flow.py", title=_("Data flow map"), url_path="data-flow"),
    st.Page("modules/privacy_notices.py", title=_("Privacy notices"), url_path="privacy-notices"),
    st.Page("modules/requests.py", title=_("Requests"), url_path="requests"),
    st.Page("modules/incidents.py", title=_("Incidents"), url_path="incidents"),
    st.Page("modules/security.py", title=_("Security"), url_path="security"),
    st.Page("modules/dpia.py", title=_("DPIA"), url_path="dpia"),
    st.Page("modules/consent_forms.py", title=_("Consent forms"), url_path="consent-forms"),
    st.Page("modules/documents.py", title=_("Document library"), url_path="documents"),
]
# Pages reached from the user menu, not shown in the top bar.
MEMBERS = st.Page("modules/members.py", title=_("Members"), url_path="members")
ACCOUNT = st.Page("modules/account.py", title=_("My account"), url_path="account")
PLATFORM = st.Page("modules/platform.py", title=_("Platform"), url_path="platform")
DPO_INBOX = st.Page("modules/dpo_inbox.py", title=_("DPO inbox"), url_path="dpo-inbox")
REPORT_REQUEST = st.Page("modules/report_request.py", title=_("Pass on a request"),
                         url_path="report-request")

ui.settle_org(DB, storage)
ROLE = access.role(DB, ui.current_org(), USER["id"])
EXTRA = [ACCOUNT]
if USER["platform_admin"]:
    EXTRA.append(PLATFORM)
if storage.is_dpo_staff(DB, USER["id"]):  # the DPO team answers the clients here
    EXTRA.append(DPO_INBOX)
if ROLE == "reporter":  # a reporter only sees the two report forms
    PAGES = [st.Page("modules/incidents.py", title=_("Report an incident"), url_path="incidents",
                     default=True), REPORT_REQUEST]
    HOME = PAGES[0]
    navigation = st.navigation([*PAGES, *EXTRA], position="hidden")
else:
    allowed = access.PAGES.get(ROLE, {"home"})
    if ui.current_org() is None and access.may_create_own_org(DB, USER["id"]):
        allowed = access.PAGES["admin"]  # each page shows "Get started" until one exists
    PAGES = [page for page in ALL_PAGES if page.url_path in allowed]
    if ROLE in ("admin", "editor"):
        EXTRA.append(MEMBERS)
    navigation = st.navigation([HOME, *PAGES, *EXTRA], position="hidden")
st.session_state["nav_paths"] = {page.url_path for page in [HOME, *PAGES, *EXTRA]}


def _menu_link(page, label: str, current: bool) -> None:
    """One link of the top bar or the section bar; the current one is plain text, marked."""
    if current:
        st.markdown(f'<span class="current">{label}</span>', unsafe_allow_html=True)
    else:
        st.page_link(page, label=label)


BY_PATH = {page.url_path: page for page in PAGES}
SECTIONS = [] if ROLE == "reporter" else menu.sections_for(BY_PATH)
SECTION = menu.section_of(navigation.url_path, SECTIONS)
with st.container(key="topnav", horizontal=True, vertical_alignment="center", gap="small"):
    with st.container(key="brand", width="content"):  # the brand opens the home page
        st.page_link(_(HOME), label=_("Castrum DPO"))
    # The menu links wrap inside their own box when space runs out, so the brand and the
    # organisation and user on the right always stay on the first line.
    with st.container(key="navlinks", horizontal=True, vertical_alignment="center", gap="small"):
        if ROLE == "reporter":  # the two report forms, no sections
            for page in PAGES:
                _menu_link(page, page.title, page.url_path == navigation.url_path)
        for section in SECTIONS:  # a drop-down list per section; a click on a page opens it
            prefix = "navcur" if section == SECTION else "navsec"  # navcur: the open section
            with st.container(key=f"{prefix}_{section.key}", width="content"):
                with st.popover(_(section.title), type="tertiary"), \
                        st.container(key=f"menulist_{section.key}", gap="small"):
                    for path in section.pages:
                        if path == navigation.url_path:  # the page open now, marked
                            st.markdown(f'<span class="menu-current">{BY_PATH[path].title}'
                                        '</span>', unsafe_allow_html=True)
                        else:
                            st.page_link(BY_PATH[path], label=BY_PATH[path].title)
    with st.container(key="account", horizontal=True, width="content", gap="small",
                      vertical_alignment="center"):
        with st.container(key="langswitch", width="content"):  # EN / FR, saved on the account
            ui_lang.switch("lang_top")
        with st.container(key="activeorg", width="content"):  # which organisation; switch
            ui.org_switcher(DB, storage)
        with st.container(key="signin", width="content"):
            with st.popover("", icon=":material/account_circle:", type="tertiary",
                            help=_("Signed in as {name}").format(name=USER["name"])):
                ui.user_menu(DB, storage, registre_check.LEGAL_FORMS, USER, ROLE)
ui.access_banners(DB, ROLE)  # support access open, licence suspended, read only
ui.dpo_help(DB, storage, ROLE)  # before the page: a page may stop early
navigation.run()
