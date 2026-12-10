"""Castrum DPO, module Registre: register of processing activities (LPD art. 12, OPDo art. 24).

Step 1 answers "do we have to keep a register?"; step 2 records one fiche per processing
activity, following the CNIL basic register template adapted to the nLPD.
The tool suggests; a person confirms. Learning prototype, synthetic data only.
"""
import re
from datetime import date

import pandas as pd
import streamlit as st

import localities
import registre_check as rc
import registre_export
import storage

db = storage.connect()

STATUS_TEXT = {
    rc.REQUIRED: ":red-badge[Register required]",
    rc.EXEMPT: ":green-badge[Exempt]",
    rc.TO_REVIEW: ":orange-badge[To review]",
    rc.OUT_OF_SCOPE: ":gray-badge[Out of scope]",
    rc.NOT_APPLICABLE: ":gray-badge[Not applicable]",
}
ANSWERS = {rc.NO: "No", rc.YES: "Yes", rc.UNSURE: "Not sure"}
HINT_TEXT = {
    "no": "No sensitive data selected: no large-scale sensitive processing.",
    "unlikely": "Sensitive data only in isolated cases: usually not large scale.",
    "possible": "Sensitive data processed regularly: look at the number of people and the volume.",
    "likely": "Health or social aid data processed regularly: probably large scale "
              "(the FDPIC names health and social action associations).",
}


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def labels(options: dict, keys) -> list:
    return [options[key] for key in keys if key in options]


def keys_of(options: dict, chosen_labels) -> list:
    reverse = {label: key for key, label in options.items()}
    return [reverse[label] for label in chosen_labels]


def show_reasons(reasons) -> None:
    for sentence, reference in reasons:
        st.markdown(f"- {sentence} :gray[({reference})]")


def organisation_form(key: str, org=None) -> dict:
    """Organisation fields; returns the values entered."""
    org = dict(org) if org else {}
    left, right = st.columns(2)
    forms = list(rc.LEGAL_FORMS)
    values = {
        "name": left.text_input("Name", org.get("name", ""), key=f"{key}_name"),
        "legal_form": right.selectbox("Legal form", forms, key=f"{key}_form",
                                      index=forms.index(org.get("legal_form", "association")),
                                      format_func=rc.LEGAL_FORMS.get),
        "address": left.text_input("Address", org.get("address") or "", key=f"{key}_address"),
    }
    places = localities.load()
    if places:  # official directory available: pick from it, typing filters the list
        current = localities.find(org.get("postcode") or "", org.get("town") or "")
        place = right.selectbox("Postcode and town", places, format_func=localities.label,
                                index=places.index(current) if current else None,
                                placeholder="Type a postcode or a town", key=f"{key}_place",
                                help=f"Official list of Swiss localities ({localities.SOURCE}).")
        values.update(dict(zip(("postcode", "town", "canton"), place or ("", "", ""))))
    else:  # no directory file: free text, checked on save
        values["postcode"] = right.text_input("Postcode", org.get("postcode") or "",
                                              key=f"{key}_postcode", max_chars=4)
        values["town"] = left.text_input("Town", org.get("town") or "", key=f"{key}_town")
        cantons = ["", *localities.CANTONS]
        values["canton"] = right.selectbox("Canton", cantons, key=f"{key}_canton",
                                           index=cantons.index(org.get("canton") or ""))
    values.update({
        "contact_email": left.text_input("Contact e-mail", org.get("contact_email") or "",
                                         key=f"{key}_email"),
        "contact_phone": right.text_input("Contact phone", org.get("contact_phone") or "",
                                          key=f"{key}_phone"),
        "responsible_name": left.text_input(
            "Responsible person (e.g. president, director)", org.get("responsible_name") or "",
            key=f"{key}_responsible"),
        "uid_number": right.text_input("UID number (CHE-…)", org.get("uid_number") or "",
                                       key=f"{key}_uid"),
        "adviser_name": left.text_input("Data protection adviser (optional, LPD art. 10)",
                                        org.get("adviser_name") or "", key=f"{key}_adviser"),
        "adviser_company": right.text_input("Adviser's company (if external)",
                                            org.get("adviser_company") or "",
                                            key=f"{key}_adviser_company"),
        "adviser_email": left.text_input("Adviser's e-mail", org.get("adviser_email") or "",
                                         key=f"{key}_adviser_email"),
        "eu_representative": right.text_input(
            "EU representative (only if the GDPR applies and there is no EU office)",
            org.get("eu_representative") or "", key=f"{key}_eu_rep"),
    })
    roles, answers = list(rc.ROLES), list(ANSWERS)
    values["role"] = left.selectbox("Role", roles, format_func=rc.ROLES.get, key=f"{key}_role",
                                    index=roles.index(org.get("role", "controller")))
    values["gdpr_applies"] = right.selectbox(
        "Does the GDPR apply?", answers, format_func=ANSWERS.get, key=f"{key}_gdpr",
        index=answers.index(org.get("gdpr_applies", rc.UNSURE)),
        help="Usually yes if the organisation is established in the EU, offers its services to "
             "people in the EU or monitors their behaviour (GDPR art. 3). A person decides.")
    return values


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Registre des activités de traitement</div>',
                unsafe_allow_html=True)
    organisations = storage.list_organisations(db)

    if not organisations:
        st.write("Start with your organisation. Its details appear in the register as the "
                 "controller (LPD art. 12 al. 2 let. a).")
        with st.form("new_org"):
            values = organisation_form("new")
            creator = st.text_input("Your name", key="new_org_actor")
            if st.form_submit_button("Create organisation", type="primary"):
                try:
                    name, form = values.pop("name"), values.pop("legal_form")
                    storage.add_organisation(db, creator, name, form, **values)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        st.stop()

    by_id = {org["id"]: org for org in organisations}
    if "reg_org_next" in st.session_state:  # select a newly created organisation
        st.session_state["reg_org"] = st.session_state.pop("reg_org_next")
    top_left, top_right = st.columns([3, 2])
    org_id = top_left.selectbox("Organisation", list(by_id),
                                format_func=lambda key: by_id[key]["name"], key="reg_org")
    actor = top_right.text_input("Your name", key="reg_actor",
                                 help="Recorded in the journal with every change.")
    org = storage.get_organisation(db, org_id)

    tab_check, tab_activities, tab_org, tab_log = st.tabs(
        ["Obligation", "Activities", "Organisation", "Journal"])

    # --- Step 1: is a register required? -------------------------------------------------------
    with tab_check:
        st.info(rc.help_text(org["legal_form"]))
        last = storage.latest_register_check(db, org_id)
        if last:
            st.markdown(f"**Last confirmed check ({last['reference_year']}):** "
                        f"{STATUS_TEXT[last['decision']]} · {last['collaborators']} collaborators · "
                        f"by {plain(last['confirmed_by'])} on {last['confirmed_at'][:10]}")

        st.markdown("**1. Collaborators on 1 January**")
        year = st.number_input("Reference year", 2023, 2100, date.today().year, key="reg_year")
        counts = {}
        columns = st.columns(4)
        previous = last["headcount"] if last else {}
        for position, (key, label, counted, basis) in enumerate(rc.HEADCOUNT_TYPES):
            counts[key] = columns[position % 4].number_input(
                label, 0, 100000, int(previous.get(key, 0)), key=f"reg_count_{key}",
                help=("Counted. " if counted else "Not counted. ") + f"Basis: {basis}.")
        depends = [key for key, *_ in rc.HEADCOUNT_TYPES if key in rc.DEPENDS]
        type_labels = {key: label for key, label, *_ in rc.HEADCOUNT_TYPES}
        excluded = st.multiselect(
            "Leave out (only if their working relationship does not make them collaborators)",
            depends, format_func=type_labels.get, key="reg_excluded")
        total = rc.total_collaborators(counts, set(excluded))
        st.markdown(f"Total counted: **{total}** collaborators "
                    f"(threshold {rc.THRESHOLD}; members who only pay a fee are not counted).")

        st.markdown("**2. Sensitive data on a large scale?** (OPDo art. 24 let. a)")
        with st.expander("Help me decide"):
            st.caption("There is no number in the law. Answer these questions; the tool gives a "
                       "hint, you decide.")
            categories = st.multiselect("Which sensitive data do you process?",
                                        list(rc.SENSITIVE_CATEGORIES),
                                        format_func=rc.SENSITIVE_CATEGORIES.get, key="reg_hint_cat")
            regular = st.checkbox("Regularly and continuously (not only in isolated cases)",
                                  key="reg_hint_regular")
            people = st.number_input("About how many people are concerned?", 0, 10000000, 0,
                                     key="reg_hint_people")
            st.markdown(f"Hint: {HINT_TEXT[rc.large_scale_hint(set(categories), regular)]}")
            if people:
                st.caption(f"{people} people concerned. Also consider the volume per person, how "
                           "long and how widely the data are processed.")
        sensitive = st.radio("Does the association process sensitive data on a large scale?",
                             list(ANSWERS), format_func=ANSWERS.get, horizontal=True,
                             key="reg_sensitive")
        st.markdown("**3. High-risk profiling?** (OPDo art. 24 let. b)")
        profiling = st.radio(
            "Does the association combine data to assess essential aspects of people's personality "
            "automatically (high-risk profiling, LPD art. 5 let. g)?",
            list(ANSWERS), format_func=ANSWERS.get, horizontal=True, key="reg_profiling")

        gdpr_answers = {"art9": rc.UNSURE, "occasional": rc.UNSURE, "risk": rc.UNSURE}
        if org["gdpr_applies"] != rc.NO:
            st.markdown("**4. GDPR** (art. 30 para. 5)")
            gdpr_answers["art9"] = st.radio(
                "Special categories (GDPR art. 9) or criminal data (art. 10)?", list(ANSWERS),
                format_func=ANSWERS.get, horizontal=True, key="reg_gdpr_art9")
            gdpr_answers["occasional"] = st.radio(
                "Is all processing only occasional? (A member list kept all year is not.)",
                list(ANSWERS), format_func=ANSWERS.get, horizontal=True, key="reg_gdpr_occ")
            gdpr_answers["risk"] = st.radio(
                "Is the processing likely to result in a risk to people's rights?", list(ANSWERS),
                format_func=ANSWERS.get, horizontal=True, key="reg_gdpr_risk")

        nlpd = rc.check_nlpd(org["legal_form"], total, sensitive, profiling)
        gdpr = rc.check_gdpr(org["gdpr_applies"], total, gdpr_answers["art9"],
                             gdpr_answers["occasional"], gdpr_answers["risk"])
        st.markdown(f"**Suggestion, nLPD:** {STATUS_TEXT[nlpd.status]}")
        show_reasons(nlpd.reasons)
        if nlpd.scope == "risky_only":
            st.caption("Only the activities with large-scale sensitive data or high-risk profiling "
                       "must be in the register; recording the others is recommended.")
        st.markdown(f"**Suggestion, GDPR:** {STATUS_TEXT[gdpr.status]}")
        show_reasons(gdpr.reasons)

        decisions = [rc.REQUIRED, rc.EXEMPT, rc.TO_REVIEW, rc.OUT_OF_SCOPE]
        decision = st.selectbox("Your decision (nLPD)", decisions, index=decisions.index(nlpd.status),
                                format_func=lambda key: key.replace("_", " ").capitalize(),
                                key=f"reg_decision_{nlpd.status}")  # resets when the suggestion changes
        note = st.text_input("Note (required if your decision differs from the suggestion)",
                             key="reg_note")
        if st.button("Confirm and save", type="primary", key="reg_save_check"):
            try:
                storage.save_register_check(
                    db, org_id, actor, int(year), counts, sensitive, profiling, set(excluded),
                    gdpr_answers["art9"], gdpr_answers["occasional"], gdpr_answers["risk"],
                    decision, note)
                st.success("Check saved.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    # --- Step 2: one fiche per processing activity ---------------------------------------------
    with tab_activities:
        activities = storage.list_activities(db, org_id)
        if activities:
            table = pd.DataFrame([{
                "Ref": a["ref"], "Activity": a["name"], "Purpose": a["purpose"],
                "Sensitive": "yes" if a["sensitive"] else "no",
                "Abroad": ", ".join(
                    f"{t['country']} ({rc.ADEQUACY_LABELS[rc.adequacy(t['country'])[0]].lower()})"
                    for t in a["transfers"]) or "-",
                "Status": rc.ACTIVITY_STATUSES[a["status"]], "Created": a["created_at"][:10],
                "Updated": a["updated_at"][:10],
            } for a in activities])
            st.dataframe(table, hide_index=True, width="stretch")
        else:
            st.caption("No activity recorded yet. Typical ones: "
                       + ("member management, donations, volunteers, newsletter, events."
                          if rc.is_nonprofit(org["legal_form"])
                          else "customers, staff and payroll, suppliers, recruitment, website."))
        tools_left, tools_mid, tools_right = st.columns(3)
        check = storage.latest_register_check(db, org_id)
        stamp = date.today().isoformat()
        tools_left.download_button(
            "Export Excel", registre_export.to_xlsx(org, activities, check),
            file_name=f"registre_{stamp}.xlsx", key="reg_export_xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        tools_mid.download_button("Export PDF", registre_export.to_pdf(org, activities, check),
                                  file_name=f"registre_{stamp}.pdf", mime="application/pdf",
                                  key="reg_export_pdf")
        if tools_right.button("Add an example fiche", key="reg_example",
                              help="A fictional example to adapt, as in the CNIL template (tab 4)."):
            try:
                example = rc.example_activity(org["legal_form"])
                st.session_state["reg_activity_next"] = storage.add_activity(
                    db, org_id, actor, example.pop("name"), example.pop("purpose"), **example)
                st.rerun()
            except ValueError as error:
                st.error(str(error))
        st.caption("The FDPIC can ask for the register during an investigation (LPD art. 49 "
                   "al. 3, art. 50); these exports give a copy to send. There is no duty to send "
                   "it otherwise (only federal bodies declare theirs, art. 12 al. 4).")

        choices = ["new"] + [a["id"] for a in activities]
        if "reg_activity_next" in st.session_state:  # open a newly created activity
            st.session_state["reg_activity"] = st.session_state.pop("reg_activity_next")
        names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
        chosen = st.selectbox("Open", choices, key="reg_activity",
                              format_func=lambda key: "＋ New activity" if key == "new" else names[key])
        current = (storage.get_activity(db, org_id, chosen) if chosen != "new"
                   else {"name": "", "purpose": "", "sub_purposes": [], "role": "controller",
                         "controller_name": "", "data_subjects": [], "data_subjects_note": "",
                         "data_categories": [], "sensitive": [], "recipients": [],
                         "recipients_note": "", "security": [], "security_note": "",
                         "transfers": [], "joint_controllers": [], "status": "draft",
                         "owner": ""})
        with st.expander("How to fill in a fiche"):
            st.markdown(rc.FICHE_HELP_FR)

        with st.form(f"activity_{chosen}"):
            left, right = st.columns(2)
            name = left.text_input("Name of the activity", current["name"])
            statuses = list(rc.ACTIVITY_STATUSES)
            status = right.selectbox("Status", statuses, index=statuses.index(current["status"]),
                                     format_func=rc.ACTIVITY_STATUSES.get)
            purpose = st.text_input("Main purpose (LPD art. 12 al. 2 let. b)", current["purpose"])
            sub_purposes = st.text_area("Sub-purposes, one per line",
                                        "\n".join(current["sub_purposes"]))
            role = left.selectbox("Role in this activity", ["controller", "processor"],
                                  index=["controller", "processor"].index(current["role"]),
                                  format_func=rc.ROLES.get)
            controller = right.text_input("Controller (only for a processor entry, art. 12 al. 3)",
                                          current["controller_name"] or "")

            st.markdown("**People and data** (let. c)")
            joint = st.text_input("Joint controllers, separated by commas (if any)",
                                  ", ".join(current["joint_controllers"]))
            subjects = st.multiselect("Categories of people",
                                      labels(rc.DATA_SUBJECTS, rc.subject_order(org["legal_form"])),
                                      labels(rc.DATA_SUBJECTS, current["data_subjects"]))
            subjects_note = st.text_input("Details on the people", current["data_subjects_note"] or "")
            category_rows = pd.DataFrame(
                [{"Category": rc.DATA_CATEGORIES[row["category"]],
                  "Description": row.get("description", ""), "Retention": row.get("retention", "")}
                 for row in current["data_categories"]],
                columns=["Category", "Description", "Retention"])
            edited_categories = st.data_editor(
                category_rows, num_rows="dynamic", hide_index=True, width="stretch",
                column_config={"Category": st.column_config.SelectboxColumn(
                    options=list(rc.DATA_CATEGORIES.values()), required=True),
                    "Retention": st.column_config.TextColumn(
                        help="Period or criteria, if possible (let. e)")})
            sensitive_data = st.multiselect(
                "Sensitive data (LPD art. 5 let. c)", list(rc.SENSITIVE_CATEGORIES.values()),
                labels(rc.SENSITIVE_CATEGORIES, current["sensitive"]))

            st.markdown("**Recipients and security** (let. d and f)")
            recipient_rows = pd.DataFrame(
                [{"Type": rc.RECIPIENTS[row["type"]], "Description": row.get("detail", "")}
                 for row in current["recipients"]], columns=["Type", "Description"])
            edited_recipients = st.data_editor(
                recipient_rows, num_rows="dynamic", hide_index=True, width="stretch",
                column_config={
                    "Type": st.column_config.SelectboxColumn(
                        options=list(rc.RECIPIENTS.values()), required=True),
                    "Description": st.column_config.TextColumn(
                        help="Who exactly, e.g. the committee, a newsletter provider in Switzerland")})
            recipients_note = st.text_input("General note on recipients (optional)",
                                            current["recipients_note"] or "")
            security = st.multiselect("Security measures", list(rc.SECURITY_MEASURES.values()),
                                      labels(rc.SECURITY_MEASURES, current["security"]))
            security_note = st.text_input("General description of security measures",
                                          current["security_note"] or "")

            st.markdown("**Disclosure abroad** (let. g)")
            st.caption("Countries with adequate protection (OPDo annex 1, state 1 December 2025): "
                       + ", ".join(rc.ADEQUATE_COUNTRIES) + ". United States: only organisations "
                       "certified under the Swiss-US Data Privacy Framework.")
            transfer_rows = pd.DataFrame(
                [{"Recipient": row.get("recipient", ""), "Country": row["country"],
                  "Safeguard": rc.SAFEGUARDS[row["safeguard"]], "Note": row.get("note", "")}
                 for row in current["transfers"]],
                columns=["Recipient", "Country", "Safeguard", "Note"])
            edited_transfers = st.data_editor(
                transfer_rows, num_rows="dynamic", hide_index=True, width="stretch",
                column_config={"Safeguard": st.column_config.SelectboxColumn(
                    options=list(rc.SAFEGUARDS.values()), required=True)})
            if current["transfers"]:
                for row in current["transfers"]:
                    status_key, note = rc.adequacy(row["country"])
                    st.caption(f"{plain(row['country'])}: {rc.ADEQUACY_LABELS[status_key]}. {note}")
            owner = st.text_input("Owner in the organisation", current["owner"] or "")

            if st.form_submit_button("Save activity", type="primary"):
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
                         "description": row["Description"] or "", "retention": row["Retention"] or ""}
                        for row in edited_categories.to_dict("records") if row.get("Category")],
                    "sensitive": keys_of(rc.SENSITIVE_CATEGORIES, sensitive_data),
                    "recipients": [
                        {"type": recipient_keys.get(row["Type"]), "detail": row["Description"] or ""}
                        for row in edited_recipients.to_dict("records") if row.get("Type")],
                    "recipients_note": recipients_note,
                    "security": keys_of(rc.SECURITY_MEASURES, security),
                    "security_note": security_note,
                    "transfers": [
                        {"recipient": row["Recipient"] or "", "country": row["Country"] or "",
                         "safeguard": safeguard_keys.get(row["Safeguard"]), "note": row["Note"] or ""}
                        for row in edited_transfers.to_dict("records")
                        if row.get("Country") or row.get("Recipient")],
                    "owner": owner,
                    "joint_controllers": [part.strip() for part in joint.split(",") if part.strip()],
                }
                try:
                    if chosen == "new":
                        new_id = storage.add_activity(db, org_id, actor, name, purpose, **fields)
                        st.session_state["reg_activity_next"] = new_id
                    else:
                        storage.update_activity(db, org_id, chosen, actor, name=name,
                                                purpose=purpose, **fields)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

    # --- Organisation details ------------------------------------------------------------------
    with tab_org:
        with st.form("edit_org"):
            values = organisation_form("edit", org)
            if st.form_submit_button("Save organisation"):
                try:
                    storage.update_organisation(db, org_id, actor, **values)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        with st.expander("＋ Add another organisation"):
            with st.form("another_org"):
                extra = organisation_form("another")
                if st.form_submit_button("Create organisation"):
                    try:
                        name, form = extra.pop("name"), extra.pop("legal_form")
                        st.session_state["reg_org_next"] = storage.add_organisation(
                            db, actor, name, form, **extra)
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))

    with tab_log:
        events = storage.list_registre_events(db, org_id)
        st.dataframe(pd.DataFrame([dict(event) for event in events],
                                  columns=["at", "actor", "action"]),
                     hide_index=True, width="stretch")
