"""Castrum DPO, module DPIA: data protection impact assessment (FADP art. 22 and 23, OPDo
art. 14; GDPR art. 35 and 36 where it applies).

Check whether a DPIA is needed (three steps, rules D1 to D6), then fill in the eight sections,
rate the risks, link measures from Security, approve, and record the consultation of the
authority. Rules are in dpia.py and storage.py; no AI; a named person confirms. UI only.
"""
import re
from datetime import date

import streamlit as st

import accounts
import dpia as dp
import dpia_catalogue as dc
import dpia_export
import registre_check as rc
import security_catalogue as sc
import storage
import support
import ui
import ui_lang
from ui_lang import _
from i18n import N_

db = storage.connect()

RESULT_BADGES = {dp.REQUIRED: _(":red-badge[Required]"), dp.RECOMMENDED: _(":orange-badge[Recommended]"),
                 dp.TO_REVIEW: _(":orange-badge[Ask your DPO]"),
                 dp.NOT_NEEDED: _(":green-badge[Not needed]")}
STATUS_BADGES = {dp.DRAFT: _(":orange-badge[Draft]"), dp.APPROVED: _(":green-badge[Approved]"),
                 dp.REVIEW_DUE: _(":red-badge[Review due]")}
LEVEL_BADGES = {dc.LOW: _(":green-badge[Low]"), dc.MEDIUM: _(":orange-badge[Medium]"),
                dc.HIGH: _(":red-badge[High]"), dc.VERY_HIGH: _(":red-badge[Very high]")}
RESIDUAL_BADGES = {dp.RESIDUAL_HIGH: _(":red-badge[Residual risk high]"),
                   dp.RESIDUAL_REDUCED: _(":green-badge[Residual risk reduced]"),
                   dp.INCOMPLETE: _(":gray-badge[Residual risk not assessed yet]")}
WIDTHS = [4.2, 1.2, 1.2, 2.2, 0.45]  # risk, before, after, measures, pencil
ROW_STYLE = """<style>
[class*="st-key-dpia_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-dpia_row"] [data-testid="stButton"] button {min-height:0; padding:0;}
[class*="st-key-dpia_head"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-dpia_head"] p {font-weight:600; color:#475569; font-size:.88rem;}
</style>"""
NOT_RATED = N_("Not rated")
TAB_OVERVIEW, TAB_CHECK, TAB_ASSESS, TAB_FAQ = (
    _(":material/dashboard: Overview"), _(":material/rule: Check: is a DPIA needed?"),
    _(":material/assignment: Assessments"), _(":material/quiz: Questions and answers"))
STATE_BADGES = {dp.NOT_CHECKED: _(":gray-badge[Not checked yet]"),
                dp.NO_DPIA: _(":green-badge[No DPIA needed]"),
                dp.TO_START: _(":orange-badge[DPIA to start]"),
                dp.IN_PROGRESS: _(":orange-badge[DPIA in progress]"),
                dp.DONE_STATE: _(":green-badge[DPIA approved]"),
                dp.REVIEW_STATE: _(":red-badge[Review needed]")}
OVERVIEW_WIDTHS = [3.2, 1.6, 5.2, 1.3]


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(text: str) -> None:
    st.session_state["dpia_flash"] = text


def go_to(tab: str, **state) -> None:
    """Open another tab on the next run (and preselect values there)."""
    st.session_state["dpia_goto"] = (tab, state)
    st.rerun()


def card(key: str, title: str, note: str = "", expanded: bool = False):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(_(title))}**" + (f" :gray[{plain(_(note))}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_dpia_{key}")


def level_badge(level: str) -> str:
    return LEVEL_BADGES.get(level, ":gray-badge[Not rated]")


def rating(label: str, scale: dict, value, key: str, help_text: str = None):
    return st.select_slider(_(label), [0, *scale], value=value or 0, key=key, help=_(help_text),
                            format_func=lambda v: _(scale.get(v, NOT_RATED)))


@st.dialog(_("Risk"), width="large")
def risk_dialog(dpia_id: int, risk_id: int) -> None:
    """Rate one risk before and after the measures and link the measures (sections 4 to 6)."""
    local = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    risk = next(r for r in storage.dpia_risk_rows(local, org_id, dpia_id) if r["id"] == risk_id)
    catalogue = ui_lang.tr(dc.RISK_BY_KEY).get(risk["risk_key"])
    rows = storage.security_rows(local, org_id)
    labels = {r["key"]: f"{r['key']} · {r['question']} ({r['status_label']})" for r in rows}
    st.markdown(f"**{plain(risk['title'])}**")
    if catalogue:
        st.caption(_('Example: {example}').format(example=catalogue.example))
    suggested = [k for k in (catalogue.measures if catalogue else ()) if k in labels]
    with st.form(f"dpia_risk_form_{risk_id}", border=False):
        title = st.text_input(_("Risk"), risk["title"])
        st.markdown(_("**4. Before the measures**"))
        left, right = st.columns(2)
        with left:
            likelihood = rating("Likelihood", ui_lang.tr(dc.LIKELIHOOD), risk["likelihood"],
                                f"dpia_l_{risk_id}")
        with right:
            severity = rating(_("Severity for the people concerned"), ui_lang.tr(dc.SEVERITY),
                              risk["severity"], f"dpia_s_{risk_id}", ui_lang.tr(dc.SEVERITY_HELP))
        st.markdown(_("**5. Measures**"))
        measures = st.multiselect(
            _("Security measures that reduce this risk"), list(labels),
            default=[k for k in risk["measures"] if k in labels], format_func=ui_lang.labels(labels),
            help=_("Suggested for this risk: {measures}. A measure counts fully only when Security shows "
                 "it as In place.").format(measures=", ".join(_(s) for s in suggested) or _("none")))
        other = st.text_area(_("Other measures (legal, organisational)"), risk["other_measures"],
                             height=70, placeholder=_("e.g. data processing agreement with "
                             "standard contractual clauses; staff instruction"))
        st.markdown(_("**6. After the measures**"))
        left, right = st.columns(2)
        with left:
            res_likelihood = rating(_("Likelihood after"), ui_lang.tr(dc.LIKELIHOOD), risk["res_likelihood"],
                                    f"dpia_rl_{risk_id}")
        with right:
            res_severity = rating(_("Severity after"), ui_lang.tr(dc.SEVERITY), risk["res_severity"],
                                  f"dpia_rs_{risk_id}", ui_lang.tr(dc.SEVERITY_HELP))
        cannot = st.checkbox(_("We cannot influence this risk (e.g. access by a foreign "
                             "authority)"), bool(risk["cannot_influence"]))
        note = st.text_area(_("Note (optional)"), risk["note"], height=60)
        saved = st.form_submit_button(_("Save"), type="primary", icon=":material/save:")
    if saved:
        try:
            storage.update_dpia_risk(local, org_id, dpia_id, risk_id, actor, title=title,
                                     likelihood=likelihood, severity=severity,
                                     measures=measures, other_measures=other,
                                     res_likelihood=res_likelihood, res_severity=res_severity,
                                     cannot_influence=cannot, note=note)
            flash(_("Risk saved."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    with st.expander(_("Plan a new security measure for this risk")):
        with st.form(f"dpia_plan_{risk_id}", border=False):
            text = st.text_input(_("Measure"), placeholder=_("e.g. encrypt the beneficiary folder"))
            left, mid, right = st.columns(3)
            area = left.selectbox(_("Area"), list(ui_lang.tr(sc.AREAS)), format_func=ui_lang.labels(sc.AREAS))
            owner = mid.text_input(_("Who is responsible?"))
            due = right.date_input(_("Due"), None, format="DD.MM.YYYY")
            planned = st.form_submit_button(_("Add to Security as planned"), icon=":material/add:")
        if planned:
            try:
                key = storage.plan_security_measure(local, org_id, dpia_id, risk_id, actor, text,
                                                    area, owner, due.isoformat() if due else "")
                flash(_('{key} added to Security (answer No, planned) and linked to the risk.').format(key=key))
                st.rerun()
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    if st.button(_("Remove this risk"), icon=":material/delete:", type="tertiary",
                 key=f"dpia_risk_del_{risk_id}"):
        storage.delete_dpia_risk(local, org_id, dpia_id, risk_id, actor)
        flash(_("Risk removed."))
        st.rerun()


def text_section(item: dict, section: str, locked: bool) -> None:
    """The text fields of one section (and the principles in section 3), saved together."""
    values = item["sections"].get(section, {})
    with st.form(wkey(f"dpia_sec_{item['id']}_{section}_{item['version']}"), border=False):
        new = {}
        for key, label, required in ui_lang.tr(dc.FIELDS)[section]:
            new[key] = st.text_area(label + (" *" if required else ""), values.get(key, ""),
                                    height=68, disabled=locked,
                                    key=wkey(f"dpia_f_{item['id']}_{section}_{key}"))
        principles = {}
        if section == "processing":
            st.markdown(_("**Data protection principles**"))
            current = item["sections"].get("principles", {})
            for key, text, ref in ui_lang.tr(dc.PRINCIPLES):
                principles[key] = st.segmented_control(
                    f"{text} ({ref})", list(ui_lang.tr(dc.PRINCIPLE_ANSWERS)),
                    format_func=ui_lang.labels(dc.PRINCIPLE_ANSWERS), default=current.get(key) or None,
                    key=wkey(f"dpia_pr_{item['id']}_{key}_{item['version']}"), disabled=locked)
        saved = st.form_submit_button(_("Save"), icon=":material/save:", disabled=locked)
    if saved:
        try:
            storage.save_dpia_sections(db, org_id, item["id"], actor, section, new)
            if section == "processing":
                storage.save_dpia_sections(db, org_id, item["id"], actor, "principles",
                                           {k: v or "" for k, v in principles.items()})
            flash(_("Section saved."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def check_tab() -> None:
    st.markdown(_("Three steps from the FDPIC fact sheet: factors that always mean a high risk, "
                "notable factors, and an overall view. Answers are suggested from your RoPA, "
                "processors and setup wizard; check and change them."))
    with st.expander(_("A planned processing that is not in the RoPA yet")):
        with st.form(wkey("dpia_planned"), border=False, clear_on_submit=True):
            left, right = st.columns(2)
            p_name = left.text_input(_("Name"), placeholder=_("e.g. Video cameras at the entrance"))
            p_purpose = right.text_input(_("Purpose"), placeholder=_("e.g. protect the building"))
            created = st.form_submit_button(_("Add as draft RoPA activity"), icon=":material/add:")
        if created:
            try:
                new_id = storage.add_planned_activity(db, org_id, actor, p_name, p_purpose)
                flash(_("Draft activity added to the RoPA. Complete it there later."))
                go_to(TAB_CHECK, dpia_chk_acts=[new_id])
            except ValueError as error:
                st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    chosen = st.multiselect(_("Activities to check (several only if they are similar, FADP "
                            "art. 22 para. 1)"), list(names), format_func=ui_lang.labels(names),
                            key=wkey("dpia_chk_acts"),
                            placeholder=_("Choose one or more RoPA activities"))
    if not chosen:
        return
    picked = [a for a in activities if a["id"] in chosen]
    suggested = dp.prefill(picked, context["processors"], context)
    asked = ui_lang.tr(dp.questions(context["gdpr"]))
    tag = "-".join(str(i) for i in sorted(chosen))
    answers = {}

    def ask(question) -> None:
        default, source = suggested.get(question.key, (None, ""))
        answers[question.key] = st.segmented_control(
            _(question.text), list(ui_lang.tr(dc.ANSWERS)), format_func=ui_lang.labels(dc.ANSWERS), default=default,
            key=wkey(f"dpia_q_{question.key}_{tag}"), help=f"{question.help} ({question.ref})")
        if source:
            st.caption(_('Suggested from: {source}').format(source=source))

    st.markdown(_("**Step 1. Factors that always mean a high risk**"))
    for question in asked["absolute"]:
        ask(question)
    st.markdown(_("**Step 2. Notable risk factors**"))
    for question in asked["notable"]:
        ask(question)
    st.markdown(_("**Step 3. Overall view**"))
    for hint in dp.hints(picked, context["needs"]):
        st.caption(_(hint))
    ask(ui_lang.tr(dc.OVERALL))
    if dp.evaluate(answers, context["gdpr"]).result == dp.REQUIRED:
        st.markdown(_("**Exemptions** :gray[(private organisations only)]"))
        for question in asked["exemptions"]:
            ask(question)
    result = dp.evaluate(answers, context["gdpr"])
    with st.container(border=True, key="dpia_result_box"):
        st.markdown(_('**Result:** {value}').format(value=RESULT_BADGES[result.result]))
        for text, ref in result.reasons:
            st.markdown(f"- {plain(text)} :gray[({plain(ref)})]")
        if result.gdpr_note:
            st.caption(_(result.gdpr_note))
    with st.form(wkey(f"dpia_decide_{tag}"), border=False):
        decision = st.radio(_("Your decision"), [dp.DO, dp.DONT], horizontal=True,
                            index=1 if result.result == dp.NOT_NEEDED else 0,
                            format_func=ui_lang.labels({dp.DO: N_("We do a DPIA"),
                                         dp.DONT: N_("We do not do a DPIA")}))
        reason = st.text_input(_("Reason (required if you do not do a recommended DPIA)"))
        confirmed = st.form_submit_button(_('Confirm as {who}').format(who=accounts.who(db, actor)), type="primary",
                                          icon=":material/how_to_reg:")
    if confirmed:
        try:
            check_id = storage.save_dpia_check(db, org_id, actor, chosen, answers, decision,
                                               reason)
            if decision == dp.DO:
                title = "DPIA: " + ", ".join(a["name"] for a in picked)
                dpia_id = storage.start_dpia(db, org_id, actor, title[:dp.MAX_TEXT], chosen,
                                             check_id)
                flash(_("Check confirmed. The DPIA is started: fill in the sections below."))
                go_to(TAB_ASSESS, dpia_pick=dpia_id)
            flash(_("Check confirmed and kept as evidence."))
            go_to(TAB_OVERVIEW)
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


LEVEL_COLOURS = {dc.LOW: "#d1fae5", dc.MEDIUM: "#fef3c7", dc.HIGH: "#fca5a5",
                 dc.VERY_HIGH: "#f87171"}


def matrix_svg(cells: dict, title: str) -> str:
    """A 4 x 4 heat map: severity upwards, likelihood to the right; each rated risk is a
    numbered dot in its cell."""
    size, left, top = 58, 92, 30
    parts = [f'<svg width="{left + 4 * size + 10}" height="{top + 4 * size + 58}" '
             f'role="img" aria-label="{title}" font-family="sans-serif">',
             f'<text x="{left + 2 * size}" y="18" text-anchor="middle" font-size="14" '
             f'font-weight="600" fill="#1f2937">{title}</text>']
    for severity in range(1, 5):
        y = top + (4 - severity) * size
        parts.append(f'<text x="{left - 6}" y="{y + size / 2 + 4}" text-anchor="end" '
                     f'font-size="11" fill="#4b5563">{ui_lang.tr(dc.SEVERITY)[severity]}</text>')
        for likelihood in range(1, 5):
            x = left + (likelihood - 1) * size
            colour = LEVEL_COLOURS[ui_lang.tr(dc.MATRIX)[severity][likelihood]]
            parts.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" '
                         f'fill="{colour}" stroke="#fff" stroke-width="2"/>')
            for index, number in enumerate(cells.get((severity, likelihood), [])[:6]):
                cx = x + 14 + (index % 3) * 15
                cy = y + 17 + (index // 3) * 22
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="8" fill="#1e3a8a"/>'
                             f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="10"'
                             f' fill="#fff">{number}</text>')
    for likelihood in range(1, 5):
        x = left + (likelihood - 0.5) * size
        parts.append(f'<text x="{x}" y="{top + 4 * size + 16}" text-anchor="middle" '
                     f'font-size="10" fill="#4b5563">{ui_lang.tr(dc.LIKELIHOOD)[likelihood]}</text>')
    parts.append(f'<text x="{left + 2 * size}" y="{top + 4 * size + 40}" text-anchor="middle" '
                 f'font-size="11" fill="#6b7280">Likelihood →</text>')
    parts.append(f'<text x="14" y="{top + 2 * size}" font-size="11" fill="#6b7280" '
                 f'transform="rotate(-90 14 {top + 2 * size})" text-anchor="middle">'
                 f'Severity →</text></svg>')
    return "".join(parts)


RESULT_STYLE = """<style>
[class*="st-key-dpia_result_"] {border-radius:12px; padding:.9rem 1rem; border:1px solid;}
.st-key-dpia_result_high {background:#fef2f2; border-color:#fecaca;}
.st-key-dpia_result_done {background:#ecfdf5; border-color:#a7f3d0;}
.st-key-dpia_result_info {background:#f8fafc; border-color:#e2e8f0;}
.dpia-result-title {font-size:1.15rem; font-weight:700; margin-bottom:.3rem;}
.st-key-dpia_result_high .dpia-result-title {color:#b91c1c;}
.st-key-dpia_result_done .dpia-result-title {color:#047857;}
</style>"""
RESULT_ICONS = {"high": ":material/report:", "done": ":material/verified:",
                "info": ":material/hourglass_empty:"}


def progress_svg(percent: int, done: int, total: int) -> str:
    """Small completion ring (blue; green when complete)."""
    colour = "#059669" if percent >= 100 else "#1d4ed8"
    radius, width = 44, 11
    length = 2 * 3.14159 * radius
    return (f'<svg width="120" height="120" viewBox="0 0 120 120" role="img" '
            f'aria-label="{percent} per cent complete">'
            f'<circle cx="60" cy="60" r="{radius}" fill="none" stroke="#e5e7eb" '
            f'stroke-width="{width}"/>'
            f'<circle cx="60" cy="60" r="{radius}" fill="none" stroke="{colour}" '
            f'stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{length * percent / 100:.1f} {length:.1f}" '
            f'transform="rotate(-90 60 60)"/>'
            f'<text x="60" y="62" text-anchor="middle" font-size="24" font-weight="700" '
            f'fill="#111827">{percent}%</text>'
            f'<text x="60" y="80" text-anchor="middle" font-size="10" fill="#6b7280">' +
            _('{done} of {total} done').format(done=done, total=total) + '</text></svg>')


def result_at_a_glance(item: dict, risks: list, result: str) -> None:
    """Top of an assessment: the two heat maps and, next to them, what the result means and
    whom to consult."""
    st.markdown(_(RESULT_STYLE), unsafe_allow_html=True)
    advice = ui_lang.tr(dp.result_advice(result, org))
    before, after, verdict = st.columns([1, 1, 1.15], vertical_alignment="center")
    before.markdown(_(matrix_svg(dp.matrix_cells(risks), _("Before the measures"))),
                    unsafe_allow_html=True)
    after.markdown(_(matrix_svg(dp.matrix_cells(risks, after=True), _("After the measures"))),
                   unsafe_allow_html=True)
    if item["status"] != dp.APPROVED:
        done = dp.progress(item, risks, org)
        ring_col, text_col = verdict.columns([1, 1.6], vertical_alignment="center")
        ring_col.markdown(_(progress_svg(done["percent"], done["done"], done["total"])),
                          unsafe_allow_html=True)
        if done["percent"] < 100:
            sections = dict(ui_lang.tr(dc.SECTIONS))
            sections["risks"] = _("4. Risks")
            text_col.markdown(_("**Complete these parts before approval:**  \n") + "  \n".join(
                _("{section} · :red[{count} missing]").format(section=_(sections[key]), count=count)
                for key, count in sorted(done["by_section"].items(),
                                         key=lambda kv: list(sections).index(kv[0]))))
        else:
            text_col.markdown(_(":green[:material/check_circle:] Everything is filled in. "
                              "Approve it in section 7."))
    with verdict.container(key=f"dpia_result_{advice['level']}"):
        st.markdown(f"<div class='dpia-result-title'>{advice['title']}</div>",
                    unsafe_allow_html=True)
        st.markdown(plain(_(advice["text"])))
        st.caption(_(advice["ref"]))
        if advice["appoint"]:
            st.markdown(_(dp.APPOINT_TEXT.format(
                email=f"[{support.SUPPORT_EMAIL}](mailto:{support.SUPPORT_EMAIL})")))
    if risks:
        st.caption("  ·  ".join(f"{n}. {r['title']}" for n, r in enumerate(risks, 1)))


def risks_box(dpia_id: int, risks: list, locked: bool) -> None:
    st.caption(_("Rate each risk before and after the measures. The level comes from a fixed "
               "4 x 4 matrix (likelihood x severity)."))
    with st.container(key=f"dpia_head_{dpia_id}"):
        for column, header in zip(st.columns(WIDTHS), ("Risk", "Before", "After",
                                                       "Measures", "")):
            column.markdown(_(header))
    for number, risk in enumerate(risks, 1):
        with st.container(key=f"dpia_row_{risk['id']}"):
            cols = st.columns(WIDTHS, vertical_alignment="center")
            cols[0].markdown(f"**{number}.** {plain(risk['title'])}")
            if risk["cannot_influence"]:
                cols[0].caption(_("Outside our control"))
            cols[1].markdown(_(level_badge(risk["before"])))
            cols[2].markdown(_(level_badge(risk["after"])))
            count = len(risk["measure_rows"]) + bool(risk["other_measures"])
            weak = len(risk["weak_measures"])
            cols[3].markdown((_('{count} measure(s)').format(count=count) + (_(' :orange[· {weak} not in place]').format(weak=weak)
                                                       if weak else ""))
                             if count else _(":gray[none yet]"))
            if not locked and cols[4].button("", key=wkey(f"dpia_edit_{risk['id']}"),
                                             type="tertiary", icon=":material/edit:",
                                             help=_("Rate and add measures")):
                risk_dialog(dpia_id, risk["id"])
    if locked:
        return
    chosen_keys = {r["risk_key"] for r in risks}
    options = [r.key for r in ui_lang.tr(dc.RISKS) if r.key not in chosen_keys] + ["custom"]
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    pick = left.selectbox(_("Add a risk"), options, key=wkey(f"dpia_addrisk_{dpia_id}"),
                          format_func=lambda k: _(ui_lang.tr(dc.RISK_BY_KEY)[k].title)
                          if k in ui_lang.tr(dc.RISK_BY_KEY) else _("Other risk (describe it)"))
    custom = ""
    if pick == "custom":
        custom = left.text_input(_("Describe the risk"), key=wkey(f"dpia_customrisk_{dpia_id}"))
    if right.button(_("Add"), icon=":material/add:", key=wkey("dpia_addrisk_go")):
        try:
            storage.add_dpia_risk(db, org_id, dpia_id, actor, "" if pick == "custom" else pick,
                                  custom)
            flash(_("Risk added."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def consultation_box(item: dict, result: str, locked: bool) -> None:
    data = item["consultation"]
    duties = ui_lang.tr(dp.consultation(result, org, data))
    if result != dp.RESIDUAL_HIGH:
        st.markdown(_("Not required while the residual risk is not high (FADP art. 23 para. 1). "
                    "You may still send the DPIA voluntarily."))
    elif any(key == "adviser_hint" for key, _law, _text in duties):
        st.info(_("Your organisation has a data protection adviser: consult them first."),
                icon=":material/support_agent:")
    for key, text, ref in duties:
        sent = data.get(f"{key}_sent", "")
        due = dp.answer_due(key, sent, bool(data.get(f"{key}_extended")))
        st.markdown(f"- {plain(text)} :gray[({plain(ref)})]"
                    + (_(' Sent {sent}; answer expected by **{due}**.').format(sent=sent, due=due) if sent else ""))
    if result != dp.RESIDUAL_HIGH or locked:
        return
    with st.form(wkey(f"dpia_consult_{item['id']}"), border=False):
        adviser = st.checkbox(
            _("We consulted our data protection adviser instead of the FDPIC, and the adviser "
            "meets the conditions of FADP art. 10 para. 3"), bool(data.get("adviser_consulted")),
            disabled=not (org.get("adviser_name") or "").strip(),
            help=_("The adviser must be {conditions} (FADP art. 23 para. 4; FADP art. 10 para. 3 let. a "
                 "to d). Enter the adviser in the organisation details first.").format(
                     conditions=_(dp.ADVISER_CONDITIONS)))
        adviser_date = st.date_input(_("Adviser consulted on"), None, format="DD.MM.YYYY")
        left, right = st.columns(2)
        fdpic_sent = left.date_input(_("Sent to the FDPIC on"), None, format="DD.MM.YYYY")
        fdpic_ext = right.checkbox(_("The FDPIC extended its deadline by one month"),
                                   bool(data.get("fdpic_extended")))
        eu_sent = eu_ext = None
        if (org.get("gdpr_applies") or "") == rc.YES:
            eu_sent = left.date_input(_("Sent to the EU authority on"), None, format="DD.MM.YYYY")
            eu_ext = right.checkbox(_("The EU authority extended by six weeks"),
                                    bool(data.get("eu_extended")))
        answer = st.text_area(_("Answer received (summary)"), data.get("fdpic_answer", ""),
                              height=60)
        saved = st.form_submit_button(_("Save"), icon=":material/save:")
    if saved:
        fields = {"adviser_consulted": adviser, "fdpic_extended": fdpic_ext,
                  "fdpic_answer": answer}
        if adviser_date:
            fields["adviser_date"] = adviser_date.isoformat()
        if fdpic_sent:
            fields["fdpic_sent"] = fdpic_sent.isoformat()
        if eu_sent:
            fields["eu_sent"] = eu_sent.isoformat()
        if eu_ext is not None:
            fields["eu_extended"] = eu_ext
        try:
            storage.save_dpia_consultation(db, org_id, item["id"], actor, **fields)
            flash(_("Consultation saved."))
            st.rerun()
        except ValueError as error:
            st.error(_('Not saved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")


def assessments_tab() -> None:
    if not dpias:
        st.info(_("No DPIA yet. Use the Check tab: when a DPIA is needed, it starts here."),
                icon=":material/info:")
        return
    labels = {d["id"]: f"{d['ref']} · {d['title']}" for d in dpias}
    ids = list(labels)
    if st.session_state.get(wkey("dpia_pick")) not in ids:
        st.session_state[wkey("dpia_pick")] = ids[-1]
    dpia_id = st.selectbox(_("Assessment"), ids, format_func=ui_lang.labels(labels), key=wkey("dpia_pick"))
    item = storage.get_dpia(db, org_id, dpia_id)
    risks = storage.dpia_risk_rows(db, org_id, dpia_id)
    state = ui_lang.tr(dp.status(_(item), context["activities"], today))
    locked = item["status"] == dp.APPROVED
    result = item["result"] if locked else dp.residual(risks)
    covered = ", ".join(names.get(i, str(i)) for i in item["activity_ids"])
    st.markdown(_('{value} {get} :gray[version {version} · {plain}]').format(value=STATUS_BADGES[state], get=RESIDUAL_BADGES.get(result, ''), version=item['version'], plain=plain(covered)))
    result_at_a_glance(item, risks, result)
    if locked:
        st.info(_('Approved by {approved_by} on {value} ({lower}). Next review {review_date}. This version is locked.').format(approved_by=item['approved_by'], value=item['approved_at'][:10], lower=dc.RESULT_ACCEPTABLE.get(item['acceptable'], '').lower(), review_date=item['review_date']), icon=":material/lock:")
        changed = ui_lang.tr(dp.changed_activities(item, context["activities"]))
        if changed:
            st.warning(_("Changed in the RoPA since approval: {activities}. Review the DPIA (GDPR art. 35 para. "
                "11).").format(activities=", ".join(a["name"] for a in changed)),
                icon=":material/warning:")
        left, right = st.columns(2)
        if left.button(_("Start a new version"), icon=":material/edit_note:", key=wkey("dpia_newv")):
            storage.new_dpia_version(db, org_id, dpia_id, actor)
            flash(_("New draft version started."))
            st.rerun()
        with right.popover(_("Processing ended"), icon=":material/event_busy:"):
            ended = st.date_input(_("End date"), today, format="DD.MM.YYYY", key=wkey("dpia_end"))
            if st.button(_("Save end date"), key=wkey("dpia_end_go")):
                storage.end_dpia_processing(db, org_id, dpia_id, actor, ended)
                flash(_("End date saved: the DPIA is kept two more years (OPDo art. 14)."))
                st.rerun()
    for text in dp.warnings(risks):
        st.warning(_(text), icon=":material/warning:")
    open_parts = {} if locked else dp.progress(item, risks, org)["by_section"]

    def note(*keys) -> str:
        count = sum(open_parts.get(k, 0) for k in keys)
        return f"· {count} missing" if count else ""

    with card("responsible", ui_lang.tr(dc.SECTIONS)[0][1], note("responsible")):
        text_section(item, "responsible", locked)
    with card("context", ui_lang.tr(dc.SECTIONS)[1][1], note("context")):
        text_section(item, "context", locked)
    with card("processing", ui_lang.tr(dc.SECTIONS)[2][1], note("processing")):
        if not locked and st.button(_("Fill empty fields from the RoPA and Processors"),
                                    icon=":material/sync:", key=wkey("dpia_refill")):
            storage.refresh_dpia_prefill(db, org_id, dpia_id, actor)
            flash(_("Empty fields filled."))
            st.rerun()
        text_section(item, "processing", locked)
    with card("risks", _("4 to 6. Risks, measures and residual risks"),
              f"· {len(risks)} risk(s) " + note("risks", "measures", "residual"),
              expanded=True):
        risks_box(dpia_id, risks, locked)
        text_section(item, "residual", locked)
    with card("result", ui_lang.tr(dc.SECTIONS)[6][1], expanded=not locked):
        st.markdown(_('Computed by the rules: {get}').format(get=RESIDUAL_BADGES.get(result, '')))
        st.caption(_("High when at least one risk stays high or very high after the measures "
                   "(FADP art. 23 para. 1)."))
        if not locked:
            with st.form(wkey(f"dpia_approve_{dpia_id}_{item['version']}"), border=False):
                acceptable = st.radio(_("Is the remaining risk acceptable?"),
                                      list(dc.RESULT_ACCEPTABLE), horizontal=True, index=None,
                                      format_func=ui_lang.labels(dc.RESULT_ACCEPTABLE))
                reason = st.text_area(_("Reason for your decision"), height=70)
                review = st.date_input(_("Next review"), None, format="DD.MM.YYYY",
                                       help=_("Empty: in 12 months."))
                approved = st.form_submit_button(_('Approve as {who}').format(who=accounts.who(db, actor)),
                                                 type="primary", icon=":material/how_to_reg:")
            if approved:
                try:
                    storage.approve_dpia(db, org_id, dpia_id, actor, acceptable, reason,
                                         review.isoformat() if review else "")
                    flash(_("DPIA approved and locked."))
                    st.rerun()
                except ValueError as error:
                    st.error(_('Not approved: {error}').format(error=ui_lang.err(error)), icon=":material/error:")
    with card("consultation", ui_lang.tr(dc.SECTIONS)[7][1], note("consultation")):
        consultation_box(item, result, locked)
    versions = storage.list_dpia_versions(db, org_id, dpia_id)
    if versions:
        with card("versions", _("Approved versions"), f"· {len(versions)}"):
            for v in versions:
                st.markdown(_('Version {version}: approved by {plain} on {value}, residual risk {lower}').format(version=v['version'], plain=plain(v['approved_by']), value=v['approved_at'][:10], lower=_(dp.RESIDUAL_LABELS.get(v['snapshot'].get('result'), '-')).lower()))
    st.download_button(_("Download this DPIA (Markdown)"), dpia_export.to_markdown(
        item, risks, org, context["activities"], storage.document_language(org)).encode("utf-8"),
        file_name=f"{item['ref']}_v{item['version']}.md", mime="text/markdown",
        icon=":material/download:", key=wkey("dpia_dl"),
        on_click=ui.log_export, args=(f"DPIA {item['ref']}",))
    allowed, why = dp.can_delete(item, today)
    if not allowed:
        st.caption(_(why))
    elif st.button(_("Delete this draft"), icon=":material/delete:", type="tertiary",
                   key=wkey("dpia_del")):
        storage.delete_dpia(db, org_id, dpia_id, actor)
        st.session_state.pop(wkey("dpia_pick"), None)
        flash(_("DPIA deleted."))
        st.rerun()


OVERVIEW_STYLE = """<style>
[class*="st-key-dpia_tile_"] {border-radius:12px; padding:.7rem .9rem .4rem; border:1px solid;
    min-height:7.6rem;}
[class*="st-key-dpia_tile_done"] {background:#ecfdf5; border-color:#a7f3d0;}
[class*="st-key-dpia_tile_partly"] {background:#fffbeb; border-color:#fde68a;}
[class*="st-key-dpia_tile_open"] {background:#fef2f2; border-color:#fecaca;}
[class*="st-key-dpia_tile_"] [data-testid="stVerticalBlock"] {gap:.15rem;}
[class*="st-key-dpia_tile_"] [data-testid="stButton"] button {min-height:0; padding:0;}
.dpia-tile-title {font-weight:600; color:#1f2937; font-size:.92rem;}
.dpia-tile-count {font-size:2rem; font-weight:600; line-height:1.1; color:#111827;}
[class*="st-key-dpia_tile_done"] .dpia-tile-count {color:#047857;}
[class*="st-key-dpia_tile_partly"] .dpia-tile-count {color:#b45309;}
[class*="st-key-dpia_tile_open"] .dpia-tile-count {color:#b91c1c;}
.st-key-dpia_ring_box {text-align:center;}
[class*="st-key-dpia_next_"] {border-bottom:1px solid #eef2f7; padding:.25rem 0;}
</style>"""


def ring_svg(percent: int, done: int, total: int) -> str:
    """Score ring: share of activities in order (green from 80 %, orange from 50 %)."""
    colour = "#059669" if percent >= 80 else "#d97706" if percent >= 50 else "#dc2626"
    radius, width = 62, 14
    length = 2 * 3.14159 * radius
    return (f'<svg width="170" height="170" viewBox="0 0 170 170" role="img" '
            f'aria-label="{percent} per cent of activities in order">'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="#e5e7eb" '
            f'stroke-width="{width}"/>'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="{colour}" '
            f'stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{length * percent / 100:.1f} {length:.1f}" '
            f'transform="rotate(-90 85 85)"/>'
            f'<text x="85" y="88" text-anchor="middle" font-size="34" font-weight="700" '
            f'fill="#111827">{percent}%</text>'
            f'<text x="85" y="112" text-anchor="middle" font-size="12" fill="#6b7280">' +
            _('{done} of {total} in order').format(done=done, total=total) + '</text></svg>')


def overview_line(row, state, sentence, action, target, prefix: str) -> None:
    activity = row["activity"]
    with st.container(key=f"dpia_row_{prefix}_{activity['id']}"):
        cols = st.columns(OVERVIEW_WIDTHS, vertical_alignment="center")
        cols[0].markdown(f"**{plain(activity['name'])}**")
        cols[0].caption(activity["ref"] + (_(" · draft in the RoPA")
                                           if activity.get("status") == "draft" else ""))
        cols[1].markdown(_(STATE_BADGES[state]))
        cols[2].markdown(plain(_(sentence)))
        go_button(cols[3], row, action, target, f"{prefix}_{activity['id']}",
                  state in dp.STEP_ORDER)


def go_button(column, row, action, target, suffix: str, primary: bool) -> None:
    if column.button(_(action), key=wkey(f"dpia_go_{suffix}"),
                     type="primary" if primary else "tertiary"):
        if target == "dpia":
            go_to(TAB_ASSESS, dpia_pick=row["dpia"]["id"])
        go_to(TAB_CHECK, dpia_chk_acts=[row["activity"]["id"]])


def overview_tab() -> None:
    """Where the organisation stands: score ring, next steps, serious gaps, coloured tiles,
    then every activity in plain words with one button to the next step."""
    if not overview:
        st.info(_("No processing activity in the RoPA yet. Add your activities there first, "
                "or describe a planned processing in the Check tab."), icon=":material/info:")
        return
    lines = []
    for row in overview:
        gaps = 0
        if row["dpia"] and row["status"] == dp.DRAFT:
            gaps = len(dp.missing(row["dpia"], storage.dpia_risk_rows(
                db, org_id, row["dpia"]["id"]), org))
        lines.append((row, *dp.explain(row, gaps)))
    states = [line[1] for line in lines]
    st.markdown(_(OVERVIEW_STYLE), unsafe_allow_html=True)
    left, right = st.columns([1, 2], gap="large")
    with left.container(key="dpia_ring_box"):
        done = sum(s in (dp.DONE_STATE, dp.NO_DPIA) for s in states)
        st.markdown(_(ring_svg(dp.score(states), done, len(states))), unsafe_allow_html=True)
        st.caption(_("Activities checked with no DPIA needed, or with an approved DPIA."))
    with right.container(key="dpia_next_box"):
        st.markdown(_("**Your next steps**"))
        steps = ui_lang.tr(dp.next_steps(lines))
        if not steps:
            st.markdown(_(":green[:material/check_circle:] Nothing open. Check again when an "
                        "activity changes or a review date comes."))
        for number, (row, state, sentence, action, target) in enumerate(steps, 1):
            with st.container(key=f"dpia_next_{row['activity']['id']}"):
                text_col, button_col = st.columns([6, 1.3], vertical_alignment="center")
                text_col.markdown(f"**{number}. {plain(row['activity']['name'])}** "
                                  f"{STATE_BADGES[state]}  \n:gray[{plain(sentence)}]")
                go_button(button_col, row, action, target, f"next_{row['activity']['id']}",
                          True)
    gap = ui_lang.tr(dp.serious_gap(lines))
    if gap:
        st.error(_(gap), icon=":material/error:")
    st.markdown(_("**Where your activities stand** :gray[· click a box to see its activities]"))
    picked = st.session_state.get(wkey("dpia_tile"))
    for column, tile in zip(st.columns(4), dp.tiles(states)):
        with column.container(key=f"dpia_tile_{tile['state']}_{tile['key']}"):
            st.markdown(f"<div class='dpia-tile-title'>{tile['title']}</div>"
                        f"<div class='dpia-tile-count'>{tile['count']}</div>",
                        unsafe_allow_html=True)
            if st.button(_("Hide") if picked == tile["key"] else _("Show"),
                         key=wkey(f"dpia_tile_go_{tile['key']}"), type="tertiary",
                         disabled=not tile["count"],
                         icon=":material/expand_less:" if picked == tile["key"]
                         else ":material/expand_more:"):
                st.session_state[wkey("dpia_tile")] = None if picked == tile["key"] \
                    else tile["key"]
                st.rerun()
    members = next((t["members"] for t in dp.tiles(states) if t["key"] == picked), None)
    shown = [line for line in lines if members is None or line[1] in members]
    with card("ov_list", "All activities" if members is None else
              next(t["title"] for t in dp.tiles(states) if t["key"] == picked),
              f"· {len(shown)}", expanded=members is not None):
        with st.container(key="dpia_head_overview"):
            for column, header in zip(st.columns(OVERVIEW_WIDTHS), (
                    N_("Activity"), N_("Status"), N_("Where it stands"), "")):
                column.markdown(_(header))
        for line in shown:
            overview_line(*line, prefix="ov")


with st.container(border=True, key="reg_box"):
    st.markdown(_('<div class="casebar">DPIA</div>'), unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    today = date.today()
    message = st.session_state.pop("dpia_flash", None)
    if message:
        st.toast(_(message), icon=":material/check_circle:")

    context = storage.dpia_context(db, org_id)
    activities = [a for a in context["activities"] if a.get("status") != "retired"]
    names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    dpias = storage.list_dpias(db, org_id)
    overview = storage.dpia_overview(db, org_id, today)

    st.markdown(_('Data controller: **{plain}**').format(plain=plain(org['name'])))
    st.markdown(_("A data protection impact assessment (DPIA) is needed before a processing that "
                "is likely to carry a high risk for the people concerned. Check each activity "
                "first; if a DPIA is needed, describe the processing, rate the risks, link the "
                "measures and decide whether what remains is acceptable (FADP art. 22 and 23)."))
    st.markdown(_(ROW_STYLE), unsafe_allow_html=True)

    goto = st.session_state.pop("dpia_goto", None)
    if goto:  # a button asked for another tab (and maybe a preselection there)
        st.session_state[wkey("dpia_tab")] = goto[0]
        for name, value in goto[1].items():
            st.session_state[wkey(name)] = value
    tab_overview, tab_check, tab_assess, tab_faq = st.tabs(
        [TAB_OVERVIEW, TAB_CHECK, TAB_ASSESS, TAB_FAQ], key=wkey("dpia_tab"), on_change="rerun")

    with tab_overview:
        overview_tab()
    with tab_check:
        check_tab()
    with tab_assess:
        assessments_tab()
    with tab_faq:
        st.markdown(_("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case."))
        for question, answer, source in ui_lang.tr(dc.FAQ):
            with st.expander(_(question)):
                st.markdown(_(answer))
                st.caption(_('Source: {source}').format(source=source))
