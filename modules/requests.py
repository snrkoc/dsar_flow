"""Castrum DPO, module Accès: handling of data subject access requests (DSAR).

Learning prototype, synthetic data only. Runs as a page of app.py.
"""
import os
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import accounts
import ai
import autocheck
import deadlines
import identity
import intake
import letters
import mailfetch
import registre_check
import reminders
import report
import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_, pgettext


def law_label(law: str) -> str:
    """Shown name of a stored law key. The stored key "nLPD" is an old internal code, kept in
    stored cases; it is never shown."""
    return {"nLPD": _("FADP"), "GDPR": _("GDPR"), "both": _("FADP and GDPR")}.get(law, law)


db = storage.connect()
org_id = ui.current_org()  # chosen in the top bar, see ui.org_switcher
if not ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    st.stop()
org = storage.get_organisation(db, org_id)
is_demo = org["name"] == storage.DEMO_ORG  # the inbox and customer file belong to the demo
alerts = reminders.collect(db, org_id=org_id)
overview = storage.stats(db, org_id=org_id)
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
    st.caption(_('Automatic check every day at {chosen:%H:%M} while this page is open. Last check: ').format(chosen=chosen) + (checked.replace("T", " ") if checked else _("not yet"))
               + ". " + (_('Mailbox: {user}.').format(user=mailbox['user']) if mailbox
                         else _("No mailbox connected (inbox folder only).")))


def storage_log_download(case_id, approved):
    connection = storage.connect()
    kind = "report" if approved else "draft report"
    storage.log_event(connection, case_id, ui.current_user() or "system", f"{kind} downloaded",
                      need=None)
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
        return ":red-badge[" + _("due today") + "]"
    return f":{'orange' if days_left <= 5 else 'green'}-badge[" + _("{days} d left").format(days=days_left) + "]"


notice = st.session_state.get("inbox_notice")
if notice:
    if notice["error"]:
        st.error(_('The automatic inbox check failed: {error}').format(error=notice['error']))
    if notice["new_ids"]:
        st.warning(_("**New request(s) found by the daily inbox check:**\n\n{lines}\n\nOpen them in the "
                     "list and confirm type and law.").format(
                       lines="\n".join(f"- {line}" for line in notice["lines"])))
    if st.button(_("Dismiss notice")):
        st.session_state.pop("inbox_notice")
        st.rerun()

# ---------------------------------------------------------------- page: new request
if page == "new":
    st.button(_("← Back to cases"), on_click=go, args=("cases",))
    st.header(_("New request"))
    with st.container(border=True):
        st.markdown(_("**Register a request by hand**"))
        form_number = st.session_state.setdefault("form_number", 0)  # new key = empty box
        message = st.text_area(_("Request text (optional, saved with the case)"),
                               key=f"message_{form_number}")
        if st.button(_("Suggest type")):
            try:
                st.session_state["suggestion"] = (message, ai.classify(message))
            except ValueError as error:
                st.error(ui_lang.err(error))
            except Exception as error:  # model not running or not installed
                st.warning(_('No suggestion available, choose the type yourself. ({error})').format(error=ui_lang.err(error)))
        suggested = None
        stored = st.session_state.get("suggestion")
        if stored and stored[0] == message:  # ignore a suggestion made for an older text
            suggested = stored[1]
            st.info(_('Model suggestion: **{suggested}**. Check it: the model can be wrong.').format(suggested=suggested))
        with st.form("new_case", clear_on_submit=True):
            requester = st.text_input(_("Requester name"))
            received = st.date_input(_("Received on"), value=date.today(), max_value=date.today())
            channel = st.selectbox(_("Received through"), list(storage.CHANNELS),
                                   format_func=ui_lang.labels(storage.CHANNELS), index=None)
            law = st.selectbox(_("Applicable law"), ["nLPD", "GDPR", "both"], format_func=law_label)
            types = ["access", "erasure", "rectification", "other"]
            request_type = st.selectbox(
                _("Request type (you decide)"), types,
                index=types.index(suggested) if suggested in types else None, format_func=_)
            if st.form_submit_button(_("Register request")):
                try:
                    if request_type is None:
                        raise ValueError(_("Choose a request type"))
                    new_id = storage.add_case(db, requester, received, law, request_type,
                                              suggested, message=message.strip() or None,
                                              channel=channel, org_id=org_id)
                    st.session_state.pop("suggestion", None)
                    st.session_state["form_number"] += 1
                    st.session_state["case_id"] = new_id
                    st.session_state["registered"] = new_id
                    st.session_state["page"] = "cases"
                    st.rerun()
                except ValueError as error:
                    st.error(ui_lang.err(error))
    db.close()
    st.stop()

# ---------------------------------------------------------------- page: cases
cases = [dict(row) for row in storage.list_cases(db, org_id)]
for case in cases:
    case["controller"] = storage.controller_line(org)  # name on letters and reports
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
        st.markdown(_('<div class="casebar">Today</div>'), unsafe_allow_html=True)
        metric_left, metric_right = st.columns(2)
        focus = st.session_state.get("focus")
        for column, key, count, label in ((metric_left, "all", overview["open"], _(pgettext("status", "Open"))),
                                          (metric_right, "overdue", overview["overdue"],
                                           _("Overdue")),
                                          (metric_left, "soon", overview["soon"],
                                           _("Due in 5 days"))):
            column.button(f"**{count}**  \n{label}", key=f"tile_{key}", width="stretch",
                          on_click=set_focus, args=(key,),
                          type="primary" if (focus or "all") == key else "secondary")
        metric_right.metric(_("Avg. days"), "-" if overview["average_days"] is None
                            else overview["average_days"])
    with st.container(border=True, key="rem_box"):
        st.markdown(_('<div class="casebar">Reminders ({alerts})</div>').format(alerts=len(alerts)),
                    unsafe_allow_html=True)
        if not alerts:
            st.caption(_("No reminders."))
        else:
            badges = {"overdue": _(":red-badge[overdue]"), "today": _(":red-badge[today]"),
                      "soon": _(":orange-badge[soon]"), "action": _(":orange-badge[to do]"),
                      "info": _(":blue-badge[info]")}
            with st.container(height=min(90 * len(alerts), 420), border=False):
                for alert in alerts:
                    st.markdown(f"{badges[alert['level']]} **{alert['requester']}** "
                                f"(#{alert['case_id']})  \n{_(alert['text'])}")

# ---- right: case detail
with right:
    if "registered" in st.session_state:
        st.success(_('Case {pop} registered.').format(pop=st.session_state.pop('registered')))
    with st.container(border=True, key="req_box"):
        st.markdown(_('<div class="casebar">Requests ({cases})</div>').format(cases=len(cases)), unsafe_allow_html=True)
        if cases:
            table = pd.DataFrame([{
                "#": c["id"], N_("Requester"): c["requester"],
                N_("Stage"): pgettext("stage", "done") if c["stage_number"] == 6 else
                         f"{c['stage_number']} {storage.STAGES[c['stage_number'] - 1]}",
                N_("Status"): c["status"], N_("Type"): c["request_type"], N_("Law"): law_label(c["law"]),
                N_("Due"): c["due"], N_("Days left"): "" if c["days_left"] is None else str(c["days_left"])} for c in shown])
            paint = {c["id"]: matches_focus(c, focus) for c in shown}
            highlighted = table.style.apply(
                lambda row: ["background-color: #dbeafe; font-weight: 600"
                             if row["#"] == case_id else
                             ("background-color: #fef3c7" if paint[row["#"]] else "")
                             for _cell in row], axis=1)
            ui.dataframe(highlighted, hide_index=True, key=table_key,
                         on_select=lambda: open_selected_case([c["id"] for c in shown],
                                                              table_key),
                         selection_mode="single-row", width="stretch",
                         height=min(35 * (len(cases) + 1) + 3, 250))
            st.caption({"soon": "Cases due within 5 days are on top (yellow). ",
                        "overdue": "Overdue cases are on top (yellow). "}.get(focus, "")
                       + _("Click a row to open the case below."))
        button_check, button_new, button_time, button_note = st.columns([1, 1, 1, 2.2])
        if button_check.button(_("Check inbox"), width="stretch", disabled=not is_demo,
                               help=None if is_demo else _('The prototype mailbox belongs to {demo_org}. No mailbox is connected for this organisation yet.').format(demo_org=storage.DEMO_ORG)):
            with st.spinner(_("Reading the mailbox and the inbox folder...")):
                st.session_state["manual_check"] = mailfetch.collect_and_process(db)
            st.rerun()  # refresh the table, reminders and numbers with the new cases
        button_new.button(_("＋ New request"), width="stretch", on_click=go, args=("new",))
        with button_time.popover(_("⏰ Check time"), width="stretch"):
            picked = st.time_input(_("Daily automatic check"), value=autocheck.get_check_time(db),
                                   step=900, key="check_time_input")
            if st.button(_("Save time"), key="save_check_time"):
                autocheck.set_check_time(db, picked)
                st.session_state["check_time_saved"] = picked.strftime("%H:%M")
                st.rerun()
            if st.session_state.get("check_time_saved"):
                st.caption(_('Saved: {check_time_saved}').format(check_time_saved=st.session_state['check_time_saved']))
        with button_note:
            auto_inbox_check()
        result = st.session_state.get("manual_check")
        if result is not None:
            added = [line for line in result if "opened" in line]
            problems = [line for line in result if "opened" not in line]
            if not result:
                st.info(_("No new messages."))
            else:
                if added:
                    st.success(_('{added} new request(s) added.').format(added=len(added))
                               + "".join(f"\n- {line}" for line in added))
                if problems:
                    st.error(_("Problems:") + "".join(f"\n- {line}" for line in problems))
    if not cases:
        st.info(_("No cases yet. Add one with the button above."))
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
        st.markdown(_('<div class="casebar">Case {case_id}: {requester}</div>').format(case_id=case_id, requester=case['requester']),
                    unsafe_allow_html=True)
        st.markdown(f":blue-badge[{current}] :gray-badge[{case['request_type']}] "
                    f":gray-badge[{law_label(case['law'])}] "
                    + (f":gray-badge[{_(storage.CHANNELS[case['channel']])}] "
                       if case.get("channel") else "") + _('{due_badge} :gray-badge[due {due}]').format(due_badge=due_badge(case), due=case['due']))
        for column, (i, name) in zip(st.columns(5), enumerate(storage.STAGES, 1)):
            mark = "✓ " if i < number else ("● " if i == number else "")
            column.button(f"{mark}{STAGE_ICONS[i - 1]} {name}", key=f"stage_{i}",
                          width="stretch", on_click=show_stage, args=(case_id, i),
                          type="primary" if i == view else "secondary")
        if view != number and number <= 5:
            st.caption(_('This case is at stage {number}: {value}.').format(number=number, value=storage.STAGES[number - 1]))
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
                st.markdown(_("**Next step**"))
                actor = ui.current_user()  # recorded in the journal
                if st.button(_('Move to {target}').format(target=target)):
                    try:
                        storage.set_status(db, case_id, target, actor)
                        st.rerun()
                    except ValueError as error:
                        st.error(ui_lang.err(error))

        # ================= stage 1: Enregistrer
        if view == 1:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown(_("**Message received**"))
                    text = case["message"] or intake.find_processed_message(
                        case_id, case["requester"], case["received"])
                    # st.text shows the message as plain text: links or formatting stay inactive
                    st.text(text or _("No message saved for this case."))
                    if case["identity"]:
                        st.success(_('Identity verified: {identity}').format(identity=case['identity']))
                    else:
                        st.error(_("Identity NOT verified. The case cannot be approved or sent."))
                        with st.expander(_("Verify identity"), expanded=True):
                            st.caption(_("Ask the requester to verify. Copy this text; the tool "
                                       "sends nothing."))
                            st.code(letters.identity_request(case), language=None, wrap_lines=True)
                            method = st.selectbox(_("How was identity checked?"), storage.METHODS,
                                                  index=None, key=f"method_{case_id}", format_func=_)
                            verifier = ui.current_user()  # recorded in the journal
                            if st.button(_("Record verification")):
                                try:
                                    storage.verify_identity(db, case_id, method, verifier)
                                    st.rerun()
                                except ValueError as error:
                                    st.error(ui_lang.err(error))
                    with st.expander(_("Acknowledgement of receipt")):
                        st.caption(_("Confirms the date, the deadline and that the answer is free. "
                                   "Copy this text; the tool sends nothing."))
                        st.code(letters.acknowledgement(case), language=None, wrap_lines=True)
            with panel_right:
                with st.container(border=True):
                    st.markdown(_("**Type and law**"))
                    if case["needs_review"]:
                        st.warning(_('Suggested type: **{request_type}**. Read the message, then confirm.').format(request_type=case['request_type']))
                        types = ["access", "erasure", "rectification", "other"]
                        guess = case["request_type"]
                        kind = st.selectbox(_("Type"), types, key=f"kind_{case_id}",
                                            index=types.index(guess) if guess in types else None, format_func=_)
                        case_law = st.selectbox(_("Law"), ["nLPD", "GDPR", "both"], index=2, format_func=law_label,
                                                key=f"law_{case_id}")
                        confirmer = ui.current_user()  # recorded in the journal
                        if st.button(_("Confirm case")):
                            try:
                                storage.confirm_case(db, case_id, kind, case_law, confirmer)
                                st.rerun()
                            except ValueError as error:
                                st.error(ui_lang.err(error))
                    else:
                        st.success(_('Confirmed: **{request_type}**, law {law_label}, due {due}.').format(request_type=case['request_type'], law_label=law_label(case['law']), due=case['due']))
                    if not case["identity"] and not case["needs_review"]:
                        st.info(_("Verify the identity (card on the left) to continue."))
            next_step_card()

        # ================= stage 2: Identifier
        if view == 2:
            with st.container(border=True):
                st.markdown(_("**Data found (register of processing activities)**"))
                if case["request_type"] != "access":
                    st.caption(_("Only for access requests."))
                elif not ready:
                    st.caption(_("Available once the case is confirmed and the identity is "
                               "verified (stage 1)."))
                elif not case["customer_id"]:
                    customers = {c["customer_id"]: f"{c['customer_id']} - {c['name']} "
                                                   f"({c['email']})"
                                 for c in identity.load_customers()}
                    chosen = st.selectbox(_("Customer record"), list(customers), index=None,
                                          format_func=ui_lang.labels(customers), key=f"customer_{case_id}")
                    linker = ui.current_user()  # recorded in the journal
                    if st.button(_("Link record")):
                        try:
                            storage.link_customer(db, case_id, chosen, linker)
                            st.rerun()
                        except ValueError as error:
                            st.error(ui_lang.err(error))
                else:
                    entries = report.register()
                    ui.dataframe([
                        {N_("Source"): report.SOURCES[s], N_("Records"): len(rows),
                         N_("Where"): entries[s]["location"], N_("Retention"): entries[s]["retention"],
                         N_("Data processor"): entries[s]["processor"],
                         N_("Security"): entries[s]["security"]}
                        for s, rows in records.items()], hide_index=True)
                    st.caption(_("The Security column is internal and never appears in the report."))
                    with st.expander(_("Records (open to review)")):
                        for source, rows in records.items():
                            if rows:
                                st.write(f"**{report.SOURCES[source]}**")
                                ui.dataframe(rows, hide_index=True)
                    if notes_found:
                        with st.expander(_('Internal notes ({notes_found}): review before deciding').format(notes_found=len(notes_found)), expanded=not case["decision"]):
                            st.caption(_("Not in the report unless you answer fully and confirm "
                                       "that they name no other person."))
                            for source_name, reference, note_text in notes_found:
                                st.text(f"{source_name} / {reference}: {note_text}")
                    gaps = report.unexplained_fields(records)
                    if gaps:
                        st.warning(_("These fields are not explained in data/lexicon.csv, so the report would show "
                                   "them without explanation: {fields}").format(fields=", ".join(gaps)))
            next_step_card()

        # ================= stage 3: Traiter
        if view == 3:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown(_("**Decision of the DPO**"))
                    if not ready or case["request_type"] != "access":
                        st.caption(_("Available for confirmed access requests with a verified "
                                   "identity."))
                    elif not case["customer_id"] and not case["decision"]:
                        st.caption(_("Link a customer record first (stage 2). Refusal or deferral "
                                   "need no record."))
                    if ready and case["decision"]:
                        label = dict(zip(storage.DECISIONS, ("Full answer", "Partial answer",
                                                             "Refusal", "Deferral")))[
                            case["decision"]]
                        ground_text = dict((g[0], g[1]) for g in storage.GROUNDS).get(
                            case["decision_ground"])
                        st.success(_('Recorded: **{label}**').format(label=label)
                                   + (_('. Ground: {ground_text}. Reason: {decision_note}').format(ground_text=ground_text, decision_note=case['decision_note'])
                                      if ground_text else ""))
                    if ready and current == "new":
                        st.info(_("Move the case to in_review (Next step) before deciding."))
                    if ready and current == "in_review":
                        options = ["full", "partial"] if case["customer_id"] else []
                        options += ["refused", "deferred"]
                        names = {"full": _("Full answer"), "partial": _("Partial answer (restriction)"),
                                 "refused": "Refusal", "deferred": "Deferral"}
                        choice = st.radio(_("Decision"), options, format_func=ui_lang.labels(names), index=None,
                                          key=f"decision_{case_id}")
                        ground, note, include = None, "", False
                        if choice == "full" and held_back:
                            include = st.checkbox(
                                _('I read the {held_back} internal note(s). They name no other person, so they go into the report.').format(held_back=held_back), key=f"include_{case_id}")
                        if choice and choice != "full":
                            grounds = {g[0]: g[1] for g in storage.GROUNDS}
                            ground = st.selectbox(_("Legal ground (FADP art. 26)"), list(grounds),
                                                  format_func=ui_lang.labels(grounds), index=None,
                                                  key=f"ground_{case_id}")
                            note = st.text_input(_("Reason, in a few words (shown to the requester)"),
                                                 key=f"note_{case_id}")
                        checked = False
                        if choice in ("full", "partial"):
                            checked = st.checkbox(
                                _("I checked that the answer is complete and correct and holds "
                                "only the requester's own data (no third-party data). A "
                                "knowingly false or incomplete answer is an offence "
                                "(FADP art. 60 para. 1 let. a)."), key=f"check_{case_id}")
                        decider = ui.current_user()  # recorded in the journal
                        if st.button(_("Record decision")):
                            try:
                                if choice == "full" and held_back and not include:
                                    raise ValueError(_("Confirm that the internal notes name no one "
                                                       "else, or choose a partial answer"))
                                storage.record_decision(db, case_id, choice, ground, note, decider,
                                                        include_internal=include,
                                                        checklist=checked)
                                st.rerun()
                            except ValueError as error:
                                st.error(ui_lang.err(error))
            with panel_right:
                if held_back:
                    st.warning(_('{held_back} internal note(s) are left out of the report. Full answer: confirm they name no one else. If they do, choose a partial answer.').format(held_back=held_back))
                    for source_name, reference, note_text in notes_found:
                        st.text(f"{source_name} / {reference}: {note_text}")
                next_step_card()

        # ================= stage 4: Répondre
        if view == 4:
            panel_left, panel_right = st.columns(2)
            with panel_left:
                with st.container(border=True):
                    st.markdown(_("**PDF report**"))
                    if ready and case["decision"]:
                        approved = current in ("approved", "sent", "closed")
                        st.markdown(_(":green-badge[approved]") if approved
                                    else _(":red-badge[DRAFT, not approved]"))
                        st.caption(_("French report with purpose, retention, origin, data processor, "
                                   "recipients and a lexicon of the terms used."))
                        st.download_button(
                            _("Download PDF") if approved else _("Download draft PDF"),
                            data=report.build_pdf(case, case["customer_id"], approved),
                            file_name=f"case{case_id}_{'report' if approved else 'draft'}.pdf",
                            mime="application/pdf",
                            on_click=storage_log_download, args=(case_id, approved),
                        )
                    else:
                        st.caption(_("Available after the decision is recorded (stage 3)."))
                next_step_card()
            with panel_right:
                if ready and case["decision"] and current in ("approved", "sent", "closed"):
                    with st.container(border=True):
                        st.markdown(_("**Delivery of the answer**"))
                        if case["delivery"]:
                            st.success(f"**{storage.DELIVERY[case['delivery']][0]}**. "
                                       f"{case['delivery_detail']}")
                        else:
                            labels = {key: value[0] for key, value in storage.DELIVERY.items()}
                            method = st.radio(_("How will the answer be delivered?"), list(labels),
                                              format_func=ui_lang.labels(labels), index=None,
                                              key=f"delivery_{case_id}")
                            if method:
                                st.caption(_(storage.DELIVERY[method][1]))
                                if method == "encrypted_email":
                                    detail = st.selectbox(_("Channel used for the password"),
                                                          storage.PASSWORD_CHANNELS, index=None,
                                                          key=f"channel_{case_id}", format_func=_)
                                else:
                                    detail = st.text_input(_("Reference (tracking number, receipt)"),
                                                           key=f"reference_{case_id}")
                                sender = ui.current_user()  # recorded in the journal
                                if st.button(_("Record delivery")):
                                    try:
                                        storage.record_delivery(db, case_id, method, detail,
                                                                sender)
                                        st.rerun()
                                    except ValueError as error:
                                        st.error(ui_lang.err(error))
                elif ready and case["decision"]:
                    st.info(_("Approve the report (Next step) to record how it is delivered."))
            if ready and case["decision"]:
                with st.expander(_("Reply letter (draft)"), expanded=current in ("approved", "sent")):
                    st.caption(_("Cover letter for the PDF. Copy it; the tool sends nothing. ")
                               + ("" if case["delivery"] else _("Record the delivery method to add "
                                  "the sentence about how the answer arrives.")))
                    st.code(letters.answer_letter(case), language=None, wrap_lines=True)

        # ================= stage 5: Clôturer
        if view == 5:
            with st.container(border=True):
                st.markdown(_("**Closing**"))
                if summary:
                    st.info(storage._summary_text(summary).capitalize() + ".")
                elif current in storage.OPEN:
                    st.caption(_("The case can be closed after the answer was sent (stage 4)."))
                if current == "closed":
                    st.success(_("This case is closed. The audit log keeps the proof of what was "
                               "done and when."))
            next_step_card()

        # ---- always available: extension and audit log
        if current in storage.OPEN and not case["needs_review"]:
            with st.expander(_("Extend the deadline")):
                st.caption(_("Use only after the requester has been told the new date and why."))
                old_due = date.fromisoformat(case["due"])
                new_due = st.date_input(_("New due date"), value=old_due + timedelta(days=30),
                                        key=f"due_{case_id}")
                reason = st.text_input(_("Reason"), key=f"reason_{case_id}")
                if reason.strip():
                    st.caption(_("Draft notice for the requester (copy it; the tool sends nothing):"))
                    st.code(letters.extension_notice(case, new_due, reason), language=None,
                            wrap_lines=True)
                extender = ui.current_user()  # recorded in the journal
                told = st.checkbox(_("The requester has been informed"), key=f"told_{case_id}")
                if st.button(_("Save extension")):
                    try:
                        if not told:
                            raise ValueError(_("Inform the requester first"))
                        storage.extend_case(db, case_id, new_due, reason, extender)
                        st.rerun()
                    except ValueError as error:
                        st.error(ui_lang.err(error))

        with st.expander(_("Audit log"), expanded=False):
            events = [dict(row, actor=accounts.who(db, row["actor"]),
                           action=accounts.humanize(db, row["action"]))
                      for row in storage.list_events(db, case_id)]
            if events:
                ui.dataframe(events, hide_index=True)
            else:
                st.write(_("No entries for this case."))

db.close()
