"""Castrum DPO, module Processors and transfers: data processors (FADP art. 9) and
disclosures of personal data abroad (FADP art. 16 and 17).

One entry per data processor: what it does, which data, where the data is stored and from where
it can be accessed, the contract, security, sub-processors and the safeguard for countries
without adequate protection. The rules in processors.py suggest what is missing; a person
decides. Learning prototype, synthetic data only. All text in English for now.
"""
import re
from datetime import date
from functools import partial

import pandas as pd
import streamlit as st

import accounts
import i18n
import library as lib
import processors as pr
import registre_check as rc
import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_

db = storage.connect()

LEVEL_BADGES = {pr.ACTION: _(":red-badge[Action needed]"), pr.CHECK: _(":orange-badge[To check]"),
                pr.INFO: _(":blue-badge[Note]")}
EMPTY = {"name": "", "service_type": "other", "service": "", "contact": "",
         "data_categories": [], "data_other": "", "hosting_country": pr.SWITZERLAND,
         "provider_country": "",
         "access_countries": [], "safeguard": "", "contract_status": "missing",
         "contract_date": "", "review_date": "", "security_checked": rc.UNSURE,
         "sub_processors": "unknown", "secrecy": rc.NO, "activity_ids": [], "note": ""}


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(area: str, text: str) -> None:
    st.session_state["dp_flash"] = {"area": area, "text": text}


FLASH = st.session_state.pop("dp_flash", None)
if FLASH:
    st.toast(_(FLASH["text"]), icon=":material/check_circle:")


def show_flash(area: str) -> None:
    if FLASH and FLASH["area"] == area:
        st.success(_(FLASH["text"]), icon=":material/check_circle:")


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(_(title))}**" + (f" :gray[{plain(_(note))}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_dp_{key}")


def open_selected_row(processor_ids: list) -> None:
    rows = st.session_state[wkey("dp_table")].selection.rows
    if rows:
        st.session_state["dp_open_next"] = processor_ids[rows[0]]


def dpa_box(processor: dict) -> None:
    """The agreement of this processor kept in the Document library (FADP art. 9 para. 1)."""
    document = storage.library_dpa(db, org_id, processor["id"])
    with st.container(border=True, key=wkey(f"dp_dpa_{processor['id']}")):
        st.markdown(_("**Data processing agreement in the Document library**"))
        if document is None:
            st.caption(_("No copy stored yet. Keep the signed agreement (or the provider's "
                         "online terms as PDF) in the Document library."))
        elif document["current"]:
            current = document["current"]
            st.caption(_("{ref}, version {version}, approved on {on} by {by}.").format(
                ref=document["ref"], version=current["version_no"],
                on=i18n.format_date(current["approved_at"], ui_lang.lang()),
                by=current["approved_by"]))
        else:
            st.caption(_("{ref} is waiting for approval.").format(ref=document["ref"]))
        if lib.suggest_signed(processor, document) and storage.library_may_edit(db, org_id,
                                                                               actor):
            st.info(_("An approved agreement is in the Document library, but the status above "
                      "is not \"Signed\"."), icon=":material/lightbulb:")
            if st.button(_("Set the status to Signed"), key=wkey(f"dp_dpa_sign_{processor['id']}"),
                         icon=":material/check:"):
                try:
                    storage.update_processor(
                        db, org_id, processor["id"], actor, contract_status="signed",
                        contract_date=processor["contract_date"]
                        or document["current"]["approved_at"][:10])
                    flash("saved", _("Status set to Signed."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)),
                             icon=":material/error:")
        st.page_link("modules/documents.py", label=_("Open the Document library"),
                     icon=":material/arrow_forward:")


def date_value(text: str):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def country_index(options: list, value: str):
    return options.index(value) if value in options else None


def show_findings(findings: list) -> None:
    if not findings:
        st.markdown(_(":green-badge[In order] Nothing missing according to the rules of this tool."))
    for level, sentence, reference in findings:
        st.markdown(f"{LEVEL_BADGES[level]} {sentence} :gray[({reference})]")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Processors and transfers</div>'), unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = storage.get_organisation(db, org_id)
    actor = ui.current_user()
    processors = storage.list_processors(db, org_id)
    activities = storage.list_activities(db, org_id)
    activity_names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    assessed = {p["id"]: pr.assess(p, org["gdpr_applies"]) for p in processors}

    role = org["role"] or "controller"
    st.markdown(_('{value}: **{plain}** :gray[(change in RoPA, tab Organisation)]').format(value=rc.ROLES[role], plain=plain(org['name'])))
    st.markdown(_(pr.INTRO))

    cards = st.columns(4)
    cards[0].metric(_("Data processors"), len(processors))
    cards[1].metric(_("Without contract"), sum(p["contract_status"] in ("missing", "in_progress")
                                            for p in processors))
    cards[2].metric(_("Data abroad"), sum(pr.abroad_status(p) == pr.ABROAD for p in processors))
    cards[3].metric(_("Action needed"), sum(pr.summary(f) == pr.ACTION for f in assessed.values()))

    tab_names = [_(":material/dns: Data processors"), _(":material/public: Disclosures abroad"),
                 _(":material/quiz: Questions and answers")]
    if role in pr.ACTS_AS_PROCESSOR:
        tab_names.insert(1, _(":material/handshake: Data controllers we work for"))
    tabs = st.tabs(tab_names)
    tab_list, tab_abroad, tab_faq = tabs[0], tabs[-2], tabs[-1]

    if role in pr.ACTS_AS_PROCESSOR:
        with tabs[1]:
            served = pr.controllers_served(activities, processors)
            if served:
                ui.dataframe(pd.DataFrame([{
                    N_("Data controller"): row["controller"], N_("Ref"): row["ref"],
                    N_("What we do for it"): row["activity"],
                    N_("Our sub-processors"): ", ".join(row["sub_processors"]) or "-",
                    N_("Countries abroad"): ", ".join(row["countries"]) or "-",
                } for row in served]), hide_index=True, width="stretch")
                st.caption(_("From the RoPA: activities with the role “Data processor”. "
                           "Sub-processors are the data processors of this list linked to "
                           "the activity."))
            else:
                st.info(_("No service for a data controller recorded yet. In the RoPA, add an "
                        "activity with the role “Data processor” and the data controller's "
                        "name (FADP art. 12 para. 3)."), icon=":material/info:")
            st.markdown(_(pr.PROCESSOR_DUTIES))

    with tab_list:
        show_flash("list")
        if role in pr.ACTS_AS_PROCESSOR:
            st.caption(_("This list holds the data processors your organisation uses. For the "
                       "data you handle for clients, they are sub-processors: each data "
                       "controller must authorise them (FADP art. 9 para. 3)."))
        if processors:
            table = pd.DataFrame([{
                N_("Ref"): p["ref"], N_("Data processor"): p["name"],
                N_("Service"): pr.SERVICE_TYPES[p["service_type"]],
                N_("Data stored in"): p["hosting_country"] or "-",
                N_("Abroad"): pr.ABROAD_LABELS[pr.abroad_status(p)],
                N_("Contract"): pr.CONTRACT_STATUS[p["contract_status"]],
                N_("Status"): pr.SUMMARY_LABELS[pr.summary(assessed[p["id"]])],
            } for p in processors])
            ui.dataframe(table, hide_index=True, width="stretch", key=wkey("dp_table"),
                         selection_mode="single-row",
                         on_select=partial(open_selected_row, [p["id"] for p in processors]))
            st.caption(_("Tick the box at the start of a row to open that data processor below."))
        else:
            st.info(_("No data processor recorded yet. Think of the services you use: cloud "
                    "storage, e-mail, accounting, newsletter, member software, IT support."),
                    icon=":material/info:")

        # Data processors already named in the RoPA, one click to add them here.
        suggestions = pr.ropa_suggestions(activities, processors)
        if suggestions:
            with card("ropa", _("Found in your RoPA"), f"{len(suggestions)} not in this list yet"):
                st.caption(_("Names given as data processors (section Recipients) or as "
                           "recipients abroad (section Disclosure abroad) in your RoPA."))
                for number, item in enumerate(suggestions):
                    left, right = st.columns([4, 1], vertical_alignment="center")
                    linked = ", ".join(activity_names[i] for i in item["activity_ids"])
                    where = f", {plain(item['country'])}" if item["country"] else ""
                    left.markdown(f"**{plain(item['name'])}**{where} :gray[({plain(linked)})]")
                    if right.button(_("Add"), key=wkey(f"dp_add_{number}"), icon=":material/add:"):
                        try:
                            country = item["country"]  # empty: asked for in the entry
                            new_id = storage.add_processor(
                                db, org_id, actor, item["name"], hosting_country=country,
                                safeguard=item["safeguard"] or "",
                                activity_ids=item["activity_ids"])
                            st.session_state["dp_open_next"] = new_id
                            flash("list", _('{name} added. Complete its entry below.').format(name=item['name']))
                            st.rerun()
                        except ValueError as error:
                            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

        choices = ["new"] + [p["id"] for p in processors]
        if "dp_open_next" in st.session_state:
            st.session_state[wkey("dp_open")] = st.session_state.pop("dp_open_next")
        names = {p["id"]: f"{p['ref']} · {p['name']}" for p in processors}
        chosen = st.selectbox(_("Open"), choices, key=wkey("dp_open"),
                              format_func=lambda k: _("＋ New data processor") if k == "new"
                              else _(names[k]))
        current = storage.get_processor(db, org_id, chosen) if chosen != "new" else dict(EMPTY)

        if chosen != "new":
            with card(f"check_{chosen}", _("What is missing"),
                      pr.SUMMARY_LABELS[pr.summary(assessed[chosen])]):
                show_findings(assessed[chosen])
                st.caption(_("Suggestions from fixed rules, not legal advice. You decide."))

        title = _("New data processor") if chosen == "new" else f"{current['ref']} · {current['name']}"
        with card(f"entry_{chosen}", title):
            if chosen != "new":
                st.caption(_('Last updated {replace} by {plain}').format(replace=current['updated_at'][:16].replace('T', ' '), plain=plain(accounts.who(db, current['updated_by']))))
            with st.form(wkey(f"dp_form_{chosen}"), border=False):
                st.markdown(_("**1. The service**"))
                left, right = st.columns(2)
                name = left.text_input(_("Name of the data processor"), current["name"],
                                       placeholder=_("e.g. Infomaniak, Microsoft, Bexio"))
                types = list(pr.SERVICE_TYPES)
                service_type = right.selectbox(_("Type of service"), types,
                                               index=types.index(current["service_type"]),
                                               format_func=ui_lang.labels(pr.SERVICE_TYPES))
                service = left.text_input(_("What it does for you"), current["service"] or "",
                                          placeholder=_("e.g. stores the member files"))
                contact = right.text_input(_("Contact (optional)"), current["contact"] or "",
                                           placeholder=_("address, e-mail or web page"))
                categories = st.multiselect(
                    _("Personal data it handles"), list(rc.DATA_CATEGORIES),
                    default=[c for c in current["data_categories"] if c in rc.DATA_CATEGORIES],
                    format_func=ui_lang.labels(rc.DATA_CATEGORIES))
                data_other = st.text_input(
                    _("Other kind of data (describe, if you chose Other)"),
                    current.get("data_other") or "")
                secrecy_keys = list(pr.ANSWERS)
                secrecy = st.radio(
                    _("Is this data under a professional secrecy duty (doctor, psychologist, "
                    "lawyer, social worker)?"), secrecy_keys, horizontal=True,
                    index=secrecy_keys.index(current["secrecy"]), format_func=ui_lang.labels(pr.ANSWERS),
                    help=_("FADP art. 9 para. 1 let. b: no secrecy duty may forbid the use of a "
                         "data processor."))

                st.markdown(_("**2. Where the data is**"))
                countries = pr.COUNTRIES + sorted(  # countries typed in earlier stay offered
                    {c for c in [current["hosting_country"], current["provider_country"],
                                 *current["access_countries"]] if c} - set(pr.COUNTRIES))
                left, middle, right = st.columns(3)
                hosting = left.selectbox(
                    _("Country where the data is stored"), countries,
                    index=country_index(countries, current["hosting_country"] or ""),
                    accept_new_options=True, placeholder=_("Choose or type a country"),
                    help=_("Location of the servers, as stated in the contract or on the "
                         "provider's website."), format_func=_)
                provider = middle.selectbox(
                    _("Country of the provider or its parent company"), countries,
                    index=country_index(countries, current["provider_country"] or ""),
                    accept_new_options=True, placeholder=_("Choose or type a country"),
                    help=_("A Swiss data centre run by a foreign group may still allow access "
                         "from abroad."), format_func=_)
                access = right.multiselect(
                    _("Countries from which staff can access the data"), countries,
                    default=[c for c in current["access_countries"]],
                    accept_new_options=True, placeholder=_("e.g. support team abroad"),
                    help=_("Support, maintenance or sub-processors abroad. Leave empty if access "
                         "is only from Switzerland."), format_func=_)
                safeguard_keys = [""] + list(rc.SAFEGUARDS)
                safeguard = st.selectbox(
                    _("Safeguard for countries without adequate protection"), safeguard_keys,
                    index=safeguard_keys.index(current["safeguard"] or ""),
                    format_func=lambda k: _(rc.SAFEGUARDS.get(k, _("None needed or not known yet"))),
                    help=_("Needed only if the data goes to a country that is not in OPDo "
                         "annex 1 (FADP art. 16 para. 2, art. 17)."))

                st.markdown(_("**3. Contract and checks**"))
                left, middle, right = st.columns(3)
                statuses = list(pr.CONTRACT_STATUS)
                contract = left.selectbox(_("Data processing agreement"), statuses,
                                          index=statuses.index(current["contract_status"]),
                                          format_func=ui_lang.labels(pr.CONTRACT_STATUS),
                                          help=_("FADP art. 9 para. 1: a contract or a law."))
                signed_on = middle.date_input(_("Date of the agreement"),
                                              date_value(current["contract_date"]),
                                              format="DD.MM.YYYY")
                review_on = right.date_input(_("Next review"), date_value(current["review_date"]),
                                             format="DD.MM.YYYY")
                left, right = st.columns(2)
                answer_keys = list(pr.ANSWERS)
                security = left.radio(
                    _("Have you checked that it keeps the data secure?"), answer_keys,
                    horizontal=True, index=answer_keys.index(current["security_checked"]),
                    format_func=ui_lang.labels(pr.ANSWERS), help=_("FADP art. 9 para. 2."))
                subs = list(pr.SUB_PROCESSORS)
                sub_processors = right.selectbox(
                    _("Use of other data processors (sub-processors)"), subs,
                    index=subs.index(current["sub_processors"]),
                    format_func=ui_lang.labels(pr.SUB_PROCESSORS), help=_("FADP art. 9 para. 3, OPDo art. 7."))

                st.markdown(_("**4. Link to the RoPA**"))
                linked = st.multiselect(
                    _("Processing activities that use this data processor"), list(activity_names),
                    default=[i for i in current["activity_ids"] if i in activity_names],
                    format_func=ui_lang.labels(activity_names),
                    placeholder=_("No activity in the RoPA yet") if not activities
                    else _("Choose activities"))
                note = st.text_area(_("Note (optional)"), current["note"] or "", height=80)
                submitted = st.form_submit_button(_("Save data processor"), type="primary",
                                                  icon=":material/save:")
            show_flash("saved")
            if submitted:
                fields = {
                    "service_type": service_type, "service": service, "contact": contact,
                    "data_categories": categories, "data_other": data_other,
                    "secrecy": secrecy,
                    "hosting_country": hosting or "", "provider_country": provider or "",
                    "access_countries": access, "safeguard": safeguard,
                    "contract_status": contract, "contract_date": signed_on or "",
                    "review_date": review_on or "", "security_checked": security,
                    "sub_processors": sub_processors, "activity_ids": linked, "note": note,
                }
                try:
                    if chosen == "new":
                        new_id = storage.add_processor(db, org_id, actor, name, **fields)
                        st.session_state["dp_open_next"] = new_id
                        ref = storage.get_processor(db, org_id, new_id)["ref"]
                        flash("saved", _('Data processor saved as {ref}.').format(ref=ref))
                    else:
                        changed = storage.update_processor(db, org_id, chosen, actor,
                                                           name=name, **fields)
                        flash("saved", _('{ref} saved.').format(ref=current['ref']) if changed
                              else _("Nothing changed, so nothing was saved."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

            if chosen != "new":
                dpa_box(current)

            if chosen != "new" and current["activity_ids"]:
                st.markdown(_("**Used in the RoPA**"))
                for activity_id in current["activity_ids"]:
                    if activity_id not in activity_names:
                        continue
                    left, right = st.columns([4, 1], vertical_alignment="center")
                    left.markdown(plain(_(activity_names[activity_id])))
                    if right.button(_("Open in RoPA"), key=wkey(f"dp_ropa_{chosen}_{activity_id}"),
                                    icon=":material/open_in_new:"):
                        st.session_state["reg_activity_next"] = activity_id
                        st.session_state["reg_from_link"] = True
                        st.switch_page("modules/ropa.py")

            if chosen != "new":
                with st.popover(_("Delete"), icon=":material/delete:"):
                    st.markdown(_('Delete **{plain}** from the list? The journal keeps a line that it was deleted.').format(plain=plain(current['name'])))
                    if st.button(_("Delete for good"), key=wkey(f"dp_delete_{chosen}"),
                                 type="primary"):
                        storage.delete_processor(db, org_id, chosen, actor)
                        st.session_state["dp_open_next"] = "new"
                        flash("list", _('{ref} deleted.').format(ref=current['ref']))
                        st.rerun()

    with tab_abroad:
        rows = pr.disclosures_abroad(processors, activities)
        st.markdown(_("Every country outside Switzerland where your personal data goes, from this "
                    "list and from the RoPA (section Disclosure abroad). Name these countries in "
                    "your privacy notice (FADP art. 19 para. 4)."))
        if rows:
            ui.dataframe(pd.DataFrame([{
                N_("Status"): {pr.ACTION: N_("Action needed"), pr.CHECK: N_("To check"),
                           pr.INFO: N_("In order")}[row["level"]],
                N_("Country"): row["country"], N_("Recipient"): row["recipient"],
                N_("Source"): row["source"],
                N_("Safeguard"): rc.SAFEGUARDS.get(row["safeguard"], "-"),
                N_("What to do"): row["note"],
            } for row in rows]), hide_index=True, width="stretch")
        else:
            st.info(_("No disclosure abroad recorded."), icon=":material/info:")
        possibly = [p for p in processors if pr.abroad_status(p) == pr.POSSIBLY_ABROAD]
        if possibly:
            st.warning(_("Possibly abroad, to check with the provider: {names}. The data is stored in "
                "Switzerland but the provider is foreign (FDPIC 2022 view on foreign authority "
                "access).").format(names=", ".join(plain(p["name"]) for p in possibly)),
                icon=":material/travel_explore:")
        st.caption(_("Countries with adequate protection (OPDo annex 1, state 1 December 2025): {countries}. "
                   "United States: only organisations certified under the Swiss-US Data Privacy "
                   "Framework.").format(countries=", ".join(_(c) for c in rc.ADEQUATE_COUNTRIES_EN)))
        st.caption(_(rc.NOT_ADEQUATE_HELP))

    with tab_faq:
        st.markdown(_("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case."))
        for question, answer, source in pr.FAQ:
            with st.expander(_(question)):
                st.markdown(_(answer))
                st.caption(_('Source: {source}').format(source=source))
        st.caption(_(rc.LEGAL_REFERENCES))
