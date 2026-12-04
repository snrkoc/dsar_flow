"""DSAR Flow: first screen (learning prototype, synthetic data only)."""
from datetime import date, timedelta

import streamlit as st

import ai
import deadlines
import identity
import intake
import report
import storage

st.set_page_config(page_title="DSAR Flow", layout="wide")
st.title("DSAR Flow")
st.caption("Learning prototype. Use synthetic data only. Not legal advice.")

db = storage.connect()

st.header("Inbox")
if st.button("Check inbox"):
    for line in intake.process_inbox(db) or ["No new messages."]:
        st.write(line)

st.header("New request")
form_number = st.session_state.setdefault("form_number", 0)  # new key = empty text box
message = st.text_area("Request text (optional, saved with the case)",
                       key=f"message_{form_number}")
if st.button("Suggest type"):
    try:
        st.session_state["suggestion"] = (message, ai.classify(message))
    except ValueError as error:
        st.error(str(error))
    except Exception as error:  # model not running or not installed
        st.warning(f"No suggestion available, choose the type yourself. ({error})")

suggested = None
stored = st.session_state.get("suggestion")
if stored and stored[0] == message:  # ignore a suggestion made for an older text
    suggested = stored[1]
    st.info(f"Model suggestion: **{suggested}**. Check it: the model can be wrong.")
with st.form("new_case", clear_on_submit=True):
    requester = st.text_input("Requester name")
    received = st.date_input("Received on", value=date.today(), max_value=date.today())
    law = st.selectbox("Applicable law", ["nLPD", "GDPR", "both"])
    types = ["access", "erasure", "rectification", "other"]
    request_type = st.selectbox(
        "Request type (you decide)",
        types,
        index=types.index(suggested) if suggested in types else None,
    )
    if st.form_submit_button("Register request"):
        try:
            if request_type is None:
                raise ValueError("Choose a request type")
            case_id = storage.add_case(db, requester, received, law, request_type, suggested,
                                       message=message.strip() or None)
            st.session_state.pop("suggestion", None)
            st.session_state["form_number"] += 1
            st.session_state["registered"] = case_id
            st.rerun()
        except ValueError as error:
            st.error(str(error))
if "registered" in st.session_state:
    st.success(f"Case {st.session_state.pop('registered')} registered.")

def open_selected_case(ids):
    """Clicking a row in the table opens that case below."""
    rows = st.session_state["case_table"].selection.rows
    if rows:
        st.session_state["case_id"] = ids[rows[0]]


def storage_log_download(case_id, approved):
    connection = storage.connect()
    kind = "report" if approved else "draft report"
    storage.log_event(connection, case_id, "system", f"{kind} downloaded")
    connection.close()


st.header("Cases")
cases = [dict(row) for row in storage.list_cases(db)]
if not cases:
    st.info("No cases yet.")
else:
    for case in cases:
        days = (date.fromisoformat(case["due"]) - date.today()).days
        case["days_left"] = None if case["status"] == "sent" else days
        case["weekend_due"] = deadlines.is_weekend(date.fromisoformat(case["due"]))
    st.caption("Select a row (box on the left) to open the case and read the message.")
    st.dataframe(
        [{key: value for key, value in case.items() if key != "message"} for case in cases],
        hide_index=True,
        key="case_table",
        on_select=lambda: open_selected_case([case["id"] for case in cases]),
        selection_mode="single-row",
    )

    st.header("Case actions")
    by_id = {case["id"]: case for case in cases}
    case_id = st.selectbox("Case id", list(by_id), key="case_id")
    case = by_id[case_id]
    st.subheader(f"Message from {case['requester']}")
    text = case["message"] or intake.find_processed_message(
        case_id, case["requester"], case["received"])
    with st.container(border=True):
        # st.text shows the message as plain text: links or formatting in it stay inactive
        st.text(text or "No message saved for this case.")
    current = by_id[case_id]["status"]
    target = storage.next_status(current)
    st.write(f"Current status: **{current}**")
    if case["identity"]:
        st.success(f"Identity verified: {case['identity']}")
    else:
        st.error("Identity NOT verified. The case cannot be approved or sent.")
        with st.expander("Verify identity", expanded=True):
            st.caption("Ask the requester to verify. Copy this text; the tool sends nothing.")
            st.code(
                f"Bonjour {case['requester']},\n\n"
                f"Nous avons reçu votre demande le {case['received']}. Avant de la traiter, "
                "nous devons vérifier votre identité. Merci de nous écrire depuis l'adresse "
                "e-mail enregistrée chez nous ou de vous connecter à votre espace client.\n\n"
                "Meilleures salutations",
                language=None, wrap_lines=True)
            method = st.selectbox("How was identity checked?", storage.METHODS, index=None,
                                  key=f"method_{case_id}")
            verifier = st.text_input("Your name", key=f"verifier_{case_id}")
            if st.button("Record verification"):
                try:
                    storage.verify_identity(db, case_id, method, verifier)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

    if by_id[case_id]["needs_review"]:
        st.warning("Opened automatically. Read the message above, then confirm.")
        types = ["access", "erasure", "rectification", "other"]
        guess = by_id[case_id]["request_type"]
        kind = st.selectbox("Type", types, key=f"kind_{case_id}",
                            index=types.index(guess) if guess in types else None)
        case_law = st.selectbox("Law", ["nLPD", "GDPR", "both"], index=2, key=f"law_{case_id}")
        confirmer = st.text_input("Your name", key=f"confirmer_{case_id}")
        if st.button("Confirm case"):
            try:
                storage.confirm_case(db, case_id, kind, case_law, confirmer)
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    elif target is None:
        st.info("This case is closed.")
    else:
        actor = st.text_input("Your name")
        if st.button(f"Move to {target}"):
            try:
                storage.set_status(db, case_id, target, actor)
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    if current != "sent" and not by_id[case_id]["needs_review"]:
        with st.expander("Extend the deadline"):
            st.caption("Use only after the requester has been told the new date and why.")
            old_due = date.fromisoformat(by_id[case_id]["due"])
            new_due = st.date_input("New due date", value=old_due + timedelta(days=30),
                                    key=f"due_{case_id}")
            reason = st.text_input("Reason", key=f"reason_{case_id}")
            extender = st.text_input("Your name", key=f"extender_{case_id}")
            told = st.checkbox("The requester has been informed", key=f"told_{case_id}")
            if st.button("Save extension"):
                try:
                    if not told:
                        raise ValueError("Inform the requester first")
                    storage.extend_case(db, case_id, new_due, reason, extender)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

    st.subheader("Access report (PDF)")
    if case["request_type"] != "access":
        st.caption("Only for access requests.")
    elif case["needs_review"] or not case["identity"] or current == "new":
        st.caption("Available once the case is confirmed, identity is verified and the case "
                   "is in review.")
    elif not case["customer_id"]:
        customers = {c["customer_id"]: f"{c['customer_id']} - {c['name']} ({c['email']})"
                     for c in identity.load_customers()}
        chosen = st.selectbox("Customer record", list(customers), index=None,
                              format_func=customers.get, key=f"customer_{case_id}")
        linker = st.text_input("Your name", key=f"linker_{case_id}")
        if st.button("Link record"):
            try:
                storage.link_customer(db, case_id, chosen, linker)
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    else:
        records, held_back = report.collect(case["customer_id"])
        for source, rows in records.items():
            st.write(f"**{report.SOURCES[source]}**: {len(rows)} record(s)")
            if rows:
                st.dataframe(rows, hide_index=True)
        if held_back:
            st.warning(f"{held_back} internal note(s) may name other people and are left out. "
                       "Review them in the source files before approving.")
        approved = current in ("approved", "sent")
        st.download_button(
            "Download PDF" if approved else "Download draft PDF",
            data=report.build_pdf(case, case["customer_id"], approved),
            file_name=f"case{case_id}_{'report' if approved else 'draft'}.pdf",
            mime="application/pdf",
            on_click=storage_log_download, args=(case_id, approved),
        )

    st.subheader("Audit log")
    events = [dict(row) for row in storage.list_events(db, case_id)]
    if events:
        st.dataframe(events, hide_index=True)
    else:
        st.write("No entries for this case.")

db.close()
