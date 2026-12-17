"""Sign-in screens: sign in, two-step code, first 2FA set-up, forgotten password, reset link
and invitation link. Screen only: every rule is in auth.py, storage.py and access.py."""
import streamlit as st

import access
import auth
import mailer
import ui_lang
from ui_lang import _

SESSION_KEYS = ("auth", "user", "auth_step", "auth_user", "auth_codes")


def _box(title: str):
    left, middle, right = st.columns([1, 1.3, 1])
    box = middle.container(border=True, key="auth_box")
    box.markdown(f'<div class="casebar">{title}</div>', unsafe_allow_html=True)
    with box.container(key="auth_lang", width="content"):  # EN / FR before sign-in
        ui_lang.switch("lang_login")
    return box


def gate(db, storage):
    """Run first on every page. Returns the signed-in user (a row of users); otherwise shows
    the right sign-in screen and stops the page."""
    params = st.query_params
    if "invite" in params:
        _invitation_screen(db, storage, params["invite"])
        st.stop()
    if "reset" in params:
        _reset_screen(db, params["reset"])
        st.stop()
    user = auth.session_user(db, st.session_state.get("auth"))
    if user is not None:
        st.session_state["user"] = user["id"]
        if st.session_state.get("auth_codes"):  # 2FA just turned on: show the codes once
            with _box(_("Recovery codes")):
                if recovery_codes_box():
                    st.session_state.pop("auth_step", None)
                    st.rerun()
            st.stop()
        if auth.must_set_up_2fa(db, user):  # e.g. the organisation now requires 2FA
            st.session_state["auth_user"] = user["id"]
            _setup_2fa_screen(db, signed_in=True)
            st.stop()
        return user
    had_session = "auth" in st.session_state
    for key in ("auth", "user"):
        st.session_state.pop(key, None)
    if not auth.accounts_exist(db):
        with _box("Castrum DPO"):
            st.markdown(_("No account exists yet. Create the platform administrator first, in "
                        "a terminal in the project folder:"))
            st.code("python -m tools.create_admin", language="bash")
            st.caption(_("Existing data from before sign-in: run python -m tools.migrate_users "
                       "instead."))
        st.stop()
    step = st.session_state.get("auth_step", "password")
    if step == "code":
        _code_screen(db)
    elif step == "setup":
        _setup_2fa_screen(db, signed_in=False)
    elif step == "codes":
        _recovery_codes_screen(db)
    elif step == "forgot":
        _forgot_screen(db)
    else:
        _password_screen(db, had_session)
    st.stop()


def _finish(db, user_id: str) -> None:
    st.session_state["auth"] = auth.start_session(db, user_id)
    st.session_state["user"] = user_id
    for key in ("auth_step", "auth_user", "auth_codes"):
        st.session_state.pop(key, None)
    st.rerun()


def _password_screen(db, had_session: bool) -> None:
    with _box(_("Sign in to Castrum DPO")):
        flash = st.session_state.pop("auth_flash", None)
        if flash:
            st.info(_(flash), icon=":material/info:")
        elif had_session:
            st.info(_("Your session has ended. Please sign in again."), icon=":material/schedule:")
        with st.form("signin", border=False):
            email = st.text_input(_("E-mail"), key="signin_email")
            password = st.text_input(_("Password"), type="password", key="signin_password")
            submitted = st.form_submit_button(_("Sign in"), type="primary", width="stretch")
        if submitted:
            try:
                user_id = auth.check_password_step(db, email, password)
            except auth.AuthError as error:
                st.error(ui_lang.err(error), icon=":material/error:")
            else:
                user = auth.get_user(db, user_id)
                if auth.needs_second_factor(db, user):
                    st.session_state.update(auth_step="code", auth_user=user_id)
                    st.rerun()
                elif auth.must_set_up_2fa(db, user):
                    st.session_state.update(auth_step="setup", auth_user=user_id)
                    st.rerun()
                else:
                    _finish(db, user_id)
        if st.button(_("Forgot your password?"), type="tertiary", key="signin_forgot"):
            st.session_state["auth_step"] = "forgot"
            st.rerun()


def _code_screen(db) -> None:
    with _box(_("Two-step verification")):
        st.markdown(_("Enter the 6-digit code from your authenticator app, or one of your "
                    "recovery codes."))
        with st.form("signin_code", border=False):
            code = st.text_input(_("Code"), key="signin_code_value", max_chars=20)
            submitted = st.form_submit_button(_("Continue"), type="primary", width="stretch")
        if submitted:
            user_id = st.session_state.get("auth_user")
            if user_id and auth.check_second_factor(db, user_id, code):
                _finish(db, user_id)
            else:
                st.error(_("The code is not correct."), icon=":material/error:")
        _back_button()


def _setup_2fa_screen(db, signed_in: bool) -> None:
    """2FA is required for this account (platform admin, Castrum DPO, or the organisation
    asks for it): set it up before going on."""
    user_id = st.session_state.get("auth_user")
    with _box(_("Set up two-step verification")):
        st.markdown(_("Your account needs two-step verification. Install an authenticator app "
                    "(for example on your phone), scan the code below, then enter the 6-digit "
                    "code it shows."))
        totp_panel(db, user_id, key="setup2fa", on_done="codes")
        if not signed_in:
            _back_button()


def totp_panel(db, user_id: str, key: str, on_done: str = None) -> None:
    """QR code + secret + confirmation field. Shared with the Account page."""
    if f"{key}_secret" not in st.session_state:
        st.session_state[f"{key}_secret"], st.session_state[f"{key}_uri"] = \
            auth.begin_totp(db, user_id)
    uri = st.session_state[f"{key}_uri"]
    try:
        import segno
        st.image(segno.make(uri, error="m").svg_data_uri(scale=5), width=200)
    except ImportError:  # the QR picture is a comfort only
        pass
    st.caption(_("Cannot scan? Enter this key in the app by hand:"))
    st.code(st.session_state[f"{key}_secret"], language=None)
    with st.form(f"{key}_form", border=False):
        code = st.text_input(_("6-digit code from the app"), max_chars=6, key=f"{key}_code")
        submitted = st.form_submit_button(_("Turn on"), type="primary")
    if submitted:
        try:
            codes = auth.confirm_totp(db, user_id, code)
        except auth.AuthError as error:
            st.error(ui_lang.err(error), icon=":material/error:")
            return
        for suffix in ("secret", "uri"):
            st.session_state.pop(f"{key}_{suffix}", None)
        st.session_state["auth_codes"] = codes
        if on_done:
            st.session_state["auth_step"] = on_done
        st.rerun()


def recovery_codes_box() -> bool:
    """Shows new recovery codes once. Returns True when the person has confirmed."""
    codes = st.session_state.get("auth_codes")
    if not codes:
        return True
    st.success(_("Two-step verification is on."), icon=":material/verified_user:")
    st.markdown(_("Keep these **recovery codes** in a safe place. Each works once, if you lose "
                "your phone. They are shown only now."))
    st.code("\n".join(codes), language=None)
    if st.button(_("I have saved them"), type="primary", key="codes_saved"):
        st.session_state.pop("auth_codes", None)
        return True
    return False


def _recovery_codes_screen(db) -> None:
    with _box(_("Recovery codes")):
        if recovery_codes_box():
            user_id = st.session_state.get("auth_user")
            if user_id:
                _finish(db, user_id)


def _forgot_screen(db) -> None:
    with _box(_("Forgot your password?")):
        st.markdown(_('Enter the e-mail of your account. If it exists, we send a link to choose a new password. The link works for {reset_minutes} minutes.').format(reset_minutes=auth.RESET_MINUTES))
        with st.form("forgot", border=False):
            email = st.text_input(_("E-mail"), key="forgot_email")
            submitted = st.form_submit_button(_("Send the link"), type="primary")
        if submitted:
            token = auth.request_reset(db, email)
            if token:
                url = mailer.reset_mail(email.strip().lower(), token, auth.RESET_MINUTES,
                                        ui_lang.lang())
                st.session_state["dev_link"] = url
            st.success(_("If an account exists for this e-mail, a link is on its way."),
                       icon=":material/mail:")
            _dev_link()
        _back_button()


def _dev_link() -> None:
    """Prototype only: mails stay in the outbox folder, so the link is shown for testing."""
    url = st.session_state.pop("dev_link", None)
    if url:
        st.caption(_('Test mode (no e-mail provider yet): the mail is in the outbox folder. [Open the link]({url})').format(url=url))


def _back_button() -> None:
    if st.button(_("Back to sign in"), type="tertiary", key="auth_back"):
        for key in ("auth_step", "auth_user", "auth_codes", "setup2fa_secret", "setup2fa_uri"):
            st.session_state.pop(key, None)
        st.rerun()


def _clear_link_and_go() -> None:
    st.query_params.clear()
    st.rerun()


def _reset_screen(db, token: str) -> None:
    with _box(_("Choose a new password")):
        st.caption(_('At least {min_password} characters. A few words you remember make a good password.').format(min_password=auth.MIN_PASSWORD))
        with st.form("reset", border=False):
            first = st.text_input(_("New password"), type="password", key="reset_new")
            second = st.text_input(_("Repeat the new password"), type="password", key="reset_again")
            submitted = st.form_submit_button(_("Save the password"), type="primary")
        if submitted:
            if first != second:
                st.error(_("The two passwords are not the same."), icon=":material/error:")
            else:
                try:
                    auth.reset_password(db, token, first)
                except auth.AuthError as error:
                    st.error(ui_lang.err(error), icon=":material/error:")
                else:
                    st.success(_("Password saved. Sign in with it now."),
                               icon=":material/check_circle:")
                    st.button(_("Go to sign in"), type="primary", key="reset_done",
                              on_click=st.query_params.clear)


def _invitation_screen(db, storage, token: str) -> None:
    invite = auth.invitation(db, token)
    with _box("Invitation"):
        if invite is None:
            st.error(_("This invitation has expired or was already used. Ask the person who "
                     "invited you for a new one."), icon=":material/error:")
            st.button(_("Go to sign in"), key="invite_none", on_click=st.query_params.clear)
            return
        org = storage.get_organisation(db, invite["org_id"]) if invite["org_id"] else None
        inviter = auth.display_name(db, invite["created_by"])
        st.markdown(_('**{inviter}** invites you to **{value}** as **{get}**.').format(inviter=inviter, value=org['name'] if org else 'Castrum DPO', get=access.ROLES.get(invite['role'], invite['role'])))
        st.caption(_(access.ROLE_HELP.get(invite["role"], "")))
        existing = auth.find_by_email(db, invite["email"])
        new_account = existing is None or existing["password_hash"] is None
        with st.form("invite", border=False):
            st.text_input(_("E-mail"), value=invite["email"], disabled=True)
            name = st.text_input(_("Your name"), key="invite_name") if existing is None else None
            if new_account:
                st.caption(_('Choose a password: at least {min_password} characters.').format(min_password=auth.MIN_PASSWORD))
                password = st.text_input(_("Password"), type="password", key="invite_pw")
                again = st.text_input(_("Repeat the password"), type="password", key="invite_pw2")
            else:
                st.caption(_("You already have an account: confirm with your password."))
                password = st.text_input(_("Your password"), type="password", key="invite_pw")
                again = password
            submitted = st.form_submit_button(_("Accept the invitation"), type="primary")
        if submitted:
            if password != again:
                st.error(_("The two passwords are not the same."), icon=":material/error:")
                return
            try:
                joined = storage.accept_invitation(db, token, name, password)
            except ValueError as error:
                st.error(ui_lang.err(error), icon=":material/error:")
                return
            st.session_state["org_next"] = joined["org_id"]
            st.success(_("Welcome! Sign in with your e-mail and password."),
                       icon=":material/check_circle:")
            st.button(_("Go to sign in"), type="primary", key="invite_done",
                      on_click=st.query_params.clear)


def sign_out(db) -> None:
    auth.end_session(db, st.session_state.get("auth"))
    for key in list(st.session_state):
        del st.session_state[key]
