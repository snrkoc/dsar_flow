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
PAGE_PREFIXES = ("reg_", "new_org_", "edit_", "case_", "req_", "check_", "open_")


PAGE_KEYS = {"page", "focus", "focus_pending", "manual_check", "inbox_notice", "registered",
             "suggestion"}


def _forget_page_state() -> None:
    for key in list(st.session_state):
        if key not in KEEP_ON_ORG_CHANGE and (str(key).startswith(PAGE_PREFIXES)
                                              or key in PAGE_KEYS):
            del st.session_state[key]


def org_bar(db, storage, legal_forms: dict) -> None:
    """Organisation picker and creation, shown under the top bar on every page."""
    organisations = storage.list_organisations(db, owner=current_user())
    by_id = {org["id"]: org["name"] for org in organisations}
    if "org_next" in st.session_state:  # select a newly created organisation
        st.session_state["org"] = st.session_state.pop("org_next")
        _forget_page_state()
    if "org_toast" in st.session_state:
        st.toast(st.session_state.pop("org_toast"), icon=":material/check_circle:")
    if st.session_state.get("org") not in by_id:
        st.session_state.pop("org", None)
    with st.container(key="orgbar", horizontal=True, vertical_alignment="center",
                      horizontal_alignment="right", gap="small"):
        if by_id:
            st.selectbox("Organisation", list(by_id), format_func=by_id.get, key="org",
                         on_change=_forget_page_state, label_visibility="collapsed",
                         width=280)
        else:
            st.caption("No organisation yet.")
        with st.popover("New organisation", icon=":material/add_business:"):
            with st.form("org_create", border=False, clear_on_submit=True):
                name = st.text_input("Name of the organisation")
                form = st.selectbox("Legal form", list(legal_forms), format_func=legal_forms.get)
                if st.form_submit_button("Create", type="primary"):
                    try:
                        st.session_state["org_next"] = storage.add_organisation(
                            db, current_user(), name, form, owner=current_user())
                        st.session_state["org_toast"] = (
                            f"Organisation “{name.strip()}” created. Add its details in RoPA, "
                            "tab Organisation.")
                        st.rerun()
                    except ValueError as error:
                        st.error(f"Not saved: {error}", icon=":material/error:")


def current_org() -> str | None:
    """Id of the organisation chosen in the top bar, or None if there is none yet."""
    return st.session_state.get("org")


def current_user() -> str:
    """User working in this browser session. No password yet: everyone starts as "demo"."""
    return st.session_state.setdefault("user", "demo")


def user_menu() -> None:
    """Content of the sign-in pop-up: who is working, and a switch until passwords exist."""
    st.markdown(f"Signed in as **{current_user()}**")
    st.caption("Each user sees only their own organisations. Sign-in with a password is not "
               "built yet, so for now you can switch user by name.")
    with st.form("switch_user", border=False, clear_on_submit=True):
        name = st.text_input("Switch to user", max_chars=60)
        if st.form_submit_button("Switch"):
            name = name.strip()
            if not name or CONTROL.search(name):
                st.error("Enter a user name.")
            else:
                st.session_state["user"] = name
                st.session_state.pop("org", None)
                _forget_page_state()
                st.rerun()
