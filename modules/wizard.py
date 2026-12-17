"""Castrum DPO, setup wizard: plain questions that draft the organisation's basic documents.

Screen only: the questions are in wizard_flow.py, the rules in wizard_rules.py and the drafts
are made by wizard_apply.py through the existing modules.
"""
import streamlit as st

import accounts
import progress
import registre_check
import storage
import ui
import wizard_apply as wa
import wizard_flow as wf
import wizard_rules as wr
import ui_lang
from ui_lang import _

BADGES = {wr.REQUIRED: "red", wr.TO_REVIEW: "orange", wr.APPLIES: "blue",
          wr.RECOMMENDED: "blue", wr.NOT_REQUIRED: "gray", wr.NOT_APPLICABLE: "gray",
          registre_check.EXEMPT: "green", registre_check.OUT_OF_SCOPE: "gray"}

LAW_BADGES = {wr.APPLIES: "blue", wr.TO_REVIEW: "orange", wr.NOT_APPLICABLE: "gray"}


def reasons_md(reasons: list) -> str:
    """Reasons as a bullet list, each with its full legal reference."""
    return "\n".join(f"- {text}" + (f" *({ref})*" if ref else "") for text, ref in reasons)


db = storage.connect()
if not ui.get_started(db, storage, registre_check.LEGAL_FORMS):
    st.stop()
org_id, user = ui.current_org(), ui.current_user()
org = dict(storage.get_organisation(db, org_id))
session = storage.get_wizard(db, org_id)
saved = session["answers"] if session else wf.defaults(org)
answers = st.session_state.setdefault("wiz_answers", dict(saved))
if "wiz_step" not in st.session_state:
    st.session_state["wiz_step"] = (wf.LAST_QUESTION_STEP + 1 if session and
                                    session["status"] == "confirmed" else
                                    (session["step"] if session else 0))
step = st.session_state["wiz_step"]


def key(qid: str) -> str:
    return f"wiz_q_{qid}"


def go(to: int) -> None:
    st.session_state["wiz_step"] = to
    st.rerun()


def save(to: int) -> None:
    try:
        storage.save_wizard(db, org_id, user, st.session_state["wiz_answers"], to)
    except ValueError as error:
        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        return
    go(to)


def ask(question: wf.Question, work: dict):
    """One widget; returns the answer (None while unanswered)."""
    value = work.get(question.id)
    if value is None:
        value = ui_lang.tr(wf.suggested(question, work))
    options = ui_lang.tr(wf.options_for(question, work))
    label, helptext = question.text, question.help or None
    if question.kind in ("yn", "choice"):
        keys = list(options)
        index = keys.index(value) if value in keys else None
        if question.kind == "yn" or len(keys) <= 3:
            return st.radio(_(label), keys, index=index, format_func=ui_lang.labels(options), horizontal=True,
                            key=key(question.id), help=_(helptext))
        return st.selectbox(_(label), keys, index=index, format_func=ui_lang.labels(options),
                            key=key(question.id), help=_(helptext), placeholder=_("Choose…"))
    if question.kind == "multi":
        default = [v for v in (value or []) if v in options]
        return st.multiselect(_(label), list(options), default=default, format_func=ui_lang.labels(options),
                              key=key(question.id), help=_(helptext), placeholder=_("Choose…"))
    if question.kind == "headcount":
        st.markdown(f"**{label}**", help=_(helptext))
        counts = dict(value or {})
        columns = st.columns(4)
        for number, (person_type, type_label) in enumerate(options.items()):
            counts[person_type] = int(columns[number % 4].number_input(
                _(type_label), min_value=0, step=1, value=int(counts.get(person_type) or 0),
                key=f"{key(question.id)}_{person_type}"))
        return counts
    return st.text_input(_(label), value=value or "", key=key(question.id), help=_(helptext),
                         max_chars=wf.MAX_TEXT)


with st.container(border=True, key="wiz_box"):
    st.markdown(_('<div class="casebar">Setup wizard</div>'), unsafe_allow_html=True)
    done, total = wf.progress(answers)
    st.progress(done / total if total else 0.0,
                text=_('{done} of {total} questions answered').format(done=done, total=total) + (
                    _(' · Step {step} of {len}: {value}').format(step=step, len=len(ui_lang.tr(wf.STEPS)), value=ui_lang.tr(wf.STEPS)[step]) if step else ""))

    if step == 0:  # welcome
        st.markdown(
            _("Answer simple questions about your organisation, about one hour in total. The "
            "tool then drafts your **record of processing activities**, your list of **data "
            "processors** and your **privacy notice**. You read and confirm everything at the "
            "end; nothing is created before.\n\n"
            "- Your answers are saved at every step: you can stop and come back later.\n"
            "- Not sure? Choose **I don't know**. Your DPO will help with these points.\n"
            "- Questions at any time: the **Ask your DPO** button, bottom right."))
        if st.button(_("Start"), type="primary", icon=":material/play_arrow:", key="wiz_start"):
            save(1)

    elif step <= wf.LAST_QUESTION_STEP:
        work = dict(answers)
        for question in ui_lang.tr(wf.QUESTIONS):
            if question.step != step or not question.shown(work):
                continue
            answer = ask(question, work)
            if answer is None and question.kind in ("yn", "choice"):
                work.pop(question.id, None)
            else:
                work[question.id] = answer
        # drop answers to questions of this step that are now hidden
        for question in ui_lang.tr(wf.QUESTIONS):
            if question.step == step and not question.shown(work):
                work.pop(question.id, None)
        st.session_state["wiz_answers"] = work
        missing = ui_lang.tr(wf.missing(work, step))
        back, stop, forward = st.columns([1, 1, 2])
        if back.button(_("Back"), icon=":material/arrow_back:", key="wiz_back"):
            save(step - 1)
        if stop.button(_("Save and stop here"), icon=":material/save:", key="wiz_stop"):
            save(step)
        if forward.button(_("Save and continue"), type="primary", icon=":material/arrow_forward:",
                          key="wiz_next"):
            if missing:
                st.warning(_("Please answer: {questions} (\"I don't know\" is a valid answer).").format(
                               questions="; ".join(_(q.text) for q in missing)), icon=":material/info:")
            else:
                save(step + 1)

    else:  # check and confirm
        missing = ui_lang.tr(wf.missing(answers))
        if missing:
            steps = sorted({q.step for q in missing})
            st.warning(_('{missing} question(s) still open, in step(s) {join}.').format(missing=len(missing), join=', '.join(map(str, steps))), icon=":material/info:")
            if st.button(_('Go to step {value}').format(value=steps[0]), key="wiz_goto"):
                go(steps[0])
            st.stop()
        findings = wr.evaluate(answers)
        confirmed = session and session["status"] == "confirmed"
        if confirmed:
            st.success(_('Confirmed by {confirmed_by} on {value}. Your drafts are in the RoPA, Processors and transfers and Privacy notices.').format(confirmed_by=session['confirmed_by'], value=session['confirmed_at'][:10]),
                       icon=":material/check_circle:")
        rows = ui_lang.tr(progress.result_rows(findings))
        counts = {group: len(items) for group, items in rows.items()}
        with st.container(border=True, key="wiz_summary"):
            st.markdown(_('<div class="casebar">What the rules found</div>'),
                        unsafe_allow_html=True)
            ui.stat_tiles([(counts[progress.REQUIRED], _("Required"), "red"),
                           (counts[progress.TO_CHECK], _("To check with your DPO"), "orange"),
                           (counts[progress.GOOD_TO_KNOW], _("Recommended or good to know"),
                            "blue"),
                           (counts[progress.NOT_NEEDED], _("Not needed"), "gray")])
            st.markdown(_("**Laws** ") + " ".join(
                f":{LAW_BADGES.get(status, 'gray')}-badge[{name}: "
                f"{ui_lang.tr(wr.STATUS_LABELS).get(status, status)}]"
                for name, status in progress.law_badges(findings)))
            with st.expander(_("Why do these laws apply?")):
                for finding in findings:
                    if finding.key in progress.LAW_KEYS:
                        st.markdown(f"**{_(finding.title)}**\n\n" + reasons_md(finding.reasons))

        sent = st.session_state.setdefault("wiz_sent", [])
        for group, heading in progress.GROUPS:
            if not rows[group]:
                continue
            box = st.expander(f"{heading} ({len(rows[group])})") \
                if group == progress.NOT_NEEDED else st.container(border=True,
                                                                   key=f"wiz_group_{group}")
            with box:
                if group != progress.NOT_NEEDED:
                    st.markdown(f'<div class="casebar">{heading}</div>', unsafe_allow_html=True)
                for row in rows[group]:
                    text, action = st.columns([5, 1.6], vertical_alignment="center")
                    badge = (f":{BADGES.get(row.status, 'gray')}-badge["
                             f"{ui_lang.tr(wr.STATUS_LABELS).get(row.status, row.status)}]")
                    muted = group == progress.NOT_NEEDED
                    text.markdown((f":gray[{_(row.title)}]" if muted else f"**{_(row.title)}**")
                                  + f" {badge}")
                    text.caption(_(row.sentence))
                    if row.ask_dpo:
                        question = ui_lang.tr(progress.dpo_question(row))
                        if question in sent:
                            action.markdown(_(":green-badge[Sent to your DPO]"))
                        elif action.button(_("Ask your DPO"), key=f"wiz_ask_{row.key}",
                                           icon=":material/support_agent:"):
                            try:
                                storage.add_support_message(
                                    db, org_id, user, _("Setup wizard: {question}").format(question=question))
                                sent.append(question)
                                st.rerun()
                            except ValueError as error:
                                st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
                    elif row.action_page and ui.can_open(row.action_page):
                        action.page_link(row.action_page, label=_(row.action_label),
                                         icon=":material/arrow_forward:")
                    if any(ref for _reason, ref in row.reasons):
                        with text.expander(_("Why?")):
                            st.markdown(_(reasons_md(row.reasons)))

        questions = ui_lang.tr(progress.unsure_questions(answers, findings))
        if questions:
            with st.container(border=True, key="wiz_dpo"):
                st.markdown(_("**Questions you answered \"I don't know\"**"))
                st.caption(_("Nothing is sent by itself. Send a question when you are ready."))
                for number, text in enumerate(questions):
                    left, right = st.columns([5, 1])
                    left.markdown(_(text))
                    if text in sent:
                        right.markdown(_(":green-badge[Sent]"))
                    elif right.button(_("Send"), key=f"wiz_send_{number}",
                                      icon=":material/send:"):
                        try:
                            storage.add_support_message(
                                db, org_id, user, _("Setup wizard: {question}").format(question=text))
                            sent.append(text)
                            st.rerun()
                        except ValueError as error:
                            st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

        todo = wa.preview(db, org_id, answers)
        with st.container(border=True, key="wiz_plan"):
            st.markdown(_("**Drafts to create**"))
            if todo["activities"]:
                st.markdown(_("RoPA, as drafts: ") + ", ".join(d["name"] for d in
                                                            todo["activities"]))
            if todo["processors"]:
                st.markdown(_("Data processors: {names}").format(names=", ".join(_(t["name"]) for t in
                                                                                  todo["processors"])))
            if todo["existing_activities"] or todo["existing_processors"]:
                st.caption(_("Already there, left as they are: {names}").format(names=", ".join(
                    todo["existing_activities"] + todo["existing_processors"])))
            st.markdown((_("Privacy notice and cookie notice: settings filled in, drafts ready to read in Privacy "
                  "notices.") if wf.is_yes(answers, "group_website") else
                _("Privacy notice: settings filled in, draft ready to read in Privacy notices.")))
            if todo["template"]:
                st.markdown(_("{template}: suggested legal bases, consent forms for the activities "
                              "based on consent, and drafts of the internal data protection "
                              "policy and the confidentiality undertaking. You review each "
                              "draft on the Dashboard.").format(template=_(todo["template"])))
        agree = st.checkbox(_('I ({who}) have read these results and confirm them.').format(who=accounts.who(db, user)),
                            key="wiz_agree")
        back, create = st.columns([1, 2])
        if back.button(_("Change my answers"), icon=":material/edit:", key="wiz_change"):
            go(1)
        if create.button(_("Create my drafts") if not confirmed else _("Confirm again and add "
                         "what is missing"), type="primary", icon=":material/check:",
                         key="wiz_create", disabled=not agree):
            try:
                created = wa.apply(db, org_id, user, answers)
            except ValueError as error:
                st.error(_('Not done: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
            else:
                st.session_state["wiz_created"] = created
                st.rerun()
        created = st.session_state.get("wiz_created")
        if created:
            st.success(_('Done: {activities} draft activity(ies) and {processors} data processor(s) added.').format(activities=len(created['activities']), processors=len(created['processors'])),
                       icon=":material/task_alt:")
            if created.get("consent_forms") or created.get("library"):
                st.success(_("From the template: {forms} consent form(s) and {documents} "
                             "document(s) drafted.").format(
                    forms=len(created.get("consent_forms") or []),
                    documents=len(created.get("library") or [])), icon=":material/task_alt:")
            st.page_link("modules/dashboard.py", label=_("See your dashboard and your next steps"),
                         icon=":material/arrow_forward:")
