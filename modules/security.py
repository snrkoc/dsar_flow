"""Castrum DPO, module Security: technical and organisational measures (FADP art. 8, OPDo
art. 1 to 5).

The single place where an organisation records how it protects personal data. RoPA, the
privacy notice, Incidents and the dashboard read from here. Rules in security.py say what is
essential or open; a named person answers and confirms. No AI. UI only: no rules here.
"""
import csv
import io
import re
from datetime import date

import pandas as pd
import streamlit as st

import registre_check as rc
import security as sec
import security_catalogue as sc
import storage
import ui

db = storage.connect()

STATUS_BADGES = {sec.OPEN: ":red-badge[Open]", sec.REVIEW: ":orange-badge[Review due]",
                 sec.CONFIRM: ":orange-badge[To confirm]", sec.PARTLY: ":orange-badge[Partly]",
                 sec.DONE: ":green-badge[In place]", sec.NOT_RELEVANT: ":gray-badge[Not relevant]",
                 sec.NOT_NEEDED: ":gray-badge[Not needed]"}
LEVEL_BADGES = {sc.ESSENTIAL: ":blue-badge[Essential]", sec.REQUIRED: ":red-badge[Required by law]",
                sec.LAW_CHECK: ":orange-badge[Maybe required]",
                sc.RECOMMENDED: ":gray-badge[Recommended]"}
WARNING_ICONS = {"action": ":material/error:", "check": ":material/warning:"}
WIDTHS = [5.2, 1.3, 1.5, 1.3, 0.45]  # measure, importance, owner, status, pencil
ROW_STYLE = """<style>
[class*="st-key-sec_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-sec_row"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {gap:.1rem;}
[class*="st-key-sec_head"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-sec_head"] p {font-weight:600; color:#475569; font-size:.88rem;}
[class*="st-key-sec_rowm"] p {color:#9ca3af;}
[class*="st-key-sec_row"] [data-testid="stButton"] button {min-height:0; padding:0;}
</style>"""


OVERVIEW_STYLE = """<style>
[class*="st-key-sec_tile_"] {border-radius:12px; padding:.7rem .9rem .4rem; border:1px solid;
    min-height:8.2rem;}
[class*="st-key-sec_tile_done"] {background:#ecfdf5; border-color:#a7f3d0;}
[class*="st-key-sec_tile_partly"] {background:#fffbeb; border-color:#fde68a;}
[class*="st-key-sec_tile_open"] {background:#fef2f2; border-color:#fecaca;}
[class*="st-key-sec_tile_"] [data-testid="stVerticalBlock"] {gap:.15rem;}
.sec-tile-title {font-weight:600; color:#1f2937; font-size:.92rem;}
.sec-tile-count {font-size:2rem; font-weight:600; line-height:1.1; color:#111827;}
.sec-tile-count span {font-size:1.1rem; color:#6b7280; font-weight:500;}
[class*="st-key-sec_tile_done"] .sec-tile-count {color:#047857;}
[class*="st-key-sec_tile_partly"] .sec-tile-count {color:#b45309;}
[class*="st-key-sec_tile_open"] .sec-tile-count {color:#b91c1c;}
[class*="st-key-sec_tile_"] [data-testid="stButton"] button {min-height:0; padding:0;}
.st-key-sec_ring_box {text-align:center;}
[class*="st-key-sec_next_"] {border-bottom:1px solid #eef2f7; padding:.25rem 0;}
</style>"""


def ring_svg(percent: int, counts: dict) -> str:
    """Score ring: share of essential measures in place (green from 80 %, orange from 50 %)."""
    colour = "#059669" if percent >= 80 else "#d97706" if percent >= 50 else "#dc2626"
    radius, width = 62, 14
    length = 2 * 3.14159 * radius
    filled = length * percent / 100
    return (f'<svg width="170" height="170" viewBox="0 0 170 170" role="img" '
            f'aria-label="{percent} per cent of essential measures in place">'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="#e5e7eb" '
            f'stroke-width="{width}"/>'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="{colour}" '
            f'stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{filled:.1f} {length:.1f}" transform="rotate(-90 85 85)"/>'
            f'<text x="85" y="88" text-anchor="middle" font-size="34" font-weight="700" '
            f'fill="#111827">{percent}%</text>'
            f'<text x="85" y="112" text-anchor="middle" font-size="12" fill="#6b7280">'
            f'{counts["done"]} of {counts["total"]} essential</text></svg>')


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(text: str) -> None:
    st.session_state["sec_flash"] = text


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_sec_{key}")


def date_value(text: str):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


@st.dialog("Security measure", width="large")
def edit_dialog(key: str) -> None:
    """Answer one measure in place: answer, owner, evidence, review date, scope."""
    local = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    row = next(r for r in storage.security_rows(local, org_id) if r["key"] == key)
    st.markdown(f"**{plain(row['question'])}**")
    st.markdown(f"{LEVEL_BADGES.get(row['level'], '')} {STATUS_BADGES[row['status']]} "
                f":gray[{plain(row['reference'])}]")
    if row["why"]:
        st.caption(row["why"])
    for tip in row["how"]:
        st.markdown(f"- {plain(tip)}")
    if row["computed"]:
        st.info("This point is answered in Processors and transfers, one data processor at a "
                "time (question \"Have you checked that it keeps the data secure?\").",
                icon=":material/info:")
        if st.button("Open Processors and transfers", icon=":material/open_in_new:"):
            st.switch_page("modules/processors.py")
        return
    if row["imported"]:
        st.warning("Taken over from your RoPA tick boxes as \"Partly\". Check the answer and "
                   "save it to confirm.", icon=":material/move_down:")
    names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    with st.form(wkey(f"sec_form_{key}"), border=False):
        options = list(sc.ANSWERS)
        answer = st.segmented_control("Answer", options, format_func=sc.ANSWERS.get,
                                      default=row["answer"] or None, key=wkey(f"sec_a_{key}"))
        left, right = st.columns(2)
        owner = left.text_input("Who is responsible?", row["owner"],
                                placeholder="e.g. Anna Muster, treasurer")
        review = right.date_input("Next review", date_value(row["review_date"]),
                                  format="DD.MM.YYYY",
                                  help="Empty: 12 months from today for Yes and Partly "
                                       "(OPDo art. 1 para. 5).")
        evidence = st.text_area("Evidence (what shows it is done)", row["evidence"], height=70,
                                placeholder="e.g. setting screenshot in the IT folder, signed "
                                            "forms in the office binder")
        link = st.text_input("Link to the evidence (optional)", row["evidence_link"],
                             placeholder="https://...")
        scope = st.multiselect("Applies to", list(names),
                               default=[i for i in row["activity_ids"] if i in names],
                               format_func=names.get, placeholder="Whole organisation",
                               help="Leave empty when the measure covers the whole "
                                    "organisation.")
        reason = st.text_input("If not relevant: why?", row["reason"],
                               placeholder="e.g. we keep no paper files")
        note = st.text_area("Note (optional)", row["note"], height=70)
        saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if saved:
        try:
            storage.save_security_answer(
                local, org_id, actor, key, answer=answer, owner=owner,
                review_date=review.isoformat() if review else "", evidence=evidence,
                evidence_link=link, activity_ids=scope, reason=reason, note=note)
            flash(f"{key} saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")
    if row["custom"]:
        if st.button("Delete this custom measure", icon=":material/delete:", type="tertiary"):
            storage.delete_security_custom(local, org_id, actor, key)
            flash(f"{key} deleted.")
            st.rerun()


@st.dialog("Protection need", width="medium")
def need_dialog(activity_id: int) -> None:
    local = storage.connect()
    line = next(r for r in sec.needs(storage.security_context(local, org_id),
                                     storage.protection_overrides(local, org_id))
                if r["activity"]["id"] == activity_id)
    activity = line["activity"]
    st.markdown(f"**{plain(activity['ref'])} · {plain(activity['name'])}**")
    st.markdown(f"Computed: **{sec.NEED_LABELS[line['computed']]}** :gray[("
                f"{plain('; '.join(line['reasons']))})]")
    st.caption("OPDo art. 1 para. 2: the protection need depends on the type of data and on "
               "the purpose, nature, extent and circumstances of the processing.")
    with st.form(wkey(f"sec_need_{activity_id}"), border=False):
        levels = list(sec.NEED_LABELS)
        level = st.radio("Protection need", levels, horizontal=True,
                         index=levels.index(line["level"]), format_func=sec.NEED_LABELS.get)
        reason = st.text_input("Why (required when you change it)",
                               line["override"]["reason"] if line["override"] else "")
        saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if saved:
        try:
            storage.set_protection_need(local, org_id, actor, activity_id,
                                        None if level == line["computed"] else level, reason)
            flash("Protection need saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


def measure_rows(area: str, row_list: list, prefix: str) -> None:
    """One area as a list: open first, done muted, pencil opens the pop-up."""
    with st.container(key=f"sec_head_{prefix}_{area}"):
        for column, header in zip(st.columns(WIDTHS), ("Measure", "Importance", "Owner",
                                                       "Status", "")):
            column.markdown(header)
    for row in [r for r in row_list if r["area"] == area]:
        muted = "m" if row["status"] in (sec.DONE, sec.NOT_RELEVANT, sec.NOT_NEEDED) else ""
        with st.container(key=f"sec_row{muted}_{prefix}_{row['key']}"):
            cols = st.columns(WIDTHS, vertical_alignment="center")
            text = f"{row['key']} · {plain(row['question'])}"
            cols[0].markdown(f":gray[{text}]" if muted else text)
            if row["activity_ids"]:
                cols[0].caption("Applies to: " + ", ".join(
                    activity_names.get(i, str(i)) for i in row["activity_ids"]))
            cols[1].markdown(LEVEL_BADGES.get(row["level"], ""))
            cols[2].markdown(plain(row["owner"]) if row["owner"] else ":gray[-]")
            cols[3].markdown(STATUS_BADGES[row["status"]])
            if cols[4].button("", key=wkey(f"sec_edit_{prefix}_{row['key']}"), type="tertiary",
                              icon=":material/edit:", help="Answer or change"):
                edit_dialog(row["key"])


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Security</div>', unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = storage.get_organisation(db, org_id)
    actor = ui.current_user()
    # First visit: the old RoPA tick boxes become answers "to confirm" (once, logged).
    imported = storage.import_ropa_security(db, org_id, actor)
    if imported and (imported["answers"] or imported["custom"]):
        flash(f"{len(imported['answers']) + len(imported['custom'])} measure(s) taken over "
              "from your RoPA. Confirm each one (marked To confirm).")
    message = st.session_state.pop("sec_flash", None)
    if message:
        st.toast(message, icon=":material/check_circle:")

    context = storage.security_context(db, org_id)
    activities = context["activities"]
    activity_names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    custom = storage.list_security_custom(db, org_id)
    rows = sec.rows(context, storage.security_answers(db, org_id), custom)
    counts = sec.progress(rows)
    found = sec.warnings(context, rows)

    st.markdown(f"Data controller: **{plain(org['name'])}**")
    st.markdown("How your organisation protects personal data: who can see what, devices, "
                "updates, backups, sending, breach readiness and rules for people. Answer each "
                "question with Yes, Partly, No, Not relevant or Don't know, and name who is "
                "responsible (FADP art. 8; OPDo art. 1 to 3).")
    st.markdown(ROW_STYLE, unsafe_allow_html=True)

    tab_names = [":material/dashboard: Overview", ":material/checklist: Checklist",
                 ":material/shield_person: Protection needs",
                 ":material/quiz: Questions and answers"]
    tab_overview, tab_list, tab_needs, tab_faq = st.tabs(tab_names)

    with tab_overview:
        st.markdown(OVERVIEW_STYLE, unsafe_allow_html=True)
        left, right = st.columns([1, 2], gap="large")
        with left.container(key="sec_ring_box"):
            st.markdown(ring_svg(sec.score(rows), counts), unsafe_allow_html=True)
            st.caption(f"{counts['open']} open · {counts['partly']} partly · "
                       f"{counts['review']} review due · {counts['confirm']} to confirm")
        with right.container(key="sec_next_box"):
            st.markdown("**Your next steps**")
            actions = sec.next_actions(rows)
            if not actions:
                st.markdown(":green[:material/check_circle:] Nothing open. Check the measures "
                            "again at their review date.")
            for number, row in enumerate(actions, 1):
                with st.container(key=f"sec_next_{row['key']}"):
                    text_col, button_col = st.columns([6, 1], vertical_alignment="center")
                    text_col.markdown(f"**{number}.** {plain(row['question'])}  \n"
                                      f"{LEVEL_BADGES.get(row['level'], '')} "
                                      f"{STATUS_BADGES[row['status']]}")
                    if button_col.button("Fix", key=wkey(f"sec_next_go_{row['key']}"),
                                         icon=":material/edit:"):
                        edit_dialog(row["key"])
        for number, (level, text, key) in enumerate(found):
            if level != "action":  # the overview shows the serious gaps only
                continue
            text_col, button_col = st.columns([6, 1], vertical_alignment="center")
            text_col.error(text, icon=WARNING_ICONS[level])
            if button_col.button("Fix", key=wkey(f"sec_warn_{number}"), icon=":material/edit:"):
                edit_dialog(key)
        st.markdown("**The seven areas** :gray[· click an area to see its measures]")
        tiles = sec.area_summary(rows)
        picked = st.session_state.get(wkey("sec_area"))
        for line in (tiles[:4], tiles[4:]):
            for column, tile in zip(st.columns(4), line):
                with column.container(key=f"sec_tile_{tile['state']}_{tile['area']}"):
                    law = " :red-badge[law]" if tile["law_gap"] else ""
                    st.markdown(f"<div class='sec-tile-title'>{tile['area']}. "
                                f"{tile['title']}</div>", unsafe_allow_html=True)
                    st.markdown(f"<div class='sec-tile-count'>{tile['done']}"
                                f"<span>/{tile['total']}</span></div>", unsafe_allow_html=True)
                    note = ", ".join(part for part in (
                        f"{tile['open']} open" if tile["open"] else "",
                        f"{tile['partly']} partly or to confirm" if tile["partly"] else "")
                        if part) or "all in place"
                    st.markdown(f":gray[{note}]{law}")
                    if st.button("Hide" if picked == tile["area"] else "Show",
                                 key=wkey(f"sec_go_area_{tile['area']}"), type="tertiary",
                                 icon=":material/expand_less:" if picked == tile["area"]
                                 else ":material/expand_more:"):
                        st.session_state[wkey("sec_area")] = (
                            None if picked == tile["area"] else tile["area"])
                        st.rerun()
        if picked:
            with card(f"ov_{picked}", f"{picked}. {sc.AREAS[picked]}"):
                measure_rows(picked, rows, "ov")

    with tab_list:
        for number, (level, text, key) in enumerate(found):
            if level == "action":  # serious gaps are on the overview
                continue
            text_col, button_col = st.columns([6, 1], vertical_alignment="center")
            text_col.warning(text, icon=WARNING_ICONS[level])
            if button_col.button("Fix", key=wkey(f"sec_chk_{number}"), icon=":material/edit:"):
                edit_dialog(key)
        for area, title in sc.AREAS.items():
            in_area = [r for r in rows if r["area"] == area]
            open_count = sum(r["status"] in sec.OPEN_STATUSES for r in in_area)
            with card(f"list_{area}", f"{area}. {title}",
                      f"· {open_count} open" if open_count else "· in order"):
                measure_rows(area, rows, "list")
        with card("custom", "Add your own measure", expanded=False):
            with st.form(wkey("sec_custom"), border=False, clear_on_submit=True):
                left, right = st.columns([3, 1])
                title = left.text_input("Measure", placeholder="e.g. alarm system in the office")
                area = right.selectbox("Area", list(sc.AREAS), format_func=sc.AREAS.get)
                added = st.form_submit_button("Add", icon=":material/add:")
            if added:
                try:
                    new_key = storage.add_security_custom(db, org_id, actor, title, area)
                    flash(f"{new_key} added. Answer it in its area.")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(sec.CSV_HEADER)
        writer.writerows(sec.csv_rows(rows, activities))
        st.download_button("Download the checklist (CSV)", buffer.getvalue().encode("utf-8-sig"),
                           file_name=f"security_measures_{date.today().isoformat()}.csv",
                           mime="text/csv", icon=":material/download:",
                           on_click=ui.log_export, args=("security checklist CSV",))

    with tab_needs:
        st.markdown("How much protection each processing activity of your RoPA needs. The tool "
                    "computes it from the data and the people concerned; you can change it "
                    "with a reason (OPDo art. 1 para. 2).")
        lines = sec.needs(context, storage.protection_overrides(db, org_id))
        if not lines:
            st.info("No processing activity in the RoPA yet.", icon=":material/info:")
        else:
            st.dataframe(pd.DataFrame([{
                "Activity": f"{line['activity']['ref']} · {line['activity']['name']}",
                "Protection need": sec.NEED_LABELS[line["level"]]
                + (" (changed)" if line["override"] else ""),
                "Why": "; ".join(line["reasons"]) if not line["override"]
                else line["override"]["reason"],
                "Measures in place": len(sec.activity_measures(rows, line["activity"]["id"])),
            } for line in lines]), hide_index=True, width="stretch")
            left, right = st.columns([3, 1], vertical_alignment="bottom")
            chosen = left.selectbox("Change the protection need of", [
                line["activity"]["id"] for line in lines], format_func=activity_names.get,
                key=wkey("sec_need_pick"))
            if right.button("Change", icon=":material/edit:", key=wkey("sec_need_go")):
                need_dialog(chosen)

    with tab_faq:
        st.markdown("Short answers for people who look after data protection in an association "
                    "or a small company. They explain the law; they are not legal advice for "
                    "your case.")
        for question, answer, source in sc.FAQ:
            with st.expander(question):
                st.markdown(answer)
                st.caption(f"Source: {source}")
