"""DSAR Flow: web interface (learning prototype, synthetic data only)."""
import os
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import ai
import autocheck
import deadlines
import identity
import intake
import letters
import mailfetch
import reminders
import report
import storage

st.set_page_config(page_title="DSAR Flow", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 1rem; max-width: 1400px;}
.topbar {display:flex; justify-content:space-between; align-items:center; background:linear-gradient(90deg,#1e3a8a,#1d4ed8); color:#fff;
         border:0; border-radius:10px; padding:.7rem 1.2rem; margin-bottom:1rem;}
.st-key-case_box, .st-key-req_box, .st-key-today_box, .st-key-rem_box {padding:0 1rem 1rem; overflow:hidden; background:#fff;}
.casebar {background:#e0e7ff; color:#1e3a8a; font-weight:600; font-size:1.05rem;
          padding:.6rem 1rem; margin:0 -1rem .9rem; border-bottom:1px solid #c7d2fe;}
.st-key-tile_all button, .st-key-tile_overdue button, .st-key-tile_soon button {
    height:auto; min-height:4.2rem; border:1px solid #e5e7eb; }
.st-key-tile_all button > div, .st-key-tile_overdue button > div, .st-key-tile_soon button > div {
    width:100%; justify-content:flex-start; text-align:left; }
.st-key-tile_all button p, .st-key-tile_overdue button p, .st-key-tile_soon button p {
    text-align:left; font-size:.8rem; line-height:1.3; margin:0; }
.st-key-tile_all button strong, .st-key-tile_overdue button strong, .st-key-tile_soon button strong {
    font-size:1.7rem; font-weight:500; }
.topbar b {font-size:1.25rem; color:#fff; letter-spacing:.02em;}
.topbar span {color:#dbeafe; font-size:.9rem;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e5e7eb; border-radius:10px;
                          padding:.4rem .7rem;}
[data-testid="stMetricLabel"] p {font-size:.74rem; color:#6b7280;}
[data-testid="stMetricValue"] {font-size:1.5rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:10px; background:#fff;}
[class*="st-key-open_"] button {justify-content:flex-start; text-align:left;}
.stepper {display:flex; margin:.2rem 0 1rem;}
.stepper span {flex:1; padding:.55rem .8rem; border:1px solid #e5e7eb; background:#fff;
               font-size:.92rem; color:#6b7280;}
.stepper span small {display:block; font-size:.7rem; opacity:.85;}
.stepper span:first-child {border-radius:8px 0 0 8px;}
.stepper span:last-child {border-radius:0 8px 8px 0;}
.stepper .done {background:#f0fdf4; border-color:#bbf7d0; color:#15803d;}
.stepper .cur {background:#1d4ed8; border-color:#1d4ed8; color:#fff; font-weight:600;}
</style>""", unsafe_allow_html=True)

st.markdown('<div class="topbar"><b>DSAR Flow</b><span>Entreprise Fictive SA · fictional data · '
            'prototype, not legal advice</span></div>', unsafe_allow_html=True)

db = storage.connect()
alerts = reminders.collect(db)
overview = storage.stats(db)
page = st.session_state.setdefault("page", "cases")


@st.fragment(run_every="60s")
def auto_inbox_check():
    """While the app is open: check the inbox once a day from 10:30 and raise a notice."""
    connection = storage.connect()
    now = datetime.now()
    if (os.environ.get("DSAR_AUTO_INBOX", "1") != "0"
            and autocheck.inbox_check_due(now, storage.get_meta(connection,
                                                                "last_inbox_check"),
                                      autocheck.get_check_time(connection))):
        result = autocheck.run_inbox_check(connection, now)
        if result["new_ids"] or result["error"]:
            st.session_state["inbox_notice"] = result
            connection.close()
            st.rerun()  # refresh the whole page so the notice and the case list update
    checked = storage.get_meta(connection, "last_inbox_check_at")
    chosen = autocheck.get_check_time(connection)
    connection.close()
    mailbox = mailfetch.settings()
    st.caption(f"Automatic check every day at {chosen:%H:%M} while this page is open. "
               "Last check: " + (checked.replace("T", " ") if checked else "not yet")
               + ". " + (f"Mailbox: {mailbox['user']}." if mailbox
                         else "No mailbox connected (inbox folder only)."))


def storage_log_download(case_id, approved):
    connection = storage.connect()
    kind = "report" if approved else "draft report"
    storage.log_event(connection, case_id, "system", f"{kind} downloaded")
    connection.close()


def go(page_name):
    st.session_state["page"] = page_name


def matches_focus(case, focus):
    """Cases an overview tile stands for: open cases overdue, or due within 5 days."""
    days = case["days_left"]
    if focus == "overdue":
        return case["status"] in storage.OPEN and days is not None and days < 0
    if focus == "soon":
        return case["status"] in storage.OPEN and days is not None and 0 <= days <= 5
    return False


def set_focus(key):
    """Clicking a tile in Today: matching cases go to the top of the table, first one opens."""
    st.session_state["focus"] = None if key == "all" else key
    st.session_state["focus_pending"] = True


def open_selected_case(ids, table_key):
    rows = st.session_state[table_key].selection.rows
    if rows:
        st.session_state["case_id"] = ids[rows[0]]


def show_stage(case_id, stage_number):
    st.session_state.setdefault("views", {})[case_id] = stage_number


STAGE_ICONS = ("📥", "🔎", "🗂️", "✉️", "🔒")  # register, identify, process, answer, close


def due_badge(case):
    days_left = case["days_left"]
    if days_left is None:
        return ":gray-badge[closed]" if case["status"] == "closed" else ":gray-badge[answered]"
    if days_left < 0:
        return f":red-badge[overdue {-days_left} d]"
    if days_left == 0:
        return ":red-badge[due today]"
    return f":{'orange' if days_left <= 5 else 'green'}-badge[{days_left} d left]"


notice = st.session_state.get("inbox_notice")
if notice:
    if notice["error"]:
        st.error(f"The automatic inbox check failed: {notice['error']}")
    if notice["new_ids"]:
        st.warning("**New request(s) found by the daily inbox check:**\n\n"
                   + "\n".join(f"- {line}" for line in notice["lines"])
                   + "\n\nOpen them in the list and confirm type and law.")
    if st.button("Dismiss notice"):
        st.session_state.pop("inbox_notice")
        st.rerun()

# ---------------------------------------------------------------- page: new request
if page == "new":
    st.button("← Back to cases", on_click=go, args=("cases",))
    st.header("New request")
    with st.container(border=True):
        st.markdown("**Register a request by hand**")
        form_number = st.session_state.setdefault("form_number", 0)  # new key = empty box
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
            channel = st.selectbox("Received through", list(storage.CHANNELS),
                                   format_func=storage.CHANNELS.get, index=None)
            law = st.selectbox("Applicable law", ["nLPD", "GDPR", "both"])
            types = ["access", "erasure", "rectification", "other"]
            request_type = st.selectbox(
                "Request type (you decide)", types,
                index=types.index(suggested) if suggested in types else None)
            if st.form_submit_button("Register request"):
                try:
                    if request_type is None:
                        raise ValueError("Choose a request type")
                    new_id = storage.add_case(db, requester, received, law, request_type,
                                              suggested, message=message.strip() or None,
                                              channel=channel)
                    st.session_state.pop("suggestion", None)
                    st.session_state["form_number"] += 1
                    st.session_state["case_id"] = new_id
                    st.session_state["registered"] = new_id
                    st.session_state["page"] = "cases"
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
    db.close()
    st.stop()

# ---------------------------------------------------------------- page: cases
cases = [dict(row) for row in storage.list_cases(db)]
for case in cases:
    days = (date.fromisoformat(case["due"]) - date.today()).days
    case["days_left"] = None if case["status"] in ("sent", "closed") else days
    case["stage_number"] = storage.stage(case)
by_id = {case["id"]: case for case in cases}
if cases and st.session_state.get("case_id") not in by_id:
    st.session_state["case_id"] = cases[0]["id"]
focus = st.session_state.get("focus")
shown = sorted(cases, key=lambda c: not matches_focus(c, focus)) if focus else list(cases)
if st.session_state.pop("focus_pending", False) and focus and matches_focus(shown[0], focus):
    st.session_state["case_id"] = shown[0]["id"]
case_id = st.session_state.get("case_id")
table_key = f"case_table_{focus}"

left, right = st.columns([1, 2.7], gap="medium")

# ---- left panel: today and reminders
with left:
    with st.container(border=True, key="today_box"):
        st.markdown('<div class="casebar">Today</div>', unsafe_allow_html=True)
        metric_left, metric_right = st.columns(2)
        focus = st.session_state.get("focus")
        for column, key, count, label in ((metric_left, "all", overview["open"], "Open"),
                                          (metric_right, "overdue", overview["overdue"],
                                           "Overdue"),
                                          (metric_left, "soon", overview["soon"],
                                           "Due in 5 days")):
            column.button(f"**{count}**  \n{label}", key=f"tile_{key}", width="stretch",
                          on_click=set_focus, args=(key,),
                          type="primary" if (focus or "all") == key else "secondary")
        metric_right.metric("Avg. days", "-" if overview["average_days"] is None
                            else overview["average_days"])
    with st.container(border=True, key="rem_box"):
        st.markdown(f'<div class="casebar">Reminders ({len(alerts)})</div>',
                    unsafe_allow_html=True)
        if not alerts:
            st.caption("No reminders.")
        else:
            badges = {"overdue": ":red-badge[overdue]", "today": ":red-badge[today]",
                      "soon": ":orange-badge[soon]", "action": ":orange-badge[to do]",
                      "info": ":blue-badge[info]"}
            with st.container(height=min(90 * len(alerts), 420), border=False):
                for alert in alerts:
                    st.markdown(f"{badges[alert['level']]} **{alert['requester']}** "
                                f"(#{alert['case_id']})  \n{alert['text']}")

# ---- right: case detail
with right:
    if "registered" in st.session_state:
        st.success(f"Case {st.session_state.pop('registered')} registered.")
    with st.container(border=True, key="req_box"):
        st.markdown(f'<div class="casebar">Requests ({len(cases)})</div>', unsafe_allow_html=True)
        if cases:
            table = pd.DataFrame([{
                "#": c["id"], "Requester": c["requester"],
                "Stage": "done" if c["stage_number"] == 6 else
                         f"{c['stage_number']} {storage.STAGES[c['stage_number'] - 1]}",
                "Status": c["status"], "Type": c["request_type"], "Law": c["law"],
                "Due": c["due"], "Days left": "" if c["days_left"] is None else str(c["days_left"])} for c in shown])
            paint = {c["id"]: matches_focus(c, focus) for c in shown}
            highlighted = table.style.apply(
                lambda row: ["background-color: #dbeafe; font-weight: 600"
                             if row["#"] == case_id else
                             ("background-color: #fef3c7" if paint[row["#"]] else "")
                             for _ in row], axis=1)
            st.dataframe(highlighted, hide_index=True, key=table_key,
                         on_select=lambda: open_selected_case([c["id"] for c in shown],
                                                              table_key),
                         selection_mode="single-row", width="stretch",
                         height=min(35 * (len(cases) + 1) + 3, 250))
            st.caption({"soon": "Cases due within 5 days are on top (yellow). ",
                        "overdue": "Overdue cases are on top (yellow). "}.get(focus, "")
                       + "Click a row to open the case below.")
        button_check, button_new, button_time, button_note = st.columns([1, 1, 1, 2.2])
        if button_check.button("Check inbox", width="stretch"):
            with st.spinner("Reading the mailbox and the inbox folder..."):
                st.session_state["manual_check"] = mailfetch.collect_and_process(db)
            st.rerun()  # refresh the table, reminders and numbers with the new cases
        button_new.button("＋ New request", width="stretch", on_click=go, args=("new",))
        with button_time.popover("⏰ Check time", width="stretch"):
            picked = st.time_input("Daily automatic check", value=autocheck.get_check_time(db),
                                   step=900, key="check_time_input")
            if st.button("Save time", key="save_check_time"):
                autocheck.set_check_time(db, picked)
                st.session_state["check_time_saved"] = picked.strftime("%H:%M")
                st.rerun()
            if st.session_state.get("check_time_saved"):
                st.caption(f"Saved: {st.session_state['check_time_saved']}")
        with button_note:
            auto_inbox_check()
        result = st.session_state.get("manual_check")
        if result is not None:
            added = [line for line in result if "opened" in line]
            problems = [line for line in result if "opened" not in line]
            if not result:
                st.info("No new messages.")
            else:
                if added:
                    st.success(f"{len(added)} new request{'s' if len(added) != 1 else ''} added."
                               + "".join(f"\n- {line}" for line in added))
                if problems:
                    st.error("Problems:" + "".join(f"\n- {line}" for line in problems))
    if not cases:
        st.info("No cases yet. Add one with the button above.")
        db.close()
        st.stop()

    case = by_id[case_id]
    current = case["status"]
    target = storage.next_status(current)
    number = case["stage_number"]
    ready = (case["request_type"] == "access" and not case["needs_review"]
             and bool(case["identity"]))

    # Which stage panel is open: follows the case when it moves on, or what the user clicked.
    last_stage = st.session_state.setdefault("last_stage", {})
    views = st.session_state.setdefault("views", {})
    if last_stage.get(case_id) != number:
        last_stage[case_id] = number
        views[case_id] = number
    view = min(views.get(case_id, number), 5)

    with st.container(border=True, key="case_box"):
        st.markdown(f'<div class="casebar">Case {case_id}: {case["requester"]}</div>',
                    unsafe_allow_html=True)
        st.markdown(f":blue-badge[{current}] :gray-badge[{case['request_type']}] "
                    f":gray-badge[{case['law']}] "
                    + (f":gray-badge[{storage.CHANNELS[case['channel']]}] "
                       if case.get("channel") else "") + f"{due_badge(case)} :gray-badge[due {case['due']}]")
        for column, (i, name) in zip(st.columns(5), enumerate(storage.STAGES, 1)):
            mark = "✓ " if i < number else ("● " if i == number else "")
            column.button(f"{mark}{STAGE_ICONS[i - 1]} {name}", key=f"stage_{i}",
                          width="stretch", on_click=show_stage, args=(case_id, i),
                          type="primary" if i == view else "secondary")
        if view != number and number <= 5:
            st.caption(f"This case is at stage {number}: {storage.STAGES[number - 1]}.")
        summary = storage.answer_summary(db, case_id) if current in ("sent", "closed") else None
        if summary:
            st.info(storage._summary_text(summary).capitalize() + ".")

        # data shared by several panels
        held_back, records, notes_found = 0, {}, []
        if ready and case["customer_id"]:
            records, held_back = report.collect(
                case["customer_id"], include_internal=bool(case["include_internal"]))
            notes_found = report.internal_notes(case["customer_id"])
            held_back = len(notes_found) if not case["include_internal"] else 0

        owner = {"in_review": 3, "approved": 4, "sent": 4, "closed": 5}.get(target)

        def next_step_card():
            """The button that moves the case on; shown in the stage that owns that step."""
            mine = owner if case["request_type"] == "access" else number
            if target is None or case["needs_review"] or view != mine:
                return
            with st.container(border=True):
                st.markdown("**Next step**")
                actor = st.text_input("Your name")
                if st.button(f"Move to {target}"):
                    try:
                        storage.set_status(db, case_id, target, actor)
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))

        # ================= stage 1: Enregistrer
        if view == 1:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown("**Message received**")
                    text = case["message"] or intake.find_processed_message(
                        case_id, case["requester"], case["received"])
                    # st.text shows the message as plain text: links or formatting stay inactive
                    st.text(text or "No message saved for this case.")
                    if case["identity"]:
                        st.success(f"Identity verified: {case['identity']}")
                    else:
                        st.error("Identity NOT verified. The case cannot be approved or sent.")
                        with st.expander("Verify identity", expanded=True):
                            st.caption("Ask the requester to verify. Copy this text; the tool "
                                       "sends nothing.")
                            st.code(letters.identity_request(case), language=None, wrap_lines=True)
                            method = st.selectbox("How was identity checked?", storage.METHODS,
                                                  index=None, key=f"method_{case_id}")
                            verifier = st.text_input("Your name", key=f"verifier_{case_id}")
                            if st.button("Record verification"):
                                try:
                                    storage.verify_identity(db, case_id, method, verifier)
                                    st.rerun()
                                except ValueError as error:
                                    st.error(str(error))
                    with st.expander("Acknowledgement of receipt"):
                        st.caption("Confirms the date, the deadline and that the answer is free. "
                                   "Copy this text; the tool sends nothing.")
                        st.code(letters.acknowledgement(case), language=None, wrap_lines=True)
            with panel_right:
                with st.container(border=True):
                    st.markdown("**Type and law**")
                    if case["needs_review"]:
                        st.warning(f"Suggested type: **{case['request_type']}**. Read the "
                                   "message, then confirm.")
                        types = ["access", "erasure", "rectification", "other"]
                        guess = case["request_type"]
                        kind = st.selectbox("Type", types, key=f"kind_{case_id}",
                                            index=types.index(guess) if guess in types else None)
                        case_law = st.selectbox("Law", ["nLPD", "GDPR", "both"], index=2,
                                                key=f"law_{case_id}")
                        confirmer = st.text_input("Your name", key=f"confirmer_{case_id}")
                        if st.button("Confirm case"):
                            try:
                                storage.confirm_case(db, case_id, kind, case_law, confirmer)
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))
                    else:
                        st.success(f"Confirmed: **{case['request_type']}**, law {case['law']}, "
                                   f"due {case['due']}.")
                    if not case["identity"] and not case["needs_review"]:
                        st.info("Verify the identity (card on the left) to continue.")
            next_step_card()

        # ================= stage 2: Identifier
        if view == 2:
            with st.container(border=True):
                st.markdown("**Data found (register of processing activities)**")
                if case["request_type"] != "access":
                    st.caption("Only for access requests.")
                elif not ready:
                    st.caption("Available once the case is confirmed and the identity is "
                               "verified (stage 1).")
                elif not case["customer_id"]:
                    customers = {c["customer_id"]: f"{c['customer_id']} - {c['name']} "
                                                   f"({c['email']})"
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
                    entries = report.register()
                    st.dataframe([
                        {"source": report.SOURCES[s], "records": len(rows),
                         "where": entries[s]["location"], "retention": entries[s]["retention"],
                         "processor": entries[s]["processor"], "security": entries[s]["security"]}
                        for s, rows in records.items()], hide_index=True)
                    st.caption("The security column is internal and never appears in the report.")
                    with st.expander("Records (open to review)"):
                        for source, rows in records.items():
                            if rows:
                                st.write(f"**{report.SOURCES[source]}**")
                                st.dataframe(rows, hide_index=True)
                    if notes_found:
                        with st.expander(f"Internal notes ({len(notes_found)}): review before "
                                         "deciding", expanded=not case["decision"]):
                            st.caption("Not in the report unless you answer fully and confirm "
                                       "that they name no other person.")
                            for source_name, reference, note_text in notes_found:
                                st.text(f"{source_name} / {reference}: {note_text}")
                    gaps = report.unexplained_fields(records)
                    if gaps:
                        st.warning("These fields are not explained in data/lexicon.csv, so the "
                                   "report would show them without explanation: " + ", ".join(gaps))
            next_step_card()

        # ================= stage 3: Traiter
        if view == 3:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown("**Decision of the DPO**")
                    if not ready or case["request_type"] != "access":
                        st.caption("Available for confirmed access requests with a verified "
                                   "identity.")
                    elif not case["customer_id"] and not case["decision"]:
                        st.caption("Link a customer record first (stage 2). Refusal or deferral "
                                   "need no record.")
                    if ready and case["decision"]:
                        label = dict(zip(storage.DECISIONS, ("Full answer", "Partial answer",
                                                             "Refusal", "Deferral")))[
                            case["decision"]]
                        ground_text = dict((g[0], g[1]) for g in storage.GROUNDS).get(
                            case["decision_ground"])
                        st.success(f"Recorded: **{label}**"
                                   + (f". Ground: {ground_text}. Reason: {case['decision_note']}"
                                      if ground_text else ""))
                    if ready and current == "new":
                        st.info("Move the case to in_review (Next step) before deciding.")
                    if ready and current == "in_review":
                        options = ["full", "partial"] if case["customer_id"] else []
                        options += ["refused", "deferred"]
                        names = {"full": "Full answer", "partial": "Partial answer (restriction)",
                                 "refused": "Refusal", "deferred": "Deferral"}
                        choice = st.radio("Decision", options, format_func=names.get, index=None,
                                          key=f"decision_{case_id}")
                        ground, note, include = None, "", False
                        if choice == "full" and held_back:
                            include = st.checkbox(
                                f"I read the {held_back} internal note(s). They name no other "
                                "person, so they go into the report.", key=f"include_{case_id}")
                        if choice and choice != "full":
                            grounds = {g[0]: g[1] for g in storage.GROUNDS}
                            ground = st.selectbox("Legal ground (art. 26 nLPD)", list(grounds),
                                                  format_func=grounds.get, index=None,
                                                  key=f"ground_{case_id}")
                            note = st.text_input("Reason, in a few words (shown to the requester)",
                                                 key=f"note_{case_id}")
                        checked = False
                        if choice in ("full", "partial"):
                            checked = st.checkbox(
                                "I checked that the answer is complete and correct and holds "
                                "only the requester's own data (no third-party data). A "
                                "knowingly false or incomplete answer is an offence "
                                "(art. 60 nLPD).", key=f"check_{case_id}")
                        decider = st.text_input("Your name", key=f"decider_{case_id}")
                        if st.button("Record decision"):
                            try:
                                if choice == "full" and held_back and not include:
                                    raise ValueError("Confirm that the internal notes name no one "
                                                     "else, or choose a partial answer")
                                storage.record_decision(db, case_id, choice, ground, note, decider,
                                                        include_internal=include,
                                                        checklist=checked)
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))
            with panel_right:
                if held_back:
                    st.warning(f"{held_back} internal note(s) are left out of the report. Full "
                               "answer: confirm they name no one else. If they do, choose a "
                               "partial answer.")
                    for source_name, reference, note_text in notes_found:
                        st.text(f"{source_name} / {reference}: {note_text}")
                next_step_card()

        # ================= stage 4: Répondre
        if view == 4:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown("**PDF report**")
                    if ready and case["decision"]:
                        approved = current in ("approved", "sent", "closed")
                        st.markdown(":green-badge[approved]" if approved
                                    else ":red-badge[DRAFT, not approved]")
                        st.caption("French report with purpose, retention, origin, processor, "
                                   "recipients and a lexicon of the terms used.")
                        st.download_button(
                            "Download PDF" if approved else "Download draft PDF",
                            data=report.build_pdf(case, case["customer_id"], approved),
                            file_name=f"case{case_id}_{'report' if approved else 'draft'}.pdf",
                            mime="application/pdf",
                            on_click=storage_log_download, args=(case_id, approved),
                        )
                    else:
                        st.caption("Available after the decision is recorded (stage 3).")
                next_step_card()
            with panel_right:
                if ready and case["decision"] and current in ("approved", "sent", "closed"):
                    with st.container(border=True):
                        st.markdown("**Delivery of the answer**")
                        if case["delivery"]:
                            st.success(f"**{storage.DELIVERY[case['delivery']][0]}**. "
                                       f"{case['delivery_detail']}")
                        else:
                            labels = {key: value[0] for key, value in storage.DELIVERY.items()}
                            method = st.radio("How will the answer be delivered?", list(labels),
                                              format_func=labels.get, index=None,
                                              key=f"delivery_{case_id}")
                            if method:
                                st.caption(storage.DELIVERY[method][1])
                                if method == "encrypted_email":
                                    detail = st.selectbox("Channel used for the password",
                                                          storage.PASSWORD_CHANNELS, index=None,
                                                          key=f"channel_{case_id}")
                                else:
                                    detail = st.text_input("Reference (tracking number, receipt)",
                                                           key=f"reference_{case_id}")
                                sender = st.text_input("Your name", key=f"sender_{case_id}")
                                if st.button("Record delivery"):
                                    try:
                                        storage.record_delivery(db, case_id, method, detail,
                                                                sender)
                                        st.rerun()
                                    except ValueError as error:
                                        st.error(str(error))
                elif ready and case["decision"]:
                    st.info("Approve the report (Next step) to record how it is delivered.")
            if ready and case["decision"]:
                with st.expander("Reply letter (draft)", expanded=current in ("approved", "sent")):
                    st.caption("Cover letter for the PDF. Copy it; the tool sends nothing. "
                               + ("" if case["delivery"] else "Record the delivery method to add "
                                  "the sentence about how the answer arrives."))
                    st.code(letters.answer_letter(case), language=None, wrap_lines=True)

        # ================= stage 5: Clôturer
        if view == 5:
            with st.container(border=True):
                st.markdown("**Closing**")
                if summary:
                    st.info(storage._summary_text(summary).capitalize() + ".")
                elif current in storage.OPEN:
                    st.caption("The case can be closed after the answer was sent (stage 4).")
                if current == "closed":
                    st.success("This case is closed. The audit log keeps the proof of what was "
                               "done and when.")
            next_step_card()

        # ---- always available: extension and audit log
        if current in storage.OPEN and not case["needs_review"]:
            with st.expander("Extend the deadline"):
                st.caption("Use only after the requester has been told the new date and why.")
                old_due = date.fromisoformat(case["due"])
                new_due = st.date_input("New due date", value=old_due + timedelta(days=30),
                                        key=f"due_{case_id}")
                reason = st.text_input("Reason", key=f"reason_{case_id}")
                if reason.strip():
                    st.caption("Draft notice for the requester (copy it; the tool sends nothing):")
                    st.code(letters.extension_notice(case, new_due, reason), language=None,
                            wrap_lines=True)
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

        with st.expander("Audit log", expanded=False):
            events = [dict(row) for row in storage.list_events(db, case_id)]
            if events:
                st.dataframe(events, hide_index=True)
            else:
                st.write("No entries for this case.")

db.close()
