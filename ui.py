"""Small helpers shared by the Castrum DPO modules."""
import html
from i18n import N_
import re

import streamlit as st
import streamlit.components.v2  # noqa: F401  (st.components.v2, the clickable map)

import access
import audit
import auth
import auth_ui
import support
import ui_lang
from ui_lang import _

CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def coming_soon(title: str, law: str, purpose: str, covers: list, builds_on: str) -> None:
    """Page for a module that is planned but not built yet."""
    with st.container(border=True, key="soon_box"):
        st.markdown(f'<div class="casebar">{title}</div>', unsafe_allow_html=True)
        st.markdown(_(":orange-badge[Planned, not built yet]") + f" :gray-badge[{law}]")
        st.write(_(purpose))
        st.markdown(_("**Will cover**") + "\n\n" + "\n".join(f"- {item}" for item in covers))
        st.caption(_(builds_on))


# --- Organisation chosen for the whole tool --------------------------------------------------
# Every module works on st.session_state["org"]. Page widgets keep their values in session
# state, so a change of organisation clears them: nothing from one client shows in another.
KEEP_ON_ORG_CHANGE = {"org", "user", "auth", "check_time", "check_time_saved"}
PAGE_PREFIXES = ("reg_", "dp_", "new_org_", "edit_", "case_", "req_", "check_", "open_", "nt_", "inc_",
                 "dpo_", "wiz_", "dash_")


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
        st.toast(_(st.session_state.pop("org_toast")), icon=":material/check_circle:")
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
    with st.popover(_(short), icon=":material/apartment:", type="tertiary",
                    help=_('Working on: {name}. Click to switch.').format(name=name)):
        st.caption(_("SWITCH ORGANISATION"))
        for org in organisations:
            current = org["id"] == org_id
            st.button(_(org["name"]), key=f"switch_org_{org['id']}", type="tertiary",
                      icon=":material/check:" if current else ":material/apartment:",
                      disabled=current, on_click=_choose_org, args=(org["id"],))


def _choose_org(org_id: str) -> None:
    st.session_state["org"] = org_id
    _forget_page_state()


def new_org_form(db, storage, legal_forms: dict, key: str) -> None:
    """Name and legal form of a new organisation; the rest goes in RoPA, tab Organisation."""
    with st.form(key, border=False, clear_on_submit=True):
        name = st.text_input(_("Name of the organisation"))
        form = st.selectbox(_("Legal form"), list(legal_forms), format_func=ui_lang.labels(legal_forms))
        roles = list(storage.rc.ROLES)
        role = st.radio(_(storage.rc.ROLE_QUESTION), roles, format_func=ui_lang.labels(storage.rc.ROLES),
                        help=_(storage.rc.ROLE_HELP))
        if st.form_submit_button(_("Create"), type="primary"):
            try:
                st.session_state["org_next"] = storage.add_organisation(
                    db, current_user(), name, form, owner=current_user(), role=role)
                st.session_state["org_toast"] = (
                    _("Organisation “{name}” created. Add its details in RoPA, "
                      "tab Organisation.").format(name=name.strip()))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def get_started(db, storage, legal_forms: dict) -> bool:
    """For a user with no organisation yet: ask for it first. Returns True if one exists."""
    if storage.list_organisations(db, owner=current_user()):
        return True
    with st.container(border=True, key="start_box"):
        st.markdown(_('<div class="casebar">Get started</div>'), unsafe_allow_html=True)
        if access.enforced(db) and access.is_platform_admin(db, current_user()):
            st.markdown(_("As platform administrator you do not join customer organisations. "
                        "Create a customer and invite its Org Admin in Platform, tab New "
                        "customer. Its content opens only when its Org Admin grants support "
                        "access."))
            if st.button(_("Open Platform"), icon=":material/admin_panel_settings:",
                         key="start_platform"):
                st.switch_page("modules/platform.py")
            return False
        if access.enforced(db) and not access.may_create_org(db, current_user()):
            st.markdown(_("You are not a member of any organisation yet. Ask your organisation's "
                        "administrator to invite you, or contact Castrum DPO."))
            return False
        st.markdown(_("To get started, enter your organisation's details. You can add the "
                    "address, contacts and adviser later in RoPA, tab Organisation."))
        new_org_form(db, storage, legal_forms, "org_first")
    return False


def can_open(page_file: str) -> bool:
    """True when the page (e.g. "modules/wizard.py") is in the signed-in person's menu."""
    paths = st.session_state.get("nav_paths")
    if paths is None:
        return True
    url = {"modules/privacy_notices.py": "privacy-notices",
           "modules/consent_forms.py": "consent-forms",
           "modules/dpo_inbox.py": "dpo-inbox",
           "modules/gap_analysis.py": "gap-analysis",
           "modules/data_flow.py": "data-flow",
           "modules/report_request.py": "report-request"}.get(
        page_file, page_file.removeprefix("modules/").removesuffix(".py"))
    return url in paths or (url == "home" and "" in paths)


def current_org() -> str | None:
    """Id of the organisation chosen in the top bar, or None if there is none yet."""
    return st.session_state.get("org")


def is_reporter(db, storage) -> bool:
    """True when the current user may only report incidents in the chosen organisation."""
    org_id = current_org()
    return bool(org_id) and storage.member_role(db, org_id, current_user()) == "reporter"


def current_user() -> str | None:
    """Id of the signed-in user. app.py sets it on every run from a valid session
    (auth_ui.gate); there is no default user any more."""
    return st.session_state.get("user")


def user_menu(db, storage, legal_forms: dict, user=None, role: str = None) -> None:
    """Content of the user menu in the top bar (opens on click: Streamlit has no hover
    menus). Each item opens a dialog or a page; items depend on the person's role."""
    user_id, org_id = current_user(), current_org()
    name = user["name"] if user else user_id
    with st.container(key="usermenu", gap=None):  # one compact line per item (app.py CSS)
        st.markdown(_('Signed in as **{name}**').format(name=name))
        if st.button(_("My account"), icon=":material/manage_accounts:", type="tertiary",
                     key="menu_account"):
            st.switch_page("modules/account.py")
        if user is not None and user["platform_admin"]:
            if st.button(_("Platform"), icon=":material/admin_panel_settings:", type="tertiary",
                         key="menu_platform"):
                st.switch_page("modules/platform.py")

        st.caption(_("ORGANISATION"))
        if org_id:
            org = storage.get_organisation(db, org_id)
            st.markdown(f"**{org['name']}**")
            if role:
                st.caption(_('Your role: {value}').format(value=access.ROLES[role]))
        if org_id and role == "admin":
            if st.button(_("Edit details"), icon=":material/edit:", type="tertiary",
                         key="menu_org_edit"):
                st.session_state["reg_open_org"] = True
                st.switch_page("modules/ropa.py")
        if org_id and role in ("admin", "editor"):
            if st.button(_("Members"), icon=":material/group:", type="tertiary", key="menu_members"):
                st.switch_page("modules/members.py")
        if not access.enforced(db) or access.may_create_own_org(db, user_id):
            if st.button(_("New organisation"), icon=":material/add_business:", type="tertiary",
                         key="menu_org_new"):
                _new_org_dialog(storage, legal_forms)
        if org_id and role == "admin":
            if st.button(_("Delete organisation"), icon=":material/delete_forever:", type="tertiary",
                         key="menu_org_delete"):
                _delete_org_dialog(storage, org_id)

        st.markdown('<hr class="menu-rule">', unsafe_allow_html=True)
        if st.button(_("Sign out"), icon=":material/logout:", type="tertiary", key="menu_logout"):
            auth_ui.sign_out(db)
            st.rerun()


def _new_org_body(storage, legal_forms: dict) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    new_org_form(db, storage, legal_forms, "org_create_menu")


def _delete_org_body(storage, org_id: str) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    org = storage.get_organisation(db, org_id)
    st.warning(_('This deletes **{name}** and everything recorded for it: record of processing activities, data processors, requests, privacy notices, incidents and the list of people with access. It cannot be undone. The journal keeps one line about the deletion. Not possible while incidents must still be kept (OPDo art. 15 para. 4: two years).').format(name=org['name']), icon=":material/warning:")
    with st.form("delete_org", border=False, clear_on_submit=True):
        typed = st.text_input(_('Type “{name}” to confirm').format(name=org['name']))
        password = (st.text_input(_("Your password"), type="password", key="delete_org_pw")
                    if access.enforced(db) else None)
        if st.form_submit_button(_("Delete organisation"), type="primary"):
            try:
                if access.enforced(db) and not auth.verify_password(db, current_user(),
                                                                    password):
                    raise ValueError(N_("The password is not correct"))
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
                st.error(_('Not deleted: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


# --- Ask your DPO: the button at the bottom of every page -------------------------------------
# The logic (contact details, checks) is in support.py and the messages in storage.py; this is
# only the screen.

def dpo_help(db, storage, role: str = None) -> None:
    """Floating button at the bottom right of every page. A client opens the pop-up with the
    three ways to reach the DPO; the DPO team gets a link to its inbox instead. Reporters and
    viewers do not write to the DPO (permission matrix)."""
    user = current_user()
    if access.enforced(db) and role in ("reporter", "viewer") \
            and not storage.is_dpo_staff(db, user):
        return
    with st.container(key="dpo_help", width="content"):
        if storage.is_dpo_staff(db, user):
            waiting = sum(line["unseen"] for line in storage.support_inbox(db, user))
            st.page_link("modules/dpo_inbox.py", icon=":material/inbox:",
                         label=_('DPO inbox ({waiting} new)').format(waiting=waiting) if waiting else _("DPO inbox"))
            return
        org_id = current_org()
        unseen = storage.unseen_support_count(db, org_id, by_dpo=False) if org_id else 0
        label = _("Ask your DPO · {count} new").format(count=unseen) if unseen else _("Ask your DPO")
        if st.button(label, icon=":material/support_agent:", type="primary",
                     key="dpo_help_open", help=_("Questions? A real data protection officer "
                                               "answers.")):
            _dpo_dialog(storage)


def _dpo_body(storage) -> None:
    db = storage.connect()  # a dialog reruns on its own thread: open its own connection
    st.markdown(_("A real data protection officer (DPO) answers your questions. Choose how you "
                "want to reach them."))
    st.warning(_(support.PRIVACY_NOTE), icon=":material/privacy_tip:")
    chat, mail, phone = st.tabs([_(":material/chat: Message"), _(":material/mail: E-mail"),
                                 _(":material/call: Phone")])
    with chat:
        _dpo_chat(db, storage)
    with mail:
        st.markdown(_('Write to **{support_email}**. Your own e-mail program opens with the address and a subject filled in.').format(support_email=support.SUPPORT_EMAIL))
        st.link_button(_("Write an e-mail"), support.mailto_link(), icon=":material/mail:")
        st.caption(_("E-mails leave the tool: they go through your own mail provider."))
    with phone:
        st.markdown(_('Call **{phone_display}**').format(phone_display=support.phone_display()))
        st.link_button(_("Call now"), support.tel_link(), icon=":material/call:")


def _dpo_chat(db, storage) -> None:
    org_id, user = current_org(), current_user()
    if org_id is None:
        st.info(_("Create your organisation first; then you can write to your DPO here. Until "
                "then, use e-mail or phone."), icon=":material/info:")
        return
    org = storage.get_organisation(db, org_id)
    st.caption(_('Conversation of **{name}**. {storage_note}').format(name=org['name'], storage_note=support.STORAGE_NOTE))
    conversation(storage.list_support_messages(db, org_id), viewer_is_dpo=False)
    storage.mark_support_seen(db, org_id, by_dpo=False)
    message_form(db, storage, org_id, user, "dpo_chat", _("Your question"),
                 _("Describe your question in a few sentences."))


def conversation(messages: list, viewer_is_dpo: bool, height: int = 300) -> None:
    """The messages of one organisation, oldest at the top; a long one scrolls."""
    if not messages:
        st.caption(_("No messages yet."))
        return
    with st.container(height=height if len(messages) > 3 else "content", border=True):
        for message in messages:
            mine = bool(message["from_dpo"]) == viewer_is_dpo
            avatar = ":material/support_agent:" if message["from_dpo"] else ":material/person:"
            with st.chat_message("user" if mine else "assistant", avatar=avatar):
                st.caption(f"{support.sender_label(message, viewer_is_dpo)} · "
                           f"{message['created_at'][:16].replace('T', ' ')}")
                st.text(message["body"])


def message_form(db, storage, org_id: str, user: str, key: str, label: str,
                 placeholder: str, in_dialog: bool = True) -> bool:
    """Text box and Send button. Personal data that a question rarely needs (AVS number,
    IBAN...) stops the first Send with a warning; pressing Send again sends it as it is.
    Returns True once a message is stored."""
    round_key = f"{key}_round"  # a new text box after each message, so it starts empty
    number = st.session_state.setdefault(round_key, 0)
    text = st.text_area(_(label), key=f"{key}_text_{number}", placeholder=_(placeholder),
                        max_chars=support.MAX_LENGTH, height=120)
    if not st.button(_("Send"), type="primary", icon=":material/send:", key=f"{key}_send"):
        return False
    hints = support.personal_data_hints(text)
    confirmed = st.session_state.get(f"{key}_confirmed") == text
    if hints and not confirmed:
        st.session_state[f"{key}_confirmed"] = text
        st.warning(_("Your message seems to contain {items}. Remove it if the DPO does not need it. To send "
                   "the message as it is, press Send again.").format(
                       items=_(" and ").join(_(h) for h in hints)),
                   icon=":material/privacy_tip:")
        return False
    try:
        storage.add_support_message(db, org_id, user, text)
    except ValueError as error:
        st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        return False
    st.session_state[round_key] = number + 1
    st.session_state.pop(f"{key}_confirmed", None)
    st.toast(_("Message sent."), icon=":material/check_circle:")
    st.rerun(scope="fragment" if in_dialog else "app")  # a pop-up stays open
    return True


# --- Access notices and export log --------------------------------------------------------------

def access_banners(db, role: str) -> None:
    """One line under the top bar when something about access is unusual: Castrum support
    can see the organisation, the licence is suspended, or the person may only read."""
    org_id, user = current_org(), current_user()
    if not org_id or not access.enforced(db):
        return
    grant = access.active_grant(db, org_id)
    if grant:
        until = grant["ends_at"][:16].replace("T", " ")
        mode = access.SUPPORT_MODES[grant["mode"]].lower()
        st.warning(_('Castrum support has access to this organisation ({mode}) until {until}. Every action is logged.').format(mode=mode, until=until) + (_(" You are working through support access.")
                                                if access.via_support(db, org_id, user) else ""),
                   icon=":material/support_agent:")
    if access.licence(db, org_id) == "suspended":
        st.error(_("The licence of this organisation is suspended: you can read, not change."),
                 icon=":material/lock:")
    elif role == "viewer":
        st.info(_("You have read-only access to this organisation."), icon=":material/visibility:")


def log_export(what: str) -> None:
    """on_click of a download button: writes who downloaded what to the audit log."""
    import storage  # here, so ui.py keeps working without the database in small tests
    db = storage.connect()
    if access.enforced(db):
        org_id, user = current_org(), current_user()
        audit.record(db, f"export downloaded: {what}", user_id=user, org_id=org_id,
                     role=access.role(db, org_id, user) if org_id else None,
                     support=bool(org_id) and access.via_support(db, org_id, user))
    db.close()


# --- Visual building blocks: count tiles, progress ring, onboarding checklist ------------------
# Colours mean the same on every screen: red = urgent or required, orange = to do or to check,
# green = in order, blue = information, grey = not needed.
TONES = {"red": ("#fef2f2", "#b91c1c", "#fecaca"), "orange": ("#fff7ed", "#c2410c", "#fed7aa"),
         "green": ("#f0fdf4", "#15803d", "#bbf7d0"), "blue": ("#eff6ff", "#1d4ed8", "#bfdbfe"),
         "gray": ("#f9fafb", "#6b7280", "#e5e7eb")}


def stat_tiles(items: list) -> None:
    """One row of count tiles. items: (number, label, tone) with tone a key of TONES."""
    cells = []
    for number, label, tone in items:
        background, text, border = TONES.get(tone, TONES["gray"])
        cells.append(f'<div class="stat-tile" style="background:{background};border-color:'
                     f'{border}"><div class="stat-num" style="color:{text}">{int(number)}</div>'
                     f'<div class="stat-label">{html.escape(label)}</div></div>')
    st.markdown(f'<div class="stat-row">{"".join(cells)}</div>', unsafe_allow_html=True)


def ring(percent: int, caption: str) -> None:
    """Progress ring with the percentage in the middle and a caption under it."""
    percent = max(0, min(100, int(percent)))
    tone = "green" if percent >= 80 else ("orange" if percent >= 40 else "red")
    colour = TONES[tone][1]
    length = 2 * 3.1416 * 42
    st.markdown(
        _('<div class="ring"><svg viewBox="0 0 100 100" width="112" height="112" role="img" aria-label="{percent}% in order"><circle cx="50" cy="50" r="42" fill="none" stroke="#e5e7eb" stroke-width="10"/><circle cx="50" cy="50" r="42" fill="none" stroke="{colour}" stroke-width="10" stroke-linecap="round" stroke-dasharray="{value:.1f} {length:.1f}" transform="rotate(-90 50 50)"/><text x="50" y="49" text-anchor="middle" font-size="20" font-weight="700" fill="#111827">{percent}%</text><text x="50" y="64" text-anchor="middle" font-size="9" fill="#6b7280">in order</text></svg><div class="ring-caption">{escape}</div></div>').format(percent=percent, colour=colour, value=length * percent / 100, length=length, escape=html.escape(caption)),
        unsafe_allow_html=True)


def pill(label: str, tone: str = "gray") -> str:
    """HTML of a small status pill (tone: a key of TONES); put it in st.markdown with
    unsafe_allow_html. The label is escaped."""
    background, text, border = TONES.get(tone, TONES["gray"])
    return (f'<span class="pill" style="background:{background};color:{text};border-color:'
            f'{border}">{html.escape(str(label))}</span>')


def bar_tiles(items: list) -> None:
    """A grid of tiles, each with a title, a percentage bar and a short note.
    items: (title, percent, note, tone) with tone a key of TONES."""
    cells = []
    for title, percent, note, tone in items:
        percent = max(0, min(100, int(percent)))
        colour = TONES.get(tone, TONES["gray"])[1]
        cells.append(f'<div class="bar-tile"><div class="bar-title">{html.escape(title)}</div>'
                     f'<div class="bar-track"><div class="bar-fill" style="width:{percent}%;'
                     f'background:{colour}"></div></div><div class="bar-note">'
                     f'<b style="color:{colour}">{percent}%</b> · {html.escape(note)}</div></div>')
    st.markdown(f'<div class="bar-grid">{"".join(cells)}</div>', unsafe_allow_html=True)


def history_bars(points: list) -> None:
    """Small column chart of past scores, oldest first. points: (label, percent)."""
    cells = []
    for label, percent in points:
        percent = max(0, min(100, int(percent)))
        tone = "green" if percent >= 80 else ("orange" if percent >= 40 else "red")
        cells.append(f'<div class="hist-col"><div class="hist-val">{percent}%</div>'
                     f'<div class="hist-bar" style="height:{max(4, percent * 0.6):.0f}px;'
                     f'background:{TONES[tone][1]}"></div><div class="hist-label">'
                     f'{html.escape(label)}</div></div>')
    st.markdown(f'<div class="hist">{"".join(cells)}</div>', unsafe_allow_html=True)


def stepper(steps: list) -> None:
    """A row of numbered steps. steps: (label, state) with state "done", "current" or "todo"."""
    cells = []
    for number, (label, state) in enumerate(steps, start=1):
        mark = "✓" if state == "done" else str(number)
        cells.append(f'<div class="step step-{state}"><span class="step-dot">{mark}</span>'
                     f'<span class="step-label">{html.escape(label)}</span></div>')
    st.markdown(f'<div class="stepper">{"".join(cells)}</div>', unsafe_allow_html=True)


def onboarding_box(steps: list, progress_module, key: str) -> None:
    """The "Your first steps" checklist: progress bar, done steps muted, the current step with a
    primary link. Steps whose page the role cannot open are left out."""
    steps = [step for step in steps if can_open(step.page)]
    done, total = progress_module.onboarding_progress(steps)
    current = progress_module.current_step(steps)
    with st.container(border=True, key=key):
        st.markdown(_('<div class="casebar">Your first steps<span class="casebar-note">{done} of {total} steps done</span></div>').format(done=done, total=total), unsafe_allow_html=True)
        st.progress(done / total if total else 1.0)
        for number, step in enumerate(steps, start=1):
            mark, text, link = st.columns([0.5, 8, 2], vertical_alignment="center")
            if step.done:
                mark.markdown(":green[:material/check_circle:]")
                text.markdown(f":gray[{_(step.title)}]")
                continue
            mark.markdown(f"**{number}**" if step is current else f":gray[{number}]")
            title = _(step.title) + (" " + _(":gray-badge[Optional]") if step.optional else "")
            text.markdown(f"**{title}**" if step is current else title)
            if step is current and step.hint:
                text.caption(_(step.hint))
            link.page_link(step.page, label=_("Start") if step is current else _("Open"),
                           icon=":material/arrow_forward:")


def open_dpo_dialog(storage) -> None:
    """Open the "Ask your DPO" pop-up from a page button (same pop-up as the floating one)."""
    _dpo_dialog(storage)


def may_ask_dpo(db, storage) -> bool:
    """True when the signed-in person may write to the DPO from a page button: not DPO staff,
    and not a reporter or viewer (same rule as the floating button)."""
    user = current_user()
    if storage.is_dpo_staff(db, user):
        return False
    if not access.enforced(db):
        return True
    return access.role(db, current_org(), user) not in ("reporter", "viewer")


# --- Tables in the session's language ---------------------------------------------------------
# Tables are built with English column names and labels (the styling code compares them); these
# wrappers show the column names, and in read-only tables the texts, in the session's language.
# The data itself is not changed, so data_editor still returns the English column names.

def _columns(data) -> list:
    frame = getattr(data, "data", data)  # a pandas Styler keeps its DataFrame in .data
    if hasattr(frame, "columns"):
        return [str(column) for column in frame.columns]
    if isinstance(frame, list) and frame and isinstance(frame[0], dict):
        return [str(column) for column in frame[0]]
    return []


def _column_config(data, config) -> dict:
    merged = {}
    for column in _columns(data):
        merged[column] = st.column_config.Column(_(column))
    for column, entry in (config or {}).items():
        if isinstance(entry, dict):
            entry = dict(entry)
            entry.setdefault("label", _(column))
            if entry.get("label") is None:
                entry["label"] = _(column)
        merged[column] = entry
    return merged


def _display(value):
    return _(value) if isinstance(value, str) else value


def dataframe(data, **kwargs):
    """st.dataframe with translated column names and texts (display only)."""
    import pandas as pd
    kwargs["column_config"] = _column_config(data, kwargs.get("column_config"))
    if ui_lang.lang() != "en":
        if isinstance(data, list):
            data = pd.DataFrame(data)
        if isinstance(data, pd.DataFrame):
            data = data.style
        if hasattr(data, "format"):
            data = data.format(_display)
    return st.dataframe(data, **kwargs)


def data_editor(data, **kwargs):
    """st.data_editor with translated column names; the values stay as they are."""
    kwargs["column_config"] = _column_config(data, kwargs.get("column_config"))
    return st.data_editor(data, **kwargs)


# Dialog titles are translated when the dialog opens (this module is imported only once).
def _new_org_dialog(storage, legal_forms: dict) -> None:
    st.dialog(_("New organisation"))(_new_org_body)(storage, legal_forms)


def _delete_org_dialog(storage, org_id: str) -> None:
    st.dialog(_("Delete organisation"))(_delete_org_body)(storage, org_id)


def _dpo_dialog(storage) -> None:
    st.dialog(_("Ask your DPO"), width="medium")(_dpo_body)(storage)


# --- Clickable drawing (data flow map) ------------------------------------------------------------
# A small inline component (st.components.v2, no extra package): it shows an SVG drawn by our
# own code and sends back the data-node of the box that was clicked. Registered once, here.
_SVG_JS = """
export default function(component) {
    const { data, setTriggerValue, parentElement } = component;
    let holder = parentElement.querySelector('.svg-map');
    if (!holder) {
        holder = document.createElement('div');
        holder.className = 'svg-map';
        parentElement.appendChild(holder);
    }
    holder.innerHTML = data;
    holder.querySelectorAll('[data-node]').forEach((box) => {
        const send = () => setTriggerValue('clicked', box.getAttribute('data-node'));
        box.onclick = send;
        box.onkeydown = (event) => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); send(); }
        };
    });
}
"""
_SVG_CSS = """
.svg-map { overflow-x: auto; }
.svg-map svg { max-width: 100%; height: auto; display: block; }
.svg-map [data-node] { cursor: pointer; outline: none; }
.svg-map [data-node]:hover > rect:first-of-type, .svg-map [data-node]:focus > rect:first-of-type {
    filter: brightness(0.96); stroke-width: 2.5; }
"""
_svg_component = None


def clickable_svg(svg: str, key: str):
    """Show an SVG (built and escaped by our own code, never raw user HTML) and return the
    data-node of the box clicked in this run, or None."""
    global _svg_component
    if _svg_component is None:
        _svg_component = st.components.v2.component("castrum_svg_map", js=_SVG_JS, css=_SVG_CSS)
    result = _svg_component(data=svg, key=key, on_clicked_change=lambda: None)
    return getattr(result, "clicked", None)
