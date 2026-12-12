"""Small helpers shared by the Castrum DPO modules."""
import re

import streamlit as st

CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def coming_soon(title: str, law: str, purpose: str, covers: list, builds_on: str) -> None:
    """Page for a module that is planned but not built yet."""
    with st.container(border=True, key="soon_box"):
        st.markdown(f'<div class="casebar">{title}</div>', unsafe_allow_html=True)
        st.markdown(":orange-badge[Planned, not built yet] " + f":gray-badge[{law}]")
        st.write(purpose)
        st.markdown("**Will cover**\n\n" + "\n".join(f"- {item}" for item in covers))
        st.caption(builds_on)


# --- Organisation chosen for the whole tool --------------------------------------------------
# Every module works on st.session_state["org"]. Page widgets keep their values in session
# state, so a change of organisation clears them: nothing from one client shows in another.
KEEP_ON_ORG_CHANGE = {"org", "user", "check_time", "check_time_saved"}
PAGE_PREFIXES = ("reg_", "dp_", "new_org_", "edit_", "case_", "req_", "check_", "open_", "nt_", "inc_")


PAGE_KEYS = {"page", "focus", "focus_pending", "manual_check", "inbox_notice", "registered",
             "suggestion"}


def _forget_page_state() -> None:
    for key in list(st.session_state):
        if key not in KEEP_ON_ORG_CHANGE and (str(key).startswith(PAGE_PREFIXES)
                                              or key in PAGE_KEYS):
            del st.session_state[key]


def settle_org(db, storage) -> None:
    """Run on every page before the top bar. The chosen organisation is a plain session value
    (no widget), set by the switcher and the user menu. Apply the choice made by the last
    action, drop one the current user may not open, and choose the first one if none is set."""
    if "org_next" in st.session_state:  # a new organisation, or another after a deletion
        st.session_state["org"] = st.session_state.pop("org_next")
        _forget_page_state()
    if "org_toast" in st.session_state:
        st.toast(st.session_state.pop("org_toast"), icon=":material/check_circle:")
    allowed = [org["id"] for org in storage.list_organisations(db, owner=current_user())]
    if st.session_state.get("org") not in allowed:
        st.session_state.pop("org", None)
        if allowed:
            st.session_state["org"] = allowed[0]


SHORT_NAME = 18  # characters of the organisation name shown in the top bar


def org_switcher(db, storage) -> None:
    """Active organisation in the top bar, next to the user icon; click to switch."""
    org_id = current_org()
    if org_id is None:
        return
    organisations = storage.list_organisations(db, owner=current_user())
    name = next(org["name"] for org in organisations if org["id"] == org_id)
    # A long name is shortened so the top bar stays on one line; the full name is in the
    # tooltip and in the list.
    short = name if len(name) <= SHORT_NAME else name[:SHORT_NAME - 1].rstrip() + "…"
    with st.popover(short, icon=":material/apartment:", type="tertiary",
                    help=f"Working on: {name}. Click to switch."):
        st.caption("SWITCH ORGANISATION")
        for org in organisations:
            current = org["id"] == org_id
            st.button(org["name"], key=f"switch_org_{org['id']}", type="tertiary",
                      icon=":material/check:" if current else ":material/apartment:",
                      disabled=current, on_click=_choose_org, args=(org["id"],))


def _choose_org(org_id: str) -> None:
    st.session_state["org"] = org_id
    _forget_page_state()


def new_org_form(db, storage, legal_forms: dict, key: str) -> None:
    """Name and legal form of a new organisation; the rest goes in RoPA, tab Organisation."""
    with st.form(key, border=False, clear_on_submit=True):
        name = st.text_input("Name of the organisation")
        form = st.selectbox("Legal form", list(legal_forms), format_func=legal_forms.get)
        roles = list(storage.rc.ROLES)
        role = st.radio(storage.rc.ROLE_QUESTION, roles, format_func=storage.rc.ROLES.get,
                        help=storage.rc.ROLE_HELP)
        if st.form_submit_button("Create", type="primary"):
            try:
                st.session_state["org_next"] = storage.add_organisation(
                    db, current_user(), name, form, owner=current_user(), role=role)
                st.session_state["org_toast"] = (
                    f"Organisation “{name.strip()}” created. Add its details in RoPA, "
                    "tab Organisation.")
                st.rerun()
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")


def get_started(db, storage, legal_forms: dict) -> bool:
    """For a user with no organisation yet: ask for it first. Returns True if one exists."""
    if storage.list_organisations(db, owner=current_user()):
        return True
    with st.container(border=True, key="start_box"):
        st.markdown('<div class="casebar">Get started</div>', unsafe_allow_html=True)
        st.markdown("To get started, enter your organisation's details. You can add the "
                    "address, contacts and adviser later in RoPA, tab Organisation.")
        new_org_form(db, storage, legal_forms, "org_first")
    return False


def current_org() -> str | None:
    """Id of the organisation chosen in the top bar, or None if there is none yet."""
    return st.session_state.get("org")


def is_reporter(db, storage) -> bool:
    """True when the current user may only report incidents in the chosen organisation."""
    org_id = current_org()
    return bool(org_id) and storage.member_role(db, org_id, current_user()) == "reporter"


def current_user() -> str:
    """User working in this browser session. No password yet: everyone starts as "demo"."""
    return st.session_state.setdefault("user", "demo")


def user_menu(db, storage, legal_forms: dict) -> None:
    """Content of the user menu in the top bar (opens on click: Streamlit has no hover
    menus). Each item opens a dialog or a page."""
    user, org_id = current_user(), current_org()
    with st.container(key="usermenu", gap=None):  # one compact line per item (app.py CSS)
        st.markdown(f"Signed in as **{user}**")
        if st.button("Settings", icon=":material/settings:", type="tertiary", key="menu_settings"):
            _settings_dialog()

        st.caption("ORGANISATION")
        if org_id:
            org = storage.get_organisation(db, org_id)
            st.markdown(f"**{org['name']}**")
        if org_id and storage.member_role(db, org_id, user) != "reporter":
            if st.button("Edit details", icon=":material/edit:", type="tertiary",
                         key="menu_org_edit"):
                st.session_state["reg_open_org"] = True
                st.switch_page("modules/ropa.py")
            if st.button("Members", icon=":material/group:", type="tertiary", key="menu_members"):
                _members_dialog(storage, org_id)
        if st.button("New organisation", icon=":material/add_business:", type="tertiary",
                     key="menu_org_new"):
            _new_org_dialog(storage, legal_forms)
        if org_id and storage.member_role(db, org_id, user) == "admin":
            if st.button("Delete organisation", icon=":material/delete_forever:", type="tertiary",
                         key="menu_org_delete"):
                _delete_org_dialog(storage, org_id)

        st.markdown('<hr class="menu-rule">', unsafe_allow_html=True)
        if st.button("Switch user", icon=":material/switch_account:", type="tertiary",
                     key="menu_switch"):
            _switch_user_dialog()
        st.button("Log out", icon=":material/logout:", type="tertiary", key="menu_logout",
                  disabled=True, help="Comes with sign-in with a password.")


@st.dialog("Settings")
def _settings_dialog() -> None:
    st.info("Your personal settings will be set here. This part comes later.",
            icon=":material/construction:")


@st.dialog("New organisation")
def _new_org_dialog(storage, legal_forms: dict) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    new_org_form(db, storage, legal_forms, "org_create_menu")


@st.dialog("Members", width="medium")
def _members_dialog(storage, org_id: str) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    org = storage.get_organisation(db, org_id)
    st.markdown(f"People with access to **{org['name']}**")
    st.dataframe([{"User": m["user"], "Role": storage.MEMBER_ROLES[m["role"]],
                   "Since": m["added_at"][:10]} for m in storage.list_members(db, org_id)],
                 hide_index=True, width="stretch")
    with st.form("add_member", border=False, clear_on_submit=True):
        new_user = st.text_input("Add a user")
        role = st.selectbox("Role", list(storage.MEMBER_ROLES),
                            format_func=storage.MEMBER_ROLES.get)
        if st.form_submit_button("Add user", type="primary"):
            try:
                storage.add_member(db, org_id, new_user, role, current_user())
                st.session_state["org_toast"] = (
                    f"{new_user.strip()} can now open {org['name']}.")
                st.rerun()
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")
    st.caption("Roles are recorded now; what each role may change applies once sign-in with a "
               "password exists.")


@st.dialog("Delete organisation")
def _delete_org_dialog(storage, org_id: str) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    org = storage.get_organisation(db, org_id)
    st.warning(f"This deletes **{org['name']}** and everything recorded for it: record of "
               "processing activities, data processors, requests, privacy notices, incidents "
               "and the list of people with access. It cannot be undone. The journal keeps one "
               "line about the deletion. Not possible while incidents must still be kept "
               "(DPO art. 15 para. 4: two years).", icon=":material/warning:")
    with st.form("delete_org", border=False, clear_on_submit=True):
        typed = st.text_input(f"Type “{org['name']}” to confirm")
        if st.form_submit_button("Delete organisation", type="primary"):
            try:
                storage.delete_organisation(db, org_id, current_user(), typed)
                # Select another organisation explicitly, so the picker in the browser
                # does not keep showing the deleted one.
                remaining = storage.list_organisations(db, owner=current_user())
                if remaining:
                    st.session_state["org_next"] = remaining[0]["id"]
                else:
                    st.session_state.pop("org", None)
                    _forget_page_state()
                st.session_state["org_toast"] = f"Organisation “{org['name']}” deleted."
                st.rerun()
            except ValueError as error:
                st.error(f"Not deleted: {error}", icon=":material/error:")


@st.dialog("Switch user")
def _switch_user_dialog() -> None:
    st.caption("Each user sees only their own organisations. Sign-in with a password is not "
               "built yet, so for now you can switch user by name.")
    with st.form("switch_user", border=False, clear_on_submit=True):
        name = st.text_input("Switch to user", max_chars=60)
        if st.form_submit_button("Switch", type="primary"):
            name = name.strip()
            if not name or CONTROL.search(name):
                st.error("Enter a user name.")
            else:
                st.session_state["user"] = name
                st.session_state.pop("org", None)
                _forget_page_state()
                st.rerun()
