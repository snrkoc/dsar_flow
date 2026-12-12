"""Castrum DPO, module Incidents: data security breaches (FADP art. 24, DPO art. 15, GDPR art. 33
and 34).

Every incident is recorded, even when nothing has to be notified. The rules in incidents.py
suggest the risk level and list who must be told and by when; a named person confirms the risk,
sends each notice outside the tool and records it here. Texts are drafted from fixed templates.
Learning prototype, synthetic data only. All text in English for now.
"""
import re
from datetime import date, datetime, time
from functools import partial

import pandas as pd
import streamlit as st

import incidents as inc
import registre_check as rc
import storage
import ui

db = storage.connect()

RISK_BADGES = {inc.NONE: ":green-badge[No risk]", inc.RISK: ":orange-badge[Risk]",
               inc.HIGH: ":red-badge[High risk]"}
REQUIREMENT_BADGES = {inc.REQUIRED: ":red-badge[Required]", inc.CHECK: ":orange-badge[To check]",
                      inc.OPTIONAL: ":blue-badge[Optional]",
                      inc.NOT_NEEDED: ":gray-badge[Not needed]"}
STATE_BADGES = {"done": ":green-badge[Sent]", "overdue": ":red-badge[Overdue]",
                "open": ":orange-badge[To do]", "none": ""}


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(text: str) -> None:
    st.session_state["inc_flash"] = text


FLASH = st.session_state.pop("inc_flash", None)
if FLASH:
    st.toast(FLASH, icon=":material/check_circle:")


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_inc_{key}")


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ") or "-"


def when_inputs(label: str, value: str, key: str, required: bool = False):
    """A date and a time side by side; returns a datetime, or None when the date is empty."""
    current = inc.parse_time(value)
    left, right = st.columns(2)
    day = left.date_input(label, current.date() if current else (date.today() if required
                                                                  else None),
                          format="DD.MM.YYYY", key=wkey(f"{key}_d"), max_value=date.today())
    default = datetime.now().time().replace(second=0, microsecond=0) if required else time(9)
    hour = right.time_input("Time", current.time() if current else default, step=300,
                            key=wkey(f"{key}_t"))
    return datetime.combine(day, hour) if day else None


def save(fields: dict, incident_id: int, message: str) -> None:
    try:
        changed = storage.update_incident(db, org_id, incident_id, actor, **fields)
        flash(message if changed else "Nothing changed, so nothing was saved.")
        st.rerun()
    except ValueError as error:
        st.error(f"Not saved: {error}", icon=":material/error:")


def open_selected_row(incident_ids: list) -> None:
    rows = st.session_state[wkey("inc_table")].selection.rows
    if rows:
        st.session_state["inc_open_next"] = incident_ids[rows[0]]


def show_incident(chosen: int) -> None:
    """The five steps of one recorded incident."""
    current = storage.get_incident(db, org_id, chosen)
    sent = notices[chosen]
    closed = current["status"] == "closed"
    level = inc.risk_level(current)
    suggested, reasons = inc.suggest_risk(current)
    st.caption(f"Recorded by {plain(current['reported_by'] or '-')} · last updated "
               f"{show_time(current['updated_at'])} by {plain(current['updated_by'])}"
               + (f" · closed, kept until {current['retain_until']}" if closed else ""))
    if closed:
        st.info("This incident is closed and read-only (DPO art. 15 para. 4: kept for at "
                "least two years).", icon=":material/lock:")

    # Step 1 ------------------------------------------------------------------------------
    with card(f"what_{chosen}", "1. What happened", f"{current['ref']} · "
              f"{show_time(current['discovered_at'])}", expanded=not closed):
        with st.form(wkey(f"inc_what_{chosen}"), border=False):
            title = st.text_input("Short title", current["title"])
            found = when_inputs("Discovered on", current["discovered_at"],
                                f"inc_found_{chosen}", required=True)
            started = when_inputs("Started on (if known)", current["started_at"],
                                  f"inc_start_{chosen}")
            ended = when_inputs("Ended on (if known)", current["ended_at"],
                                f"inc_end_{chosen}")
            description = st.text_area("What happened?", current["description"] or "",
                                       height=90)
            effects = st.multiselect("What happened to the data?", list(inc.EFFECTS),
                                     default=current["effects"], format_func=inc.EFFECTS.get)
            left, right = st.columns(2)
            causes = list(inc.CAUSES)
            cause = left.selectbox("Cause", causes, index=causes.index(current["cause"]),
                                   format_func=inc.CAUSES.get)
            processor_keys = [None] + list(processors)
            processor = right.selectbox(
                "Data processor involved (if any)", processor_keys,
                index=processor_keys.index(current["processor_id"])
                if current["processor_id"] in processor_keys else 0,
                format_func=lambda k: "None" if k is None else processors[k],
                help="From Processors and transfers. Its contract should say how fast it "
                     "must tell you.")
            roles = list(inc.ROLES)
            role = st.radio("Whose data is it?", roles, format_func=inc.ROLES.get,
                            index=roles.index(current["role"]))
            left, right = st.columns(2)
            controller = left.text_input(
                "Data controller to inform (if we are its data processor)",
                current["controller_name"] or "")
            hours = right.number_input(
                "Delay in our contract with it, in hours (empty if none)", min_value=0,
                max_value=720, value=current["controller_hours"], step=1,
                help="FADP art. 24 para. 3 and GDPR art. 33 para. 2 say “as soon as "
                     "possible”; many contracts fix a number of hours.")
            if st.form_submit_button("Save", type="primary", icon=":material/save:",
                                     disabled=closed):
                save({"title": title, "discovered_at": found, "started_at": started or "",
                      "ended_at": ended or "", "description": description,
                      "effects": effects, "cause": cause, "processor_id": processor,
                      "role": role, "controller_name": controller,
                      "controller_hours": hours}, chosen, "Step 1 saved.")

    # Step 2 ------------------------------------------------------------------------------
    with card(f"scope_{chosen}", "2. Personal data and people affected",
              inc.PERSONAL_DATA[current["personal_data"]], expanded=not closed):
        linked = [i for i in current["activity_ids"] if i in activity_names]
        if linked and not closed:
            if st.button("Copy data and people from the linked RoPA activities",
                         key=wkey(f"inc_fill_{chosen}"), icon=":material/content_copy:"):
                chosen_acts = [a for a in activities if a["id"] in linked]
                merged = {
                    "data_categories": sorted({c for a in chosen_acts
                                               for c in a["data_categories"]
                                               if c in rc.DATA_CATEGORIES}
                                              | set(current["data_categories"])),
                    "sensitive": sorted({s for a in chosen_acts for s in a["sensitive"]
                                         if s in rc.SENSITIVE_CATEGORIES}
                                        | set(current["sensitive"])),
                    "data_subjects": sorted({s for a in chosen_acts
                                             for s in a["data_subjects"]
                                             if s in rc.DATA_SUBJECTS}
                                            | set(current["data_subjects"]))}
                save(merged, chosen, "Copied from the RoPA. Check and correct below.")
        with st.form(wkey(f"inc_scope_{chosen}"), border=False):
            pd_keys = list(inc.PERSONAL_DATA)
            personal = st.radio("Is personal data affected?", pd_keys, horizontal=True,
                                index=pd_keys.index(current["personal_data"]),
                                format_func=inc.PERSONAL_DATA.get,
                                help="No: it is a security incident, documented only. Not "
                                     "known yet: the deadlines still run.")
            acts = st.multiselect("RoPA activities concerned", list(activity_names),
                                  default=linked, format_func=activity_names.get,
                                  placeholder="No activity in the RoPA yet"
                                  if not activities else "Choose activities")
            categories = st.multiselect("Kinds of data", list(rc.DATA_CATEGORIES),
                                        default=current["data_categories"],
                                        format_func=rc.DATA_CATEGORIES.get)
            sensitive = st.multiselect("Sensitive data", list(rc.SENSITIVE_CATEGORIES),
                                       default=current["sensitive"],
                                       format_func=rc.SENSITIVE_CATEGORIES.get,
                                       help="FADP art. 5 let. c.")
            subjects = st.multiselect("People concerned", list(rc.DATA_SUBJECTS),
                                      default=current["data_subjects"],
                                      format_func=rc.DATA_SUBJECTS.get)
            left, right = st.columns(2)
            people = left.number_input("About how many people?", min_value=0,
                                       value=current["people_count"], step=1)
            records = right.number_input("About how many records or files?", min_value=0,
                                         value=current["records_count"], step=1)
            st.markdown("Where do the people affected live?")
            countries = st.data_editor(
                pd.DataFrame(current["countries"] or [{"country": inc.SWITZERLAND,
                                                       "people": None}],
                             columns=["country", "people"]),
                num_rows="dynamic", hide_index=True, key=wkey(f"inc_countries_{chosen}"),
                column_config={
                    "country": st.column_config.SelectboxColumn(
                        "Country", options=inc.COUNTRIES, required=True),
                    "people": st.column_config.NumberColumn("People (about)", min_value=0,
                                                            step=1)})
            encrypt_keys = list(inc.ANSWERS)
            encrypted = st.radio("Was the data encrypted, with the key kept safe?",
                                 encrypt_keys, horizontal=True,
                                 index=encrypt_keys.index(current["encrypted"]),
                                 format_func=inc.ANSWERS.get)
            establishments = [""] + inc.EU_EEA
            establishment = st.selectbox(
                "Main establishment of your organisation in the EU/EEA", establishments,
                index=establishments.index(current["eu_establishment"] or ""),
                format_func=lambda k: k or "None (usual for a Swiss organisation)",
                help="Only with an establishment in the EU does one lead authority handle "
                     "the case (GDPR art. 56 para. 1).")
            if st.form_submit_button("Save", type="primary", icon=":material/save:",
                                     disabled=closed):
                save({"personal_data": personal, "activity_ids": acts,
                      "data_categories": categories, "sensitive": sensitive,
                      "data_subjects": subjects, "people_count": people,
                      "records_count": records,
                      "countries": countries.to_dict("records"), "encrypted": encrypted,
                      "eu_establishment": establishment}, chosen, "Step 2 saved.")

    # Step 3 ------------------------------------------------------------------------------
    note = ("not needed" if current["personal_data"] == inc.NO else
            inc.RISK_LEVELS[level] + (" confirmed" if current["risk_confirmed"]
                                      else " suggested, to confirm"))
    with card(f"risk_{chosen}", "3. Risk for the people", note, expanded=not closed):
        if current["personal_data"] == inc.NO:
            st.markdown("No personal data: no risk assessment needed.")
        else:
            with st.form(wkey(f"inc_risk_{chosen}"), border=False):
                answers = {}
                keys = list(inc.ANSWERS)
                for key, question in inc.RISK_QUESTIONS.items():
                    answers[key] = st.radio(
                        question, keys, horizontal=True, format_func=inc.ANSWERS.get,
                        index=keys.index(current["risk_answers"].get(key, inc.UNSURE)),
                        key=wkey(f"inc_q_{key}_{chosen}"))
                consequences = st.text_area("Possible consequences for the people",
                                            current["consequences"] or "", height=70)
                if st.form_submit_button("Save answers", icon=":material/save:",
                                         disabled=closed):
                    save({"risk_answers": answers, "consequences": consequences}, chosen,
                         "Answers saved.")
            st.markdown(f"**Suggested by the rules:** {RISK_BADGES[suggested]}")
            for reason in reasons:
                st.markdown(f"- {plain(reason)}")
            st.caption("A notice to the FDPIC is needed only for a likely high risk "
                       "(FADP art. 24 para. 1); under the GDPR, for any risk (GDPR art. 33 "
                       "para. 1). Suggestions from fixed rules, not legal advice.")
            if current["risk_confirmed"]:
                st.markdown(f"**Confirmed:** {RISK_BADGES[current['risk_confirmed']]} by "
                            f"{plain(current['confirmed_by'])} on "
                            f"{show_time(current['confirmed_at'])}: "
                            f"{plain(current['risk_reason'])}")
                if current["risk_confirmed"] != suggested:
                    st.warning("The confirmed level differs from the current suggestion. "
                               "Check whether it still fits.", icon=":material/warning:")
            if not closed:
                with st.form(wkey(f"inc_confirm_{chosen}"), border=False):
                    levels = list(inc.RISK_LEVELS)
                    confirmed = st.radio("Risk level you confirm", levels, horizontal=True,
                                         index=levels.index(current["risk_confirmed"]
                                                            or suggested),
                                         format_func=inc.RISK_LEVELS.get)
                    reason = st.text_area("Why this level?", current["risk_reason"] or "",
                                          height=70, help="Kept in the register, above "
                                          "all when nothing is notified.")
                    if st.form_submit_button("Confirm risk level", type="primary",
                                             icon=":material/verified:"):
                        try:
                            storage.confirm_risk(db, org_id, chosen, actor, confirmed,
                                                 reason)
                            flash("Risk level confirmed.")
                            st.rerun()
                        except ValueError as error:
                            st.error(f"Not saved: {error}", icon=":material/error:")

    # Step 4 ------------------------------------------------------------------------------
    rows = inc.duties(current, org, now)
    todo = sum(inc.duty_state(d, sent, now) in ("open", "overdue")
               and d["requirement"] == inc.REQUIRED for d in rows)
    with card(f"duties_{chosen}", "4. Who must be told, and by when",
              f"{todo} required notice(s) to send" if todo else "nothing required to send",
              expanded=not closed):
        if not current["risk_confirmed"] and current["personal_data"] != inc.NO:
            st.warning("Based on the suggested risk level until a person confirms it in "
                       "step 3.", icon=":material/info:")
        st.dataframe(pd.DataFrame([{
            "To do": d["title"], "Requirement": inc.REQUIREMENT_LABELS[d["requirement"]],
            "Deadline": d["deadline_text"] if not d["due"] else
            f"{d['due']:%d.%m.%Y %H:%M} ({inc.countdown(d['due'], now)})",
            "Status": inc.STATE_LABELS[inc.duty_state(d, sent, now)],
            "Legal basis": d["basis"]} for d in rows]),
            hide_index=True, width="stretch")
        if any(d["kind"] == inc.PEOPLE for d in rows) or current["exceptions"]:
            with st.form(wkey(f"inc_people_{chosen}"), border=False):
                st.markdown("**Informing the people affected**")
                exceptions = st.multiselect(
                    "Exceptions that apply (optional)", list(inc.EXCEPTIONS),
                    default=current["exceptions"],
                    format_func=lambda k: f"{inc.EXCEPTIONS[k][0]} ({inc.EXCEPTIONS[k][1]})")
                why = st.text_area("Why the exception applies", current["exceptions_reason"]
                                   or "", height=60)
                ordered = list(inc.ANSWERS)
                fdpic = st.radio("Has the FDPIC asked you to inform them?", ordered,
                                 horizontal=True, format_func=inc.ANSWERS.get,
                                 index=ordered.index(current["fdpic_ordered"]))
                if st.form_submit_button("Save", icon=":material/save:", disabled=closed):
                    if exceptions and not why.strip():
                        st.error("Not saved: write why the exception applies.",
                                 icon=":material/error:")
                    else:
                        save({"exceptions": exceptions, "exceptions_reason": why,
                              "fdpic_ordered": fdpic}, chosen, "Saved.")
        for number, duty in enumerate(rows):
            if duty["kind"] in (inc.DOCUMENT, inc.OTHER, inc.FOREIGN) \
                    or duty["requirement"] == inc.NOT_NEEDED:
                if duty["kind"] in (inc.OTHER, inc.FOREIGN):
                    st.markdown(f"{REQUIREMENT_BADGES[duty['requirement']]} "
                                f"**{plain(duty['title'])}**: {plain(duty['note'])}")
                continue
            state = inc.duty_state(duty, sent, now)
            with st.expander(f"{duty['title']}", expanded=state == "overdue",
                             key=f"reg_sec_inc_{chosen}_{number}"):
                st.markdown(f"{REQUIREMENT_BADGES[duty['requirement']]} "
                            f"{STATE_BADGES[state]} {plain(duty['note'])} "
                            f":gray[({plain(duty['basis'])})]")
                done = [n for n in sent if n["duty"] == inc.duty_key(duty)]
                for n in done:
                    st.markdown(f":material/check: {'Follow-up' if n['follow_up'] else 'Sent'}"
                                f" {show_time(n['sent_at'])} by {plain(n['actor'])}, "
                                f"{inc.CHANNELS[n['channel']].lower()}"
                                + (f", reference {plain(n['reference'])}" if n["reference"]
                                   else ""))
                text = st.text_area("Draft (edit it, then send it yourself)",
                                    inc.draft(duty, current, org), height=260,
                                    key=wkey(f"inc_draft_{chosen}_{number}"),
                                    disabled=closed)
                if closed:
                    continue
                with st.form(wkey(f"inc_sent_{chosen}_{number}"), border=False):
                    st.markdown("**Record that it was sent**")
                    sent_at = when_inputs("Sent on", now.isoformat(timespec="minutes"),
                                          f"inc_sent_at_{chosen}_{number}", required=True)
                    left, right = st.columns(2)
                    channel = left.selectbox("How", list(inc.CHANNELS),
                                             format_func=inc.CHANNELS.get)
                    reference = right.text_input("Reference or receipt number (optional)")
                    late = st.text_area("Reasons for the delay (needed after 72 hours for "
                                        "an EU authority)", height=60) \
                        if duty["kind"] == inc.EU else ""
                    follow_up = st.checkbox("This is a follow-up with new facts",
                                            value=bool(done))
                    if st.form_submit_button("Record as sent", type="primary",
                                             icon=":material/send:"):
                        try:
                            storage.record_notice(db, org_id, chosen, actor, duty, sent_at,
                                                  channel, reference, text, late,
                                                  follow_up)
                            flash("Notice recorded.")
                            st.rerun()
                        except ValueError as error:
                            st.error(f"Not saved: {error}", icon=":material/error:")

    # Step 5 ------------------------------------------------------------------------------
    with card(f"close_{chosen}", "5. Measures, lessons and closing",
              inc.STATUSES[current["status"]], expanded=not closed):
        with st.form(wkey(f"inc_close_{chosen}"), border=False):
            measures = st.text_area("Measures taken or planned (to stop it and limit the "
                                    "harm)", current["measures"] or "", height=80)
            root = st.text_area("Root cause", current["root_cause"] or "", height=60)
            lessons = st.text_area("Lessons and follow-up actions (security, contracts, "
                                   "training)", current["lessons"] or "", height=60)
            if st.form_submit_button("Save step 5", icon=":material/save:", disabled=closed):
                save({"measures": measures, "root_cause": root, "lessons": lessons}, chosen,
                     "Step 5 saved.")
        if not closed:
            st.caption("Closing makes the incident read-only. It is kept for at least two "
                       "years from the last notice (DPO art. 15 para. 4).")
            if st.button("Close incident", key=wkey(f"inc_do_close_{chosen}"),
                         icon=":material/lock:"):
                try:
                    storage.close_incident(db, org_id, chosen, actor)
                    flash(f"{current['ref']} closed.")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not closed: {error}", icon=":material/error:")

    with card(f"journal_{chosen}", "Journal", expanded=False):
        st.dataframe(pd.DataFrame([{"When": show_time(e["at"]), "Who": e["actor"],
                                    "What": e["action"]}
                                   for e in storage.list_incident_events(db, org_id,
                                                                         chosen)]),
                     hide_index=True, width="stretch")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Incidents</div>', unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    now = datetime.now()
    incidents = storage.list_incidents(db, org_id)
    notices = {i["id"]: storage.list_notices(db, org_id, i["id"]) for i in incidents}
    processors = {p["id"]: f"{p['ref']} · {p['name']}" for p in storage.list_processors(db, org_id)}
    activities = storage.list_activities(db, org_id)
    activity_names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}

    st.markdown(inc.INTRO)
    open_ones = [i for i in incidents if i["status"] == "open"]
    overdue = sum(inc.duty_state(d, notices[i["id"]], now) == "overdue"
                  for i in open_ones for d in inc.duties(i, org, now))
    cards = st.columns(4)
    cards[0].metric("Open incidents", len(open_ones))
    cards[1].metric("Notices overdue", overdue)
    cards[2].metric("High risk, open", sum(inc.risk_level(i) == inc.HIGH
                                           and i["personal_data"] != inc.NO for i in open_ones))
    cards[3].metric(f"Recorded in {now.year}", sum(i["discovered_at"][:4] == str(now.year)
                                                   for i in incidents))

    tab_list, tab_register, tab_faq = st.tabs([
        ":material/report: Incidents", ":material/menu_book: Register",
        ":material/quiz: Questions and answers"])

    with tab_list:
        if incidents:
            def sort_key(i):
                due = inc.next_deadline(i, org, notices[i["id"]], now)
                return (i["status"] != "open", due or datetime.max, i["discovered_at"])

            ordered = sorted(incidents, key=sort_key)
            table = pd.DataFrame([{
                "Ref": i["ref"], "Discovered": show_time(i["discovered_at"]),
                "Incident": i["title"],
                "Personal data": inc.PERSONAL_DATA[i["personal_data"]],
                "Risk": "-" if i["personal_data"] == inc.NO else
                inc.RISK_LEVELS[inc.risk_level(i)] + ("" if i["risk_confirmed"] else " (to confirm)"),
                "Next deadline": inc.countdown(inc.next_deadline(i, org, notices[i["id"]], now), now)
                if i["status"] == "open" else "-",
                "Status": inc.STATUSES[i["status"]],
            } for i in ordered])

            def mute_closed(row):
                color = "color:#9ca3af" if row["Status"] == "Closed" else ""
                return [color] * len(row)

            st.dataframe(table.style.apply(mute_closed, axis=1), hide_index=True,
                         width="stretch", key=wkey("inc_table"), selection_mode="single-row",
                         on_select=partial(open_selected_row, [i["id"] for i in ordered]))
            st.caption("Open incidents first, the most urgent at the top. Tick the box at the "
                       "start of a row to open it below.")
        else:
            st.info("No incident recorded yet. Record every incident, even a small one: a lost "
                    "phone, an e-mail sent to the wrong person, a hacked account.",
                    icon=":material/info:")

        choices = ["new"] + [i["id"] for i in incidents]
        if "inc_open_next" in st.session_state:
            st.session_state[wkey("inc_open")] = st.session_state.pop("inc_open_next")
        names = {i["id"]: f"{i['ref']} · {i['title']}" for i in incidents}
        chosen = st.selectbox("Open", choices, key=wkey("inc_open"),
                              format_func=lambda k: "＋ Record a new incident" if k == "new"
                              else names[k])

        if chosen == "new":
            with card("new", "Record a new incident"):
                st.caption("Record it as soon as you know. The time of discovery starts the "
                           "deadlines. You can complete the rest later.")
                with st.form(wkey("inc_new"), border=False):
                    title = st.text_input("Short title", placeholder="e.g. Laptop stolen from "
                                          "the office car")
                    found = when_inputs("When did you discover it?", "", "inc_new_found",
                                        required=True)
                    description = st.text_area("What happened?", height=90)
                    left, right = st.columns(2)
                    causes = list(inc.CAUSES)
                    cause = left.selectbox("Cause", causes, format_func=inc.CAUSES.get,
                                           index=causes.index("other"))
                    roles = list(inc.ROLES)
                    role = right.radio("Whose data is it?", roles, format_func=inc.ROLES.get,
                                       index=1 if org["role"] == "processor" else 0)
                    if st.form_submit_button("Record incident", type="primary",
                                             icon=":material/save:"):
                        try:
                            new_id = storage.add_incident(db, org_id, actor, title, found,
                                                          description=description,
                                                          cause=cause, role=role,
                                                          reported_by=actor)
                            st.session_state["inc_open_next"] = new_id
                            ref = storage.get_incident(db, org_id, new_id)["ref"]
                            flash(f"Incident recorded as {ref}. Complete it step by step below.")
                            st.rerun()
                        except ValueError as error:
                            st.error(f"Not saved: {error}", icon=":material/error:")
        else:
            show_incident(chosen)

    with tab_register:
        st.markdown("All incidents of the organisation, including those not notified, with the "
                    "reason. Show it to the FDPIC or an EU authority if they ask "
                    "(DPO art. 15 para. 4; GDPR art. 33 para. 5).")
        if incidents:
            register = pd.DataFrame([{
                "Ref": i["ref"], "Discovered": show_time(i["discovered_at"]),
                "Incident": i["title"], "What happened": ", ".join(
                    inc.EFFECTS[e] for e in i["effects"]),
                "Personal data": inc.PERSONAL_DATA[i["personal_data"]],
                "People (about)": i["people_count"],
                "Risk confirmed": inc.RISK_LEVELS.get(i["risk_confirmed"], "-"),
                "Why": i["risk_reason"] or "",
                "Notices sent": "; ".join(f"{n['title']} ({n['sent_at'][:10]})"
                                          for n in notices[i["id"]]) or "None",
                "Measures": i["measures"] or "", "Status": inc.STATUSES[i["status"]],
                "Kept until": i["retain_until"] or "-"} for i in incidents])
            st.dataframe(register, hide_index=True, width="stretch")
            st.download_button("Download the register (CSV)",
                               register.to_csv(index=False).encode("utf-8"),
                               file_name=f"incident_register_{date.today()}.csv",
                               mime="text/csv", icon=":material/download:")
        else:
            st.info("The register is empty.", icon=":material/info:")

    with tab_faq:
        st.markdown("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case.")
        for question, answer, source in inc.FAQ:
            with st.expander(question):
                st.markdown(answer)
                st.caption(f"Source: {source}")
