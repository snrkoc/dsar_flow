"""Castrum DPO, module Gap analysis: "do you really do what the law asks?", once a year.

Two views: the results (score, counts, themes, action plan, history) and the check itself (one
theme at a time, answers saved as they are given). What the other modules already know is
read from them and never asked again.

Screen only: the catalogue is in gap_catalogue.py, the rules in gap.py, storage, roles and the
audit log in storage.py. A named Org Admin or Editor approves.
"""
import html
from datetime import date

import streamlit as st

import gap
import gap_catalogue as gc
import gap_export
import i18n
import storage
import ui
import ui_lang
from ui_lang import _

db = storage.connect()

PRIORITY_TONES = {gc.CRITICAL: "red", gc.IMPORTANT: "orange", gc.GOOD: "blue"}
RESULT_TONES = {gap.OK: "green", gap.PARTLY: "orange", gap.GAP: "red", gap.TO_CHECK: "blue",
                gap.NOT_RELEVANT: "gray", gap.OPEN: "gray"}
ANSWER_OPTIONS = list(gc.ANSWERS) + [gc.NOT_RELEVANT]


def wkey(name: str) -> str:
    """Widget key per organisation, so no value given for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def day(value) -> str:
    return i18n.format_date(value, ui_lang.lang()) if value else "–"


def tone(percent: int) -> str:
    return "green" if percent >= 80 else ("orange" if percent >= 40 else "red")


def refs(result: gap.Result) -> str:
    return " · ".join(_(ref) for ref in result.refs)


def priority_pill(result: gap.Result) -> str:
    return ui.pill(_(gc.PRIORITY_LABELS[result.priority]), PRIORITY_TONES[result.priority])


def result_pill(result: gap.Result) -> str:
    return ui.pill(_(gap.RESULT_LABELS[result.result]), RESULT_TONES[result.result])


def found(result: gap.Result) -> str:
    """What was found (automatic check) or what was answered (question)."""
    if result.kind == gc.AUTO:
        return str(ui_lang.tr(result.detail)) if result.detail else ""
    if not result.answer:
        return _("Not answered yet.")
    text = _("Your answer: {answer}").format(answer=_(gc.ANSWER_LABELS[result.answer]))
    if result.reason:
        text += " (" + result.reason + ")"
    return text


def report_file(check_id: int, kind: str):
    """The PDF or Word report of an approved check, built only when the person clicks."""
    def fetch() -> bytes:
        conn = storage.connect()  # runs on its own thread
        try:
            check = storage.get_gap_check(conn, org_id, check_id)
            org = storage.get_organisation(conn, org_id)
            report = gap_export.build(check, dict(org), storage.document_language(org))
        finally:
            conn.close()
        return gap_export.to_pdf(report) if kind == "pdf" else gap_export.to_docx(report)
    return fetch


def report_buttons(check: dict, key: str) -> None:
    """Download the report of an approved check as PDF and as Word (each download logged)."""
    lang = storage.document_language(storage.get_organisation(db, org_id))
    stem = gap_export.file_name(gap_export.GapReport(
        "", check["ref"], "", "", "", 0, lang, None), "").rstrip(".")
    left, right, _rest = st.columns([1.2, 1.2, 3])
    left.download_button(_("Report (PDF)"), report_file(check["id"], "pdf"),
                         file_name=f"{stem}.pdf", mime="application/pdf",
                         icon=":material/picture_as_pdf:", key=wkey(f"gap_pdf_{key}"),
                         on_click=ui.log_export, args=(f"gap analysis {check['ref']} (PDF)",),
                         use_container_width=True)
    right.download_button(
        _("Report (Word)"), report_file(check["id"], "docx"), file_name=f"{stem}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        icon=":material/description:", key=wkey(f"gap_docx_{key}"), on_click=ui.log_export,
        args=(f"gap analysis {check['ref']} (Word)",), use_container_width=True)


def flash(text: str) -> None:
    st.session_state["gap_flash"] = text


def go(view: str, theme: str = None) -> None:
    st.session_state["gap_view"] = view
    if theme:
        st.session_state["gap_theme"] = theme


org_id = ui.current_org()
user = ui.current_user()
if not org_id:
    st.info(_("Choose or create an organisation in the top bar first."), icon=":material/info:")
    st.stop()

may_edit = storage.gap_may_edit(db, org_id, user)
draft = storage.gap_draft(db, org_id)
history = storage.list_gap_checks(db, org_id)  # approved, newest first
latest = history[0] if history else None
view = st.session_state.get("gap_view", "results")
if view == "check" and not (draft and may_edit):
    view = "results"

if st.session_state.get("gap_flash"):
    st.success(st.session_state.pop("gap_flash"), icon=":material/check_circle:")


# --- The check: one theme at a time --------------------------------------------------------------

def save_answer(check_id: int, key: str) -> None:
    """Autosave of one answer (Not relevant waits for its reason)."""
    answer = st.session_state.get(wkey(f"gap_a_{key}"))
    if not answer or answer == gc.NOT_RELEVANT:
        return
    conn = storage.connect()  # a callback may run on another thread than the page
    try:
        storage.save_gap_answer(conn, org_id, check_id, user, key, answer)
    except ValueError as error:
        st.session_state["gap_error"] = ui_lang.err(error)
    finally:
        conn.close()


def question_card(check: dict, result: gap.Result) -> None:
    item = result.item
    saved = check["answers"].get(item.key, {})
    with st.container(border=True, key=f"gap_q_{item.key}"):
        st.markdown(f"**{_(item.question)}** " + priority_pill(result), unsafe_allow_html=True)
        if item.hint:
            st.caption(_(item.hint))
        name = wkey(f"gap_a_{item.key}")
        if name not in st.session_state and saved.get("answer"):
            st.session_state[name] = saved["answer"]
        answer = st.segmented_control(
            _("Answer"), ANSWER_OPTIONS, format_func=ui_lang.labels(gc.ANSWER_LABELS), key=name,
            label_visibility="collapsed", on_change=save_answer, args=(check["id"], item.key))
        if answer == gc.NOT_RELEVANT:
            left, right = st.columns([4, 1], vertical_alignment="bottom")
            reason = left.text_input(_("Why does this not apply to you?"),
                                     value=saved.get("reason", ""), max_chars=gap.MAX_REASON,
                                     key=wkey(f"gap_r_{item.key}"))
            if right.button(_("Save"), key=wkey(f"gap_rs_{item.key}")):
                try:
                    storage.save_gap_answer(db, org_id, check["id"], user, item.key,
                                            gc.NOT_RELEVANT, reason)
                    st.rerun()
                except ValueError as error:
                    st.error(ui_lang.err(error), icon=":material/error:")
            if saved.get("answer") != gc.NOT_RELEVANT:
                st.caption(_("Give a short reason, then save."))
        with st.expander(_("Why?")):
            st.markdown(_(item.why))
            st.caption(refs(result))


def check_view(check: dict) -> None:
    results = storage.gap_results(db, org_id, check)
    by_key = {r.key: r for r in results}
    theme = st.session_state.get("gap_theme") or gap.first_open_theme(results)
    if theme not in gc.THEME_KEYS:
        theme = gc.THEME_KEYS[0]
    number = gc.THEME_KEYS.index(theme)
    counts = gap.counts(results)
    answered = counts["questions"] - counts["open_questions"]

    st.markdown(_('<div class="casebar">Gap analysis {ref}<span class="casebar-note">Started {day}</span></div>').format(ref=check["ref"], day=day(check["created_at"])), unsafe_allow_html=True)
    ui.stepper([(_(t.title), "current" if t.key == theme else
                 ("done" if gap.theme_done(results, t.key) else "todo")) for t in gc.THEMES])
    if st.session_state.get("gap_error"):
        st.error(st.session_state.pop("gap_error"), icon=":material/error:")

    main, side = st.columns([3, 1.15])
    with main:
        st.markdown(_("#### {number}. {title}").format(number=number + 1,
                                                       title=_(gc.THEMES[number].title)))
        autos = gap.autos_for(results, theme)
        if autos:
            with st.container(border=True, key="gap_known"):
                st.markdown(_('<div class="casebar">Already known from your tool<span class="casebar-note">not asked again</span></div>'), unsafe_allow_html=True)
                for result in autos:
                    st.markdown(f"{result_pill(result)} **{_(result.item.title)}**",
                                unsafe_allow_html=True)
                    st.caption(_("{found} Source: {source}.").format(
                        found=found(result), source=_(gc.SOURCES[result.item.module])))
        questions = gap.questions_for(theme)
        if not questions:
            st.info(_("No questions in this theme: everything comes from your other pages."),
                    icon=":material/info:")
        for item in questions:
            question_card(check, by_key[item.key])

        back, _gap, forward = st.columns([1, 2, 1.4])
        if number > 0 and back.button(_("Back"), icon=":material/arrow_back:",
                                      key="gap_back", use_container_width=True):
            go("check", gc.THEME_KEYS[number - 1])
            st.rerun()
        if number < len(gc.THEMES) - 1:
            if forward.button(_("Next theme"), icon=":material/arrow_forward:", type="primary",
                              key="gap_next", use_container_width=True):
                go("check", gc.THEME_KEYS[number + 1])
                st.rerun()
        elif forward.button(_("See the results"), icon=":material/insights:", type="primary",
                            key="gap_done", use_container_width=True):
            go("results")
            st.rerun()

    with side:
        with st.container(border=True, key="gap_side"):
            st.markdown(_('<div class="casebar">So far</div>'), unsafe_allow_html=True)
            ui.ring(gap.score(results), _("Gap score (draft)"))
            st.progress(answered / counts["questions"] if counts["questions"] else 1.0,
                        text=_("{answered} of {total} questions answered").format(
                            answered=answered, total=counts["questions"]))
            ui.stat_tiles([(counts["critical"], _("Critical"), "red"),
                           (counts["important"], _("Important"), "orange")])
            st.caption(_("Answers are saved as you go. You can stop and continue later."))
            if st.button(_("Results"), icon=":material/insights:", key="gap_side_results",
                         use_container_width=True):
                go("results")
                st.rerun()


# --- The results ---------------------------------------------------------------------------------

def plan_row(result: gap.Result, sent: list, can_ask: bool) -> None:
    item = result.item
    with st.container(key=f"gap_row_{result.key}"):
        text, action = st.columns([5, 1.7], vertical_alignment="center")
        source = (_(gc.SOURCES[item.module]) if result.kind == gc.AUTO and item.module
                  else _("Your answer"))
        text.markdown(f"{priority_pill(result)} {result_pill(result)} "
                      f"<b>{html.escape(_(item.title))}</b>",
                      unsafe_allow_html=True)
        text.caption(_("{found} · {source} · {refs}").format(found=found(result), source=source,
                                                             refs=refs(result)))
        with text.expander(_("Why?")):
            st.markdown(_(item.why))
        if result.result == gap.TO_CHECK and can_ask:
            question = str(ui_lang.tr(gap.dpo_question(result)))
            if question in sent:
                action.markdown(_(":green-badge[Sent to your DPO]"))
            elif action.button(_("Ask your DPO"), key=wkey(f"gap_ask_{result.key}"),
                               icon=":material/support_agent:"):
                try:
                    storage.add_support_message(db, org_id, user, question)
                    sent.append(question)
                    st.rerun()
                except ValueError as error:
                    st.error(_("Not sent: {error}").format(error=ui_lang.err(error)),
                             icon=":material/error:")
        elif item.module and ui.can_open(gc.PAGES[item.module]):
            action.page_link(gc.PAGES[item.module], label=_(item.action),
                             icon=":material/arrow_forward:")


def results_view() -> None:
    shown = draft or latest
    st.markdown(_('<div class="casebar">Gap analysis<span class="casebar-note">Do you really do what the law asks? Once a year.</span></div>'), unsafe_allow_html=True)
    if not shown:
        with st.container(border=True, key="gap_summary"):
            st.markdown(_('<div class="casebar">Your first gap analysis</div>'),
                        unsafe_allow_html=True)
            st.markdown(_("The tool already knows a lot from your other pages (RoPA, processors, "
                          "security measures, documents...). It checks those by itself and asks "
                          "you only what it cannot know: about **{questions} questions** in 8 "
                          "themes, about 15 minutes. You get a score, the gaps sorted by "
                          "importance and one button per gap to fix it.").format(
                              questions=len(gc.QUESTIONS)))
            if may_edit:
                if st.button(_("Start the gap analysis"), type="primary",
                             icon=":material/play_arrow:", key="gap_start"):
                    start()
            else:
                st.caption(_("An Org Admin or Editor starts and approves the gap analysis."))
        return

    results = storage.gap_results(db, org_id, shown)
    counts = gap.counts(results)
    score = gap.score(results)
    is_draft = shown["status"] == "draft"

    with st.container(border=True, key="gap_summary"):
        title = (_("Draft {ref}, not approved yet").format(ref=shown["ref"]) if is_draft else
                 _("{ref}, approved").format(ref=shown["ref"]))
        st.markdown(f'<div class="casebar">{title}</div>', unsafe_allow_html=True)
        ring, body = st.columns([1.1, 4], vertical_alignment="center")
        with ring:
            ui.ring(score, _("Gap score"))
        with body:
            ui.stat_tiles([(counts["critical"], _("Critical gaps"), "red"),
                           (counts["important"], _("Important gaps"), "orange"),
                           (counts["to_check"], _("To check"), "blue"),
                           (counts["in_place"], _("In place"), "green")])
            if is_draft:
                answered = counts["questions"] - counts["open_questions"]
                st.caption(_("{answered} of {total} questions answered. {auto} automatic checks "
                             "read from your other pages.").format(
                                 answered=answered, total=counts["questions"],
                                 auto=counts["auto"]))
            else:
                st.caption(_("Approved by {who} on {day}. Next check due {due}.").format(
                    who=shown["approved_by"], day=day(shown["approved_at"]),
                    due=day(gap.next_due(shown["approved_at"]))))
        buttons(is_draft, results)

    ui.bar_tiles([(_(t.title), t.percent,
                   _("{ok} of {total} in place").format(ok=t.ok, total=t.relevant)
                   + (_(", {n} not answered").format(n=t.open_questions)
                      if t.open_questions else ""), tone(t.percent))
                  for t in gap.themes(results)])

    plan = gap.action_plan(results)
    with st.container(border=True, key="gap_plan"):
        st.markdown(_('<div class="casebar">Action plan<span class="casebar-note">most important first</span></div>'), unsafe_allow_html=True)
        choices = {"all": _("All ({n})").format(n=len(plan)),
                   gc.CRITICAL: _("Critical ({n})").format(n=counts["critical"]),
                   gc.IMPORTANT: _("Important ({n})").format(n=counts["important"]),
                   gc.GOOD: _("Good practice ({n})").format(n=counts["good"]),
                   gap.TO_CHECK: _("To check ({n})").format(n=counts["to_check"])}
        chosen = st.segmented_control(_("Show"), list(choices), format_func=choices.get,
                                      default="all", key=wkey("gap_filter"),
                                      label_visibility="collapsed") or "all"
        rows = [r for r in plan if chosen == "all"
                or (chosen == gap.TO_CHECK and r.result == gap.TO_CHECK)
                or (chosen != gap.TO_CHECK and r.priority == chosen
                    and r.result != gap.TO_CHECK)]
        if not plan:
            st.success(_("No gaps found. Well done: keep it up and repeat the check in a year."),
                       icon=":material/verified:")
        elif not rows:
            st.caption(_("Nothing in this group."))
        sent = st.session_state.setdefault("gap_sent", [])
        can_ask = ui.may_ask_dpo(db, storage)
        for result in rows:
            plan_row(result, sent, can_ask)

    done = gap.in_place(results)
    with st.expander(_("Already in place ({n})").format(n=len(done))):
        for result in done:
            st.markdown(f"{result_pill(result)} {_(result.item.title)}",
                        unsafe_allow_html=True)
            st.caption(found(result))

    with st.expander(_("History ({n} approved)").format(n=len(history))):
        if len(history) > 1:
            ui.history_bars([(c["ref"], c["score"]) for c in reversed(history)])
        if not history:
            st.caption(_("No approved gap analysis yet."))
        for check in history:
            st.markdown(_("**{ref}**: {score}%, approved by {who} on {day} ({critical} critical, "
                          "{important} important gaps)").format(
                ref=check["ref"], score=check["score"], who=check["approved_by"],
                day=day(check["approved_at"]), critical=check["counts"].get("critical", 0),
                important=check["counts"].get("important", 0)))
            report_buttons(check, f"h{check['id']}")


def start() -> None:
    try:
        storage.start_gap_check(db, org_id, user)
        st.session_state.pop("gap_theme", None)
        go("check")
        st.rerun()
    except ValueError as error:
        st.error(ui_lang.err(error), icon=":material/error:")


def buttons(is_draft: bool, results: list) -> None:
    """Continue / start, approve and discard, for an Org Admin or Editor."""
    if not may_edit:
        if not is_draft:
            report_buttons(latest, "latest")
        return
    if not is_draft:
        report_buttons(latest, "latest")
        due = gap.next_due(latest["approved_at"]) if latest else None
        label = (_("Start the yearly check") if due and due <= date.today()
                 else _("Start a new check"))
        if st.button(label, icon=":material/play_arrow:", key="gap_new"):
            start()
        return
    ready = gap.ready_to_approve(results)
    left, middle, right = st.columns([1.3, 1.3, 1])
    if left.button(_("Continue the check"), icon=":material/edit:", key="gap_continue",
                   type="secondary" if ready else "primary", use_container_width=True):
        st.session_state.pop("gap_theme", None)
        go("check")
        st.rerun()
    if right.button(_("Discard draft"), icon=":material/delete:", key="gap_discard",
                    use_container_width=True):
        st.session_state["gap_confirm_discard"] = True
    if st.session_state.get("gap_confirm_discard"):
        st.warning(_("Discard this draft and all its answers?"), icon=":material/warning:")
        yes, no, _rest = st.columns([1, 1, 3])
        if yes.button(_("Yes, discard"), key="gap_discard_yes"):
            storage.discard_gap_draft(db, org_id, draft["id"], user)
            st.session_state.pop("gap_confirm_discard", None)
            flash(_("Draft discarded."))
            st.rerun()
        if no.button(_("Cancel"), key="gap_discard_no"):
            st.session_state.pop("gap_confirm_discard", None)
            st.rerun()
    if not ready:
        middle.caption(_("Answer every question to approve (Not sure is an answer too)."))
        return
    with st.container(border=True, key="gap_approve"):
        st.markdown(_('<div class="casebar">Approve</div>'), unsafe_allow_html=True)
        confirmed = st.checkbox(_("I have read the results and the answers are correct to the "
                                  "best of my knowledge."), key=wkey("gap_confirm"))
        if st.button(_("Approve the gap analysis"), type="primary", disabled=not confirmed,
                     icon=":material/verified:", key="gap_approve_btn"):
            try:
                score = storage.approve_gap_check(db, org_id, draft["id"], user)
                flash(_("Gap analysis approved: score {score}%. Next check in 12 months.").format(
                    score=score))
                st.rerun()
            except ValueError as error:
                st.error(ui_lang.err(error), icon=":material/error:")


if view == "check":
    check_view(draft)
else:
    results_view()
