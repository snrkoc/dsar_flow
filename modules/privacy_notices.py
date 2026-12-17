"""Castrum DPO, module Privacy notices: the privacy notice (FADP art. 19 to 21, GDPR art. 13
and 14) and the website cookie notice (LTC art. 45c, FADP).

The drafts are filled from the organisation's details, its RoPA activities and its data
processors, with fixed templates (notices.py). Missing information shows in the draft and in
"What is missing". A person edits the settings, reads the draft and approves a version; the
tool publishes nothing. The internal data protection policy is not here (module Documents).
Learning prototype, synthetic data only. The tool is in English; each notice can be written in
English or French (notice_texts.py), chosen per notice.
"""
import re
from datetime import date

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import notice_texts as nx
import notices as nt
import processors as pr
import registre_check as rc
import security as sec
import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_

db = storage.connect()

# "[To complete: ...]" or "[À compléter : ...]", as escaped by plain()
TODO = re.compile(r"\\\[(To complete|À compléter) ?\\: (.*?)\\\]")


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def marked(text) -> str:
    """Plain text, with the "[To complete: ...]" placeholders highlighted."""
    def highlight(m):
        colon = " :" if m.group(1) == "À compléter" else ":"  # French spacing
        return f":orange-background[**{m.group(1)}{colon}** {m.group(2)}]"
    return TODO.sub(highlight, plain(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """Expander styled as a card. A link in a table can open it: the key then gets a new
    number, so the card shows open and keeps its state afterwards."""
    opened = st.session_state.setdefault("nt_opened", {})
    if st.session_state.get("nt_focus") == key:
        opened[key] = opened.get(key, 0) + 1
        expanded = True
    label = f"**{plain(_(title))}**" + (f" :gray[{plain(_(note))}]" if note else "")
    suffix = f"_{opened[key]}" if key in opened else ""
    return st.expander(label, expanded=expanded, key=f"reg_card_nt_{key}{suffix}")


def scroll_to_focus() -> None:
    """Scroll the page to the card a link opened (once)."""
    key = st.session_state.pop("nt_focus", None)
    if not key:
        return
    number = st.session_state.get("nt_opened", {}).get(key)
    css = f"st-key-reg_card_nt_{key}" + (f"_{number}" if number else "")
    components.html(f"""<script>
      const find = () => window.parent.document.querySelector(".{css}");
      let tries = 0;
      const go = () => {{ const el = find();
        if (el) {{ el.scrollIntoView({{behavior: "smooth", block: "start"}}); }}
        else if (tries++ < 20) {{ setTimeout(go, 100); }} }};
      go();
    </script>""", height=0)


def flash(area: str, text: str) -> None:
    st.session_state["nt_flash"] = {"area": area, "text": text}


FLASH = st.session_state.pop("nt_flash", None)
if FLASH:
    st.toast(_(FLASH["text"]), icon=":material/check_circle:")


def show_flash(area: str) -> None:
    if FLASH and FLASH["area"] == area:
        st.success(_(FLASH["text"]), icon=":material/check_circle:")


def date_value(text: str):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def show_draft(notice: dict) -> None:
    st.markdown(f"#### {plain(notice['title'])}")
    for section in notice["sections"]:
        if section["title"]:
            st.markdown(f"##### {plain(section['title'])}")
        for kind, content in section["blocks"]:
            if kind == "ul":
                st.markdown("\n".join(f"- {marked(item)}" for item in content))
            elif kind == "h3":
                st.markdown(f"**{plain(content)}**")
            else:
                st.markdown(_(marked(content)))


def save(kind: str, settings: dict, area: str, log_note: str = "") -> None:
    try:
        changed = storage.save_notice_settings(db, org_id, kind, actor, settings, log_note)
        flash(area, _("Settings saved. The draft below is updated.") if changed
              else _("Nothing changed, so nothing was saved."))
        st.rerun()
    except ValueError as error:
        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def set_language(kind: str, org_id: str, actor: str, org: dict) -> None:
    """The notice language changes at once (callback: own connection, it runs before the
    page)."""
    conn = storage.connect()
    stored = storage.get_notice_settings(conn, org_id, kind)
    settings = (nt.settings_with_defaults(kind, stored) if kind == nt.PRIVACY
                else nt.cookie_settings_for(org, stored))
    settings["language"] = st.session_state[wkey(f"nt_lang_{kind}")]
    storage.save_notice_settings(conn, org_id, kind, actor, settings)


def save_edits(kind: str, settings: dict, edited: dict, message: str) -> None:
    try:
        storage.save_notice_settings(db, org_id, kind, actor, {**settings, "edited": edited},
                                     "text edited by hand" if edited.get("body")
                                     else "back to the generated text")
        st.session_state[f"nt_edit_n_{kind}"] = st.session_state.get(f"nt_edit_n_{kind}", 0) + 1
        flash(f"draft_{kind}", message)
        st.rerun()
    except ValueError as error:
        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def edit_area(kind: str, generated: dict, notice: dict, settings: dict) -> None:
    """The draft text, edited by hand. Kept in the settings with the generated text it started
    from, so the page can tell when the data changed afterwards."""
    generated_body = nt.to_markdown(generated)
    st.caption(_("Change the text as you like. Keep the marks: # title, ## section, "
               "### subtitle, - list item. Your text is used for the preview, the downloads "
               "and the approval. If your RoPA or the settings change later, the page tells you."))
    text = st.text_area(_("Text of the notice"), nt.to_markdown(notice), height=620,
                        key=wkey(f"nt_text_{kind}_{st.session_state.get(f'nt_edit_n_{kind}', 0)}"),
                        label_visibility="collapsed")
    save_col, reset_col = st.columns(2)
    if save_col.button(_("Save my text"), type="primary", icon=":material/save:",
                       key=wkey(f"nt_save_text_{kind}"), width="stretch"):
        if text.strip() == generated_body.strip():
            save_edits(kind, settings, {}, _("Same as the generated text: no edits kept."))
        else:
            save_edits(kind, settings, {"body": text, "base": generated_body, "by": actor},
                       _("Your text is saved. It is used for the preview, the downloads and the "
                       "approval."))
    if settings.get("edited") and reset_col.button(
            _("Back to the generated text"), icon=":material/restart_alt:",
            key=wkey(f"nt_reset_text_{kind}"), width="stretch",
            help=_("Drops your edits. The approved versions stay in the history.")):
        save_edits(kind, settings, {}, _("Your edits are dropped. The draft is generated again "
                   "from your data."))


def draft_panel(kind: str, generated: dict, settings: dict) -> None:
    """Right column: the draft with its toolbar (status, language, edit, downloads,
    approval)."""
    notice, state = nt.with_edits(generated, settings)
    versions = storage.list_notice_versions(db, org_id, kind)
    body = nt.to_markdown(notice)
    with st.container(border=True, key=f"nt_draftbox_{kind}"):
        st.markdown(_('<div class="nt-bar">Draft<span class="nt-bar-note">check and adapt '
                    'before you publish it</span></div>'), unsafe_allow_html=True)
        status, language = st.columns([1, 1], vertical_alignment="center")
        latest = versions[0] if versions else None
        if latest and latest["body"] == body:
            status.markdown(_(':green-badge[:material/verified: Approved, v{version}]').format(version=latest['version']),
                            help=_('Same text as version {version}, approved by {approved_by} on {value}.').format(version=latest['version'], approved_by=latest['approved_by'], value=latest['approved_at'][:10]))
        elif latest:
            status.markdown(_(':orange-badge[Changed since v{version}]').format(version=latest['version']),
                            help=_("The draft differs from the last approved version. Review it "
                                 "and approve a new version."))
        else:
            status.markdown(_(":gray-badge[Not approved yet]"))
        languages = list(nx.LANGUAGES)
        language.selectbox(
            _("Language of the notice"), languages,
            index=languages.index(nt.notice_language(settings, org)),
            format_func=lambda code: _("Notice in {language}").format(language=_(nx.LANGUAGES[code])),
            key=wkey(f"nt_lang_{kind}"), on_change=set_language, label_visibility="collapsed",
            args=(kind, org_id, actor, org),
            help=_("The screens keep the language you chose. The fixed wording and the choice lists "
                 "of the notice are written in the notice language. Texts you typed are used as "
                 "typed: give their wording under Texts in the notice language."))
        slug = re.sub(r"[^a-z0-9]+", "-", f"{kind}-notice-{org['name']}".lower()).strip("-")
        download, approve = st.columns(2)
        with download.popover(_("Download"), icon=":material/download:", width="stretch"):
            st.download_button(_("Markdown"), body, f"{slug}.md", "text/markdown",
                               icon=":material/description:", key=wkey(f"nt_md_{kind}"),
                               on_click=ui.log_export, args=(f"{kind} notice Markdown",))
            st.download_button(_("HTML (for the website)"), nt.to_html(notice), f"{slug}.html",
                               "text/html", icon=":material/code:", key=wkey(f"nt_html_{kind}"),
                               on_click=ui.log_export, args=(f"{kind} notice HTML",))
            st.download_button(_("PDF"), nt.to_pdf(notice), f"{slug}.pdf", "application/pdf",
                               icon=":material/picture_as_pdf:", key=wkey(f"nt_pdf_{kind}"),
                               on_click=ui.log_export, args=(f"{kind} notice PDF",))
        with approve.popover(_("Approve"), icon=":material/verified:", type="primary",
                             width="stretch"):
            st.markdown(_("You confirm that you have read this draft and that it matches what "
                        "your organisation does. The text is kept as a numbered version; "
                        "earlier versions stay in the history."))
            if nt.TODO_PATTERN.search(body):
                st.warning(_("The draft still has parts to complete."), icon=":material/warning:")
            note = st.text_input(_("Note (optional)"), key=wkey(f"nt_note_{kind}"),
                                 placeholder=_("e.g. published on the website on ..."))
            if st.button(_("Approve this version"), type="primary",
                         key=wkey(f"nt_approve_{kind}")):
                try:
                    number = storage.approve_notice(db, org_id, kind, actor, body, note,
                                                    settings["effective_date"])
                    flash(f"draft_{kind}", _('Version {number} approved. Publish it yourself, for example on your website.').format(number=number))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        changed = nt.changed_since(latest["approved_at"], activities, processors) \
            if latest and kind == nt.PRIVACY and latest["body"] != body else []
        if changed:
            st.warning(_("Changed in the RoPA or in Processors and transfers since the last "
                       "approved version: ") + plain(", ".join(changed)),
                       icon=":material/sync_problem:")
        if state != "generated":
            st.caption(_(":material/edit_note: This text was edited by hand."))
        if state == "outdated":
            st.warning(_("Your RoPA, your data processors or the notice settings changed after "
                       "the text was edited by hand. Your text does not show these changes."),
                       icon=":material/sync_problem:")
            keep, regenerate = st.columns(2)
            if keep.button(_("Keep my text"), key=wkey(f"nt_keep_text_{kind}"), width="stretch",
                           help=_("You checked your text: hide this warning.")):
                save_edits(kind, settings, {**settings["edited"],
                                            "base": nt.to_markdown(generated)},
                           _("Your text is kept."))
            if regenerate.button(_("Use the new generated text"), key=wkey(f"nt_regen_{kind}"),
                                 width="stretch", help=_("Drops your edits.")):
                save_edits(kind, settings, {}, _("The draft is generated again from your data. "
                           "Your edits are dropped."))
        show_flash(f"draft_{kind}")
        editing = st.toggle(_("Edit the text"), key=wkey(
            f"nt_edit_{kind}_{st.session_state.get(f'nt_edit_n_{kind}', 0)}"))
        if editing:
            edit_area(kind, generated, notice, settings)
        else:
            with st.container(height=780, border=False):
                show_draft(notice)


STEP_STYLE = """<style>
[class*="st-key-nt_progress_"] {background:#f8faff; border:1px solid #dbe4ff; border-radius:10px;
    padding:.8rem 1rem .9rem; margin-bottom:.6rem;}
[class*="st-key-nt_progress_"] [data-testid="stProgress"] p {color:#1e3a8a;}
[class*="st-key-nt_step_"] {border-radius:8px; padding:.5rem .75rem; border:1px solid; gap:.1rem;
    height:100%;}
[class*="st-key-nt_step_done"] {background:#ecfdf5; border-color:#a7f3d0;}
[class*="st-key-nt_step_done"] p, [class*="st-key-nt_step_done"] span {color:#047857 !important;}
[class*="st-key-nt_step_current"] {background:#eff6ff; border-color:#93c5fd;}
[class*="st-key-nt_step_current"] p, [class*="st-key-nt_step_current"] span {color:#1d4ed8 !important;}
[class*="st-key-nt_step_todo"] {background:#fff; border-color:#e5e7eb;}
[class*="st-key-nt_step_todo"] p, [class*="st-key-nt_step_todo"] span {color:#9ca3af !important;}
[class*="st-key-nt_step_"] [data-testid="stCaptionContainer"] p {font-size:.8rem; opacity:.85;}
</style>"""


def progress_steps(kind: str, rows: list, generated: dict, settings: dict) -> None:
    """Progress bar and the three steps: complete, read, approve and publish."""
    notice = nt.with_edits(generated, settings)[0]
    answered = sum(r["status"] == "answered" for r in rows)
    versions = storage.list_notice_versions(db, org_id, kind)
    approved = bool(versions) and versions[0]["body"] == nt.to_markdown(notice)
    complete = answered == len(rows)
    st.markdown(_(STEP_STYLE), unsafe_allow_html=True)
    with st.container(key=f"nt_progress_{kind}"):
        st.progress(answered / len(rows),
                    text=_('**Ready: {answered} of {rows} questions answered**').format(answered=answered, rows=len(rows)))
        steps = [(_("1. Complete what is missing"), _("the list on the left, or the pop-ups"),
                  "done" if complete else "current"),
                 (_("2. Read the draft"), _("on the right, in the language of the notice"),
                  "done" if approved else "current" if complete else "todo"),
                 (_("3. Approve and publish"), _("button Approve, then publish it yourself"),
                  "done" if approved else "todo")]
        icons = {"done": ":material/check_circle:", "current": ":material/arrow_circle_right:",
                 "todo": ":material/radio_button_unchecked:"}
        for number, (column, (label, hint, state)) in enumerate(zip(st.columns(3), steps)):
            with column.container(key=f"nt_step_{state}_{kind}_{number}"):
                st.markdown(f"{icons[state]} **{label}**")
                st.caption(_(hint))


def texts_card(kind: str, notice: dict, settings: dict) -> None:
    """Texts typed in another language than the notice: the person gives the wording for the
    notice. Kept with the notice settings, per language; the RoPA is not changed."""
    lang = notice["lang"]
    stored = nt.overrides_for(settings, lang)
    flagged = notice["foreign_texts"]
    with card(f"texts_{kind}", _("Texts in the notice language"),
              _("{count} to check").format(count=len(flagged)) if flagged else nx.LANGUAGES[lang],
              expanded=bool(flagged)):
        st.caption(_('The notice is in {value}. Texts typed in the RoPA, in Processors and transfers or on this page are used as typed. Write here how each one should read in the notice; the RoPA keeps its own text. The tool flags texts that seem to be in another language; it does not translate.').format(value=_(nx.LANGUAGES[lang])))
        show_all = st.toggle(_("Show all typed texts, not only the flagged ones"),
                             key=wkey(f"nt_all_texts_{kind}"))
        originals = list(dict.fromkeys(
            (notice["free_texts"] if show_all else flagged) + list(stored)))
        if not originals:
            st.markdown(_(":green-badge[In order] No typed text seems to be in another language."))
            return
        rows = pd.DataFrame([{N_("Text as typed"): o, N_("Text in the notice"): stored.get(o, "")}
                             for o in originals],
                            columns=[N_("Text as typed"), N_("Text in the notice")])
        with st.form(wkey(f"nt_texts_form_{kind}"), border=False):
            edited = ui.data_editor(
                rows, hide_index=True, width="stretch", key=wkey(f"nt_texts_{kind}"),
                disabled=["Text as typed"], num_rows="fixed")
            submitted = st.form_submit_button(_("Save texts"), type="primary",
                                              icon=":material/save:")
        show_flash(f"texts_{kind}")
        if submitted:
            pairs = [{"original": str(row["Text as typed"]).strip(),
                      "text": "" if row["Text in the notice"] is None
                      else str(row["Text in the notice"]).strip()}
                     for row in edited.to_dict("records")]
            # Keep the wording of texts not shown now (e.g. when only flagged texts are shown).
            kept = [{"original": o, "text": t} for o, t in stored.items() if o not in originals]
            overrides = dict(settings.get("text_overrides") or {})
            overrides[lang] = kept + [p for p in pairs if p["original"] and p["text"]]
            save(kind, {**settings, "text_overrides": overrides}, f"texts_{kind}")


ROW_STYLE = """<style>
[class*="st-key-nt_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-nt_row"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {gap:.1rem;}
[class*="st-key-nt_head_"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-nt_head_"] p {font-weight:600; color:#475569; font-size:.88rem;}
[class*="st-key-nt_row"] [data-testid="stButton"] button {min-height:0; padding:0;
    justify-content:flex-start; text-align:left; color:#1d4ed8;}
[class*="st-key-nt_row"] [data-testid="stButton"] button p,
[class*="st-key-nt_sub"] [data-testid="stButton"] button p {font-size:.88rem; white-space:normal;
    overflow:visible; text-overflow:clip;}
[class*="st-key-nt_rowm_"] [data-testid="stButton"] button {color:#9ca3af;}
.nt-bar {background:#e0e7ff; color:#1e3a8a; font-weight:600; font-size:1.02rem;
    padding:.55rem 1rem; margin:-1rem -1rem .4rem; border-bottom:1px solid #c7d2fe;
    border-radius:10px 10px 0 0;}
.nt-bar-note {font-weight:400; font-size:.85rem; color:#4f5fa8; margin-left:.5rem;}
[class*="st-key-nt_draftbox_"] {overflow:hidden;}
[class*="st-key-nt_listbox_"] details {border-color:#c7d2fe;}
[class*="st-key-nt_listbox_"] summary {background:#e0e7ff; border-radius:8px 8px 0 0;}
[class*="st-key-nt_listbox_"] summary p, [class*="st-key-nt_listbox_"] summary span
    {color:#1e3a8a; font-size:1.02rem;}
[class*="st-key-nt_listbox_"] details:not([open]) summary {border-radius:8px;}
[class*="st-key-nt_sub"] {padding:.15rem 0 .35rem 1.4rem; border-bottom:1px dashed #eef2f7;}
[class*="st-key-nt_sub"] [data-testid="stMarkdownContainer"] p {font-size:.9rem;}
[class*="st-key-nt_sub"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {gap:.1rem;}
[class*="st-key-nt_sub"] [data-testid="stButton"] button {min-height:0; padding:0;
    justify-content:flex-start; text-align:left; color:#1d4ed8;}
[class*="st-key-nt_subm_"] p {color:#9ca3af;}
</style>"""
WIDTHS = [5.4, 1.5, 0.45]  # question, status, pencil


def open_where(where: str, kind: str) -> None:
    """Go to the place where a point is answered: another page, a tab or a card of this page.
    Another page keeps the session (st.switch_page), so the organisation stays selected."""
    if where == nt.WHERE_ROPA_ORG:
        st.session_state["reg_open_org"] = True
        st.switch_page("modules/ropa.py")
    elif where == nt.WHERE_ROPA:
        st.session_state["reg_from_link"] = True
        st.switch_page("modules/ropa.py")
    elif where == nt.WHERE_PROCESSORS:
        st.switch_page("modules/processors.py")
    elif where == nt.WHERE_SECURITY:
        st.switch_page("modules/security.py")
    elif where == "Tab Cookie notice":
        st.session_state["nt_tab"] = nt.COOKIES
    else:
        st.session_state["nt_focus"] = {nt.WHERE_HERE: f"settings_{kind}",
                                        nt.WHERE_TEXTS: f"texts_{kind}",
                                        nt.WHERE_ADD: "add_activity"}.get(where, "")
        st.session_state["nt_tab"] = kind
    st.rerun()


FULL_PAGES = (nt.WHERE_ROPA_ORG, nt.WHERE_ROPA, nt.WHERE_PROCESSORS, nt.WHERE_SECURITY)


@st.dialog(_("Fill in what is missing"), width="large")
def fix_dialog(title: str, fixes: list, where: str, kind: str) -> None:
    """Only the fields one point needs. Saved where the data lives (organisation, RoPA,
    data processors, notice settings), so nothing is typed twice and the page stays open."""
    global db
    db = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    st.markdown(f"**{plain(_(title))}**")
    by_id = {a["id"]: a for a in activities}
    processor_by_id = {p["id"]: p for p in processors}
    changes = []  # (description, function to save)
    with st.form(wkey("nt_fix_form"), border=False):
        for number, item in enumerate(fixes):
            changes.append(fix_fields(item, number, by_id, processor_by_id))
        saved = st.form_submit_button(_("Save"), type="primary", icon=":material/save:")
    if where in FULL_PAGES and st.button(_('Open {where} instead').format(where=where), type="tertiary",
                                          icon=":material/open_in_new:",
                                          key=wkey("nt_fix_full")):
        open_where(where, kind)
    if saved:
        try:
            done = [save_change() for save_change in changes if save_change]
            flash("fix", _("Saved. The notice and the tables are updated.") if any(done)
                  else _("Nothing changed, so nothing was saved."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


CONSENT_LABELS = {
    "consent_where": (_("Where are the consents kept?"),
                      _("e.g. in the newsletter tool, the cookie banner tool, signed forms")),
    "consent_withdraw": (_("How can people withdraw their consent?"),
                         _("e.g. link in every newsletter, e-mail to info@...")),
    "consent_proof": (_("How can you show that a person consented?"),
                      _("e.g. the tool keeps date and time of each sign-up"))}


def fix_fields(item: dict, number: int, by_id: dict, processor_by_id: dict):
    """Widgets for one fix; returns a function that saves them (True if something changed)."""
    key = lambda name: wkey(f"nt_fix_{number}_{name}")  # noqa: E731
    fields, record_id = item["fields"], item["id"]
    if item["type"] == "org":
        values = {}
        labels = {"address": N_("Street and number"), "postcode": N_("Postcode"), "town": N_("Town"),
                  "contact_email": N_("E-mail"), "contact_phone": N_("Phone")}
        if "gdpr_applies" in fields:
            options = list(nt.ANSWERS)
            values["gdpr_applies"] = st.radio(
                _("Does the GDPR apply (people in the EU, offers to them, monitoring)?"), options,
                index=options.index(org.get("gdpr_applies") or rc.UNSURE), horizontal=True,
                format_func=ui_lang.labels(nt.ANSWERS), key=key("gdpr"))
        columns = st.columns(len([f for f in fields if f in labels]) or 1)
        for column, field in zip(columns, [f for f in fields if f in labels]):
            values[field] = column.text_input(_(labels[field]), org.get(field) or "",
                                              key=key(field))

        def save_org():
            before = dict(storage.get_organisation(db, org_id))
            storage.update_organisation(db, org_id, actor,
                                        **{k: v.strip() for k, v in values.items()})
            return dict(storage.get_organisation(db, org_id)) != before
        return save_org

    if item["type"] == "activity_add":
        st.caption(_("Saved in the RoPA as a draft entry, where you can complete it later."))
        left, right = st.columns(2)
        name = left.text_input(_("Activity"), placeholder=_("e.g. Member management"), key=key("name"))
        purpose = right.text_input(_("Purpose (why you use the data)"), key=key("purpose"),
                                   placeholder=_("e.g. manage memberships and fees"))
        subjects = left.multiselect(_("People concerned"), rc.subject_order(org["legal_form"]),
                                    format_func=ui_lang.labels(rc.DATA_SUBJECTS), key=key("subjects"))
        categories = right.multiselect(_("Data"), list(rc.DATA_CATEGORIES),
                                       format_func=ui_lang.labels(rc.DATA_CATEGORIES), key=key("cats"))
        retention = st.text_input(_("How long you keep it"), key=key("retention"),
                                  placeholder=_("e.g. membership, then 2 years"))

        def save_new():
            storage.add_activity(db, org_id, actor, name.strip(), purpose.strip(),
                                 data_subjects=subjects, data_categories=[
                                     {"category": c, "description": "",
                                      "retention": retention.strip()} for c in categories])
            return True
        return save_new

    if item["type"] == "activity":
        activity = by_id.get(record_id)
        if not activity:
            return None
        st.markdown(f"{plain(activity['ref'])} · **{plain(activity['name'])}**")
        rows = [dict(r) for r in activity.get("data_categories", [])]
        update = {}
        if "data_categories" in fields or ("retention" in fields and not rows):
            chosen = st.multiselect(_("Data"), list(rc.DATA_CATEGORIES),
                                    default=[r["category"] for r in rows
                                             if r.get("category") in rc.DATA_CATEGORIES],
                                    format_func=ui_lang.labels(rc.DATA_CATEGORIES), key=key("cats"))
            update["categories"] = chosen
        if "retention" in fields:
            update["retention"] = st.text_input(
                _("How long you keep the data"), key=key("retention"),
                placeholder=_("e.g. membership, then 2 years"),
                help=_("Used for every data category of this activity that has no period yet."))
        if "security" in fields:
            update["security"] = st.multiselect(
                _("Security measures"), list(rc.SECURITY_MEASURES),
                default=activity.get("security", []), format_func=ui_lang.labels(rc.SECURITY_MEASURES),
                key=key("security"))
        consent_fields = [f for f in rc.CONSENT_FIELDS if f in fields]
        if consent_fields:
            st.caption(_("This activity is based on consent. Say where the consents are recorded "
                       "(e.g. newsletter tool, cookie banner tool, signed forms in a folder), not "
                       "who consented: the tool keeps no list of people."))
            for field in consent_fields:
                update[field] = st.text_input(_(CONSENT_LABELS[field][0]), key=key(field),
                                              value=activity.get(field) or "",
                                              placeholder=_(CONSENT_LABELS[field][1]))

        def save_activity():
            new_rows = rows
            if "categories" in update:
                known = {r.get("category"): r for r in rows}
                new_rows = [known.get(c, {"category": c, "description": "", "retention": ""})
                            for c in update["categories"]]
            if (update.get("retention") or "").strip() and not new_rows:
                raise ValueError(_("choose the data this period applies to"))
            if (update.get("retention") or "").strip():
                new_rows = [dict(r, retention=r.get("retention") or update["retention"].strip())
                            for r in new_rows]
            fields_to_save = {"data_categories": new_rows}
            if "security" in update:
                fields_to_save["security"] = update["security"]
            for field in consent_fields:
                fields_to_save[field] = update[field].strip()
            if consent_fields:
                fields_to_save["consent"] = "yes"
            before = storage.get_activity(db, org_id, activity["id"])
            storage.update_activity(db, org_id, activity["id"], actor, **fields_to_save)
            return storage.get_activity(db, org_id, activity["id"]) != before
        return save_activity

    if item["type"] == "setting":
        settings = dict(privacy_settings)
        values = {}
        if "legal_basis" in fields:
            activity = by_id.get(record_id)
            if not activity:
                return None
            current = settings["legal_bases"].get(str(record_id)) or {}
            options = [""] + list(nt.LEGAL_BASES)
            left, right = st.columns(2)
            values["basis"] = left.selectbox(
                _('Legal basis (GDPR) of {ref} · {name}').format(ref=activity['ref'], name=activity['name']), options,
                index=options.index(current.get("basis", "")) if current.get("basis", "")
                in options else 0, format_func=lambda k: _(nt.LEGAL_BASES.get(k, _("Choose"))),
                key=key("basis"))
            values["interest"] = right.text_input(
                _("Legitimate interest (only for let. f)"), current.get("interest", ""),
                key=key("interest"), placeholder=_("e.g. improve our services"))
        answers = list(nt.ANSWERS)
        if "other_sources" in fields:
            values["other_sources"] = st.radio(
                _("Do you also receive data about people from others (a partner, an authority, "
                "a public source)?"), answers, index=answers.index(settings["other_sources"]),
                horizontal=True, format_func=ui_lang.labels(nt.ANSWERS), key=key("sources"))
            values["sources_text"] = st.text_input(
                _("If yes, which sources"), settings["sources_text"], key=key("sources_text"),
                placeholder=_("e.g. the social services of the commune"))
        if "automated" in fields:
            values["automated"] = st.radio(
                _("Is any decision about a person taken solely by a computer, without a person "
                "checking it?"), answers, index=answers.index(settings["automated"]),
                horizontal=True, format_func=ui_lang.labels(nt.ANSWERS), key=key("automated"))
            values["automated_text"] = st.text_input(
                _("If yes, which decisions and how they work"), settings["automated_text"],
                key=key("automated_text"))
        if "contact" in fields:
            values["contact"] = st.text_input(
                _("Contact for data protection requests"), settings["contact"],
                placeholder=_("e-mail or postal address"), key=key("contact"))
        if "audience" in fields:
            values["audience"] = st.text_input(
                _("Who is this notice for?"), settings["audience"], key=key("audience"),
                placeholder=_("e.g. members, donors, volunteers and visitors of our website"))

        def save_setting():
            fresh = nt.settings_with_defaults(
                nt.PRIVACY, storage.get_notice_settings(db, org_id, nt.PRIVACY))
            for field, value in values.items():
                if field in ("basis", "interest"):
                    continue
                fresh[field] = value.strip() if isinstance(value, str) else value
            if "basis" in values:
                bases = dict(fresh["legal_bases"])
                if values["basis"]:
                    bases[str(record_id)] = {"basis": values["basis"],
                                             "interest": values["interest"].strip()}
                else:
                    bases.pop(str(record_id), None)
                fresh["legal_bases"] = bases
            return storage.save_notice_settings(db, org_id, nt.PRIVACY, actor, fresh)
        return save_setting

    if item["type"] == "processor":
        processor = processor_by_id.get(record_id)
        if not processor:
            return None
        st.markdown(f"{plain(processor['ref'])} · **{plain(processor['name'])}**")
        values = {}
        if "hosting_country" in fields:
            values["hosting_country"] = st.selectbox(
                _("Country where the data is stored"), pr.COUNTRIES, index=None,
                accept_new_options=True, placeholder=_("Choose or type a country"),
                key=key("country"), format_func=_)
        if "safeguard" in fields:
            options = [""] + list(rc.SAFEGUARDS)
            values["safeguard"] = st.selectbox(
                _("Safeguard for countries without adequate protection"), options,
                index=options.index(processor.get("safeguard") or ""),
                format_func=lambda k: _(rc.SAFEGUARDS.get(k, _("Not known yet"))),
                key=key("safeguard"),
                help=_("FADP art. 16 para. 2 and art. 17."))

        def save_processor():
            clean = {k: v for k, v in values.items() if v is not None}
            return storage.update_processor(db, org_id, processor["id"], actor, **clean)
        return save_processor

    if item["type"] == "processor_add":
        st.caption(_("A short entry in Processors and transfers. Add the contract and the other "
                   "details there later."))
        left, right = st.columns(2)
        name = left.text_input(_("Name of the provider"), key=key("name"),
                               placeholder=_("e.g. Infomaniak, Microsoft 365"))
        service = right.selectbox(_("Service"), list(pr.SERVICE_TYPES),
                                  format_func=ui_lang.labels(pr.SERVICE_TYPES), key=key("service"))
        country = left.selectbox(_("Country where the data is stored"), pr.COUNTRIES, index=0,
                                 accept_new_options=True, key=key("country"), format_func=_)
        names = {a["id"]: f"{a['ref']} · {a['name']}" for a in nt.included_activities(activities)}
        linked = right.multiselect(_("Used for"), list(names), format_func=ui_lang.labels(names),
                                   key=key("activities"))

        def save_new_processor():
            storage.add_processor(db, org_id, actor, name.strip(), service_type=service,
                                  hosting_country=country or "", activity_ids=linked)
            return True
        return save_new_processor

    if item["type"] == "processor_link":
        activity = by_id.get(record_id)
        if not activity:
            return None
        names = {p["id"]: f"{p['ref']} · {p['name']}" for p in processors}
        if not names:
            st.caption(_("No data processor in the list yet: add one in Processors and transfers."))
            return None
        chosen = st.multiselect(_('Data processors used for {ref} · {name}').format(ref=activity['ref'], name=activity['name']), list(names), format_func=ui_lang.labels(names),
                                key=key("link"))

        def save_link():
            changed = False
            for processor_id in chosen:
                ids = list(processor_by_id[processor_id].get("activity_ids") or [])
                if record_id not in ids:
                    changed |= storage.update_processor(db, org_id, processor_id, actor,
                                                        activity_ids=ids + [record_id])
            return changed
        return save_link
    return None


FINDING_BADGES = {nt.ACTION: _(":red-badge[Action needed]"), nt.CHECK: _(":orange-badge[To check]"),
                  nt.INFO: _(":gray-badge[Note]")}


def where_link(column, where: str, fixes: list, title: str, kind: str, key: str) -> None:
    """The "where" cell: a pop-up with the missing fields if there are any, else a link to
    the page or card where the point is answered."""
    if not where:
        return
    label = (_("This page, Website and cookies") if kind == nt.COOKIES and where == nt.WHERE_HERE
             else _(where))
    if column.button("", key=wkey(key), type="tertiary", icon=":material/edit:",
                     help=_('Fill in here · {label}').format(label=label) if fixes else _('Open {label}').format(label=label)):
        if fixes:
            fix_dialog(title, fixes, where, kind)
        else:
            open_where(where, kind)


def checklist_view(kind: str, rows: list, leftovers: list) -> None:
    """One list: each question with what is missing under it. Open questions first, answered
    ones below in grey; points that belong to no question at the end."""
    st.markdown(_(ROW_STYLE), unsafe_allow_html=True)
    open_count = sum(row["status"] == "open" for row in rows)
    with st.expander(_('**Questions to answer** :gray[· {open_count} open · {value} answered]').format(open_count=open_count, value=len(rows) - open_count), expanded=True,
                     key=f"nt_listbox_{kind}"):
        checklist_rows(kind, rows, leftovers)


OTHER_POINTS = N_("Other points")


def checklist_rows(kind: str, rows: list, leftovers: list) -> None:
    with st.container(key=f"nt_head_{kind}"):
        for column, header in zip(st.columns(WIDTHS), (_("Question"), _("Status"), "")):
            column.markdown(_(header))
    ordered = sorted(rows, key=lambda row: row["status"] != "open")  # stable
    groups = [(row["question"], row["status"] == "open", row["detail"], row["where"],
               row["fixes"], row["findings"]) for row in ordered]
    if leftovers:
        groups.append((OTHER_POINTS, any(f["level"] != nt.INFO for f in leftovers), "", "",
                       [], leftovers))
    for number, (question, is_open, detail, where, fixes, findings) in enumerate(groups):
        muted = "" if is_open else "m"
        with st.container(key=f"nt_row{muted}_{kind}_{number}"):
            left, right, middle = st.columns(WIDTHS)
            left.markdown(f"**{plain(_(question))}**" if is_open else f":gray[{plain(_(question))}]")
            if is_open and not findings:  # e.g. the scope: nothing below, the link is here
                if detail:
                    left.caption(plain(_(detail)))
                where_link(middle, where, fixes, question, kind, f"nt_go_{kind}_{number}")
            elif not is_open and where and question != OTHER_POINTS:
                where_link(middle, where, [], question, kind, f"nt_go_{kind}_{number}")
            right.markdown(_(":orange-badge[Open]") if is_open
                           else _(":green[:material/check: Answered]")
                           if question != OTHER_POINTS else _(":gray[Notes]"))
        shown = findings if is_open else [f for f in findings if f["level"] == nt.INFO]
        for sub, item in enumerate(shown):
            with st.container(key=f"nt_sub{muted}_{kind}_{number}_{sub}"):
                left, right, middle = st.columns(WIDTHS)
                left.markdown(plain(_(item["text"])))
                left.caption(plain(_(item["reference"])))
                where_link(middle, item["where"], item.get("fixes", []), item["text"], kind,
                           f"nt_go_{kind}_{number}_{sub}")
                right.markdown(_(FINDING_BADGES[item["level"]]))


def add_activity_card(has_activities: bool) -> None:
    """Short entry for organisations that keep no full RoPA (it may not be required, OPDo
    art. 24): only what a notice needs. It is saved as a RoPA activity, so nothing is typed
    twice and the entry can be completed in the RoPA later."""
    with card("add_activity", _("Add a processing activity"), _("only what the notice needs"),
              expanded=not has_activities):
        st.caption(_("No full record needed? Describe each activity here in a few words. It is "
                   "saved in the RoPA as a draft entry, where you can complete it later. "
                   "Data processors and countries abroad go in Processors and transfers."))
        with st.form(wkey("nt_add_form"), border=False, clear_on_submit=True):
            left, right = st.columns(2)
            name = left.text_input(_("Activity"), placeholder=_("e.g. Member management"))
            purpose = right.text_input(_("Purpose (why you use the data)"),
                                       placeholder=_("e.g. manage memberships and fees"))
            subjects = left.multiselect(_("People concerned"), rc.subject_order(org["legal_form"]),
                                        format_func=ui_lang.labels(rc.DATA_SUBJECTS))
            categories = right.multiselect(_("Data"), list(rc.DATA_CATEGORIES),
                                           format_func=ui_lang.labels(rc.DATA_CATEGORIES))
            recipients = left.multiselect(
                _("Who receives the data"), [k for k in rc.RECIPIENTS if k != "abroad"],
                format_func=ui_lang.labels(rc.RECIPIENTS))
            retention = right.text_input(_("How long you keep it"),
                                         placeholder=_("e.g. membership, then 2 years"))
            added = st.form_submit_button(_("Add activity"), icon=":material/add:")
        show_flash("add_activity")
        if added:
            try:
                activity_id = storage.add_activity(
                    db, org_id, actor, name.strip(), purpose.strip(),
                    data_subjects=subjects,
                    data_categories=[{"category": c, "description": "",
                                      "retention": retention.strip()} for c in categories],
                    recipients=[{"type": r, "detail": ""} for r in recipients])
                ref = storage.get_activity(db, org_id, activity_id)["ref"]
                flash("add_activity", _('Activity saved in the RoPA as {ref}. The draft below is updated.').format(ref=ref))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Privacy notices</div>'), unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    activities = storage.list_activities(db, org_id)
    processors = storage.list_processors(db, org_id)
    included = nt.included_activities(activities)
    gdpr = nt.gdpr_applies(org)

    with st.container(horizontal=True, vertical_alignment="center", gap="small",
                      key="nt_header"):
        st.markdown(_('Data controller: **{plain}** · GDPR applies: **{get}**').format(plain=plain(org['name']), get=nt.ANSWERS.get(org['gdpr_applies'], 'Not sure')), width="content")
        change = st.button("", type="tertiary", icon=":material/edit:", key=wkey("nt_gdpr"),
                           help=_("Change whether the GDPR applies"))
    if change:
        fix_dialog(_("Does the GDPR apply to your organisation?"),
                   [nt.fix("org", ("gdpr_applies",))], nt.WHERE_ROPA_ORG, nt.PRIVACY)
    st.caption(_("When you collect personal data, you must tell people who you are, why you use "
               "the data, who receives it and to which countries it goes (FADP art. 19). The "
               "drafts are filled from your RoPA and your data processors: answer the open "
               "questions, read the draft, approve it, then publish it yourself."))
    show_flash("fix")

    privacy_settings = nt.settings_with_defaults(
        nt.PRIVACY, storage.get_notice_settings(db, org_id, nt.PRIVACY))
    cookie_settings = nt.cookie_settings_for(
        org, storage.get_notice_settings(db, org_id, nt.COOKIES))
    security_areas = ui_lang.tr(sec.notice_areas(storage.security_rows(db, org_id)))  # FADP art. 8
    privacy = nt.privacy_notice(org, activities, processors, privacy_settings,
                                security_areas=security_areas)
    cookie = nt.cookie_notice(org, cookie_settings)

    tab_names = [_(":material/policy: Privacy notice"), _(":material/cookie: Cookie notice"),
                 _(":material/history: Approved versions")]
    # A link in a table can open the cookie tab: a new key number makes the default apply.
    wanted = st.session_state.pop("nt_tab", None)
    if wanted:
        st.session_state["nt_tab_n"] = st.session_state.get("nt_tab_n", 0) + 1
    tab_privacy, tab_cookie, tab_versions = st.tabs(
        tab_names, default=tab_names[1] if wanted == nt.COOKIES else tab_names[0],
        key=wkey(f"nt_tabs_{st.session_state.get('nt_tab_n', 0)}"))

    with tab_privacy:
        guided = nt.guided_checklist(privacy, privacy_settings)
        progress_steps(nt.PRIVACY, guided, privacy, privacy_settings)
        left, right = st.columns([1.15, 1], gap="large")
        with right:
            draft_panel(nt.PRIVACY, privacy, privacy_settings)
        with left:
            checklist_view(nt.PRIVACY, guided, nt.unassigned(privacy, guided))
            texts_card(nt.PRIVACY, privacy, privacy_settings)
            add_activity_card(bool(included))
            with card("settings_privacy", _("Notice settings (advanced)"),
                      _("everything the RoPA does not hold, in one form"), expanded=False):
                s = privacy_settings
                with st.form(wkey("nt_privacy_form"), border=False):
                    st.markdown(_("**Scope of the notice**"))
                    audience = st.text_input(
                        _("Who is this notice for?"), s["audience"],
                        placeholder=_("e.g. members, donors, volunteers and visitors of our website"))
                    activity_names = {a["id"]: f"{a['ref']} · {a['name']}"
                                      for a in nt.included_activities(activities)}
                    scope = st.multiselect(
                        _("Activities covered"), list(activity_names),
                        default=[i for i in s["scope_ids"] if i in activity_names],
                        format_func=ui_lang.labels(activity_names), placeholder=_("All activities of the RoPA"),
                        help=_("Leave empty to cover every activity. Choose some if you publish "
                             "several notices, e.g. one for staff and one for members."))
                    st.markdown(_("**Other information**"))
                    left, right = st.columns(2)
                    website = left.text_input(_("Website (optional)"), s["website"],
                                              placeholder=_("e.g. www.association.ch"))
                    contact = right.text_input(
                        _("Contact for data protection requests"), s["contact"],
                        placeholder=org["contact_email"] or _("e-mail or postal address"),
                        help=_("Empty: the e-mail of the organisation is used."))
                    keys = list(nt.ANSWERS)
                    other = st.radio(_("Do you also receive data about people from others (a "
                                     "partner, an authority, a public source)?"), keys,
                                     index=keys.index(s["other_sources"]), horizontal=True,
                                     format_func=ui_lang.labels(nt.ANSWERS),
                                     help=_("FADP art. 19 para. 3 and 5."))
                    sources = st.text_input(_("If yes, which sources"), s["sources_text"],
                                            placeholder=_("e.g. the social services of the commune"))
                    automated = st.radio(_("Is any decision about a person taken solely by a computer, "
                                         "without a person checking it?"), keys,
                                         index=keys.index(s["automated"]), horizontal=True,
                                         format_func=ui_lang.labels(nt.ANSWERS), help=_("FADP art. 21."))
                    automated_text = st.text_input(_("If yes, which decisions and how they work"),
                                                   s["automated_text"])
                    law_forum = st.text_area(
                        _("Applicable law and place of jurisdiction (optional)"), s["law_forum"],
                        height=70, placeholder=_("e.g. This notice is governed by Swiss law."),
                        help=_("Optional section. Have a lawyer check any place of jurisdiction: it "
                             "may not bind consumers or employees."))
                    effective = st.date_input(_("Entry into force (date from which this version "
                                              "applies)"), date_value(s["effective_date"]),
                                              format="DD.MM.YYYY", help=_("Empty: today's date."))
                    bases = {}
                    if gdpr:
                        st.markdown(_("**Legal basis of each activity (GDPR art. 6 para. 1)**"))
                        st.caption(_("The GDPR asks the notice to give the legal basis of each "
                                   "activity (art. 13 para. 1 let. c). The Swiss law does not."))
                        basis_keys = [""] + list(nt.LEGAL_BASES)
                        for activity in included:
                            current = s["legal_bases"].get(str(activity["id"])) or {}
                            left, right = st.columns(2)
                            basis = left.selectbox(
                                f"{activity['ref']} · {activity['name']}", basis_keys,
                                index=basis_keys.index(current.get("basis", "")) if current.get(
                                    "basis", "") in basis_keys else 0,
                                format_func=lambda k: _(nt.LEGAL_BASES.get(k, _("Choose"))),
                                key=wkey(f"nt_basis_{activity['id']}"))
                            interest = right.text_input(
                                _("Legitimate interest (only for let. f)"), current.get("interest", ""),
                                key=wkey(f"nt_interest_{activity['id']}"),
                                placeholder=_("e.g. improve our services, defend our rights"))
                            if basis:
                                bases[str(activity["id"])] = {"basis": basis,
                                                              "interest": interest.strip()}
                    submitted = st.form_submit_button(_("Save settings"), type="primary",
                                                      icon=":material/save:")
                show_flash("privacy")
                if submitted:
                    save(nt.PRIVACY, {
                        **s, "website": website.strip(), "contact": contact.strip(),
                        "other_sources": other, "sources_text": sources.strip(),
                        "automated": automated, "automated_text": automated_text.strip(),
                        "legal_bases": bases if gdpr else s["legal_bases"],
                        "effective_date": effective.isoformat() if effective else "",
                        "scope_ids": scope, "audience": audience.strip(),
                        "law_forum": law_forum.strip()}, "privacy")

    with tab_cookie:
        cookie_rows = nt.cookie_checklist(cookie)
        progress_steps(nt.COOKIES, cookie_rows, cookie, cookie_settings)
        left, right = st.columns([1.15, 1], gap="large")
        with right:
            draft_panel(nt.COOKIES, cookie, cookie_settings)
        with left:
            st.caption(_("If your website uses cookies or similar tools (statistics, maps, videos, "
                       "social media buttons), visitors must be told what they do and that they "
                       "can refuse them (LTC art. 45c let. b). Essential cookies need no choice."))
            checklist_view(nt.COOKIES, cookie_rows, nt.unassigned(cookie, cookie_rows))
            texts_card(nt.COOKIES, cookie, cookie_settings)
            with card("settings_cookies", _("Website and cookies"),
                      _("the list of cookies and the visitors' choice"), expanded=False):
                s = cookie_settings
                with st.form(wkey("nt_cookie_form"), border=False):
                    website = st.text_input(_("Website"), s["website"] or privacy_settings["website"],
                                            placeholder=_("e.g. www.association.ch"))
                    st.markdown(_("**Cookies and tools of the website**"))
                    st.caption(_("One row per cookie or tool. Find them with your web agency, a "
                               "cookie scanner or the developer tools of your browser."))
                    rows = pd.DataFrame([{
                        N_("Name"): c["name"], N_("Provider"): c["provider"],
                        N_("Category"): nt.COOKIE_CATEGORIES.get(c["category"], ""),
                        N_("Purpose"): c["purpose"], N_("Kept for"): c["duration"],
                        N_("Provider country"): c["country"]}
                        for c in nt.clean_cookie_rows(s["cookies"])],
                        columns=[N_("Name"), N_("Provider"), N_("Category"), N_("Purpose"),
                                 N_("Kept for"), N_("Provider country")])
                    edited = ui.data_editor(
                        rows, num_rows="dynamic", hide_index=True, width="stretch",
                        key=wkey("nt_cookie_rows"),
                        column_config={N_("Category"): st.column_config.SelectboxColumn(
                            options=list(nt.COOKIE_CATEGORIES.values()), required=True)})
                    refuse = st.multiselect(_("How visitors can refuse non-essential cookies"),
                                            list(nt.REFUSE_METHODS),
                                            default=[k for k in s["refuse"]
                                                     if k in nt.REFUSE_METHODS],
                                            format_func=ui_lang.labels(nt.REFUSE_METHODS))
                    models = list(nt.CONSENT_MODELS)
                    model = st.radio(_("Non-essential cookies"), models,
                                     index=models.index(s["consent_model"]),
                                     format_func=ui_lang.labels(nt.CONSENT_MODELS))
                    if gdpr:
                        st.markdown(_(":blue-badge[GDPR applies] Opt-in is preselected. You can still "
                                    "choose opt-out, with a reason that is kept in the journal."))
                    opt_out_reason = st.text_input(
                        _("Reason for opt-out") + (_(" (required, the GDPR applies)") if gdpr
                                                else _(" (optional)")), s["opt_out_reason"],
                        placeholder=_("e.g. the website does not address visitors in the EU"))
                    st.info(_(nt.CONSENT_HELP), icon=":material/info:")
                    keys = list(nt.ANSWERS)
                    left, right = st.columns(2)
                    sensitive_site = left.radio(
                        _("Does the website deal with health, religion, politics, trade unions or "
                        "social aid?"), keys, index=keys.index(s["sensitive_site"]), horizontal=True,
                        format_func=ui_lang.labels(nt.ANSWERS), help=_("Sensitive data, FADP art. 5 let. c."))
                    profiling = right.radio(
                        _("Do cookies of other providers follow visitors across websites (advertising "
                        "profiles)?"), keys, index=keys.index(s["profiling"]), horizontal=True,
                        format_func=ui_lang.labels(nt.ANSWERS), help=_("High-risk profiling, FADP art. 5 let. g."))
                    effective = st.date_input(_("Version date shown in the notice"),
                                              date_value(s["effective_date"]), format="DD.MM.YYYY",
                                              help=_("Empty: today's date."))
                    submitted = st.form_submit_button(_("Save settings"), type="primary",
                                                      icon=":material/save:")
                show_flash("cookies")
                if submitted:
                    by_label = {label: key for key, label in nt.COOKIE_CATEGORIES.items()}
                    cookies = nt.clean_cookie_rows([{
                        "name": row["Name"], "provider": row["Provider"],
                        "category": by_label.get(row["Category"], ""), "purpose": row["Purpose"],
                        "duration": row["Kept for"], "country": row["Provider country"]}
                        for row in edited.to_dict("records")])
                    error = nt.opt_out_error(org, model, opt_out_reason)
                    reason = opt_out_reason.strip() if model == "opt_out" else ""
                    if error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
                    else:
                        save(nt.COOKIES, {
                            **s, "website": website.strip(), "cookies": cookies, "refuse": refuse,
                            "consent_model": model, "opt_out_reason": reason,
                            "sensitive_site": sensitive_site, "profiling": profiling,
                            "effective_date": effective.isoformat() if effective else ""},
                            "cookies", f"opt-out chosen although the GDPR applies, reason: {reason}"
                            if gdpr and reason else "")
            with card("faq_cookies", _("Questions and answers on cookies"), expanded=False):
                for question, answer, source in nt.COOKIE_FAQ:
                    st.markdown(f"**{question}**")
                    st.markdown(_(answer))
                    st.caption(_('Source: {source}').format(source=source))
            st.caption(_("Swiss rules: LTC art. 45c (telecommunications act, SR 784.10) and the FADP, "
                       "as explained in the FDPIC guide on cookies, version 1.1 of 6 October 2025."))

    with tab_versions:
        st.markdown(_("Each approved version is kept with its date and the person who approved "
                    "it, so you can show what people were told and when. Versions are never "
                    "changed or deleted; a new approval adds a version."))
        for kind, label in nt.KINDS.items():
            versions = storage.list_notice_versions(db, org_id, kind)
            st.markdown(f"**{label}**")
            if not versions:
                st.caption(_("No approved version yet."))
                continue
            ui.dataframe(pd.DataFrame([{
                N_("Version"): v["version"],
                N_("Status"): N_("Current") if i == 0 else _("Replaced by version {version}").format(version=versions[i - 1]["version"]),
                N_("Applies from"): nt._date_text(v["effective_date"] or v["approved_at"][:10],
                                              date.today()),
                N_("Approved on"): v["approved_at"][:16].replace("T", " "),
                N_("Approved by"): v["approved_by"], N_("Note"): v["note"] or "",
            } for i, v in enumerate(versions)]), hide_index=True, width="stretch")
            for version in versions:
                title = (f"Version {version['version']} · approved {version['approved_at'][:10]}"
                         f" by {version['approved_by']}")
                with st.expander(plain(_(title))):
                    if version["note"]:
                        st.caption(_('Note: {plain}').format(plain=plain(version['note'])))
                    st.download_button(_("Markdown"), version["body"],
                                       f"{kind}-notice-v{version['version']}.md",
                                       "text/markdown", icon=":material/download:",
                                       key=wkey(f"nt_v_{kind}_{version['version']}"),
                                       on_click=ui.log_export,
                                       args=(f"{kind} notice v{version['version']}",))
                    st.code(version["body"], language="markdown", wrap_lines=True)
        st.caption(_(rc.LEGAL_REFERENCES))

scroll_to_focus()
