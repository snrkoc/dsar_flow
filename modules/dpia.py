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

db = storage.connect()

RESULT_BADGES = {dp.REQUIRED: ":red-badge[Required]", dp.RECOMMENDED: ":orange-badge[Recommended]",
                 dp.TO_REVIEW: ":orange-badge[Ask your DPO]",
                 dp.NOT_NEEDED: ":green-badge[Not needed]"}
STATUS_BADGES = {dp.DRAFT: ":orange-badge[Draft]", dp.APPROVED: ":green-badge[Approved]",
                 dp.REVIEW_DUE: ":red-badge[Review due]"}
LEVEL_BADGES = {dc.LOW: ":green-badge[Low]", dc.MEDIUM: ":orange-badge[Medium]",
                dc.HIGH: ":red-badge[High]", dc.VERY_HIGH: ":red-badge[Very high]"}
RESIDUAL_BADGES = {dp.RESIDUAL_HIGH: ":red-badge[Residual risk high]",
                   dp.RESIDUAL_REDUCED: ":green-badge[Residual risk reduced]",
                   dp.INCOMPLETE: ":gray-badge[Residual risk not assessed yet]"}
WIDTHS = [4.2, 1.2, 1.2, 2.2, 0.45]  # risk, before, after, measures, pencil
ROW_STYLE = """<style>
[class*="st-key-dpia_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-dpia_row"] [data-testid="stButton"] button {min-height:0; padding:0;}
[class*="st-key-dpia_head"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-dpia_head"] p {font-weight:600; color:#475569; font-size:.88rem;}
</style>"""
NOT_RATED = "Not rated"
TAB_OVERVIEW, TAB_CHECK, TAB_ASSESS, TAB_FAQ = (
    ":material/dashboard: Overview", ":material/rule: Check: is a DPIA needed?",
    ":material/assignment: Assessments", ":material/quiz: Questions and answers")
STATE_BADGES = {dp.NOT_CHECKED: ":gray-badge[Not checked yet]",
                dp.NO_DPIA: ":green-badge[No DPIA needed]",
                dp.TO_START: ":orange-badge[DPIA to start]",
                dp.IN_PROGRESS: ":orange-badge[DPIA in progress]",
                dp.DONE_STATE: ":green-badge[DPIA approved]",
                dp.REVIEW_STATE: ":red-badge[Review needed]"}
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
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_dpia_{key}")


def level_badge(level: str) -> str:
    return LEVEL_BADGES.get(level, ":gray-badge[Not rated]")


def rating(label: str, scale: dict, value, key: str, help_text: str = None):
    return st.select_slider(label, [0, *scale], value=value or 0, key=key, help=help_text,
                            format_func=lambda v: scale.get(v, NOT_RATED))


@st.dialog("Risk", width="large")
def risk_dialog(dpia_id: int, risk_id: int) -> None:
    """Rate one risk before and after the measures and link the measures (sections 4 to 6)."""
    local = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    risk = next(r for r in storage.dpia_risk_rows(local, org_id, dpia_id) if r["id"] == risk_id)
    catalogue = dc.RISK_BY_KEY.get(risk["risk_key"])
    rows = storage.security_rows(local, org_id)
    labels = {r["key"]: f"{r['key']} · {r['question']} ({r['status_label']})" for r in rows}
    st.markdown(f"**{plain(risk['title'])}**")
    if catalogue:
        st.caption(f"Example: {catalogue.example}")
    suggested = [k for k in (catalogue.measures if catalogue else ()) if k in labels]
    with st.form(f"dpia_risk_form_{risk_id}", border=False):
        title = st.text_input("Risk", risk["title"])
        st.markdown("**4. Before the measures**")
        left, right = st.columns(2)
        with left:
            likelihood = rating("Likelihood", dc.LIKELIHOOD, risk["likelihood"],
                                f"dpia_l_{risk_id}")
        with right:
            severity = rating("Severity for the people concerned", dc.SEVERITY,
                              risk["severity"], f"dpia_s_{risk_id}", dc.SEVERITY_HELP)
        st.markdown("**5. Measures**")
        measures = st.multiselect(
            "Security measures that reduce this risk", list(labels),
            default=[k for k in risk["measures"] if k in labels], format_func=labels.get,
            help="Suggested for this risk: " + (", ".join(suggested) or "none") + ". A measure "
                 "counts fully only when Security shows it as In place.")
        other = st.text_area("Other measures (legal, organisational)", risk["other_measures"],
                             height=70, placeholder="e.g. data processing agreement with "
                             "standard contractual clauses; staff instruction")
        st.markdown("**6. After the measures**")
        left, right = st.columns(2)
        with left:
            res_likelihood = rating("Likelihood after", dc.LIKELIHOOD, risk["res_likelihood"],
                                    f"dpia_rl_{risk_id}")
        with right:
            res_severity = rating("Severity after", dc.SEVERITY, risk["res_severity"],
                                  f"dpia_rs_{risk_id}", dc.SEVERITY_HELP)
        cannot = st.checkbox("We cannot influence this risk (e.g. access by a foreign "
                             "authority)", bool(risk["cannot_influence"]))
        note = st.text_area("Note (optional)", risk["note"], height=60)
        saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if saved:
        try:
            storage.update_dpia_risk(local, org_id, dpia_id, risk_id, actor, title=title,
                                     likelihood=likelihood, severity=severity,
                                     measures=measures, other_measures=other,
                                     res_likelihood=res_likelihood, res_severity=res_severity,
                                     cannot_influence=cannot, note=note)
            flash("Risk saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")
    with st.expander("Plan a new security measure for this risk"):
        with st.form(f"dpia_plan_{risk_id}", border=False):
            text = st.text_input("Measure", placeholder="e.g. encrypt the beneficiary folder")
            left, mid, right = st.columns(3)
            area = left.selectbox("Area", list(sc.AREAS), format_func=sc.AREAS.get)
            owner = mid.text_input("Who is responsible?")
            due = right.date_input("Due", None, format="DD.MM.YYYY")
            planned = st.form_submit_button("Add to Security as planned", icon=":material/add:")
        if planned:
            try:
                key = storage.plan_security_measure(local, org_id, dpia_id, risk_id, actor, text,
                                                    area, owner, due.isoformat() if due else "")
                flash(f"{key} added to Security (answer No, planned) and linked to the risk.")
                st.rerun()
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")
    if st.button("Remove this risk", icon=":material/delete:", type="tertiary",
                 key=f"dpia_risk_del_{risk_id}"):
        storage.delete_dpia_risk(local, org_id, dpia_id, risk_id, actor)
        flash("Risk removed.")
        st.rerun()


def text_section(item: dict, section: str, locked: bool) -> None:
    """The text fields of one section (and the principles in section 3), saved together."""
    values = item["sections"].get(section, {})
    with st.form(wkey(f"dpia_sec_{item['id']}_{section}_{item['version']}"), border=False):
        new = {}
        for key, label, required in dc.FIELDS[section]:
            new[key] = st.text_area(label + (" *" if required else ""), values.get(key, ""),
                                    height=68, disabled=locked,
                                    key=wkey(f"dpia_f_{item['id']}_{section}_{key}"))
        principles = {}
        if section == "processing":
            st.markdown("**Data protection principles**")
            current = item["sections"].get("principles", {})
            for key, text, ref in dc.PRINCIPLES:
                principles[key] = st.segmented_control(
                    f"{text} ({ref})", list(dc.PRINCIPLE_ANSWERS),
                    format_func=dc.PRINCIPLE_ANSWERS.get, default=current.get(key) or None,
                    key=wkey(f"dpia_pr_{item['id']}_{key}_{item['version']}"), disabled=locked)
        saved = st.form_submit_button("Save", icon=":material/save:", disabled=locked)
    if saved:
        try:
            storage.save_dpia_sections(db, org_id, item["id"], actor, section, new)
            if section == "processing":
                storage.save_dpia_sections(db, org_id, item["id"], actor, "principles",
                                           {k: v or "" for k, v in principles.items()})
            flash("Section saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


def check_tab() -> None:
    st.markdown("Three steps from the FDPIC fact sheet: factors that always mean a high risk, "
                "notable factors, and an overall view. Answers are suggested from your RoPA, "
                "processors and setup wizard; check and change them.")
    with st.expander("A planned processing that is not in the RoPA yet"):
        with st.form(wkey("dpia_planned"), border=False, clear_on_submit=True):
            left, right = st.columns(2)
            p_name = left.text_input("Name", placeholder="e.g. Video cameras at the entrance")
            p_purpose = right.text_input("Purpose", placeholder="e.g. protect the building")
            created = st.form_submit_button("Add as draft RoPA activity", icon=":material/add:")
        if created:
            try:
                new_id = storage.add_planned_activity(db, org_id, actor, p_name, p_purpose)
                flash("Draft activity added to the RoPA. Complete it there later.")
                go_to(TAB_CHECK, dpia_chk_acts=[new_id])
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")
    chosen = st.multiselect("Activities to check (several only if they are similar, FADP "
                            "art. 22 para. 1)", list(names), format_func=names.get,
                            key=wkey("dpia_chk_acts"),
                            placeholder="Choose one or more RoPA activities")
    if not chosen:
        return
    picked = [a for a in activities if a["id"] in chosen]
    suggested = dp.prefill(picked, context["processors"], context)
    asked = dp.questions(context["gdpr"])
    tag = "-".join(str(i) for i in sorted(chosen))
    answers = {}

    def ask(question) -> None:
        default, source = suggested.get(question.key, (None, ""))
        answers[question.key] = st.segmented_control(
            question.text, list(dc.ANSWERS), format_func=dc.ANSWERS.get, default=default,
            key=wkey(f"dpia_q_{question.key}_{tag}"), help=f"{question.help} ({question.ref})")
        if source:
            st.caption(f"Suggested from: {source}")

    st.markdown("**Step 1. Factors that always mean a high risk**")
    for question in asked["absolute"]:
        ask(question)
    st.markdown("**Step 2. Notable risk factors**")
    for question in asked["notable"]:
        ask(question)
    st.markdown("**Step 3. Overall view**")
    for hint in dp.hints(picked, context["needs"]):
        st.caption(hint)
    ask(dc.OVERALL)
    if dp.evaluate(answers, context["gdpr"]).result == dp.REQUIRED:
        st.markdown("**Exemptions** :gray[(private organisations only)]")
        for question in asked["exemptions"]:
            ask(question)
    result = dp.evaluate(answers, context["gdpr"])
    with st.container(border=True, key="dpia_result_box"):
        st.markdown(f"**Result:** {RESULT_BADGES[result.result]}")
        for text, ref in result.reasons:
            st.markdown(f"- {plain(text)} :gray[({plain(ref)})]")
        if result.gdpr_note:
            st.caption(result.gdpr_note)
    with st.form(wkey(f"dpia_decide_{tag}"), border=False):
        decision = st.radio("Your decision", [dp.DO, dp.DONT], horizontal=True,
                            index=1 if result.result == dp.NOT_NEEDED else 0,
                            format_func={dp.DO: "We do a DPIA",
                                         dp.DONT: "We do not do a DPIA"}.get)
        reason = st.text_input("Reason (required if you do not do a recommended DPIA)")
        confirmed = st.form_submit_button(f"Confirm as {accounts.who(db, actor)}", type="primary",
                                          icon=":material/how_to_reg:")
    if confirmed:
        try:
            check_id = storage.save_dpia_check(db, org_id, actor, chosen, answers, decision,
                                               reason)
            if decision == dp.DO:
                title = "DPIA: " + ", ".join(a["name"] for a in picked)
                dpia_id = storage.start_dpia(db, org_id, actor, title[:dp.MAX_TEXT], chosen,
                                             check_id)
                flash("Check confirmed. The DPIA is started: fill in the sections below.")
                go_to(TAB_ASSESS, dpia_pick=dpia_id)
            flash("Check confirmed and kept as evidence.")
            go_to(TAB_OVERVIEW)
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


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
                     f'font-size="11" fill="#4b5563">{dc.SEVERITY[severity]}</text>')
        for likelihood in range(1, 5):
            x = left + (likelihood - 1) * size
            colour = LEVEL_COLOURS[dc.MATRIX[severity][likelihood]]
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
                     f'font-size="10" fill="#4b5563">{dc.LIKELIHOOD[likelihood]}</text>')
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
            f'<text x="60" y="80" text-anchor="middle" font-size="10" fill="#6b7280">'
            f'{done} of {total} done</text></svg>')


def result_at_a_glance(item: dict, risks: list, result: str) -> None:
    """Top of an assessment: the two heat maps and, next to them, what the result means and
    whom to consult."""
    st.markdown(RESULT_STYLE, unsafe_allow_html=True)
    advice = dp.result_advice(result, org)
    before, after, verdict = st.columns([1, 1, 1.15], vertical_alignment="center")
    before.markdown(matrix_svg(dp.matrix_cells(risks), "Before the measures"),
                    unsafe_allow_html=True)
    after.markdown(matrix_svg(dp.matrix_cells(risks, after=True), "After the measures"),
                   unsafe_allow_html=True)
    if item["status"] != dp.APPROVED:
        done = dp.progress(item, risks, org)
        ring_col, text_col = verdict.columns([1, 1.6], vertical_alignment="center")
        ring_col.markdown(progress_svg(done["percent"], done["done"], done["total"]),
                          unsafe_allow_html=True)
        if done["percent"] < 100:
            sections = dict(dc.SECTIONS)
            sections["risks"] = "4. Risks"
            text_col.markdown("**Complete these parts before approval:**  \n" + "  \n".join(
                f"{sections[key]} · :red[{count} missing]"
                for key, count in sorted(done["by_section"].items(),
                                         key=lambda kv: list(sections).index(kv[0]))))
        else:
            text_col.markdown(":green[:material/check_circle:] Everything is filled in. "
                              "Approve it in section 7.")
    with verdict.container(key=f"dpia_result_{advice['level']}"):
        st.markdown(f"<div class='dpia-result-title'>{advice['title']}</div>",
                    unsafe_allow_html=True)
        st.markdown(plain(advice["text"]))
        st.caption(advice["ref"])
        if advice["appoint"]:
            st.markdown(dp.APPOINT_TEXT.format(
                email=f"[{support.SUPPORT_EMAIL}](mailto:{support.SUPPORT_EMAIL})"))
    if risks:
        st.caption("  ·  ".join(f"{n}. {r['title']}" for n, r in enumerate(risks, 1)))


def risks_box(dpia_id: int, risks: list, locked: bool) -> None:
    st.caption("Rate each risk before and after the measures. The level comes from a fixed "
               "4 x 4 matrix (likelihood x severity).")
    with st.container(key=f"dpia_head_{dpia_id}"):
        for column, header in zip(st.columns(WIDTHS), ("Risk", "Before", "After",
                                                       "Measures", "")):
            column.markdown(header)
    for number, risk in enumerate(risks, 1):
        with st.container(key=f"dpia_row_{risk['id']}"):
            cols = st.columns(WIDTHS, vertical_alignment="center")
            cols[0].markdown(f"**{number}.** {plain(risk['title'])}")
            if risk["cannot_influence"]:
                cols[0].caption("Outside our control")
            cols[1].markdown(level_badge(risk["before"]))
            cols[2].markdown(level_badge(risk["after"]))
            count = len(risk["measure_rows"]) + bool(risk["other_measures"])
            weak = len(risk["weak_measures"])
            cols[3].markdown((f"{count} measure(s)" + (f" :orange[· {weak} not in place]"
                                                       if weak else ""))
                             if count else ":gray[none yet]")
            if not locked and cols[4].button("", key=wkey(f"dpia_edit_{risk['id']}"),
                                             type="tertiary", icon=":material/edit:",
                                             help="Rate and add measures"):
                risk_dialog(dpia_id, risk["id"])
    if locked:
        return
    chosen_keys = {r["risk_key"] for r in risks}
    options = [r.key for r in dc.RISKS if r.key not in chosen_keys] + ["custom"]
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    pick = left.selectbox("Add a risk", options, key=wkey(f"dpia_addrisk_{dpia_id}"),
                          format_func=lambda k: dc.RISK_BY_KEY[k].title
                          if k in dc.RISK_BY_KEY else "Other risk (describe it)")
    custom = ""
    if pick == "custom":
        custom = left.text_input("Describe the risk", key=wkey(f"dpia_customrisk_{dpia_id}"))
    if right.button("Add", icon=":material/add:", key=wkey("dpia_addrisk_go")):
        try:
            storage.add_dpia_risk(db, org_id, dpia_id, actor, "" if pick == "custom" else pick,
                                  custom)
            flash("Risk added.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


def consultation_box(item: dict, result: str, locked: bool) -> None:
    data = item["consultation"]
    duties = dp.consultation(result, org, data)
    if result != dp.RESIDUAL_HIGH:
        st.markdown("Not required while the residual risk is not high (FADP art. 23 para. 1). "
                    "You may still send the DPIA voluntarily.")
    elif any(key == "adviser_hint" for key, _, _ in duties):
        st.info("Your organisation has a data protection adviser: consult them first.",
                icon=":material/support_agent:")
    for key, text, ref in duties:
        sent = data.get(f"{key}_sent", "")
        due = dp.answer_due(key, sent, bool(data.get(f"{key}_extended")))
        st.markdown(f"- {plain(text)} :gray[({plain(ref)})]"
                    + (f" Sent {sent}; answer expected by **{due}**." if sent else ""))
    if result != dp.RESIDUAL_HIGH or locked:
        return
    with st.form(wkey(f"dpia_consult_{item['id']}"), border=False):
        adviser = st.checkbox(
            "We consulted our data protection adviser instead of the FDPIC, and the adviser "
            "meets the conditions of FADP art. 10 para. 3", bool(data.get("adviser_consulted")),
            disabled=not (org.get("adviser_name") or "").strip(),
            help="The adviser must be " + dp.ADVISER_CONDITIONS + " (FADP art. 23 para. 4; "
                 "art. 10 para. 3 let. a to d). Enter the adviser in the organisation details "
                 "first.")
        adviser_date = st.date_input("Adviser consulted on", None, format="DD.MM.YYYY")
        left, right = st.columns(2)
        fdpic_sent = left.date_input("Sent to the FDPIC on", None, format="DD.MM.YYYY")
        fdpic_ext = right.checkbox("The FDPIC extended its deadline by one month",
                                   bool(data.get("fdpic_extended")))
        eu_sent = eu_ext = None
        if (org.get("gdpr_applies") or "") == rc.YES:
            eu_sent = left.date_input("Sent to the EU authority on", None, format="DD.MM.YYYY")
            eu_ext = right.checkbox("The EU authority extended by six weeks",
                                    bool(data.get("eu_extended")))
        answer = st.text_area("Answer received (summary)", data.get("fdpic_answer", ""),
                              height=60)
        saved = st.form_submit_button("Save", icon=":material/save:")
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
            flash("Consultation saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


def assessments_tab() -> None:
    if not dpias:
        st.info("No DPIA yet. Use the Check tab: when a DPIA is needed, it starts here.",
                icon=":material/info:")
        return
    labels = {d["id"]: f"{d['ref']} · {d['title']}" for d in dpias}
    ids = list(labels)
    if st.session_state.get(wkey("dpia_pick")) not in ids:
        st.session_state[wkey("dpia_pick")] = ids[-1]
    dpia_id = st.selectbox("Assessment", ids, format_func=labels.get, key=wkey("dpia_pick"))
    item = storage.get_dpia(db, org_id, dpia_id)
    risks = storage.dpia_risk_rows(db, org_id, dpia_id)
    state = dp.status(item, context["activities"], today)
    locked = item["status"] == dp.APPROVED
    result = item["result"] if locked else dp.residual(risks)
    covered = ", ".join(names.get(i, str(i)) for i in item["activity_ids"])
    st.markdown(f"{STATUS_BADGES[state]} {RESIDUAL_BADGES.get(result, '')} "
                f":gray[version {item['version']} · {plain(covered)}]")
    result_at_a_glance(item, risks, result)
    if locked:
        st.info(f"Approved by {item['approved_by']} on {item['approved_at'][:10]} "
                f"({dc.RESULT_ACCEPTABLE.get(item['acceptable'], '').lower()}). Next review "
                f"{item['review_date']}. This version is locked.", icon=":material/lock:")
        changed = dp.changed_activities(item, context["activities"])
        if changed:
            st.warning("Changed in the RoPA since approval: " + ", ".join(
                a["name"] for a in changed) + ". Review the DPIA (GDPR art. 35 para. 11).",
                icon=":material/warning:")
        left, right = st.columns(2)
        if left.button("Start a new version", icon=":material/edit_note:", key=wkey("dpia_newv")):
            storage.new_dpia_version(db, org_id, dpia_id, actor)
            flash("New draft version started.")
            st.rerun()
        with right.popover("Processing ended", icon=":material/event_busy:"):
            ended = st.date_input("End date", today, format="DD.MM.YYYY", key=wkey("dpia_end"))
            if st.button("Save end date", key=wkey("dpia_end_go")):
                storage.end_dpia_processing(db, org_id, dpia_id, actor, ended)
                flash("End date saved: the DPIA is kept two more years (OPDo art. 14).")
                st.rerun()
    for text in dp.warnings(risks):
        st.warning(text, icon=":material/warning:")
    open_parts = {} if locked else dp.progress(item, risks, org)["by_section"]

    def note(*keys) -> str:
        count = sum(open_parts.get(k, 0) for k in keys)
        return f"· {count} missing" if count else ""

    with card("responsible", dc.SECTIONS[0][1], note("responsible")):
        text_section(item, "responsible", locked)
    with card("context", dc.SECTIONS[1][1], note("context")):
        text_section(item, "context", locked)
    with card("processing", dc.SECTIONS[2][1], note("processing")):
        if not locked and st.button("Fill empty fields from the RoPA and Processors",
                                    icon=":material/sync:", key=wkey("dpia_refill")):
            storage.refresh_dpia_prefill(db, org_id, dpia_id, actor)
            flash("Empty fields filled.")
            st.rerun()
        text_section(item, "processing", locked)
    with card("risks", "4 to 6. Risks, measures and residual risks",
              f"· {len(risks)} risk(s) " + note("risks", "measures", "residual"),
              expanded=True):
        risks_box(dpia_id, risks, locked)
        text_section(item, "residual", locked)
    with card("result", dc.SECTIONS[6][1], expanded=not locked):
        st.markdown(f"Computed by the rules: {RESIDUAL_BADGES.get(result, '')}")
        st.caption("High when at least one risk stays high or very high after the measures "
                   "(FADP art. 23 para. 1).")
        if not locked:
            with st.form(wkey(f"dpia_approve_{dpia_id}_{item['version']}"), border=False):
                acceptable = st.radio("Is the remaining risk acceptable?",
                                      list(dc.RESULT_ACCEPTABLE), horizontal=True, index=None,
                                      format_func=dc.RESULT_ACCEPTABLE.get)
                reason = st.text_area("Reason for your decision", height=70)
                review = st.date_input("Next review", None, format="DD.MM.YYYY",
                                       help="Empty: in 12 months.")
                approved = st.form_submit_button(f"Approve as {accounts.who(db, actor)}",
                                                 type="primary", icon=":material/how_to_reg:")
            if approved:
                try:
                    storage.approve_dpia(db, org_id, dpia_id, actor, acceptable, reason,
                                         review.isoformat() if review else "")
                    flash("DPIA approved and locked.")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not approved: {error}", icon=":material/error:")
    with card("consultation", dc.SECTIONS[7][1], note("consultation")):
        consultation_box(item, result, locked)
    versions = storage.list_dpia_versions(db, org_id, dpia_id)
    if versions:
        with card("versions", "Approved versions", f"· {len(versions)}"):
            for v in versions:
                st.markdown(f"Version {v['version']}: approved by {plain(v['approved_by'])} on "
                            f"{v['approved_at'][:10]}, residual risk "
                            f"{dp.RESIDUAL_LABELS.get(v['snapshot'].get('result'), '-').lower()}")
    st.download_button("Download this DPIA (Markdown)", dpia_export.to_markdown(
        item, risks, org, context["activities"]).encode("utf-8"),
        file_name=f"{item['ref']}_v{item['version']}.md", mime="text/markdown",
        icon=":material/download:", key=wkey("dpia_dl"),
        on_click=ui.log_export, args=(f"DPIA {item['ref']}",))
    allowed, why = dp.can_delete(item, today)
    if not allowed:
        st.caption(why)
    elif st.button("Delete this draft", icon=":material/delete:", type="tertiary",
                   key=wkey("dpia_del")):
        storage.delete_dpia(db, org_id, dpia_id, actor)
        st.session_state.pop(wkey("dpia_pick"), None)
        flash("DPIA deleted.")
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
            f'<text x="85" y="112" text-anchor="middle" font-size="12" fill="#6b7280">'
            f'{done} of {total} in order</text></svg>')


def overview_line(row, state, sentence, action, target, prefix: str) -> None:
    activity = row["activity"]
    with st.container(key=f"dpia_row_{prefix}_{activity['id']}"):
        cols = st.columns(OVERVIEW_WIDTHS, vertical_alignment="center")
        cols[0].markdown(f"**{plain(activity['name'])}**")
        cols[0].caption(activity["ref"] + (" · draft in the RoPA"
                                           if activity.get("status") == "draft" else ""))
        cols[1].markdown(STATE_BADGES[state])
        cols[2].markdown(plain(sentence))
        go_button(cols[3], row, action, target, f"{prefix}_{activity['id']}",
                  state in dp.STEP_ORDER)


def go_button(column, row, action, target, suffix: str, primary: bool) -> None:
    if column.button(action, key=wkey(f"dpia_go_{suffix}"),
                     type="primary" if primary else "tertiary"):
        if target == "dpia":
            go_to(TAB_ASSESS, dpia_pick=row["dpia"]["id"])
        go_to(TAB_CHECK, dpia_chk_acts=[row["activity"]["id"]])


def overview_tab() -> None:
    """Where the organisation stands: score ring, next steps, serious gaps, coloured tiles,
    then every activity in plain words with one button to the next step."""
    if not overview:
        st.info("No processing activity in the RoPA yet. Add your activities there first, "
                "or describe a planned processing in the Check tab.", icon=":material/info:")
        return
    lines = []
    for row in overview:
        gaps = 0
        if row["dpia"] and row["status"] == dp.DRAFT:
            gaps = len(dp.missing(row["dpia"], storage.dpia_risk_rows(
                db, org_id, row["dpia"]["id"]), org))
        lines.append((row, *dp.explain(row, gaps)))
    states = [line[1] for line in lines]
    st.markdown(OVERVIEW_STYLE, unsafe_allow_html=True)
    left, right = st.columns([1, 2], gap="large")
    with left.container(key="dpia_ring_box"):
        done = sum(s in (dp.DONE_STATE, dp.NO_DPIA) for s in states)
        st.markdown(ring_svg(dp.score(states), done, len(states)), unsafe_allow_html=True)
        st.caption("Activities checked with no DPIA needed, or with an approved DPIA.")
    with right.container(key="dpia_next_box"):
        st.markdown("**Your next steps**")
        steps = dp.next_steps(lines)
        if not steps:
            st.markdown(":green[:material/check_circle:] Nothing open. Check again when an "
                        "activity changes or a review date comes.")
        for number, (row, state, sentence, action, target) in enumerate(steps, 1):
            with st.container(key=f"dpia_next_{row['activity']['id']}"):
                text_col, button_col = st.columns([6, 1.3], vertical_alignment="center")
                text_col.markdown(f"**{number}. {plain(row['activity']['name'])}** "
                                  f"{STATE_BADGES[state]}  \n:gray[{plain(sentence)}]")
                go_button(button_col, row, action, target, f"next_{row['activity']['id']}",
                          True)
    gap = dp.serious_gap(lines)
    if gap:
        st.error(gap, icon=":material/error:")
    st.markdown("**Where your activities stand** :gray[· click a box to see its activities]")
    picked = st.session_state.get(wkey("dpia_tile"))
    for column, tile in zip(st.columns(4), dp.tiles(states)):
        with column.container(key=f"dpia_tile_{tile['state']}_{tile['key']}"):
            st.markdown(f"<div class='dpia-tile-title'>{tile['title']}</div>"
                        f"<div class='dpia-tile-count'>{tile['count']}</div>",
                        unsafe_allow_html=True)
            if st.button("Hide" if picked == tile["key"] else "Show",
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
                    "Activity", "Status", "Where it stands", "")):
                column.markdown(header)
        for line in shown:
            overview_line(*line, prefix="ov")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">DPIA</div>', unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    today = date.today()
    message = st.session_state.pop("dpia_flash", None)
    if message:
        st.toast(message, icon=":material/check_circle:")

    context = storage.dpia_context(db, org_id)
    activities = [a for a in context["activities"] if a.get("status") != "retired"]
    names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    dpias = storage.list_dpias(db, org_id)
    overview = storage.dpia_overview(db, org_id, today)

    st.markdown(f"Data controller: **{plain(org['name'])}**")
    st.markdown("A data protection impact assessment (DPIA) is needed before a processing that "
                "is likely to carry a high risk for the people concerned. Check each activity "
                "first; if a DPIA is needed, describe the processing, rate the risks, link the "
                "measures and decide whether what remains is acceptable (FADP art. 22 and 23).")
    st.markdown(ROW_STYLE, unsafe_allow_html=True)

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
        st.markdown("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case.")
        for question, answer, source in dc.FAQ:
            with st.expander(question):
                st.markdown(answer)
                st.caption(f"Source: {source}")
