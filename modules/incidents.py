"""Castrum DPO, module Incidents: data security breaches (FADP art. 24, OPDo art. 15, GDPR art. 33
and 34).

Every incident is recorded, even when nothing has to be notified. The rules in incidents.py
suggest the risk level and list who must be told and by when; a named person confirms the risk,
sends each notice outside the tool and records it here. Texts are drafted from fixed templates.
Learning prototype, synthetic data only. All text in English for now.
"""
import html
import re
from datetime import date, datetime, time, timedelta
from functools import partial

import pandas as pd
import streamlit as st

import accounts
import alerts
import incidents as inc
import registre_check as rc
import security as sec
import storage
import ui
import ui_lang
from ui_lang import _
from i18n import N_

db = storage.connect()

RISK_BADGES = {inc.NONE: _(":green-badge[No risk]"), inc.RISK: _(":orange-badge[Risk]"),
               inc.HIGH: _(":red-badge[High risk]")}
REQUIREMENT_BADGES = {inc.REQUIRED: _(":red-badge[Required]"), inc.CHECK: _(":orange-badge[To check]"),
                      inc.OPTIONAL: _(":blue-badge[Optional]"),
                      inc.NOT_NEEDED: _(":gray-badge[Not needed]")}
STATE_BADGES = {"done": _(":green-badge[Sent]"), "overdue": _(":red-badge[Overdue]"),
                "open": _(":orange-badge[To do]"), "none": ""}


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
    st.toast(_(FLASH), icon=":material/check_circle:")


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(_(title))}**" + (f" :gray[{plain(_(note))}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_inc_{key}")


def show_time(text: str) -> str:
    return (text or "")[:16].replace("T", " ") or "-"


def when_inputs(label: str, value: str, key: str, required: bool = False):
    """A date and a time side by side; returns a datetime, or None when the date is empty."""
    current = inc.parse_time(value)
    left, right = st.columns(2)
    day = left.date_input(_(label), current.date() if current else (date.today() if required
                                                                  else None),
                          format="DD.MM.YYYY", key=wkey(f"{key}_d"), max_value=date.today())
    default = datetime.now().time().replace(second=0, microsecond=0) if required else time(9)
    hour = right.time_input(_("Time"), current.time() if current else default, step=300,
                            key=wkey(f"{key}_t"))
    return datetime.combine(day, hour) if day else None


def save(fields: dict, incident_id: int, message: str) -> None:
    try:
        changed = storage.update_incident(db, org_id, incident_id, actor, **fields)
        flash(message if changed else _("Nothing changed, so nothing was saved."))
        st.rerun()
    except ValueError as error:
        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def open_selected_row(incident_ids: list) -> None:
    rows = st.session_state[wkey("inc_table")].selection.rows
    if rows:
        st.session_state["inc_open_next"] = incident_ids[rows[0]]


def report_form(key: str) -> None:
    """The staff form: tell the data protection contact about an incident."""
    st.warning(_(inc.REPORT_WARNING), icon=":material/campaign:")
    with st.form(wkey(key), border=False, clear_on_submit=True):
        what = st.text_area(_("What happened?"), height=100,
                            placeholder=_("e.g. My laptop with the member list was stolen "
                                        "from the car this morning."))
        kinds = list(inc.REPORT_KINDS)
        kind = st.selectbox(_("What kind of incident is it?"), kinds,
                            format_func=lambda k: _(inc.REPORT_KINDS[k][0]))
        noticed = when_inputs(_("When did you notice it?"), "", f"{key}_noticed", required=True)
        started = when_inputs(_("When did it start? (if known)"), "", f"{key}_started")
        systems = st.text_input(_("Which data, files or systems are concerned?"),
                                placeholder=_("e.g. member list, shared drive, e-mail account"))
        left, right = st.columns(2)
        answers = list(inc.PERSONAL_DATA)
        personal = left.radio(_("Is personal data concerned (names, addresses, health...)?"),
                              answers, index=answers.index(inc.UNSURE), horizontal=True,
                              format_func=lambda k: _("I don't know") if k == inc.UNSURE
                              else _(inc.PERSONAL_DATA[k]))
        people = right.number_input(_("About how many people? (if known)"), min_value=0,
                                    value=None, step=1)
        done = st.text_area(_("What has been done so far?"), height=70,
                            placeholder=_("e.g. password changed, IT provider called"))
        ticket = st.text_input(_("Ticket number in your own system (optional)"))
        if st.form_submit_button(_("Send report"), type="primary", icon=":material/send:"):
            try:
                report_id = storage.add_report(db, org_id, actor, noticed, what, kind,
                                               started_at=started or "", systems=systems,
                                               personal_data=personal, people_count=people,
                                               actions_taken=done, external_ticket=ticket)
                report = storage.get_report(db, org_id, report_id)
                outcome = alerts.send_report_alert(org, report)
                storage.set_report_alert(db, org_id, report_id, outcome)
                flash(_('Report {ref} sent to the data protection contact. Thank you.').format(ref=report['ref']))
                st.rerun()
            except ValueError as error:
                st.error(_('Not sent: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def report_table(reports: list, with_reporter: bool) -> None:
    rows = [{"Ref": r["ref"], "Sent": show_time(r["reported_at"]),
             "Noticed": show_time(r["noticed_at"]),
             **({"Reported by": r["reporter"]} if with_reporter else {}),
             "Kind": inc.REPORT_KINDS[r["kind"]][0], "What happened": r["what"],
             "Status": inc.REPORT_STATUSES[r["status"]]}
            for r in sorted(reports, key=lambda r: (r["status"] != "new", -r["id"]))]

    def mute_done(row):
        return ["color:#9ca3af" if row["Status"] != "New" else ""] * len(row)

    ui.dataframe(pd.DataFrame(rows).style.apply(mute_done, axis=1), hide_index=True,
                 width="stretch")


def triage(report: dict, incidents: list) -> None:
    """The DPO's three choices for one new report."""
    st.markdown(f"**{plain(report['what'])}**")
    details = [(N_("Kind"), _(inc.REPORT_KINDS[report["kind"]][0])),
               (N_("Noticed"), show_time(report["noticed_at"])),
               (N_("Started"), show_time(report["started_at"])),
               (N_("Data or systems"), report["systems"] or "-"),
               (N_("Personal data"), _(inc.PERSONAL_DATA[report["personal_data"]])),
               (N_("People (about)"), report["people_count"] if report["people_count"] is not None
                else "-"),
               (N_("Done so far"), report["actions_taken"] or "-"),
               (N_("Ticket"), report["external_ticket"] or "-"),
               (N_("Reported by"), _("{who} on {time}").format(who=report["reporter"],
                                                          time=show_time(report["reported_at"]))),
               (N_("E-mail alert"), report["alert"] or "-")]
    st.markdown("\n".join(_("- {name}: {value}").format(name=_(name), value=plain(value))
                          for name, value in details))
    st.caption(_("The deadlines start when the reporter noticed the incident: staff knowing "
               "means the organisation knows."))
    left, middle, right = st.columns(3)
    if left.button(_("Create incident"), key=wkey(f"inc_rpt_create_{report['id']}"),
                   type="primary", icon=":material/add_alert:"):
        try:
            new_id = storage.triage_report(db, org_id, report["id"], actor, "create")
            st.session_state["inc_open_next"] = new_id
            flash(_('Incident created from {ref}. Complete it in the tab Incidents.').format(ref=report['ref']))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    open_ones = {i["id"]: f"{i['ref']} · {i['title']}" for i in incidents
                 if i["status"] == "open"}
    with middle.popover(_("Add to an incident"), icon=":material/link:",
                        disabled=not open_ones):
        target = st.selectbox(_("Incident"), list(open_ones), format_func=ui_lang.labels(open_ones),
                              key=wkey(f"inc_rpt_target_{report['id']}"))
        if st.button(_("Add"), key=wkey(f"inc_rpt_merge_{report['id']}")):
            try:
                storage.triage_report(db, org_id, report["id"], actor, "merge",
                                      incident_id=target)
                flash(_('{ref} added to the incident.').format(ref=report['ref']))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    with right.popover(_("Not a data breach"), icon=":material/block:"):
        reason = st.text_area(_("Why is it not a personal data breach?"),
                              key=wkey(f"inc_rpt_reason_{report['id']}"), height=70)
        if st.button(_("Save decision"), key=wkey(f"inc_rpt_no_{report['id']}")):
            try:
                storage.triage_report(db, org_id, report["id"], actor, "not_breach",
                                      reason=reason)
                flash(_('{ref} recorded as not a personal data breach.').format(ref=report['ref']))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


LEVEL_STYLE = {inc.NONE: ("#ecfdf5", "#047857", "#a7f3d0"),
               inc.RISK: ("#fff7ed", "#c2410c", "#fed7aa"),
               inc.HIGH: ("#fef2f2", "#b91c1c", "#fecaca"),
               "unknown": ("#f3f4f6", "#374151", "#e5e7eb")}
CHIP = {"done": ("✓", "#047857", "#ecfdf5"), "overdue": ("!", "#b91c1c", "#fef2f2"),
        "open": ("●", "#b91c1c", "#fff"), "optional": ("○", "#1d4ed8", "#fff"),
        "check": ("?", "#c2410c", "#fff"), "not_needed": ("–", "#6b7280", "#f9fafb")}
STEP_STYLE = """<style>
[class*="st-key-inc_progress_"] {background:#f8faff; border:1px solid #dbe4ff; border-radius:10px;
    padding:.7rem 1rem .8rem; margin-bottom:.4rem;}
[class*="st-key-inc_step_"] {border-radius:8px; padding:.45rem .7rem; border:1px solid; gap:0;
    height:100%;}
[class*="st-key-inc_step_done"] {background:#ecfdf5; border-color:#a7f3d0;}
[class*="st-key-inc_step_done"] p, [class*="st-key-inc_step_done"] span {color:#047857 !important;}
[class*="st-key-inc_step_current"] {background:#eff6ff; border-color:#93c5fd;}
[class*="st-key-inc_step_current"] p, [class*="st-key-inc_step_current"] span {color:#1d4ed8 !important;}
[class*="st-key-inc_step_todo"] {background:#fff; border-color:#e5e7eb;}
[class*="st-key-inc_step_todo"] p, [class*="st-key-inc_step_todo"] span {color:#9ca3af !important;}
[class*="st-key-inc_duty_"] {border-radius:10px; padding:.7rem .9rem; border:1px solid #e5e7eb;
    background:#fff;}
[class*="st-key-inc_duty_overdue"] {border-color:#fca5a5; background:#fff5f5;}
[class*="st-key-inc_duty_open"] {border-color:#fdba74;}
[class*="st-key-inc_duty_done"] {border-color:#a7f3d0; background:#f6fefb;}
.inc-banner {border-radius:12px; padding:1rem 1.2rem; border:1px solid; margin:.2rem 0 .6rem;}
.inc-banner .lvl {font-size:1.6rem; font-weight:700; letter-spacing:.02em;}
.inc-banner .sub {font-size:.92rem; margin-left:.5rem; opacity:.85;}
.inc-banner .next {font-size:1rem; font-weight:600; margin-top:.3rem;}
.inc-chip {display:inline-block; border:1px solid currentColor; border-radius:999px;
    padding:.15rem .65rem; margin:.45rem .35rem 0 0; font-size:.86rem; font-weight:500;}
table.inc-matrix {border-collapse:collapse; width:100%; font-size:.86rem; margin:.2rem 0 .3rem;}
table.inc-matrix th, table.inc-matrix td {border:1px solid #e5e7eb; padding:.35rem .6rem;
    text-align:center;}
table.inc-matrix td:first-child, table.inc-matrix th:first-child {text-align:left;}
table.inc-matrix .law {color:#6b7280; font-size:.78rem;}
</style>"""


def chip_state(duty: dict, sent: list) -> str:
    state = ui_lang.tr(inc.duty_state(duty, sent, now))
    if state in ("done", "overdue"):
        return state
    return {inc.REQUIRED: "open", inc.OPTIONAL: "optional", inc.CHECK: "check",
            inc.NOT_NEEDED: "not_needed"}[duty["requirement"]]


def short_title(duty: dict) -> str:
    return {inc.DOCUMENT: "Document", inc.FDPIC: "FDPIC", inc.FDPIC_VOLUNTARY: "FDPIC (voluntary)",
            inc.EU: f"Authority {duty['country']}".strip(), inc.PEOPLE: "Inform the people",
            inc.CONTROLLER: "Data controller",
            inc.FOREIGN: f"Check {duty['country']}"}.get(duty["kind"], duty["title"])


def risk_banner(current: dict, level: str, rows: list, sent: list) -> None:
    """The risk level in colour, the nearest deadline and what the level means."""
    unknown = current["personal_data"] == inc.UNSURE
    no_data = current["personal_data"] == inc.NO
    key = "unknown" if unknown else level
    background, color, border = LEVEL_STYLE[key if not no_data else inc.NONE]
    if no_data:
        label = _("No personal data").upper()
        sub = _("security incident: document it, nothing to notify")
    else:
        label = _(inc.RISK_LEVELS[level]).upper()
        sub = (_("confirmed by {who} on {time}").format(who=current["confirmed_by"],
                                                         time=show_time(current["confirmed_at"]))
               if current["risk_confirmed"] else _("suggested by the rules, to confirm"))
        if unknown:
            sub = _("{status} · personal data not known yet: the deadlines run anyway").format(
                status=sub)
    due = inc.next_deadline(current, org, sent, now)
    nxt = ""
    if due and current["status"] == "open":
        first = min((d for d in inc.open_duties(current, org, sent, now) if d["due"]),
                    key=lambda d: d["due"])
        late = due < now
        nxt = (f'<div class="next" style="color:{"#b91c1c" if late else color}">'
               + html.escape((_("Overdue: {duty}, {due} ({countdown})") if late else
                              _("Next deadline: {duty}, {due} ({countdown})")).format(
                   duty=short_title(first), due=f"{due:%d.%m.%Y %H:%M}",
                   countdown=_(inc.countdown(due, now))))
               + '</div>')
    chips = ""
    for duty in rows:
        if duty["kind"] == inc.OTHER:
            continue
        mark, chip_color, chip_bg = CHIP[chip_state(duty, sent)]
        extra = (f" · {_(inc.countdown(duty['due'], now))}"
                 if duty["due"] and chip_state(duty, sent) in ("open", "overdue") else "")
        chips += (f'<span class="inc-chip" style="color:{chip_color}; background:{chip_bg}">'
                  f'{mark} {html.escape(short_title(duty))}{extra}</span>')
    st.markdown(f'<div class="inc-banner" style="background:{background}; color:{color}; '
                f'border-color:{border}"><span class="lvl">{label}</span>'
                f'<span class="sub">{html.escape(sub)}</span>{nxt}<div>{chips}</div></div>',
                unsafe_allow_html=True)
    if not no_data:
        gdpr = inc.gdpr_in_play(current, org)
        column = list(inc.RISK_LEVELS).index(level)
        head = "".join(
            f'<th style="{"background:%s; color:%s" % LEVEL_STYLE[lv][:2] if i == column else ""}">'
            f'{inc.RISK_LEVELS[lv]}</th>' for i, lv in enumerate(inc.RISK_LEVELS))
        body = ""
        for name, law, cells in inc.risk_matrix(gdpr):
            tds = "".join(
                f'<td style="{"background:%s; font-weight:600" % LEVEL_STYLE[level][0] if i == column else "color:#9ca3af"}">{cell}</td>'
                for i, cell in enumerate(cells))
            body += f'<tr><td>{name} <span class="law">{law}</span></td>{tds}</tr>'
        st.markdown(_('<table class="inc-matrix"><tr><th>What the level means</th>{head}</tr>{body}</table>').format(head=head, body=body), unsafe_allow_html=True)
        if not gdpr:
            st.caption(_("GDPR rows hidden: no people in the EU/EEA recorded, or the GDPR does "
                       "not apply to your organisation (RoPA, tab Organisation)."))


def confirm_popover(current: dict, suggested: str) -> None:
    label = (_("Change the risk level") if current["risk_confirmed"]
             else _("Confirm: {level}").format(level=_(inc.RISK_LEVELS[suggested]).lower()))
    with st.popover(label, icon=":material/verified:",
                    type="secondary" if current["risk_confirmed"] else "primary"):
        with st.form(wkey(f"inc_confirm_{current['id']}"), border=False):
            levels = list(inc.RISK_LEVELS)
            confirmed = st.radio(_("Risk level you confirm"), levels, horizontal=True,
                                 index=levels.index(current["risk_confirmed"] or suggested),
                                 format_func=ui_lang.labels(inc.RISK_LEVELS))
            reason = st.text_area(_("Why this level?"), current["risk_reason"] or "", height=90,
                                  help=_("Kept in the register, above all when nothing is "
                                       "notified."))
            if st.form_submit_button(_("Confirm risk level"), type="primary",
                                     icon=":material/verified:"):
                try:
                    storage.confirm_risk(db, org_id, current["id"], actor, confirmed, reason)
                    flash(_("Risk level confirmed."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def progress_box(chosen: int, states: list) -> None:
    icons = {"done": ":material/check_circle:", "current": ":material/arrow_circle_right:",
             "todo": ":material/radio_button_unchecked:"}
    with st.container(key=f"inc_progress_{chosen}"):
        done = states.count("done")
        st.progress(done / len(states), text=_('**{done} of {states} steps done**').format(done=done, states=len(states)))
        for number, (column, state) in enumerate(zip(st.columns(len(states)), states)):
            with column.container(key=f"inc_step_{state}_{chosen}_{number}"):
                st.markdown(f"{icons[state]} **{number + 1}. {inc.STEPS[number]}**")


def duty_card(chosen: int, number: int, duty: dict, current: dict, sent: list,
              closed: bool) -> None:
    """One notice: who, by when, status, the draft and the record that it was sent."""
    state = ui_lang.tr(inc.duty_state(duty, sent, now))
    with st.container(key=f"inc_duty_{state}_{chosen}_{number}"):
        left, right = st.columns([3, 1], vertical_alignment="top")
        left.markdown(f"**{plain(duty['title'])}** {REQUIREMENT_BADGES[duty['requirement']]} "
                      f"{STATE_BADGES[state]}")
        left.markdown(f"{plain(duty['note'])} :gray[({plain(duty['basis'])})]")
        if duty["due"] and state != "done":
            colour = "red" if state == "overdue" or duty["due"] - now < timedelta(hours=24) \
                else "orange"
            right.markdown(_(':{colour}[**{countdown}**]  \n:gray[by {due:%d.%m.%Y %H:%M}]').format(colour=colour, countdown=_(inc.countdown(duty['due'], now)), due=duty['due']))
        else:
            right.markdown(f":gray[{plain(duty['deadline_text'])}]")
        done = [n for n in sent if n["duty"] == inc.duty_key(duty)]
        for n in done:
            left.markdown(_(':material/check: {value} {show_time} by {plain}, {lower}').format(value=_('Follow-up') if n['follow_up'] else _('Sent'), show_time=show_time(n['sent_at']), plain=plain(accounts.who(db, n['actor'])), lower=_(inc.CHANNELS[n['channel']]).lower())
                          + (_(', reference {plain}').format(plain=plain(n['reference'])) if n["reference"] else ""))
        buttons = st.columns([1.2, 1.4, 6], gap="small")
        with buttons[0].popover(_("Open draft"), icon=":material/description:"):
            text = st.text_area(_("Draft (edit it, then send it yourself)"),
                                inc.draft(duty, current, org, storage.document_language(org)),
                                height=320,
                                key=wkey(f"inc_draft_{chosen}_{number}"), disabled=closed)
            st.download_button(_("Download as text"), text.encode("utf-8"),
                               file_name=f"{current['ref']}_{inc.duty_key(duty)}.txt",
                               key=wkey(f"inc_dl_{chosen}_{number}"),
                               icon=":material/download:", on_click=ui.log_export,
                               args=(f"incident notice {current['ref']}",))
        if closed:
            return
        with buttons[1].popover(_("Follow-up sent") if done else _("Mark as sent"),
                                icon=":material/send:"):
            with st.form(wkey(f"inc_sent_{chosen}_{number}"), border=False):
                sent_at = when_inputs(_("Sent on"), now.isoformat(timespec="minutes"),
                                      f"inc_sent_at_{chosen}_{number}", required=True)
                channel = st.selectbox(_("How"), list(inc.CHANNELS), format_func=ui_lang.labels(inc.CHANNELS))
                reference = st.text_input(_("Reference or receipt number (optional)"))
                late = st.text_area(_("Reasons for the delay (needed after 72 hours for an EU "
                                    "authority)"), height=60) if duty["kind"] == inc.EU else ""
                follow_up = st.checkbox(_("This is a follow-up with new facts"), value=bool(done))
                if st.form_submit_button(_("Record as sent"), type="primary",
                                         icon=":material/send:"):
                    try:
                        storage.record_notice(db, org_id, chosen, actor, duty, sent_at,
                                              channel, reference, text, late, follow_up)
                        flash(_("Notice recorded."))
                        st.rerun()
                    except ValueError as error:
                        st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def show_incident(chosen: int) -> None:
    """The five steps of one recorded incident."""
    current = storage.get_incident(db, org_id, chosen)
    sent = notices[chosen]
    closed = current["status"] == "closed"
    level = inc.risk_level(current)
    suggested, reasons = ui_lang.tr(inc.suggest_risk(current))
    st.caption(_('Recorded by {plain} · last updated {show_time} by {plain2}').format(plain=plain(accounts.who(db, current['reported_by']) or '-'), show_time=show_time(current['updated_at']), plain2=plain(accounts.who(db, current['updated_by'])))
               + (_(' · closed, kept until {retain_until}').format(retain_until=current['retain_until']) if closed else ""))
    if closed:
        st.info(_("This incident is closed and read-only (OPDo art. 15 para. 4: kept for at "
                "least two years)."), icon=":material/lock:")
    rows = ui_lang.tr(inc.duties(current, org, now))
    states = ui_lang.tr(inc.step_states(current, org, sent, now))
    st.markdown(_(STEP_STYLE), unsafe_allow_html=True)
    risk_banner(current, level, rows, sent)
    if not closed and current["personal_data"] != inc.NO:
        confirm_popover(current, suggested)
    progress_box(chosen, states)

    def is_open(step: int) -> bool:
        return not closed and states[step] == "current"

    # Step 1 ------------------------------------------------------------------------------
    with card(f"what_{chosen}", _("1. What happened"), _(f"{current['ref']} · "
              f"{show_time(current['discovered_at'])}"), expanded=is_open(0)):
        with st.form(wkey(f"inc_what_{chosen}"), border=False):
            title = st.text_input(_("Short title"), current["title"])
            found = when_inputs(_("Discovered on"), current["discovered_at"],
                                f"inc_found_{chosen}", required=True)
            started = when_inputs(_("Started on (if known)"), current["started_at"],
                                  f"inc_start_{chosen}")
            ended = when_inputs(_("Ended on (if known)"), current["ended_at"],
                                f"inc_end_{chosen}")
            description = st.text_area(_("What happened?"), current["description"] or "",
                                       height=90)
            effects = st.multiselect(_("What happened to the data?"), list(inc.EFFECTS),
                                     default=current["effects"], format_func=ui_lang.labels(inc.EFFECTS))
            left, right = st.columns(2)
            causes = list(inc.CAUSES)
            cause = left.selectbox(_("Cause"), causes, index=causes.index(current["cause"]),
                                   format_func=ui_lang.labels(inc.CAUSES))
            processor_keys = [None] + list(processors)
            processor = right.selectbox(
                _("Data processor involved (if any)"), processor_keys,
                index=processor_keys.index(current["processor_id"])
                if current["processor_id"] in processor_keys else 0,
                format_func=lambda k: _("None") if k is None else _(processors[k]),
                help=_("From Processors and transfers. Its contract should say how fast it "
                     "must tell you."))
            roles = list(inc.ROLES)
            role = st.radio(_("Whose data is it?"), roles, format_func=ui_lang.labels(inc.ROLES),
                            index=roles.index(current["role"]))
            left, right = st.columns(2)
            controller = left.text_input(
                _("Data controller to inform (if we are its data processor)"),
                current["controller_name"] or "")
            hours = right.number_input(
                _("Delay in our contract with it, in hours (empty if none)"), min_value=0,
                max_value=720, value=current["controller_hours"], step=1,
                help=_("FADP art. 24 para. 3 and GDPR art. 33 para. 2 say “as soon as "
                     "possible”; many contracts fix a number of hours."))
            if st.form_submit_button(_("Save"), type="primary", icon=":material/save:",
                                     disabled=closed):
                save({"title": title, "discovered_at": found, "started_at": started or "",
                      "ended_at": ended or "", "description": description,
                      "effects": effects, "cause": cause, "processor_id": processor,
                      "role": role, "controller_name": controller,
                      "controller_hours": hours}, chosen, "Step 1 saved.")

    # Step 2 ------------------------------------------------------------------------------
    with card(f"scope_{chosen}", _("2. Personal data and people affected"),
              inc.PERSONAL_DATA[current["personal_data"]], expanded=is_open(1)):
        linked = [i for i in current["activity_ids"] if i in activity_names]
        if linked and not closed:
            if st.button(_("Copy data and people from the linked RoPA activities"),
                         key=wkey(f"inc_fill_{chosen}"), icon=":material/content_copy:"):
                chosen_acts = [a for a in activities if a["id"] in linked]
                merged = inc.copy_from_ropa(current, chosen_acts)
                save(merged, chosen, _("Copied from the RoPA. Check and correct below."))
        with st.form(wkey(f"inc_scope_{chosen}"), border=False):
            pd_keys = list(inc.PERSONAL_DATA)
            personal = st.radio(_("Is personal data affected?"), pd_keys, horizontal=True,
                                index=pd_keys.index(current["personal_data"]),
                                format_func=ui_lang.labels(inc.PERSONAL_DATA),
                                help=_("No: it is a security incident, documented only. Not "
                                     "known yet: the deadlines still run."))
            acts = st.multiselect(_("RoPA activities concerned"), list(activity_names),
                                  default=linked, format_func=ui_lang.labels(activity_names),
                                  placeholder=_("No activity in the RoPA yet")
                                  if not activities else _("Choose activities"))
            categories = st.multiselect(_("Kinds of data"), list(rc.DATA_CATEGORIES),
                                        default=current["data_categories"],
                                        format_func=ui_lang.labels(rc.DATA_CATEGORIES))
            data_other = st.text_input(_("Other kind of data (describe, if you chose Other)"),
                                       current["data_other"] or "",
                                       placeholder=_("e.g. photos of events, membership cards"))
            sensitive = st.multiselect(_("Sensitive data"), list(rc.SENSITIVE_CATEGORIES),
                                       default=current["sensitive"],
                                       format_func=ui_lang.labels(rc.SENSITIVE_CATEGORIES),
                                       help=_("FADP art. 5 let. c."))
            subjects = st.multiselect(_("People concerned"), list(rc.DATA_SUBJECTS),
                                      default=current["data_subjects"],
                                      format_func=ui_lang.labels(rc.DATA_SUBJECTS))
            subjects_other = st.text_input(_("Other people (describe, if you chose Other)"),
                                           current["subjects_other"] or "")
            left, right = st.columns(2)
            people = left.number_input(_("About how many people?"), min_value=0,
                                       value=current["people_count"], step=1)
            records = right.number_input(_("About how many records or files?"), min_value=0,
                                         value=current["records_count"], step=1)
            st.markdown(_("Where do the people affected live?"))
            countries = ui.data_editor(
                pd.DataFrame(current["countries"] or [{"country": inc.SWITZERLAND,
                                                       "people": None}],
                             columns=["country", "people"]),
                num_rows="dynamic", hide_index=True, key=wkey(f"inc_countries_{chosen}"),
                column_config={
                    "country": st.column_config.SelectboxColumn(
                        _("Country"), options=inc.COUNTRIES, required=True),
                    "people": st.column_config.NumberColumn(_("People (about)"), min_value=0,
                                                            step=1)})
            encrypt_keys = list(inc.ANSWERS)
            encrypted = st.radio(_("Was the data encrypted, with the key kept safe?"),
                                 encrypt_keys, horizontal=True,
                                 index=encrypt_keys.index(current["encrypted"]),
                                 format_func=ui_lang.labels(inc.ANSWERS))
            hint = ui_lang.tr(sec.encryption_hint(security_rows))  # from Security; never answers for you
            if hint:
                st.caption(_(hint))
            establishments = [""] + inc.EU_EEA
            establishment = st.selectbox(
                _("Main establishment of your organisation in the EU/EEA"), establishments,
                index=establishments.index(current["eu_establishment"] or ""),
                format_func=lambda k: (k or _("None (usual for a Swiss organisation)")),
                help=_("Only with an establishment in the EU does one lead authority handle "
                     "the case (GDPR art. 56 para. 1)."))
            if st.form_submit_button(_("Save"), type="primary", icon=":material/save:",
                                     disabled=closed):
                save({"personal_data": personal, "activity_ids": acts,
                      "data_categories": categories, "data_other": data_other,
                      "subjects_other": subjects_other, "sensitive": sensitive,
                      "data_subjects": subjects, "people_count": people,
                      "records_count": records,
                      "countries": countries.to_dict("records"), "encrypted": encrypted,
                      "eu_establishment": establishment}, chosen, "Step 2 saved.")

    # Step 3 ------------------------------------------------------------------------------
    note = (_("not needed") if current["personal_data"] == inc.NO else
            (_("{level} confirmed") if current["risk_confirmed"]
             else _("{level} suggested, to confirm")).format(level=_(inc.RISK_LEVELS[level])))
    with card(f"risk_{chosen}", _("3. Risk for the people"), note, expanded=is_open(2)):
        if current["personal_data"] == inc.NO:
            st.markdown(_("No personal data: no risk assessment needed."))
        else:
            st.caption(_("Answer what you know; “Not sure” counts as yes. Answers marked "
                       "“from step 2” were filled in from the data and people you listed."))
            given = inc.prefilled_answers(current)
            with st.form(wkey(f"inc_risk_{chosen}"), border=False):
                answers = {}
                keys = list(inc.ANSWERS)
                for key, question in inc.RISK_QUESTIONS.items():
                    left, right = st.columns([3, 2], vertical_alignment="center")
                    saved = current["risk_answers"].get(key)
                    effect = inc.answer_effect(key, saved) if saved else ""
                    marks = {"up": " :red[" + _("↑ raises the risk") + "]",
                             "down": " :green[" + _("↓ lowers the risk") + "]"}.get(effect, "")
                    origin = (" :gray[" + _("(from step 2)") + "]"
                              if key in given and not saved else "")
                    left.markdown(f"{_(question)}{marks}{origin}")
                    answers[key] = right.segmented_control(
                        _(question), keys, format_func=ui_lang.labels(inc.ANSWERS),
                        default=saved or given.get(key, inc.UNSURE), label_visibility="collapsed",
                        key=wkey(f"inc_q_{key}_{chosen}")) or inc.UNSURE
                consequences = st.text_area(_("Possible consequences for the people"),
                                            current["consequences"] or "", height=70)
                if st.form_submit_button(_("Save answers"), type="primary",
                                         icon=":material/save:", disabled=closed):
                    save({"risk_answers": answers, "consequences": consequences}, chosen,
                         _("Answers saved. See the risk level at the top."))
            st.markdown(_('**Suggested by the rules:** {value}').format(value=RISK_BADGES[suggested]))
            for reason in reasons:
                st.markdown(f"- {plain(reason)}")
            if current["risk_confirmed"]:
                st.markdown(_('**Confirmed:** {value} by {plain}: {plain2}').format(value=RISK_BADGES[current['risk_confirmed']], plain=plain(current['confirmed_by']), plain2=plain(current['risk_reason'])))
                if current["risk_confirmed"] != suggested:
                    st.warning(_("The confirmed level differs from the current suggestion. "
                               "Check whether it still fits (button at the top)."),
                               icon=":material/warning:")
            st.caption(_("Suggestions from fixed rules, not legal advice. Confirm or change the "
                       "level with the button under the coloured box at the top."))

    # Step 4 ------------------------------------------------------------------------------
    todo = sum(inc.duty_state(d, sent, now) in ("open", "overdue")
               and d["requirement"] == inc.REQUIRED for d in rows)
    with card(f"duties_{chosen}", _("4. Who must be told, and by when"),
              f"{todo} required notice(s) to send" if todo else "nothing required to send",
              expanded=is_open(3) or (not closed and todo > 0
                                      and states[2] == "done")):
        if not current["risk_confirmed"] and current["personal_data"] != inc.NO:
            st.warning(_("Based on the suggested risk level until a person confirms it (button "
                       "at the top)."), icon=":material/info:")
        for number, duty in enumerate(rows):
            if duty["kind"] in (inc.DOCUMENT, inc.OTHER, inc.FOREIGN) \
                    or duty["requirement"] == inc.NOT_NEEDED:
                continue
            duty_card(chosen, number, duty, current, sent, closed)
        for duty in rows:
            if duty["kind"] in (inc.FOREIGN, inc.OTHER) or duty["requirement"] == inc.NOT_NEEDED:
                st.markdown(f"{REQUIREMENT_BADGES[duty['requirement']]} "
                            f"**{plain(duty['title'])}**: {plain(duty['note'])}")
        if any(d["kind"] == inc.PEOPLE for d in rows) or current["exceptions"]:
            with st.expander(_("Exceptions to informing the people, FDPIC request"),
                             key=f"reg_sec_inc_people_{chosen}"):
                with st.form(wkey(f"inc_people_{chosen}"), border=False):
                    exceptions = st.multiselect(
                        _("Exceptions that apply (optional)"), list(inc.EXCEPTIONS),
                        default=current["exceptions"],
                        format_func=lambda k: f"{_(inc.EXCEPTIONS[k][0])} ({_(inc.EXCEPTIONS[k][1])})")
                    why = st.text_area(_("Why the exception applies"),
                                       current["exceptions_reason"] or "", height=60)
                    ordered = list(inc.ANSWERS)
                    fdpic = st.radio(_("Has the FDPIC asked you to inform them?"), ordered,
                                     horizontal=True, format_func=ui_lang.labels(inc.ANSWERS),
                                     index=ordered.index(current["fdpic_ordered"]))
                    if st.form_submit_button(_("Save"), icon=":material/save:", disabled=closed):
                        if exceptions and not why.strip():
                            st.error(_("Not saved: write why the exception applies."),
                                     icon=":material/error:")
                        else:
                            save({"exceptions": exceptions, "exceptions_reason": why,
                                  "fdpic_ordered": fdpic}, chosen, "Saved.")

    # Step 5 ------------------------------------------------------------------------------
    with card(f"close_{chosen}", _("5. Measures, lessons and closing"),
              inc.STATUSES[current["status"]], expanded=is_open(4)):
        with st.form(wkey(f"inc_close_{chosen}"), border=False):
            measures = st.text_area(_("Measures taken or planned (to stop it and limit the "
                                    "harm)"), current["measures"] or "", height=80)
            root = st.text_area(_("Root cause"), current["root_cause"] or "", height=60)
            lessons = st.text_area(_("Lessons and follow-up actions (security, contracts, "
                                   "training)"), current["lessons"] or "", height=60)
            if st.form_submit_button(_("Save step 5"), icon=":material/save:", disabled=closed):
                save({"measures": measures, "root_cause": root, "lessons": lessons}, chosen,
                     "Step 5 saved.")
        answered = [r for r in security_rows if r["answer"] and not r["computed"]]
        if not closed and answered:
            with st.popover(_("Review a security measure"), icon=":material/shield:",
                            help=_("After an incident, mark a measure in Security for review "
                                 "(OPDo art. 1 para. 5).")):
                labels = {r["key"]: f"{r['key']} · {r['question']}" for r in answered}
                pick = st.selectbox(_("Measure"), list(labels), format_func=ui_lang.labels(labels),
                                    key=wkey(f"inc_sec_pick_{chosen}"))
                if st.button(_("Set for review"), key=wkey(f"inc_sec_review_{chosen}"),
                             type="primary"):
                    storage.mark_security_review(db, org_id, actor, pick,
                                                 _("after incident {ref}").format(
                                                     ref=current["ref"]))
                    flash(_('{pick} set for review in Security.').format(pick=pick))
                    st.rerun()
        if not closed:
            st.caption(_("Closing makes the incident read-only. It is kept for at least two "
                       "years from the last notice (OPDo art. 15 para. 4)."))
            if st.button(_("Close incident"), key=wkey(f"inc_do_close_{chosen}"),
                         icon=":material/lock:"):
                try:
                    storage.close_incident(db, org_id, chosen, actor)
                    flash(_('{ref} closed.').format(ref=current['ref']))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not closed: {error}').format(error=ui_lang.err(error)), icon=":material/error:")

    with card(f"journal_{chosen}", _("Journal"), expanded=False):
        ui.dataframe(pd.DataFrame([{N_("When"): show_time(e["at"]), N_("Who"): accounts.who(db, e["actor"]),
                                    N_("What"): accounts.humanize(db, e["action"])}
                                   for e in storage.list_incident_events(db, org_id,
                                                                         chosen)]),
                     hide_index=True, width="stretch")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">Incidents</div>'), unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    if ui.is_reporter(db, storage):  # staff who may only report: the form and their reports
        st.markdown(_('Tell the data protection contact of **{plain}** about a security incident: something lost, stolen, sent to the wrong person, hacked, deleted or blocked.').format(plain=plain(org['name'])))
        report_form("inc_report_reporter")
        mine = storage.list_reports(db, org_id, reporter=actor)
        if mine:
            st.markdown(_("**Your reports**"))
            report_table(mine, with_reporter=False)
        st.stop()
    now = datetime.now()
    incidents = storage.list_incidents(db, org_id)
    notices = {i["id"]: storage.list_notices(db, org_id, i["id"]) for i in incidents}
    processors = {p["id"]: f"{p['ref']} · {p['name']}" for p in storage.list_processors(db, org_id)}
    activities = storage.list_activities(db, org_id)
    activity_names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    security_rows = storage.security_rows(db, org_id)

    st.markdown(_(inc.INTRO))
    open_ones = [i for i in incidents if i["status"] == "open"]
    overdue = sum(inc.duty_state(d, notices[i["id"]], now) == "overdue"
                  for i in open_ones for d in inc.duties(i, org, now))
    cards = st.columns(4)
    cards[0].metric(_("Open incidents"), len(open_ones))
    cards[1].metric(_("Notices overdue"), overdue)
    cards[2].metric(_("High risk, open"), sum(inc.risk_level(i) == inc.HIGH
                                           and i["personal_data"] != inc.NO for i in open_ones))
    cards[3].metric(_('Recorded in {year}').format(year=now.year), sum(i["discovered_at"][:4] == str(now.year)
                                                   for i in incidents))

    reports = storage.list_reports(db, org_id)
    new_reports = [r for r in reports if r["status"] == "new"]
    if new_reports:
        st.warning(_('{new_reports} new incident report(s) from staff to look at: tab Reports.').format(new_reports=len(new_reports)), icon=":material/inbox:")
    not_ready = ui_lang.tr(sec.readiness(security_rows))
    if not_ready:
        st.info(_("Breach readiness is not complete in Security: {questions} (OPDo art. 3 para. 3 let. "
                "c).").format(questions="; ".join(plain(_(r["question"])) for r in not_ready)),
            icon=":material/shield:")
    tab_list, tab_reports, tab_register, tab_faq = st.tabs([
        _(":material/report: Incidents"),
        f":material/inbox: Reports ({len(new_reports)} new)" if new_reports
        else _(":material/inbox: Reports"),
        _(":material/menu_book: Register"), _(":material/quiz: Questions and answers")])

    with tab_reports:
        st.markdown(_("Reports sent by staff with the form below, or by people with the role "
                    "Reporter. Decide for each new one: create an incident, add it to an "
                    "existing incident, or record why it is not a personal data breach."))
        for report in new_reports:
            with card(f"rpt_{report['id']}", f"{report['ref']} · new report",
                      f"noticed {show_time(report['noticed_at'])} by {report['reporter']}"):
                triage(report, incidents)
        if reports:
            report_table(reports, with_reporter=True)
        else:
            st.info(_("No report yet. Add people who should report incidents as members with "
                    "the role Reporter (user menu, Members)."), icon=":material/info:")
        with card("rpt_form", _("Report an incident (staff form)"), expanded=False):
            report_form("inc_report_staff")

    with tab_list:
        if incidents:
            def sort_key(i):
                due = inc.next_deadline(i, org, notices[i["id"]], now)
                return (i["status"] != "open", due or datetime.max, i["discovered_at"])

            ordered = sorted(incidents, key=sort_key)
            table = pd.DataFrame([{
                N_("Ref"): i["ref"], N_("Discovered"): show_time(i["discovered_at"]),
                N_("Incident"): i["title"],
                N_("Personal data"): inc.PERSONAL_DATA[i["personal_data"]],
                N_("Risk"): "-" if i["personal_data"] == inc.NO else
                _(inc.RISK_LEVELS[inc.risk_level(i)]) + ("" if i["risk_confirmed"] else _(" (to confirm)")),
                N_("Next deadline"): _(inc.countdown(inc.next_deadline(i, org, notices[i["id"]], now), now))
                if i["status"] == "open" else "-",
                N_("Status"): inc.STATUSES[i["status"]],
            } for i in ordered])

            urgent = {i["ref"]: (lambda due: due is not None and due - now < timedelta(hours=24))(
                inc.next_deadline(i, org, notices[i["id"]], now)) for i in ordered
                if i["status"] == "open"}
            risk_colours = {_(inc.RISK_LEVELS[inc.HIGH]): "background:#fef2f2; color:#b91c1c",
                            _(inc.RISK_LEVELS[inc.RISK]): "background:#fff7ed; color:#c2410c",
                            _(inc.RISK_LEVELS[inc.NONE]): "background:#ecfdf5; color:#047857"}

            def mute_closed(row):
                if row["Status"] == "Closed":
                    return ["color:#9ca3af"] * len(row)
                styles = []
                for column, value in row.items():
                    if column == "Risk":
                        base = next((c for label, c in risk_colours.items()
                                     if str(value).startswith(label)), "")
                        styles.append(base + ("; font-weight:600" if base else ""))
                    elif column == "Next deadline" and urgent.get(row["Ref"]):
                        styles.append("color:#b91c1c; font-weight:600")
                    else:
                        styles.append("")
                return styles

            ui.dataframe(table.style.apply(mute_closed, axis=1), hide_index=True,
                         width="stretch", key=wkey("inc_table"), selection_mode="single-row",
                         on_select=partial(open_selected_row, [i["id"] for i in ordered]))
            st.caption(_("Open incidents first, the most urgent at the top. Tick the box at the "
                       "start of a row to open it below."))
        else:
            st.info(_("No incident recorded yet. Record every incident, even a small one: a lost "
                    "phone, an e-mail sent to the wrong person, a hacked account."),
                    icon=":material/info:")

        choices = ["new"] + [i["id"] for i in incidents]
        if "inc_open_next" in st.session_state:
            st.session_state[wkey("inc_open")] = st.session_state.pop("inc_open_next")
        names = {i["id"]: f"{i['ref']} · {i['title']}" for i in incidents}
        chosen = st.selectbox(_("Open"), choices, key=wkey("inc_open"),
                              format_func=lambda k: _("＋ Record a new incident") if k == "new"
                              else _(names[k]))

        if chosen == "new":
            with card("new", _("Record a new incident")):
                st.caption(_("Record it as soon as you know. The time of discovery starts the "
                           "deadlines. You can complete the rest later."))
                with st.form(wkey("inc_new"), border=False):
                    title = st.text_input(_("Short title"), placeholder=_("e.g. Laptop stolen from "
                                          "the office car"))
                    found = when_inputs(_("When did you discover it?"), "", "inc_new_found",
                                        required=True)
                    description = st.text_area(_("What happened?"), height=90)
                    left, right = st.columns(2)
                    causes = list(inc.CAUSES)
                    cause = left.selectbox(_("Cause"), causes, format_func=ui_lang.labels(inc.CAUSES),
                                           index=causes.index("other"))
                    roles = list(inc.ROLES)
                    role = right.radio(_("Whose data is it?"), roles, format_func=ui_lang.labels(inc.ROLES),
                                       index=1 if org["role"] == "processor" else 0)
                    if st.form_submit_button(_("Record incident"), type="primary",
                                             icon=":material/save:"):
                        try:
                            new_id = storage.add_incident(db, org_id, actor, title, found,
                                                          description=description,
                                                          cause=cause, role=role,
                                                          reported_by=actor)
                            st.session_state["inc_open_next"] = new_id
                            ref = storage.get_incident(db, org_id, new_id)["ref"]
                            flash(_('Incident recorded as {ref}. Complete it step by step below.').format(ref=ref))
                            st.rerun()
                        except ValueError as error:
                            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
        else:
            show_incident(chosen)

    with tab_register:
        st.markdown(_("All incidents of the organisation, including those not notified, with the "
                    "reason. Show it to the FDPIC or an EU authority if they ask "
                    "(OPDo art. 15 para. 4; GDPR art. 33 para. 5)."))
        if incidents:
            register = pd.DataFrame([{
                N_("Ref"): i["ref"], N_("Discovered"): show_time(i["discovered_at"]),
                N_("Incident"): i["title"], N_("What happened"): ", ".join(
                    inc.EFFECTS[e] for e in i["effects"]),
                N_("Personal data"): inc.PERSONAL_DATA[i["personal_data"]],
                N_("People (about)"): i["people_count"],
                N_("Risk confirmed"): inc.RISK_LEVELS.get(i["risk_confirmed"], "-"),
                N_("Why"): i["risk_reason"] or "",
                N_("Notices sent"): "; ".join(f"{n['title']} ({n['sent_at'][:10]})"
                                          for n in notices[i["id"]]) or "None",
                N_("Measures"): i["measures"] or "", N_("Status"): inc.STATUSES[i["status"]],
                N_("Kept until"): i["retain_until"] or "-"} for i in incidents])
            ui.dataframe(register, hide_index=True, width="stretch")
            st.download_button(_("Download the register (CSV)"),
                               register.to_csv(index=False).encode("utf-8"),
                               file_name=f"incident_register_{date.today()}.csv",
                               mime="text/csv", icon=":material/download:",
                               on_click=ui.log_export, args=("incident register CSV",))
        else:
            st.info(_("The register is empty."), icon=":material/info:")

    with tab_faq:
        st.markdown(_("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case."))
        for question, answer, source in inc.FAQ:
            with st.expander(_(question)):
                st.markdown(_(answer))
                st.caption(_('Source: {source}').format(source=source))
