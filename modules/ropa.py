"""Castrum DPO, module RoPA: record of processing activities (FADP art. 12, OPDo art. 24).

Step 1 answers "do we have to keep a record?"; step 2 records one entry per processing
activity, following the CNIL basic register template adapted to Swiss law.
The tool suggests; a person confirms. Learning prototype, synthetic data only.
All text is in English for now; a French version of the whole app comes later.
"""
import re
from datetime import date

import pandas as pd
from functools import partial
import streamlit as st

import accounts
import i18n
from i18n import N_
import localities
import processors as pr
import registre_ai
import registre_catalogue as catalogue
import registre_check as rc
import registre_export
import security as sec
import storage
import ui
import ui_lang
from ui_lang import _

db = storage.connect()

STATUS_TEXT = {
    rc.REQUIRED: _(":red-badge[Record required]"),
    rc.EXEMPT: _(":green-badge[Exempt]"),
    rc.TO_REVIEW: _(":orange-badge[To review]"),
    rc.OUT_OF_SCOPE: _(":gray-badge[Out of scope]"),
    rc.NOT_APPLICABLE: _(":gray-badge[Not applicable]"),
}
DECISION_LABELS = {rc.REQUIRED: _("Record required"), rc.EXEMPT: _("Exempt"),
                   rc.TO_REVIEW: _("To review"), rc.OUT_OF_SCOPE: _("Out of scope")}
ANSWERS = {rc.NO: _("No"), rc.YES: _("Yes"), rc.UNSURE: _("Not sure")}
HINT_TEXT = {
    "no": _("No sensitive data selected: no large-scale sensitive processing."),
    "unlikely": _("Sensitive data only in isolated cases: usually not large scale."),
    "possible": _("Sensitive data processed regularly: look at the number of people and the volume."),
    "likely": _("Health or social aid data processed regularly: probably large scale "
              "(the FDPIC names health and social action associations)."),
}
EMPTY_ACTIVITY = {"name": "", "purpose": "", "sub_purposes": [], "role": "controller",
                  "controller_name": "", "data_subjects": [], "data_subjects_note": "",
                  "data_categories": [], "sensitive": [], "recipients": [], "recipients_note": "",
                  "security": [], "security_note": "", "transfers": [], "joint_controllers": [],
                  "status": "draft", "owner": ""}


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def cell(value) -> str:
    """Text of a data_editor cell; an empty cell comes back as None or NaN."""
    return "" if value is None or pd.isna(value) else str(value).strip()


def labels(options: dict, keys) -> list:
    return [options[key] for key in keys if key in options]


def keys_of(options: dict, chosen_labels) -> list:
    reverse = {label: key for key, label in options.items()}
    return [reverse[label] for label in chosen_labels]


def show_reasons(reasons) -> None:
    for sentence, reference in reasons:
        st.markdown(f"- {sentence} :gray[({reference})]")


# --- Feedback after a save --------------------------------------------------------------------
# A save ends with st.rerun(), which would wipe a message shown before it. The message is kept in
# the session, then shown once as a toast and once next to the button that saved.

def flash(area: str, text: str) -> None:
    st.session_state["ropa_flash"] = {"area": area, "text": text}


FLASH = st.session_state.pop("ropa_flash", None)
if FLASH:
    st.toast(_(FLASH["text"]), icon=":material/check_circle:")


def show_flash(area: str) -> None:
    if FLASH and FLASH["area"] == area:
        st.success(_(FLASH["text"]), icon=":material/check_circle:")


def subsection(number: int, title: str, note: str = ""):
    """Numbered part of an entry that opens and closes (styled in app.py)."""
    box = st.container(key=f"reg_sec_{number}")
    label = f"**{number}. {_(title)}**" + (f" :gray[{_(note)}]" if note else "")
    return box.expander(label, expanded=True)


def wkey(name: str) -> str:
    """Widget key for the chosen organisation. A new key gives a fresh widget, so no answer
    typed for one organisation stays on screen for another (the browser keeps the value of
    a widget whose key does not change)."""
    return f"{name}__{ui.current_org()}"


def open_selected_row(activity_ids: list) -> None:
    """Table row clicked: open that activity in the entry editor below."""
    rows = st.session_state[wkey("reg_table")].selection.rows
    if rows:
        st.session_state["reg_activity_next"] = activity_ids[rows[0]]


def card(key: str, title: str, note: str = ""):
    """A box whose title bar opens and closes it (styled like the Accès bars, see app.py)."""
    label = f"**{plain(_(title))}**" + (f" :gray[{plain(_(note))}]" if note else "")
    return st.expander(label, expanded=True, key=key)




def processor_links(activity: dict) -> None:
    """Data processors of this activity, kept in the module Processors and transfers."""
    processors = storage.list_processors(db, activity["org_id"])
    linked, missing = pr.linked_to_activity(processors, activity)
    st.markdown(_("**Data processors of this activity** :gray[(FADP art. 9, details in "
                "Processors and transfers)]"))
    if not linked and not missing:
        st.caption(_("None linked. Add a recipient of type “Data processors” in section 3 with "
                   "its name, or link this activity from Processors and transfers."))
    for processor in linked:
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(f"{plain(processor['ref'])} · **{plain(processor['name'])}** "
                      f":gray[{plain(processor['hosting_country'] or '')}]")
        if right.button(_("Open"), key=wkey(f"reg_dp_open_{processor['id']}"),
                        icon=":material/open_in_new:"):
            st.session_state["dp_open_next"] = processor["id"]
            st.switch_page("modules/processors.py")
    for number, name in enumerate(missing):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(_('**{plain}** :orange-badge[not in Processors and transfers yet]').format(plain=plain(name)))
        if right.button(_("Add"), key=wkey(f"reg_dp_add_{activity['id']}_{number}"),
                        icon=":material/add:",
                        help=_("Creates the data processor, linked to this activity, and opens it.")):
            new_id = storage.add_processor(db, activity["org_id"], ui.current_user(), name,
                                           activity_ids=[activity["id"]])
            st.session_state["dp_open_next"] = new_id
            st.session_state["dp_flash"] = {"area": "saved", "text": f"{name} added from "
                                            f"RoPA {activity['ref']}. Complete its entry."}
            st.switch_page("modules/processors.py")


def security_summary(activity: dict) -> None:
    """Section 4, read-only: the measures recorded in Security (the single source) that
    protect this activity, and its protection need (OPDo art. 1 para. 2)."""
    if not activity.get("id"):
        st.caption(_("Measures are recorded once for the whole organisation in Security. Save "
                   "this activity first; then it shows the measures that protect it."))
        return
    org_id = activity["org_id"]
    context = storage.security_context(db, org_id)
    rows = ui_lang.tr(sec.rows(context, storage.security_answers(db, org_id),
                    storage.list_security_custom(db, org_id)))
    line = next((n for n in sec.needs(context, storage.protection_overrides(db, org_id))
                 if n["activity"]["id"] == activity["id"]), None)
    if line:
        why = line["override"]["reason"] if line["override"] else "; ".join(line["reasons"])
        st.markdown(_('Protection need: **{value}** :gray[({plain})]').format(value=sec.NEED_LABELS[line['level']], plain=plain(why)))
    measures = ui_lang.tr(sec.activity_measures(rows, activity["id"]))
    if measures:
        for row in measures:
            badge = ":orange-badge[to confirm]" if row["imported"] else (
                ":orange-badge[partly]" if row["answer"] == "partly" else "")
            st.markdown(f"- {plain(row['question'].rstrip('?'))} {badge}")
    else:
        st.caption(_("No measure recorded in Security yet."))
    st.caption(_("Recorded once for the whole organisation in Security, not here. Use the "
               "button Open Security below the form to change them."))


def security_link(activity: dict) -> None:
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.markdown(_("**Security measures of this activity** :gray[(FADP art. 8, kept in "
                  "Security)]"))
    if right.button(_("Open Security"), key=wkey(f"reg_sec_open_{activity['id']}"),
                    icon=":material/open_in_new:"):
        st.switch_page("modules/security.py")


def organisation_form(key: str, org=None) -> dict:
    """Organisation fields; returns the values entered."""
    org = dict(org) if org else {}
    left, right = st.columns(2)
    forms = list(rc.LEGAL_FORMS)
    values = {
        "name": left.text_input(_("Name"), org.get("name", ""), key=f"{key}_name"),
        "legal_form": right.selectbox(_("Legal form"), forms, key=f"{key}_form",
                                      index=forms.index(org.get("legal_form", "association")),
                                      format_func=ui_lang.labels(rc.LEGAL_FORMS)),
    }
    roles = list(rc.ROLES)
    values["role"] = st.radio(_(rc.ROLE_QUESTION), roles, format_func=ui_lang.labels(rc.ROLES),
                              key=f"{key}_role", horizontal=True, help=_(rc.ROLE_HELP),
                              index=roles.index(org.get("role") or "controller"))
    left, right = st.columns(2)
    values["address"] = left.text_input(_("Address"), org.get("address") or "",
                                        key=f"{key}_address")
    places = localities.load()
    if places:  # official directory available: pick from it, typing filters the list
        current = localities.find(org.get("postcode") or "", org.get("town") or "")
        place = right.selectbox(_("Postcode and town"), places, format_func=localities.label,
                                index=places.index(current) if current else None,
                                placeholder=_("Type a postcode or a town"), key=f"{key}_place",
                                help=_('Official list of Swiss localities ({source}).').format(source=localities.SOURCE))
        values.update(dict(zip(("postcode", "town", "canton"), place or ("", "", ""))))
    else:  # no directory file: free text, checked on save
        values["postcode"] = right.text_input(_("Postcode"), org.get("postcode") or "",
                                              key=f"{key}_postcode", max_chars=4)
        values["town"] = left.text_input(_("Town"), org.get("town") or "", key=f"{key}_town")
        cantons = ["", *localities.CANTONS]
        values["canton"] = right.selectbox(_("Canton"), cantons, key=f"{key}_canton",
                                           index=cantons.index(org.get("canton") or ""), format_func=_)
    values.update({
        "contact_email": left.text_input(_("Contact e-mail"), org.get("contact_email") or "",
                                         key=f"{key}_email"),
        "contact_phone": right.text_input(_("Contact phone"), org.get("contact_phone") or "",
                                          key=f"{key}_phone"),
        "responsible_name": left.text_input(
            _("Responsible person (e.g. president, director)"), org.get("responsible_name") or "",
            key=f"{key}_responsible"),
        "uid_number": right.text_input(_("UID number (CHE-…)"), org.get("uid_number") or "",
                                       key=f"{key}_uid"),
        "adviser_name": left.text_input(_("Data protection adviser (optional, FADP art. 10)"),
                                        org.get("adviser_name") or "", key=f"{key}_adviser"),
        "adviser_company": right.text_input(_("Adviser's company (if external)"),
                                            org.get("adviser_company") or "",
                                            key=f"{key}_adviser_company"),
        "adviser_email": left.text_input(_("Adviser's e-mail"), org.get("adviser_email") or "",
                                         key=f"{key}_adviser_email"),
        "eu_representative": right.text_input(
            _("EU representative (only if the GDPR applies and there is no EU office)"),
            org.get("eu_representative") or "", key=f"{key}_eu_rep"),
    })
    languages = list(i18n.LANGUAGES)
    values["document_language"] = left.selectbox(
        _("Language of documents"), languages, format_func=i18n.LANGUAGES.get,
        key=f"{key}_doclang", index=languages.index(storage.document_language(org)),
        help=_("Default language of the privacy notice, consent forms, letters and reports. "
             "Each document can still be made in another language."))
    answers = list(ANSWERS)
    values["gdpr_applies"] = right.selectbox(
        _("Does the GDPR apply?"), answers, format_func=ui_lang.labels(ANSWERS), key=f"{key}_gdpr",
        index=answers.index(org.get("gdpr_applies", rc.UNSURE)),
        help=_("Usually yes if the organisation is established in the EU, offers its services to "
             "people in the EU or monitors their behaviour (GDPR art. 3). A person decides."))
    return values


def draft_register(org, activities, actor) -> None:
    """Suggest catalogue activities from a description; a person ticks and confirms."""
    st.info(_("This feature uses AI. The AI only suggests activities; you decide which ones to "
            "keep and check every draft entry before you save it."), icon=":material/smart_toy:")
    st.caption(_("Describe the organisation in a few sentences. The local AI and fixed keyword "
               "rules suggest typical activities from the Castrum DPO catalogue; you tick the ones "
               "that apply. Ticked activities become draft entries with prefilled fields to adapt."))
    description = st.text_area(
        _("What does your organisation do?"), key=wkey("reg_draft_text"),
        max_chars=registre_ai.MAX_DESCRIPTION,
        placeholder=_("e.g. Association in Lausanne giving social aid to migrants, with 40 "
                    "volunteers. We receive donations and send a newsletter."))
    if st.button(_("Suggest activities"), key=wkey("reg_draft_suggest"), icon=":material/auto_awesome:"):
        if not description.strip():
            st.error(_("Describe the organisation first."))
        else:
            rules = registre_ai.keyword_activities(description, org["legal_form"])
            with st.spinner(_("Asking the local model…")):
                try:
                    ai_keys = registre_ai.suggest_activities(description, org["legal_form"])
                    note = ""
                except registre_ai.AIUnavailable as error:
                    ai_keys, note = [], _("{error}. These suggestions come from keyword rules only.").format(
                        error=ui_lang.err(error))
            previous = st.session_state.get("reg_draft", {})
            st.session_state["reg_draft"] = {"org": org["id"], "ai": ai_keys, "rules": rules,
                                             "note": note, "round": previous.get("round", 0) + 1}
    draft = st.session_state.get("reg_draft")
    if draft and draft["org"] != org["id"]:
        draft = None
    if draft and draft["note"]:
        st.warning(_(draft["note"]))
    existing = {a["name"].casefold() for a in activities}
    round_ = draft["round"] if draft else 0
    selected = []
    columns = st.columns(2)
    for position, key in enumerate(catalogue.entries_for(org["legal_form"])):
        entry = ui_lang.tr(catalogue.CATALOGUE)[key]
        sources = [label for label, keys in (("AI", draft["ai"] if draft else []),
                                             ("keywords", draft["rules"] if draft else []))
                   if key in keys]
        present = entry["name"].casefold() in existing
        column = columns[position % 2]
        if column.checkbox(_(entry["name"]), value=bool(sources) and not present, disabled=present,
                           key=wkey(f"reg_draft_{key}_{round_}"), help=_(entry["purpose"])):
            selected.append(key)
        notes = []
        if present:
            notes.append(_("already in the record"))
        elif sources:
            notes.append(_("suggested by {sources}").format(sources=_(" and ").join(sources)))
        if entry.get("check_sensitive"):
            notes.append("check for sensitive data")
        if notes:
            text = ", ".join(notes)
            column.caption(text[0].upper() + text[1:])
    if st.button(_("Add selected as draft entries"), type="primary", key=wkey("reg_draft_add"),
                 disabled=not selected):
        try:
            for key in selected:
                fiche = i18n.translated(catalogue.draft_fiche(key),  # in the documents' language
                                        storage.document_language(org))
                storage.add_activity(db, org["id"], actor, fiche.pop("name"), fiche.pop("purpose"),
                                     **fiche)
            st.session_state.pop("reg_draft", None)
            flash("activities", _("{count} draft entry(ies) added. Open each one to adapt it.")
                  .format(count=len(selected)))
            st.rerun()
        except ValueError as error:
            st.error(ui_lang.err(error))


def sensitive_flags(activity, actor) -> None:
    """Warn when the entry's text points at sensitive data that is neither ticked nor dismissed."""
    flags = registre_ai.open_flags(activity)
    if not flags:
        return
    lines = [f"- **{rc.SENSITIVE_CATEGORIES[key]}**: found "
             + ", ".join(f"“{plain(term)}”" for term in terms) for key, terms in flags.items()]
    st.warning(_("This entry probably contains sensitive data (FADP art. 5 let. c). You decide; "
               "the choice is recorded in the journal.\n\n") + "\n".join(lines),
               icon=":material/warning:")
    mark, dismiss, _spare = st.columns([1, 1, 3])
    if mark.button(_("Mark as sensitive"), key=f"reg_flag_mark_{activity['id']}"):
        change = {"sensitive": [k for k in rc.SENSITIVE_CATEGORIES
                                if k in activity["sensitive"] or k in flags]}
        message = _("Marked as sensitive data.")
    elif dismiss.button(_("Not sensitive"), key=f"reg_flag_dismiss_{activity['id']}"):
        change = {"sensitive_dismissed": [k for k in rc.SENSITIVE_CATEGORIES
                                          if k in activity["sensitive_dismissed"] or k in flags]}
        message = _("Recorded as not sensitive.")
    else:
        return
    try:
        storage.update_activity(db, activity["org_id"], activity["id"], actor, **change)
        flash("activity", message)
        st.rerun()
    except ValueError as error:
        st.error(ui_lang.err(error))


def summary(org_id: str, activities: list) -> None:
    """Key figures at the top of the page."""
    last = storage.latest_register_check(db, org_id)
    duty = _(DECISION_LABELS.get(last["decision"], last["decision"])) if last else _("Not checked")
    cards = st.columns(5)
    cards[0].metric(_("Record duty"), duty,
                    help=_('Last confirmed check: {value}').format(value=last['confirmed_at'][:10]) if last else
                    _("Answer the questions in the Obligation check tab."))
    cards[1].metric(_("Activities"), len(activities))
    cards[2].metric(_("Active"), sum(a["status"] == "active" for a in activities))
    cards[3].metric(_("With sensitive data"), sum(bool(a["sensitive"]) for a in activities))
    cards[4].metric(_("Disclosed abroad"), sum(bool(a["transfers"]) for a in activities))


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Record of Processing Activities (RoPA)</div>'),
                unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()  # chosen in the top bar, see ui.org_switcher
    org = storage.get_organisation(db, org_id)
    top_left, top_right = st.columns([3, 2])
    top_left.markdown(f"#### {plain(org['name'])}")
    role_ref = {"controller": N_("FADP art. 12 para. 2 let. a"),
                "processor": N_("FADP art. 12 para. 3")}.get(
        org["role"], N_("FADP art. 12 para. 2 let. a and para. 3"))
    top_left.caption(_("{legal_form} · {address} · {role} ({ref}), details in the Organisation "
                       "tab").format(
        legal_form=_(rc.LEGAL_FORMS.get(org["legal_form"], org["legal_form"])),
        address=(plain(storage.controller_line(org).split(", ", 1)[1])
                 if ", " in storage.controller_line(org) else _("address not entered yet")),
        role=_(rc.ROLES[org["role"] or "controller"]).lower(), ref=_(role_ref)))
    actor = ui.current_user()  # recorded in the journal with every change
    top_right.caption(_('Changes are recorded in the journal as **{plain}**.').format(plain=plain(actor)))
    activities = storage.list_activities(db, org_id)
    summary(org_id, activities)
    show_flash("top")

    tab_names = [_(":material/fact_check: Obligation check"), _(":material/list_alt: Activities"),
                 _(":material/apartment: Organisation"), _(":material/history: Journal")]
    # First tab shown: the obligation check while the record is empty, the activities once
    # there are some, or when another page links to one activity (e.g. Processors).
    # The user menu's "Edit details" opens the Organisation tab.
    open_activities = bool(activities) or st.session_state.get("reg_from_link")
    open_org = st.session_state.pop("reg_open_org", False)
    first = tab_names[2] if open_org else tab_names[1] if open_activities else tab_names[0]
    tab_check, tab_activities, tab_org, tab_log = st.tabs(
        tab_names, default=first, key=wkey("reg_tabs") + (
            "_org" if open_org else "_link" if st.session_state.get("reg_from_link") else ""))
    st.session_state.pop("reg_from_link", None)

    # --- Step 1: is a record required? ---------------------------------------------------------
    with tab_check:
        last = storage.latest_register_check(db, org_id)
        with st.expander(_("When is a record required?"), expanded=last is None,
                         icon=":material/help:"):
            with st.container(key="reg_help"):  # smaller text, see app.py
                st.markdown(_(rc.help_text(org["legal_form"])))
                st.caption(_(rc.LEGAL_REFERENCES))
        questions, result = st.columns([3, 2], gap="large")

        with questions:
            with card("reg_card_1", _("1. Collaborators"), _("Ordinance on Data Protection, OPDo art. 24")):
                st.caption(_("Count the people who work for the organisation on 1 January of the "
                           "reference year."))
                year = st.number_input(_("Reference year"), 2023, 2100, date.today().year,
                                       key=wkey("reg_year"))
                counts = {}
                columns = st.columns(4)
                previous = last["headcount"] if last else {}
                for position, (key, label, counted, basis) in enumerate(rc.HEADCOUNT_TYPES):
                    counts[key] = columns[position % 4].number_input(
                        _(label), 0, 100000, int(previous.get(key, 0)), key=wkey(f"reg_count_{key}"),
                        help=(_("Counted. ") if counted else _("Not counted. ")) + _('Basis: {basis}.').format(basis=basis))
                depends = [key for key, *_ in rc.HEADCOUNT_TYPES if key in rc.DEPENDS]
                type_labels = {key: label for key, label, *_ in rc.HEADCOUNT_TYPES}
                excluded = st.multiselect(
                    _("Leave out (only if their working relationship does not make them "
                    "collaborators)"), depends, format_func=ui_lang.labels(type_labels), key=wkey("reg_excluded"))
                total = rc.total_collaborators(counts, set(excluded))
                st.markdown(_('Total counted: **{total}** collaborators (threshold {threshold}; members who only pay a fee are not counted).').format(total=total, threshold=rc.THRESHOLD))

            with card("reg_card_2", _("2. Sensitive data on a large scale?"), _("OPDo art. 24 let. a")):
                ticked = {key for a in activities for key in a["sensitive"]}
                short = {key: label.split(",")[0] for key, label in rc.SENSITIVE_CATEGORIES.items()}
                marked = [f"{a['ref']} ({', '.join(short[k] for k in a['sensitive'])})"
                          for a in activities if a["sensitive"]]
                unchecked = [a["ref"] for a in activities if registre_ai.open_flags(a)]
                if marked:
                    st.markdown(_("Entries with sensitive data: ") + plain("; ".join(marked)))
                if unchecked:
                    st.warning(_("Possible sensitive data not yet reviewed in {entries}. Open the entry in Activities to "
                               "decide.").format(entries=", ".join(unchecked)), icon=":material/warning:")
                with st.popover(_("Help me decide"), icon=":material/help:"):
                    st.caption(_("There is no number in the law. Answer these questions; the tool "
                               "gives a hint, you decide."))
                    categories = st.multiselect(
                        _("Which sensitive data do you process?"), list(rc.SENSITIVE_CATEGORIES),
                        [key for key in rc.SENSITIVE_CATEGORIES if key in ticked],
                        format_func=ui_lang.labels(rc.SENSITIVE_CATEGORIES),
                        key=wkey("reg_hint_cat_" + "-".join(sorted(ticked))),
                        help=_("Prefilled from the sensitive data ticked in the entries."))
                    regular = st.checkbox(_("Regularly and continuously (not only in isolated "
                                          "cases)"), key=wkey("reg_hint_regular"))
                    people = st.number_input(_("About how many people are concerned?"), 0,
                                             10000000, 0, key=wkey("reg_hint_people"))
                    st.markdown(_('Hint: {value}').format(value=HINT_TEXT[rc.large_scale_hint(set(categories), regular)]))
                    if people:
                        st.caption(_('{people} people concerned. Also consider the volume per person, how long and how widely the data are processed.').format(people=people))
                sensitive = st.radio(_("Does the organisation process sensitive data on a large "
                                     "scale?"), list(ANSWERS), format_func=ui_lang.labels(ANSWERS),
                                     horizontal=True, key=wkey("reg_sensitive"))

            with card("reg_card_3", _("3. High-risk profiling?"), _("OPDo art. 24 let. b")):
                profiling = st.radio(
                    _("Does the organisation combine data to assess essential aspects of people's "
                    "personality automatically (high-risk profiling, FADP art. 5 let. g)?"),
                    list(ANSWERS), format_func=ui_lang.labels(ANSWERS), horizontal=True, key=wkey("reg_profiling"))

            gdpr_answers = {"art9": rc.UNSURE, "occasional": rc.UNSURE, "risk": rc.UNSURE}
            if org["gdpr_applies"] != rc.NO:
                with card("reg_card_4", _("4. GDPR"), _("art. 30 para. 5")):
                    gdpr_answers["art9"] = st.radio(
                        _("Special categories (GDPR art. 9) or criminal data (art. 10)?"),
                        list(ANSWERS), format_func=ui_lang.labels(ANSWERS), horizontal=True,
                        key=wkey("reg_gdpr_art9"))
                    gdpr_answers["occasional"] = st.radio(
                        _("Is all processing only occasional? (A member list kept all year is "
                        "not.)"), list(ANSWERS), format_func=ui_lang.labels(ANSWERS), horizontal=True,
                        key=wkey("reg_gdpr_occ"))
                    gdpr_answers["risk"] = st.radio(
                        _("Is the processing likely to result in a risk to people's rights?"),
                        list(ANSWERS), format_func=ui_lang.labels(ANSWERS), horizontal=True,
                        key=wkey("reg_gdpr_risk"))

        nlpd = ui_lang.tr(rc.check_nlpd(org["legal_form"], total, sensitive, profiling))
        gdpr = ui_lang.tr(rc.check_gdpr(org["gdpr_applies"], total, gdpr_answers["art9"],
                             gdpr_answers["occasional"], gdpr_answers["risk"]))
        with result:
            with card("reg_card_result", _("Result")):
                st.markdown(_('Suggestion, Swiss law (FADP art. 12, OPDo art. 24): {value}').format(value=STATUS_TEXT[nlpd.status]))
                show_reasons(nlpd.reasons)
                if nlpd.scope == "risky_only":
                    st.caption(_("Only the activities with large-scale sensitive data or high-risk "
                               "profiling must be in the record; recording the others is "
                               "recommended."))
                st.markdown(_('Suggestion, GDPR: {value}').format(value=STATUS_TEXT[gdpr.status]))
                show_reasons(gdpr.reasons)
                st.divider()
                decisions = [rc.REQUIRED, rc.EXEMPT, rc.TO_REVIEW, rc.OUT_OF_SCOPE]
                decision = st.selectbox(_("Your decision (Swiss law)"), decisions,
                                        index=decisions.index(nlpd.status),
                                        format_func=ui_lang.labels(DECISION_LABELS),
                                        key=wkey(f"reg_decision_{nlpd.status}"))  # resets with suggestion
                note = st.text_input(_("Note (required if your decision differs from the "
                                     "suggestion)"), key=wkey("reg_note"))
                if st.button(_("Confirm and save"), type="primary", key="reg_save_check",
                             width="stretch", icon=":material/check:"):
                    try:
                        storage.save_register_check(
                            db, org_id, actor, int(year), counts, sensitive, profiling,
                            set(excluded), gdpr_answers["art9"], gdpr_answers["occasional"],
                            gdpr_answers["risk"], decision, note)
                        flash("check", _('Check saved: {lower} ({year}).').format(lower=DECISION_LABELS[decision].lower(), year=int(year)))
                        st.rerun()
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
                show_flash("check")
                st.caption(_(rc.LEGAL_REFERENCES))
                if last:
                    st.caption(_('Last confirmed check ({reference_year}): {get}, {collaborators} collaborators, by {plain} on {value}.').format(reference_year=last['reference_year'], get=DECISION_LABELS.get(last['decision'], last['decision']), collaborators=last['collaborators'], plain=plain(last['confirmed_by']), value=last['confirmed_at'][:10]))

    # --- Step 2: one entry per processing activity ---------------------------------------------
    with tab_activities:
        show_flash("activities")
        if activities:
            table = pd.DataFrame([{
                N_("Ref"): a["ref"], N_("Activity"): a["name"], N_("Purpose"): a["purpose"],
                N_("Sensitive"): N_("yes") if a["sensitive"] else (
                    N_("to check") if registre_ai.open_flags(a) else N_("no")),
                N_("Abroad"): ", ".join(
                    f"{t['country']} ({_(rc.ADEQUACY_LABELS[rc.adequacy(t['country'])[0]]).lower()})"
                    for t in a["transfers"]) or "-",
                N_("Status"): rc.ACTIVITY_STATUSES[a["status"]], N_("Created"): a["created_at"][:10],
                N_("Updated"): a["updated_at"][:10],
            } for a in activities])
            ui.dataframe(table, hide_index=True, width="stretch", key=wkey("reg_table"),
                         selection_mode="single-row",
                         on_select=partial(open_selected_row, [a["id"] for a in activities]))
            st.caption(_("Tick the box at the start of a row to open that activity below."))
        else:
            st.info(_("No activity recorded yet. Start from a description below, add an example, "
                    "or create a new entry."), icon=":material/info:")

        tools = st.columns(4)
        check = storage.latest_register_check(db, org_id)
        stamp = date.today().isoformat()
        security_rows = storage.security_rows(db, org_id)  # let. f comes from Security
        doc_lang = storage.document_language(org)
        exported = [dict(a, security_text=sec.ropa_text(security_rows, a["id"], doc_lang))
                    for a in activities]
        tools[0].download_button(
            _("Export Excel"), registre_export.to_xlsx(org, exported, check, doc_lang),
            file_name=f"ropa_{stamp}.xlsx", key="reg_export_xlsx", width="stretch",
            icon=":material/table_view:",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click=ui.log_export, args=("RoPA Excel",))
        tools[1].download_button(_("Export PDF"), registre_export.to_pdf(org, exported, check, doc_lang),
                                 file_name=f"ropa_{stamp}.pdf", mime="application/pdf",
                                 key="reg_export_pdf", width="stretch",
                                 icon=":material/picture_as_pdf:",
                                 on_click=ui.log_export, args=("RoPA PDF",))
        if tools[2].button(_("Add an example"), key="reg_example", width="stretch",
                           icon=":material/lightbulb:",
                           help=_("A fictional example to adapt, as in the CNIL template (tab 4).")):
            try:
                example = i18n.translated(rc.example_activity(org["legal_form"]),
                                          storage.document_language(org))
                st.session_state["reg_activity_next"] = storage.add_activity(
                    db, org_id, actor, example.pop("name"), example.pop("purpose"), **example)
                flash("activity", _("Example added. Adapt it to your organisation."))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        if tools[3].button(_("New activity"), key="reg_new", width="stretch", icon=":material/add:"):
            st.session_state["reg_activity_next"] = "new"
            st.rerun()
        st.caption(_("The FDPIC can ask for the record during an investigation (FADP art. 49 "
                   "para. 3, art. 50); these exports give a copy to send. There is no duty to send "
                   "it otherwise (only federal bodies declare theirs, art. 12 para. 4)."))

        with st.expander(_("Draft the record from a description :violet-badge[:material/info: Uses AI]"),
                         expanded=not activities,
                         icon=":material/auto_awesome:"):
            draft_register(org, activities, actor)

        choices = ["new"] + [a["id"] for a in activities]
        if "reg_activity_next" in st.session_state:  # open a newly created activity
            st.session_state[wkey("reg_activity")] = st.session_state.pop("reg_activity_next")
        names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
        chosen = st.selectbox(_("Open"), choices, key=wkey("reg_activity"),
                              format_func=lambda key: _("＋ New activity") if key == "new" else _(names[key]))
        current = (storage.get_activity(db, org_id, chosen) if chosen != "new"
                   else dict(EMPTY_ACTIVITY))

        entry_title = (_("New activity") if chosen == "new"
                       else f"{current['ref']} · {current['name']}")
        entry_note = "" if chosen == "new" else rc.ACTIVITY_STATUSES[current["status"]]
        with card(f"reg_entry_{chosen}", entry_title, entry_note):
            if chosen != "new":
                st.caption(_('Last updated {replace} by {plain}').format(replace=current['updated_at'][:16].replace('T', ' '), plain=plain(accounts.who(db, current['updated_by']))))
            show_flash("activity")
            if chosen != "new":
                sensitive_flags(current, actor)
                gaps = ui_lang.tr(rc.consent_gaps(current))
                if gaps:
                    st.warning(_("This activity is based on consent. Still to record: {fields} (section 6, {reference})."
                               ).format(fields=", ".join(_(rc.CONSENT_FIELDS[g]) for g in gaps),
                                        reference=_(rc.CONSENT_REFERENCE)),
                               icon=":material/how_to_reg:")
            with st.popover(_("How to fill in an entry"), icon=":material/help:"):
                st.markdown(_(rc.FICHE_HELP_EN))
                st.caption(_(rc.LEGAL_REFERENCES))

            with st.form(f"activity_{chosen}", border=False):
                with subsection(1, _("Activity and purpose"), _("FADP art. 12 para. 2 let. b")):
                    left, right = st.columns([3, 1])
                    name = left.text_input(_("Name of the activity"), current["name"])
                    statuses = list(rc.ACTIVITY_STATUSES)
                    status = right.selectbox(_("Status"), statuses,
                                             index=statuses.index(current["status"]),
                                             format_func=ui_lang.labels(rc.ACTIVITY_STATUSES))
                    purpose = st.text_input(_("Main purpose (FADP art. 12 para. 2 let. b)"),
                                            current["purpose"])
                    sub_purposes = st.text_area(_("Sub-purposes, one per line"),
                                                "\n".join(current["sub_purposes"]), height=100)
                    left, right = st.columns(2)
                    role = left.selectbox(_("Role in this activity"), ["controller", "processor"],
                                          index=["controller", "processor"].index(current["role"]),
                                          format_func=ui_lang.labels(rc.ROLES))
                    controller = right.text_input(
                        _("Data controller (only for a data processor entry, art. 12 para. 3)"),
                        current["controller_name"] or "")
                    joint = st.text_input(_("Joint data controllers, separated by commas (if any)"),
                                          ", ".join(current["joint_controllers"]))

                with subsection(2, _("People and data"), _("FADP art. 12 para. 2 let. c and e")):
                    subjects = st.multiselect(
                        _("Categories of people"),
                        labels(rc.DATA_SUBJECTS, rc.subject_order(org["legal_form"])),
                        labels(rc.DATA_SUBJECTS, current["data_subjects"]), format_func=_)
                    subjects_note = st.text_input(_("Details on the people"),
                                                  current["data_subjects_note"] or "")
                    category_rows = pd.DataFrame(
                        [{N_("Category"): rc.DATA_CATEGORIES[row["category"]],
                          N_("Description"): row.get("description", ""),
                          N_("Retention"): row.get("retention", "")}
                         for row in current["data_categories"]],
                        columns=["Category", "Description", "Retention"])
                    st.caption(_("Categories of personal data and how long they are kept. Click the "
                               "empty row to add one."))
                    edited_categories = ui.data_editor(
                        category_rows, num_rows="dynamic", hide_index=True, width="stretch",
                        column_config={N_("Category"): st.column_config.SelectboxColumn(
                            options=list(rc.DATA_CATEGORIES.values()), required=True),
                            N_("Retention"): st.column_config.TextColumn(
                                help=_("Period or criteria, if possible (let. e)"))})
                    sensitive_data = st.multiselect(
                        _("Sensitive data (FADP art. 5 let. c)"), list(rc.SENSITIVE_CATEGORIES.values()),
                        labels(rc.SENSITIVE_CATEGORIES, current["sensitive"]), format_func=_)

                with subsection(3, _("Recipients"), _("FADP art. 12 para. 2 let. d")):
                    st.caption(_("Name each data processor in the description. After saving, "
                               "they appear under “Data processors of this activity” at the end "
                               "of this entry, linked to Processors and transfers."))
                    recipient_rows = pd.DataFrame(
                        [{N_("Type"): rc.RECIPIENTS[row["type"]], N_("Description"): row.get("detail", "")}
                         for row in current["recipients"]], columns=["Type", "Description"])
                    edited_recipients = ui.data_editor(
                        recipient_rows, num_rows="dynamic", hide_index=True, width="stretch",
                        column_config={
                            N_("Type"): st.column_config.SelectboxColumn(
                                options=list(rc.RECIPIENTS.values()), required=True),
                            N_("Description"): st.column_config.TextColumn(
                                help=_("Who exactly, e.g. the committee, a newsletter provider in "
                                     "Switzerland"))})
                    recipients_note = st.text_input(_("General note on recipients (optional)"),
                                                    current["recipients_note"] or "")

                with subsection(4, _("Security measures"), _("FADP art. 12 para. 2 let. f")):
                    security_summary(current)

                with subsection(5, _("Disclosure abroad"), _("FADP art. 12 para. 2 let. g")):
                    st.caption(_("Countries with adequate protection (OPDo annex 1, state 1 December 2025): {countries}. "
                               "United States: only organisations certified under the Swiss-US "
                               "Data Privacy Framework.").format(
                                   countries=", ".join(_(c) for c in rc.ADEQUATE_COUNTRIES_EN)))
                    st.caption(_(rc.NOT_ADEQUATE_HELP))
                    transfer_rows = pd.DataFrame(
                        [{N_("Recipient"): row.get("recipient", ""), N_("Country"): row["country"],
                          N_("Safeguard"): rc.SAFEGUARDS[row["safeguard"]], N_("Note"): row.get("note", "")}
                         for row in current["transfers"]],
                        columns=["Recipient", "Country", "Safeguard", "Note"])
                    edited_transfers = ui.data_editor(
                        transfer_rows, num_rows="dynamic", hide_index=True, width="stretch",
                        column_config={N_("Safeguard"): st.column_config.SelectboxColumn(
                            options=list(rc.SAFEGUARDS.values()), required=True)})
                    for row in current["transfers"]:
                        status_key, adequacy_note = ui_lang.tr(rc.adequacy(row["country"]))
                        st.caption(f"{plain(row['country'])}: {rc.ADEQUACY_LABELS[status_key]}. "
                                   f"{adequacy_note}")

                with subsection(6, _("Consent"), rc.CONSENT_REFERENCE):
                    st.caption(_("If people give their consent for this activity (e.g. newsletter, "
                               "photos, non-essential cookies), you must be able to show it and "
                               "they must be able to withdraw it as easily as they gave it. "
                               "Record where the consents are kept, not who consented: the tool "
                               "keeps no list of people."))
                    choices = list(rc.CONSENT_CHOICES)
                    consent = st.selectbox(
                        _("Is this activity based on consent?"), choices,
                        index=choices.index(current.get("consent") or ""),
                        format_func=ui_lang.labels(rc.CONSENT_CHOICES))
                    consent_where = st.text_input(
                        _("Where are the consents kept?"), current.get("consent_where") or "",
                        placeholder=_("e.g. in the newsletter tool, the cookie banner tool, "
                                    "signed forms in a folder"))
                    left, right = st.columns(2)
                    consent_withdraw = left.text_input(
                        _("How can people withdraw their consent?"),
                        current.get("consent_withdraw") or "",
                        placeholder=_("e.g. link in every newsletter, e-mail to info@..."))
                    consent_proof = right.text_input(
                        _("How can you show that a person consented?"),
                        current.get("consent_proof") or "",
                        placeholder=_("e.g. the tool keeps date and time of each sign-up"))

                st.divider()
                owner = st.text_input(_("Owner in the organisation"), current["owner"] or "")
                submitted = st.form_submit_button(
                    _("Save activity"), type="primary", icon=":material/save:")

            show_flash("activity_saved")  # next to the button that saved
            if submitted:
                safeguard_keys = {label: key for key, label in rc.SAFEGUARDS.items()}
                category_keys = {label: key for key, label in rc.DATA_CATEGORIES.items()}
                recipient_keys = {label: key for key, label in rc.RECIPIENTS.items()}
                fields = {
                    "status": status, "role": role, "controller_name": controller,
                    "sub_purposes": [line.strip() for line in sub_purposes.splitlines()
                                     if line.strip()],
                    "data_subjects": keys_of(rc.DATA_SUBJECTS, subjects),
                    "data_subjects_note": subjects_note,
                    "data_categories": [
                        {"category": category_keys.get(row["Category"]),
                         "description": cell(row["Description"]),
                         "retention": cell(row["Retention"])}
                        for row in edited_categories.to_dict("records") if cell(row["Category"])],
                    "sensitive": keys_of(rc.SENSITIVE_CATEGORIES, sensitive_data),
                    "recipients": [
                        {"type": recipient_keys.get(row["Type"]), "detail": cell(row["Description"])}
                        for row in edited_recipients.to_dict("records") if cell(row["Type"])],
                    "recipients_note": recipients_note,
                    "transfers": [
                        {"recipient": cell(row["Recipient"]), "country": cell(row["Country"]),
                         "safeguard": safeguard_keys.get(cell(row["Safeguard"])),
                         "note": cell(row["Note"])}
                        for row in edited_transfers.to_dict("records")
                        if cell(row["Country"]) or cell(row["Recipient"])],
                    "owner": owner, "consent": consent, "consent_where": consent_where,
                    "consent_withdraw": consent_withdraw, "consent_proof": consent_proof,
                    "joint_controllers": [part.strip() for part in joint.split(",")
                                          if part.strip()],
                }
                try:
                    if chosen == "new":
                        new_id = storage.add_activity(db, org_id, actor, name, purpose, **fields)
                        st.session_state["reg_activity_next"] = new_id
                        ref = storage.get_activity(db, org_id, new_id)["ref"]
                        flash("activity_saved", _('Activity saved as {ref}.').format(ref=ref))
                    else:
                        before = storage.get_activity(db, org_id, chosen)["updated_at"]
                        storage.update_activity(db, org_id, chosen, actor, name=name,
                                                purpose=purpose, **fields)
                        changed = storage.get_activity(db, org_id, chosen)["updated_at"] != before
                        flash("activity_saved", _('{ref} saved.').format(ref=current['ref']) if changed
                              else _("Nothing changed, so nothing was saved."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

            if chosen != "new":
                processor_links(current)
                security_link(current)

    # --- Organisation details ------------------------------------------------------------------
    with tab_org:
        show_flash("organisation")
        with st.form("edit_org"):
            values = organisation_form(wkey("edit"), org)  # fresh fields per organisation
            if st.form_submit_button(_("Save organisation"), type="primary", icon=":material/save:"):
                try:
                    storage.update_organisation(db, org_id, actor, **values)
                    flash("organisation", _("Organisation saved."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

        st.caption(_("Members, a new organisation and deleting this one: user menu, top right "
                   "of the bar."))

    with tab_log:
        events = storage.list_registre_events(db, org_id)
        ui.dataframe(pd.DataFrame([dict(event, actor=accounts.who(db, event["actor"]),
                                       action=accounts.humanize(db, event["action"]))
                                   for event in reversed(events)],
                                  columns=["at", "actor", "action"]).rename(
                         columns={"at": N_("When"), "actor": N_("Who"), "action": N_("What")}),
                     hide_index=True, width="stretch")
