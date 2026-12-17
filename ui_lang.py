"""Language of the screens for the person using the tool (Streamlit side of i18n.py).

Screens import the short names:  from ui_lang import _, ngettext
The language lives in this browser session (st.session_state["lang"]). Before sign-in it comes
from the browser or the EN / FR switch; after sign-in from the person's account. The rules
(which languages exist, formats, legal references) are in i18n.py.
"""
import streamlit as st

import auth
import i18n

SWITCH_LABELS = {"en": "EN", "fr": "FR"}


def lang() -> str:
    """Language of the screens in this session: "en" or "fr"."""
    return i18n.normalise(st.session_state.get("lang"))


def _(text: str) -> str:
    """The screen text in the session's language (English when not translated)."""
    return i18n.gettext(text, lang())


def tr(value):
    """Catalogue data (rows, steps, questions, findings) in the session's language, for showing
    it: see i18n.translated. Never save the result: records keep their own language."""
    return i18n.translated(value, lang())


def err(error) -> str:
    """The message of an error raised by a backend module, in the session's language.
    Backend messages are marked N_() or built with i18n.fmt; other messages stay as they are."""
    if isinstance(error, str):
        return _(error)
    message = error.args[0] if error.args and isinstance(error.args[0], str) else str(error)
    return _(message)


def labels(mapping: dict):
    """A format_func for a choice list: the label of each key, in the session's language.
    The labels are marked N_() where the mapping is defined."""
    return lambda key: _(mapping.get(key, key))


def ngettext(singular: str, plural: str, count: int) -> str:
    """Singular or plural screen text for `count`, in the session's language."""
    return i18n.ngettext(singular, plural, count, lang())


def settle(db, user=None) -> None:
    """Run at the start of every page. Sets the session language once from the browser; after
    sign-in, takes the language stored on the account, or stores the session's language there
    if the account has none yet (first sign-in) or the person just used the switch."""
    if "lang" not in st.session_state:
        st.session_state["lang"] = i18n.from_browser(getattr(st.context, "locale", None))
    if user is None:
        return
    if st.session_state.get("lang_user") != user["id"]:  # first run after sign-in
        st.session_state["lang_user"] = user["id"]
        stored = user["language"] if "language" in user.keys() else None
        if stored in i18n.LANGUAGES and not st.session_state.get("lang_changed"):
            st.session_state["lang"] = stored
            return
        st.session_state["lang_changed"] = True
    if st.session_state.pop("lang_changed", False):
        auth.set_language(db, user["id"], lang())


def _apply(key: str) -> None:
    # A callback: no database here (it may run on another thread); settle() saves the choice.
    chosen = st.session_state.get(key)
    if chosen not in i18n.LANGUAGES:  # clicked the chosen one again: keep the language
        return
    st.session_state["lang"] = chosen
    st.session_state["lang_changed"] = True


def switch(key: str) -> None:
    """EN / FR switch. When a user is signed in, settle() saves the choice on the account."""
    st.session_state[key] = lang()  # always show the current language
    st.segmented_control(
        _("Language of the screens"), list(i18n.LANGUAGES), format_func=SWITCH_LABELS.get, key=key,
        label_visibility="collapsed", on_change=_apply, args=(key,))
