"""Castrum DPO, module Document library: the organisation's internal data protection documents
(policies, procedures, processing agreements, evidence), what is still missing and when each
must be reviewed (OPDo art. 5; FADP art. 9 para. 1; GDPR art. 24 para. 2).

Screen only: the rules are in library.py, the templates in library_texts.py and
library_export.py, storage, roles and the audit log in storage.py. A named person approves.
"""
import re
from datetime import date

import streamlit as st

import i18n
import library as lib
import library_export
import registre_check as rc
import storage
import ui
import ui_lang
from i18n import N_
from ui_lang import _

db = storage.connect()

STATUS_BADGES = {lib.MISSING: _(":red-badge[Missing]"),
                 lib.OVERDUE: _(":red-badge[Review overdue]"),
                 lib.REVIEW_DUE: _(":orange-badge[Review due]"),
                 lib.DRAFT: _(":gray-badge[Draft]"),
                 lib.APPROVED: _(":green-badge[Approved]"),
                 lib.NONE: _(":gray-badge[Not needed]")}
WIDTHS = [3.6, 1.9, 1.5, 1.6, 1.3, 1.5]
STYLE = """<style>
[class*="st-key-lib_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-lib_row_muted"] p, [class*="st-key-lib_row_muted"] [data-testid="stCaptionContainer"]
    {color:#9ca3af;}
[class*="st-key-lib_head"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-lib_head"] p {font-weight:600; color:#475569; font-size:.88rem;}
[class*="st-key-lib_row"] [data-testid="stButton"] button {white-space:nowrap;}
</style>"""


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(text: str) -> None:
    st.session_state["lib_flash"] = text


def day(value) -> str:
    return i18n.format_date(value, ui_lang.lang()) if value else "–"


def row_title(row: lib.Row) -> str:
    if row.document:
        return row.document["title"]
    return str(ui_lang.tr(row.label))


def downloader(org: str, user: str, version_id: int):
    """The file of a version, fetched only when the person clicks (the fetch is logged)."""
    def fetch() -> bytes:
        conn = storage.connect()  # runs on its own thread
        try:
            return storage.get_library_file(conn, org, version_id, user)["content"]
        finally:
            conn.close()
    return fetch


def download_button(column, version: dict, key: str, label: str = N_("Download")) -> None:
    column.download_button(_(label), downloader(org_id, actor, version["id"]),
                           file_name=version["filename"], mime=version["mime"],
                           key=wkey(f"lib_dl_{key}_{version['id']}"),
                           icon=":material/download:", on_click="ignore")


# --- Pop-ups ------------------------------------------------------------------------------------

def upload_form(key: str, doc_type: str = None, processor_id: int = None,
                document: dict = None) -> None:
    """Upload a new document (type, title, review cycle, file) or a new version of one."""
    with st.form(wkey(f"lib_up_{key}"), border=False, clear_on_submit=False):
        if document is None:
            if doc_type is None:
                doc_type = st.selectbox(_("Type of document"), lib.UPLOAD_TYPES,
                                        format_func=lambda k: _(lib.BY_KEY[k].label),
                                        key=wkey(f"lib_up_type_{key}"))
            kind = lib.BY_KEY[doc_type]
            if kind.per_processor:
                processors = {p["id"]: p["name"] for p in storage.list_processors(db, org_id)}
                if not processors:
                    st.info(_("Add the service provider in Processors and transfers first."),
                            icon=":material/info:")
                    st.form_submit_button(_("Save"), disabled=True)
                    return
                ids = list(processors)
                processor_id = st.selectbox(
                    _("Service provider"), ids,
                    index=ids.index(processor_id) if processor_id in ids else 0,
                    format_func=processors.get, key=wkey(f"lib_up_proc_{key}"))
            default = _(kind.label)
            title = st.text_input(_("Title"), default, max_chars=lib.MAX_TITLE,
                                  key=wkey(f"lib_up_title_{key}"))
            months = st.selectbox(_("Review every"), lib.REVIEW_CHOICES,
                                  index=lib.REVIEW_CHOICES.index(kind.review_months),
                                  format_func=months_label, key=wkey(f"lib_up_months_{key}"))
        upload = st.file_uploader(_("File (PDF, Word, Excel, OpenDocument, PNG or JPG, at most "
                                    "10 MB)"),
                                  type=sorted(lib.FILE_TYPES), key=wkey(f"lib_up_file_{key}"))
        note = st.text_input(_("Note (optional)"), max_chars=lib.MAX_NOTE,
                             key=wkey(f"lib_up_note_{key}"))
        st.caption(_("Do not upload files about individual people (member files, ID copies): "
                     "the library is for the organisation's own documents."))
        saved = st.form_submit_button(_("Save as draft"), type="primary",
                                      icon=":material/upload:")
    if not saved:
        return
    if upload is None:
        st.error(_("Choose a file first."), icon=":material/error:")
        return
    try:
        if document is None:
            if lib.BY_KEY[doc_type].per_processor:
                name = dict((p["id"], p["name"]) for p in storage.list_processors(db, org_id))
                title = title if title != default else str(ui_lang.tr(i18n.fmt(
                    N_("{label}: {name}"), label=lib.BY_KEY[doc_type].label,
                    name=name[processor_id])))
            storage.add_library_document(db, org_id, actor, doc_type, title, upload.name,
                                         upload.getvalue(), processor_id=processor_id,
                                         note=note, review_months=months)
        else:
            storage.add_library_version(db, org_id, document["id"], actor, upload.name,
                                        upload.getvalue(), note)
        flash(_("Saved as a draft. Click Open on its row to approve it."))
        st.rerun()
    except ValueError as error:
        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def months_label(months: int) -> str:
    return _("No review date") if not months else _("{months} months").format(months=months)


@st.dialog(_("Add a document"), width="large")
def upload_dialog(doc_type: str = None, processor_id: int = None) -> None:
    global db
    db = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    if doc_type:
        kind = lib.BY_KEY[doc_type]
        st.markdown(f"**{_(kind.label)}**")
        st.caption(_(kind.help) + (f" ({_(kind.ref)})" if kind.ref else ""))
    upload_form("new", doc_type, processor_id)


@st.dialog(_("Draft from template"), width="large")
def template_dialog(doc_type: str) -> None:
    global db
    db = storage.connect()
    kind = lib.BY_KEY[doc_type]
    st.markdown(f"**{_(kind.label)}**")
    st.caption(_(kind.help) + (f" ({_(kind.ref)})" if kind.ref else ""))
    st.markdown(_("**1. Get the draft.** A Word file filled with your organisation's data. "
                  "Complete the parts in yellow [brackets] and have it checked."))
    data = storage.library_template_data(db, org_id)
    languages = list(i18n.LANGUAGES)
    lang = st.radio(_("Language of the document"), languages, horizontal=True,
                    index=languages.index(storage.document_language(data["org"])),
                    format_func=i18n.LANGUAGES.get, key=wkey(f"lib_tpl_lang_{doc_type}"))
    draft = library_export.build(doc_type, data["org"], data["activities"], data["processors"],
                                 lang)
    st.download_button(_("Download Word draft"), library_export.to_docx(draft),
                       file_name=library_export.filename(draft),
                       mime=lib.FILE_TYPES["docx"], icon=":material/download:",
                       key=wkey(f"lib_tpl_dl_{doc_type}"), on_click=ui.log_export,
                       args=(f"library template {doc_type}",))
    st.markdown(_("**2. Upload the final version.** It is saved as a draft until a named "
                  "person approves it."))
    upload_form(f"tpl_{doc_type}", doc_type)


@st.dialog(_("Document"), width="large")
def document_dialog(document_id: int) -> None:
    """One document: current and waiting versions, approval, review, settings, history."""
    global db
    db = storage.connect()
    try:
        document = storage.get_library_document(db, org_id, document_id)
    except ValueError:
        st.info(_("This document no longer exists."))
        return
    kind = lib.BY_KEY.get(document["doc_type"], lib.BY_KEY["other"])
    st.markdown(f"**{plain(document['ref'])} · {plain(document['title'])}**")
    st.caption(_(kind.label) + (f" · {_(kind.ref)}" if kind.ref else ""))
    current, draft = document["current"], document["draft"]
    if current:
        with st.container(border=True):
            text, button = st.columns([4, 1.4], vertical_alignment="center")
            text.markdown(_("**Approved version {version}** · {file}  \n:gray[Approved by "
                            "{by} on {on} · SHA-256 {sha}...]").format(
                version=current["version_no"], file=plain(current["filename"]),
                by=plain(current["approved_by"]), on=day(current["approved_at"]),
                sha=current["sha256"][:16]))
            download_button(button, current, "cur")
            review = lib.review_status(document["next_review"], today)
            if document["next_review"]:
                st.markdown(_("Next review: **{on}** {badge}").format(
                    on=day(document["next_review"]),
                    badge=STATUS_BADGES[review] if review != lib.APPROVED else ""))
            if editable and document["next_review"] and not draft:
                if st.button(_("Reviewed: still valid"), key=wkey("lib_review"),
                             icon=":material/task_alt:",
                             help=_("Moves the review date on, keeps the same file.")):
                    act(storage.confirm_library_review, document_id,
                        message=_("Review recorded."))
    if draft:
        with st.container(border=True):
            text, button = st.columns([4, 1.4], vertical_alignment="center")
            text.markdown(_("**Version {version} waiting for approval** · {file}  \n:gray["
                            "Uploaded by {by} on {on} · SHA-256 {sha}...]").format(
                version=draft["version_no"], file=plain(draft["filename"]),
                by=plain(draft["uploaded_by"]), on=day(draft["uploaded_at"]),
                sha=draft["sha256"][:16]))
            if draft["note"]:
                st.caption(plain(draft["note"]))
            download_button(button, draft, "draft")
            if editable:
                agree = st.checkbox(_("I have read this version and approve it"),
                                    key=wkey("lib_agree"))
                left, right = st.columns(2)
                if left.button(_("Approve"), type="primary", disabled=not agree,
                               key=wkey("lib_approve"), icon=":material/verified:"):
                    act(storage.approve_library_version, document_id,
                        message=_("Approved. The next review date is set."))
                if right.button(_("Delete this draft"), key=wkey("lib_del_draft"),
                                icon=":material/delete:"):
                    act(storage.delete_library_draft, document_id, message=_("Draft deleted."))
    if not editable:
        history(document_id)
        return
    if not draft:
        with st.expander(_("Upload a new version"), icon=":material/upload:"):
            upload_form(f"ver_{document_id}", document=document)
    with st.expander(_("Settings"), icon=":material/settings:"):
        with st.form(wkey(f"lib_set_{document_id}"), border=False):
            title = st.text_input(_("Title"), document["title"], max_chars=lib.MAX_TITLE)
            months = st.selectbox(_("Review every"), lib.REVIEW_CHOICES,
                                  index=lib.REVIEW_CHOICES.index(document["review_months"])
                                  if document["review_months"] in lib.REVIEW_CHOICES else 2,
                                  format_func=months_label)
            if st.form_submit_button(_("Save"), icon=":material/save:"):
                act(storage.set_library_document, document_id, title=title,
                    review_months=months, message=_("Saved."))
        st.caption(_("Archive a document you no longer use (for example a contract that has "
                     "ended). Approved versions stay readable as evidence; nothing is "
                     "deleted."))
        if st.button(_("Archive this document"), key=wkey("lib_archive"),
                     icon=":material/inventory_2:", disabled=bool(draft)):
            act(storage.archive_library_document, document_id, message=_("Archived."))
    history(document_id)


def history(document_id: int) -> None:
    versions = storage.list_library_versions(db, org_id, document_id)
    if len(versions) < 2:
        return
    with st.expander(_("All versions ({count})").format(count=len(versions)),
                     icon=":material/history:"):
        for version in versions:
            text, button = st.columns([4, 1.4], vertical_alignment="center")
            state = (_("approved {on}").format(on=day(version["approved_at"]))
                     if version["approved_at"] else _("waiting for approval"))
            if version["archived_at"]:
                state += _(", replaced {on}").format(on=day(version["archived_at"]))
            text.markdown(f"**v{version['version_no']}** · {plain(version['filename'])}  \n"
                          f":gray[{state}]")
            download_button(button, version, "hist")


def act(function, document_id: int, message: str, **kwargs) -> None:
    """Run a storage change for a document, then close the pop-up with a message."""
    try:
        function(db, org_id, document_id, actor, **kwargs)
        flash(message)
        st.rerun()
    except ValueError as error:
        st.error(_('Not done: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


@st.dialog(_("Training session"), width="large")
def training_dialog() -> None:
    global db
    db = storage.connect()
    st.caption(_("Record the session, not the people: date, topic, group and number. Keep the "
                 "signed attendance sheet as a document of type Training record if you have "
                 "one."))
    sheets = {d["id"]: f"{d['ref']} · {d['title']}"
              for d in storage.list_library_documents(db, org_id) if d["doc_type"] == "training"}
    with st.form(wkey("lib_train_form"), border=False):
        when = st.date_input(_("Date"), today, max_value=today, format="DD.MM.YYYY")
        topic = st.text_input(_("Topic"), placeholder=_("e.g. phishing, passwords, how to "
                                                        "report a breach"),
                              max_chars=lib.MAX_TITLE)
        audience = st.selectbox(_("Who took part"), list(lib.AUDIENCES),
                                format_func=ui_lang.labels(lib.AUDIENCES))
        people = st.number_input(_("Number of people"), 1, lib.MAX_PARTICIPANTS, 1)
        sheet = st.selectbox(_("Attendance sheet (optional)"), [None, *sheets],
                             format_func=lambda i: _("None") if i is None else sheets[i])
        note = st.text_input(_("Note (optional)"), max_chars=lib.MAX_NOTE)
        saved = st.form_submit_button(_("Save"), type="primary", icon=":material/save:")
    if saved:
        try:
            storage.add_training_session(db, org_id, actor, when, topic, audience, people,
                                         note, sheet)
            flash(_("Training session saved."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)),
                     icon=":material/error:")


# --- The page -----------------------------------------------------------------------------------

def action(column, row: lib.Row) -> None:
    """The button at the end of a row."""
    key = row.key
    if row.document:
        if column.button(_("Open"), key=wkey(f"lib_open_{key}"), icon=":material/edit:",
                         type="tertiary"):
            document_dialog(row.document["id"])
        return
    if not editable or row.status == lib.NONE:
        return
    if row.doc_type == "training":
        if column.button(_("Add session"), key=wkey(f"lib_go_{key}"),
                         type="primary" if row.status != lib.APPROVED else "tertiary"):
            training_dialog()
    elif row.doc_type in lib.TEMPLATE_TYPES:
        if column.button(_("Draft"), key=wkey(f"lib_go_{key}"), type="primary",
                         icon=":material/edit_document:",
                         help=_("Get a Word draft from the template, then upload it")):
            template_dialog(row.doc_type)
    elif column.button(_("Upload"), key=wkey(f"lib_go_{key}"), type="primary",
                       icon=":material/upload:"):
        upload_dialog(row.doc_type, (row.processor or {}).get("id"))


def need_table(row_list: list) -> None:
    with st.container(key="lib_head"):
        for column, header in zip(st.columns(WIDTHS),
                                  (N_("Document"), N_("Needed"), N_("Status"), N_("Version"),
                                   N_("Next review"), "")):
            column.markdown(_(header) if header else "")
    for row in row_list:
        muted = "_muted" if row.status in (lib.APPROVED, lib.NONE) else ""
        with st.container(key=f"lib_row{muted}_{row.key}"):
            cols = st.columns(WIDTHS, vertical_alignment="center")
            cols[0].markdown(f"**{plain(row_title(row))}**")
            reason = _(lib.need_reason(row.doc_type, context))
            cols[0].caption(" · ".join(p for p in (_(row.ref) if row.ref else "", reason) if p))
            cols[1].markdown(_(lib.NEED_LABELS[row.need]))
            badge = STATUS_BADGES[row.status]
            if row.has_draft:
                badge += " " + _(":gray-badge[New version waiting]")
            cols[2].markdown(badge)
            current = (row.document or {}).get("current")
            if current:
                cols[3].markdown(f"v{current['version_no']} · {day(current['approved_at'])}")
            elif row.last_training:
                cols[3].markdown(_("Last: {on}").format(on=day(row.last_training)))
            else:
                cols[3].markdown("–")
            following = (row.document or {}).get("next_review")
            if row.last_training:
                following = lib.add_months(row.last_training, 12)
            cols[4].markdown(day(following) if following else "–")
            action(cols[5], row)


def training_box() -> None:
    last = sessions[0]["day"] if sessions else None
    note = (_("· {count} sessions, last {on}").format(count=len(sessions), on=day(last))
            if sessions else _("· none yet"))
    with st.expander(f"**{_('Training log')}** :gray[{note}]", icon=":material/school:"):
        if editable and st.button(_("Add session"), key=wkey("lib_train_add"),
                                  icon=":material/add:"):
            training_dialog()
        if not sessions:
            st.caption(_("A short session each year (phishing, passwords, how to report a "
                         "breach) is evidence for Security measure G2 (GDPR art. 39 para. 1 "
                         "let. b)."))
        for session in sessions:
            text, button = st.columns([5, 1], vertical_alignment="center")
            text.markdown(_("**{on}** · {topic}  \n:gray[{audience} · {people} people]").format(
                on=day(session["day"]), topic=plain(session["topic"]),
                audience=_(lib.AUDIENCES[session["audience"]]), people=session["participants"]))
            if editable and button.button(_("Delete"), key=wkey(f"lib_train_del_{session['id']}"),
                                          type="tertiary", icon=":material/delete:"):
                try:
                    storage.delete_training_session(db, org_id, session["id"], actor)
                    flash(_("Training session deleted."))
                    st.rerun()
                except ValueError as error:
                    st.error(ui_lang.err(error), icon=":material/error:")


def outputs_box() -> None:
    outputs = storage.library_module_outputs(db, org_id)
    with st.expander(f"**{_('Produced by other modules')}** :gray[· {len(outputs)}]",
                     icon=":material/folder_shared:"):
        st.caption(_("Approved documents kept by their own page. Open the page to read or "
                     "download them."))
        if not outputs:
            st.caption(_("None yet."))
        for item in outputs:
            text, link = st.columns([5, 1.2], vertical_alignment="center")
            text.markdown(f"**{plain(ui_lang.tr(item['label']))}**  \n:gray["
                          + _("approved {on} by {by}").format(on=day(item["approved_at"]),
                                                              by=plain(item["approved_by"]))
                          + "]")
            if ui.can_open(item["page"]):
                link.page_link(item["page"], label=_("Open"), icon=":material/arrow_forward:")


def archive_box() -> None:
    versions = storage.archived_library_versions(db, org_id)
    with st.expander(f"**{_('Archived versions')}** :gray[· {len(versions)}]",
                     icon=":material/inventory_2:"):
        st.caption(_("Replaced or archived approved versions, kept as evidence."))
        if not versions:
            st.caption(_("None yet."))
        for version in versions:
            text, button = st.columns([5, 1.2], vertical_alignment="center")
            text.markdown(f"**{plain(version['ref'])} · {plain(version['title'])}** "
                          f"v{version['version_no']}  \n:gray["
                          + _("approved {on} by {by}").format(on=day(version["approved_at"]),
                                                              by=plain(version["approved_by"]))
                          + "]")
            download_button(button, version, "arch")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Document library</div>'), unsafe_allow_html=True)
    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()
    st.markdown(STYLE, unsafe_allow_html=True)
    org_id = ui.current_org()
    actor = ui.current_user()
    editable = storage.library_may_edit(db, org_id, actor)
    message = st.session_state.pop("lib_flash", None)
    if message:
        st.toast(_(message), icon=":material/check_circle:")
    today = date.today()
    context = storage.library_context(db, org_id)
    sessions = context["sessions"]
    rows = lib.rows(context, context["documents"], sessions, today)
    numbers = lib.counts(rows)

    st.markdown(_("Your internal data protection documents, what is still missing and when to "
                  "review them. Privacy and cookie notices are in Privacy notices."))
    ui.stat_tiles([(numbers["approved"], _("Approved documents"), "green"),
                   (numbers["missing"], _("Missing (required or recommended)"),
                    "red" if numbers["missing"] else "gray"),
                   (numbers["review"], _("Review due in 30 days or overdue"),
                    "orange" if numbers["review"] else "gray"),
                   (numbers["drafts"], _("Drafts waiting for approval"), "blue")])

    with st.container(border=True, key="lib_need_box"):
        title, add = st.columns([5, 1.6], vertical_alignment="center")
        title.markdown(_("**What you need**"))
        if editable and add.button(_("Add a document"), key=wkey("lib_add"),
                                   icon=":material/add:"):
            upload_dialog()
        need_table(rows)

    training_box()
    outputs_box()
    archive_box()
