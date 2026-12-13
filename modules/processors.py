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
import processors as pr
import registre_check as rc
import storage
import ui

db = storage.connect()

LEVEL_BADGES = {pr.ACTION: ":red-badge[Action needed]", pr.CHECK: ":orange-badge[To check]",
                pr.INFO: ":blue-badge[Note]"}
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
    st.toast(FLASH["text"], icon=":material/check_circle:")


def show_flash(area: str) -> None:
    if FLASH and FLASH["area"] == area:
        st.success(FLASH["text"], icon=":material/check_circle:")


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_dp_{key}")


def open_selected_row(processor_ids: list) -> None:
    rows = st.session_state[wkey("dp_table")].selection.rows
    if rows:
        st.session_state["dp_open_next"] = processor_ids[rows[0]]


def date_value(text: str):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def country_index(options: list, value: str):
    return options.index(value) if value in options else None


def show_findings(findings: list) -> None:
    if not findings:
        st.markdown(":green-badge[In order] Nothing missing according to the rules of this tool.")
    for level, sentence, reference in findings:
        st.markdown(f"{LEVEL_BADGES[level]} {sentence} :gray[({reference})]")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Processors and transfers</div>', unsafe_allow_html=True)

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
    st.markdown(f"{rc.ROLES[role]}: **{plain(org['name'])}** :gray[(change in RoPA, tab "
                f"Organisation)]")
    st.markdown(pr.INTRO)

    cards = st.columns(4)
    cards[0].metric("Data processors", len(processors))
    cards[1].metric("Without contract", sum(p["contract_status"] in ("missing", "in_progress")
                                            for p in processors))
    cards[2].metric("Data abroad", sum(pr.abroad_status(p) == pr.ABROAD for p in processors))
    cards[3].metric("Action needed", sum(pr.summary(f) == pr.ACTION for f in assessed.values()))

    tab_names = [":material/dns: Data processors", ":material/public: Disclosures abroad",
                 ":material/quiz: Questions and answers"]
    if role in pr.ACTS_AS_PROCESSOR:
        tab_names.insert(1, ":material/handshake: Data controllers we work for")
    tabs = st.tabs(tab_names)
    tab_list, tab_abroad, tab_faq = tabs[0], tabs[-2], tabs[-1]

    if role in pr.ACTS_AS_PROCESSOR:
        with tabs[1]:
            served = pr.controllers_served(activities, processors)
            if served:
                st.dataframe(pd.DataFrame([{
                    "Data controller": row["controller"], "Ref": row["ref"],
                    "What we do for it": row["activity"],
                    "Our sub-processors": ", ".join(row["sub_processors"]) or "-",
                    "Countries abroad": ", ".join(row["countries"]) or "-",
                } for row in served]), hide_index=True, width="stretch")
                st.caption("From the RoPA: activities with the role “Data processor”. "
                           "Sub-processors are the data processors of this list linked to "
                           "the activity.")
            else:
                st.info("No service for a data controller recorded yet. In the RoPA, add an "
                        "activity with the role “Data processor” and the data controller's "
                        "name (FADP art. 12 para. 3).", icon=":material/info:")
            st.markdown(pr.PROCESSOR_DUTIES)

    with tab_list:
        show_flash("list")
        if role in pr.ACTS_AS_PROCESSOR:
            st.caption("This list holds the data processors your organisation uses. For the "
                       "data you handle for clients, they are sub-processors: each data "
                       "controller must authorise them (FADP art. 9 para. 3).")
        if processors:
            table = pd.DataFrame([{
                "Ref": p["ref"], "Data processor": p["name"],
                "Service": pr.SERVICE_TYPES[p["service_type"]],
                "Data stored in": p["hosting_country"] or "-",
                "Abroad": pr.ABROAD_LABELS[pr.abroad_status(p)],
                "Contract": pr.CONTRACT_STATUS[p["contract_status"]],
                "Status": pr.SUMMARY_LABELS[pr.summary(assessed[p["id"]])],
            } for p in processors])
            st.dataframe(table, hide_index=True, width="stretch", key=wkey("dp_table"),
                         selection_mode="single-row",
                         on_select=partial(open_selected_row, [p["id"] for p in processors]))
            st.caption("Tick the box at the start of a row to open that data processor below.")
        else:
            st.info("No data processor recorded yet. Think of the services you use: cloud "
                    "storage, e-mail, accounting, newsletter, member software, IT support.",
                    icon=":material/info:")

        # Data processors already named in the RoPA, one click to add them here.
        suggestions = pr.ropa_suggestions(activities, processors)
        if suggestions:
            with card("ropa", "Found in your RoPA", f"{len(suggestions)} not in this list yet"):
                st.caption("Names given as data processors (section Recipients) or as "
                           "recipients abroad (section Disclosure abroad) in your RoPA.")
                for number, item in enumerate(suggestions):
                    left, right = st.columns([4, 1], vertical_alignment="center")
                    linked = ", ".join(activity_names[i] for i in item["activity_ids"])
                    where = f", {plain(item['country'])}" if item["country"] else ""
                    left.markdown(f"**{plain(item['name'])}**{where} :gray[({plain(linked)})]")
                    if right.button("Add", key=wkey(f"dp_add_{number}"), icon=":material/add:"):
                        try:
                            country = item["country"]  # empty: asked for in the entry
                            new_id = storage.add_processor(
                                db, org_id, actor, item["name"], hosting_country=country,
                                safeguard=item["safeguard"] or "",
                                activity_ids=item["activity_ids"])
                            st.session_state["dp_open_next"] = new_id
                            flash("list", f"{item['name']} added. Complete its entry below.")
                            st.rerun()
                        except ValueError as error:
                            st.error(f"Not saved: {error}", icon=":material/error:")

        choices = ["new"] + [p["id"] for p in processors]
        if "dp_open_next" in st.session_state:
            st.session_state[wkey("dp_open")] = st.session_state.pop("dp_open_next")
        names = {p["id"]: f"{p['ref']} · {p['name']}" for p in processors}
        chosen = st.selectbox("Open", choices, key=wkey("dp_open"),
                              format_func=lambda k: "＋ New data processor" if k == "new"
                              else names[k])
        current = storage.get_processor(db, org_id, chosen) if chosen != "new" else dict(EMPTY)

        if chosen != "new":
            with card(f"check_{chosen}", "What is missing",
                      pr.SUMMARY_LABELS[pr.summary(assessed[chosen])]):
                show_findings(assessed[chosen])
                st.caption("Suggestions from fixed rules, not legal advice. You decide.")

        title = "New data processor" if chosen == "new" else f"{current['ref']} · {current['name']}"
        with card(f"entry_{chosen}", title):
            if chosen != "new":
                st.caption(f"Last updated {current['updated_at'][:16].replace('T', ' ')} "
                           f"by {plain(accounts.who(db, current['updated_by']))}")
            with st.form(wkey(f"dp_form_{chosen}"), border=False):
                st.markdown("**1. The service**")
                left, right = st.columns(2)
                name = left.text_input("Name of the data processor", current["name"],
                                       placeholder="e.g. Infomaniak, Microsoft, Bexio")
                types = list(pr.SERVICE_TYPES)
                service_type = right.selectbox("Type of service", types,
                                               index=types.index(current["service_type"]),
                                               format_func=pr.SERVICE_TYPES.get)
                service = left.text_input("What it does for you", current["service"] or "",
                                          placeholder="e.g. stores the member files")
                contact = right.text_input("Contact (optional)", current["contact"] or "",
                                           placeholder="address, e-mail or web page")
                categories = st.multiselect(
                    "Personal data it handles", list(rc.DATA_CATEGORIES),
                    default=[c for c in current["data_categories"] if c in rc.DATA_CATEGORIES],
                    format_func=rc.DATA_CATEGORIES.get)
                data_other = st.text_input(
                    "Other kind of data (describe, if you chose Other)",
                    current.get("data_other") or "")
                secrecy_keys = list(pr.ANSWERS)
                secrecy = st.radio(
                    "Is this data under a professional secrecy duty (doctor, psychologist, "
                    "lawyer, social worker)?", secrecy_keys, horizontal=True,
                    index=secrecy_keys.index(current["secrecy"]), format_func=pr.ANSWERS.get,
                    help="FADP art. 9 para. 1 let. b: no secrecy duty may forbid the use of a "
                         "data processor.")

                st.markdown("**2. Where the data is**")
                countries = pr.COUNTRIES + sorted(  # countries typed in earlier stay offered
                    {c for c in [current["hosting_country"], current["provider_country"],
                                 *current["access_countries"]] if c} - set(pr.COUNTRIES))
                left, middle, right = st.columns(3)
                hosting = left.selectbox(
                    "Country where the data is stored", countries,
                    index=country_index(countries, current["hosting_country"] or ""),
                    accept_new_options=True, placeholder="Choose or type a country",
                    help="Location of the servers, as stated in the contract or on the "
                         "provider's website.")
                provider = middle.selectbox(
                    "Country of the provider or its parent company", countries,
                    index=country_index(countries, current["provider_country"] or ""),
                    accept_new_options=True, placeholder="Choose or type a country",
                    help="A Swiss data centre run by a foreign group may still allow access "
                         "from abroad.")
                access = right.multiselect(
                    "Countries from which staff can access the data", countries,
                    default=[c for c in current["access_countries"]],
                    accept_new_options=True, placeholder="e.g. support team abroad",
                    help="Support, maintenance or sub-processors abroad. Leave empty if access "
                         "is only from Switzerland.")
                safeguard_keys = [""] + list(rc.SAFEGUARDS)
                safeguard = st.selectbox(
                    "Safeguard for countries without adequate protection", safeguard_keys,
                    index=safeguard_keys.index(current["safeguard"] or ""),
                    format_func=lambda k: rc.SAFEGUARDS.get(k, "None needed or not known yet"),
                    help="Needed only if the data goes to a country that is not in OPDo "
                         "annex 1 (FADP art. 16 para. 2, art. 17).")

                st.markdown("**3. Contract and checks**")
                left, middle, right = st.columns(3)
                statuses = list(pr.CONTRACT_STATUS)
                contract = left.selectbox("Data processing agreement", statuses,
                                          index=statuses.index(current["contract_status"]),
                                          format_func=pr.CONTRACT_STATUS.get,
                                          help="FADP art. 9 para. 1: a contract or a law.")
                signed_on = middle.date_input("Date of the agreement",
                                              date_value(current["contract_date"]),
                                              format="DD.MM.YYYY")
                review_on = right.date_input("Next review", date_value(current["review_date"]),
                                             format="DD.MM.YYYY")
                left, right = st.columns(2)
                answer_keys = list(pr.ANSWERS)
                security = left.radio(
                    "Have you checked that it keeps the data secure?", answer_keys,
                    horizontal=True, index=answer_keys.index(current["security_checked"]),
                    format_func=pr.ANSWERS.get, help="FADP art. 9 para. 2.")
                subs = list(pr.SUB_PROCESSORS)
                sub_processors = right.selectbox(
                    "Use of other data processors (sub-processors)", subs,
                    index=subs.index(current["sub_processors"]),
                    format_func=pr.SUB_PROCESSORS.get, help="FADP art. 9 para. 3, OPDo art. 7.")

                st.markdown("**4. Link to the RoPA**")
                linked = st.multiselect(
                    "Processing activities that use this data processor", list(activity_names),
                    default=[i for i in current["activity_ids"] if i in activity_names],
                    format_func=activity_names.get,
                    placeholder="No activity in the RoPA yet" if not activities
                    else "Choose activities")
                note = st.text_area("Note (optional)", current["note"] or "", height=80)
                submitted = st.form_submit_button("Save data processor", type="primary",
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
                        flash("saved", f"Data processor saved as {ref}.")
                    else:
                        changed = storage.update_processor(db, org_id, chosen, actor,
                                                           name=name, **fields)
                        flash("saved", f"{current['ref']} saved." if changed
                              else "Nothing changed, so nothing was saved.")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")

            if chosen != "new" and current["activity_ids"]:
                st.markdown("**Used in the RoPA**")
                for activity_id in current["activity_ids"]:
                    if activity_id not in activity_names:
                        continue
                    left, right = st.columns([4, 1], vertical_alignment="center")
                    left.markdown(plain(activity_names[activity_id]))
                    if right.button("Open in RoPA", key=wkey(f"dp_ropa_{chosen}_{activity_id}"),
                                    icon=":material/open_in_new:"):
                        st.session_state["reg_activity_next"] = activity_id
                        st.session_state["reg_from_link"] = True
                        st.switch_page("modules/ropa.py")

            if chosen != "new":
                with st.popover("Delete", icon=":material/delete:"):
                    st.markdown(f"Delete **{plain(current['name'])}** from the list? The journal "
                                "keeps a line that it was deleted.")
                    if st.button("Delete for good", key=wkey(f"dp_delete_{chosen}"),
                                 type="primary"):
                        storage.delete_processor(db, org_id, chosen, actor)
                        st.session_state["dp_open_next"] = "new"
                        flash("list", f"{current['ref']} deleted.")
                        st.rerun()

    with tab_abroad:
        rows = pr.disclosures_abroad(processors, activities)
        st.markdown("Every country outside Switzerland where your personal data goes, from this "
                    "list and from the RoPA (section Disclosure abroad). Name these countries in "
                    "your privacy notice (FADP art. 19 para. 4).")
        if rows:
            st.dataframe(pd.DataFrame([{
                "Status": {pr.ACTION: "Action needed", pr.CHECK: "To check",
                           pr.INFO: "In order"}[row["level"]],
                "Country": row["country"], "Recipient": row["recipient"],
                "Source": row["source"],
                "Safeguard": rc.SAFEGUARDS.get(row["safeguard"], "-"),
                "What to do": row["note"],
            } for row in rows]), hide_index=True, width="stretch")
        else:
            st.info("No disclosure abroad recorded.", icon=":material/info:")
        possibly = [p for p in processors if pr.abroad_status(p) == pr.POSSIBLY_ABROAD]
        if possibly:
            st.warning("Possibly abroad, to check with the provider: " + ", ".join(
                plain(p["name"]) for p in possibly) + ". The data is stored in Switzerland but "
                "the provider is foreign (FDPIC 2022 view on foreign authority access).",
                icon=":material/travel_explore:")
        st.caption("Countries with adequate protection (OPDo annex 1, state 1 December 2025): "
                   + ", ".join(rc.ADEQUATE_COUNTRIES_EN) + ". United States: only organisations "
                   "certified under the Swiss-US Data Privacy Framework.")
        st.caption(rc.NOT_ADEQUATE_HELP)

    with tab_faq:
        st.markdown("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case.")
        for question, answer, source in pr.FAQ:
            with st.expander(question):
                st.markdown(answer)
                st.caption(f"Source: {source}")
        st.caption(rc.LEGAL_REFERENCES)
