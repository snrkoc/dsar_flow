"""Castrum DPO, module Consent forms: written consent forms built from the RoPA (FADP art. 6
para. 6 and 7; GDPR art. 7 to 9 where it applies).

Overview of the activities based on consent, the forms (settings, points to fix, preview,
approval, PDF) and short questions and answers. Rules are in consent_forms.py, texts in
consent_texts.py, the PDF in consent_export.py, storage in storage.py; no AI; a named person
approves. UI only.
"""
import re

import streamlit as st

import accounts
import consent_export as ce
import consent_forms as cf
import consent_texts as ct
import registre_check as rc
import storage
import ui

db = storage.connect()

TAB_OVERVIEW, TAB_FORMS, TAB_FAQ = (":material/dashboard: Overview",
                                    ":material/description: Forms",
                                    ":material/quiz: Questions and answers")
STATE_BADGES = {cf.NO_FORM: ":red-badge[No form yet]", cf.IN_DRAFT: ":orange-badge[Form in draft]",
                cf.UPDATE: ":red-badge[Needs update]", cf.READY: ":green-badge[Ready to use]",
                cf.RETIRED: ":gray-badge[No longer used]"}
LEVEL_BADGES = {cf.ACTION: ":red-badge[To do]", cf.CHECK: ":orange-badge[To check]",
                cf.INFO: ":blue-badge[Good to know]"}
OVERVIEW_WIDTHS = [3.2, 1.6, 5.2, 1.3]
FORM_WIDTHS = [0.9, 3.2, 3.6, 1.6, 2.2, 0.45]
STYLE = """<style>
[class*="st-key-cf_tile_"] {border-radius:12px; padding:.7rem .9rem .4rem; border:1px solid;
    min-height:7.6rem;}
[class*="st-key-cf_tile_done"] {background:#ecfdf5; border-color:#a7f3d0;}
[class*="st-key-cf_tile_partly"] {background:#fffbeb; border-color:#fde68a;}
[class*="st-key-cf_tile_open"] {background:#fef2f2; border-color:#fecaca;}
[class*="st-key-cf_tile_"] [data-testid="stVerticalBlock"] {gap:.15rem;}
[class*="st-key-cf_tile_"] [data-testid="stButton"] button {min-height:0; padding:0;}
.cf-tile-title {font-weight:600; color:#1f2937; font-size:.92rem;}
.cf-tile-count {font-size:2rem; font-weight:600; line-height:1.1; color:#111827;}
[class*="st-key-cf_tile_done"] .cf-tile-count {color:#047857;}
[class*="st-key-cf_tile_partly"] .cf-tile-count {color:#b45309;}
[class*="st-key-cf_tile_open"] .cf-tile-count {color:#b91c1c;}
.st-key-cf_ring_box {text-align:center;}
[class*="st-key-cf_next_"] {border-bottom:1px solid #eef2f7; padding:.25rem 0;}
[class*="st-key-cf_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-cf_row"] [data-testid="stButton"] button {min-height:0; padding:0;}
[class*="st-key-cf_row_muted"] p {color:#9ca3af;}
[class*="st-key-cf_head"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-cf_head"] p {font-weight:600; color:#475569; font-size:.88rem;}
.st-key-cf_preview {background:#fcfcfd;}
</style>"""
CONSENT_LABELS = {
    "consent_withdraw": ("How can people withdraw their consent?",
                         "e.g. e-mail to info@..., a note to the office"),
    "consent_where": ("Where are the signed forms kept?",
                      "e.g. binder in the office, folder on our Swiss server"),
    "consent_proof": ("How can you show that a person consented?",
                      "e.g. the signed paper form, dated")}


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def flash(text: str) -> None:
    st.session_state["cf_flash"] = text


def go_to(tab: str, **state) -> None:
    st.session_state["cf_goto"] = (tab, state)
    st.rerun()


def card(key: str, title: str, note: str = "", expanded: bool = False):
    """A box whose title bar opens and closes it (same style as the RoPA boxes, see app.py)."""
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    return st.expander(label, expanded=expanded, key=f"reg_card_cf_{key}")


def ring_svg(percent: int, done: int, total: int) -> str:
    """Score ring: share of activities with a ready form (green from 80 %, orange from 50 %)."""
    colour = "#059669" if percent >= 80 else "#d97706" if percent >= 50 else "#dc2626"
    radius, width = 62, 14
    length = 2 * 3.14159 * radius
    return (f'<svg width="170" height="170" viewBox="0 0 170 170" role="img" '
            f'aria-label="{percent} per cent of activities with a ready form">'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="#e5e7eb" '
            f'stroke-width="{width}"/>'
            f'<circle cx="85" cy="85" r="{radius}" fill="none" stroke="{colour}" '
            f'stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{length * percent / 100:.1f} {length:.1f}" '
            f'transform="rotate(-90 85 85)"/>'
            f'<text x="85" y="88" text-anchor="middle" font-size="34" font-weight="700" '
            f'fill="#111827">{percent}%</text>'
            f'<text x="85" y="112" text-anchor="middle" font-size="12" fill="#6b7280">'
            f'{done} of {total} ready</text></svg>')


def open_row(row: dict) -> None:
    """The button of an overview row: create the form, or open it."""
    if row["state"] == cf.NO_FORM:
        activity = row["activity"]
        form_id = storage.add_consent_form(db, org_id, actor,
                                           f"Consent form - {activity['name']}"[:cf.MAX_TITLE],
                                           [activity["id"]])
        flash("Form created from the RoPA. Answer the open points, read it and approve it.")
        go_to(TAB_FORMS, cf_pick=form_id)
    go_to(TAB_FORMS, cf_pick=row["form"]["id"])


def row_button(column, row: dict, label: str, suffix: str, primary: bool) -> None:
    if column.button(label, key=wkey(f"cf_go_{suffix}"),
                     type="primary" if primary else "tertiary"):
        open_row(row)


def overview_tab() -> None:
    if not rows:
        st.info("No activity in your RoPA is based on consent yet. If you ask people for "
                "their consent (for example a newsletter for non-members, photos published "
                "online, health information for a camp), set \"Is this activity based on "
                "consent?\" to Yes in the RoPA, section 6.", icon=":material/info:")
        st.page_link("modules/ropa.py", label="Open the RoPA", icon=":material/arrow_forward:")
        return
    lines = [(row, *cf.explain(row)) for row in rows]
    states = [row["state"] for row in rows]
    left, right = st.columns([1, 2], gap="large")
    with left.container(key="cf_ring_box"):
        st.markdown(ring_svg(cf.score(states), states.count(cf.READY), len(states)),
                    unsafe_allow_html=True)
        st.caption("Activities based on consent with an approved, up-to-date form.")
    with right.container(key="cf_next_box"):
        st.markdown("**Your next steps**")
        steps = cf.next_steps(rows)
        if not steps:
            st.markdown(":green[:material/check_circle:] Nothing open. Print the forms from "
                        "the Forms tab and keep the signed copies where the RoPA says.")
        for number, row in enumerate(steps, 1):
            sentence, action = cf.explain(row)
            with st.container(key=f"cf_next_{row['activity']['id']}"):
                text_col, button_col = st.columns([6, 1.3], vertical_alignment="center")
                text_col.markdown(f"**{number}. {plain(row['activity']['name'])}** "
                                  f"{STATE_BADGES[row['state']]}  \n:gray[{plain(sentence)}]")
                row_button(button_col, row, action, f"next_{row['activity']['id']}", True)
    gap = cf.serious_gap(rows)
    if gap:
        st.error(gap, icon=":material/error:")
    st.markdown("**Where your activities stand** :gray[· click a box to see its activities]")
    picked = st.session_state.get(wkey("cf_tile"))
    tile_list = cf.tiles(states)
    for column, tile in zip(st.columns(4), tile_list):
        with column.container(key=f"cf_tile_{tile['state']}_{tile['key']}"):
            st.markdown(f"<div class='cf-tile-title'>{tile['title']}</div>"
                        f"<div class='cf-tile-count'>{tile['count']}</div>",
                        unsafe_allow_html=True)
            if st.button("Hide" if picked == tile["key"] else "Show",
                         key=wkey(f"cf_tile_go_{tile['key']}"), type="tertiary",
                         disabled=not tile["count"],
                         icon=":material/expand_less:" if picked == tile["key"]
                         else ":material/expand_more:"):
                st.session_state[wkey("cf_tile")] = None if picked == tile["key"] \
                    else tile["key"]
                st.rerun()
    members = next((t["members"] for t in tile_list if t["key"] == picked), None)
    shown = [line for line in lines if members is None or line[0]["state"] in members]
    shown.sort(key=lambda line: line[0]["state"] == cf.READY)  # open items first
    with card("ov_list", "All activities based on consent" if members is None else
              next(t["title"] for t in tile_list if t["key"] == picked),
              f"· {len(shown)}", expanded=members is not None):
        with st.container(key="cf_head_overview"):
            for column, header in zip(st.columns(OVERVIEW_WIDTHS),
                                      ("Activity", "Status", "Where it stands", "")):
                column.markdown(header)
        for row, sentence, action in shown:
            activity = row["activity"]
            muted = "_muted" if row["state"] == cf.READY else ""
            with st.container(key=f"cf_row{muted}_ov_{activity['id']}"):
                cols = st.columns(OVERVIEW_WIDTHS, vertical_alignment="center")
                cols[0].markdown(f"**{plain(activity['name'])}**")
                cols[0].caption(activity["ref"] + (" · sensitive data"
                                                   if activity.get("sensitive") else ""))
                cols[1].markdown(STATE_BADGES[row["state"]])
                cols[2].markdown(plain(sentence))
                row_button(cols[3], row, action, f"ov_{activity['id']}",
                           row["state"] in cf.STEP_ORDER)


@st.dialog("Fill in what is missing", width="large")
def activity_dialog(activity_id: int) -> None:
    """The consent fields of one RoPA activity, saved in the RoPA (nothing typed twice)."""
    global db
    db = storage.connect()  # the pop-up reruns on its own, in another thread than the page
    activity = storage.get_activity(db, org_id, activity_id)
    st.markdown(f"**{plain(activity['ref'])} · {plain(activity['name'])}**")
    st.caption("Saved in the RoPA, section 6 (consent). Record where the consents are, not "
               "who consented.")
    with st.form(wkey(f"cf_act_form_{activity_id}"), border=False):
        values = {key: st.text_input(label, activity.get(key) or "", placeholder=hint,
                                     key=wkey(f"cf_act_{activity_id}_{key}"))
                  for key, (label, hint) in CONSENT_LABELS.items()}
        saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if saved:
        try:
            storage.update_activity(db, org_id, activity_id, actor, **values)
            flash("Saved in the RoPA. The form is updated.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


@st.dialog("Organisation details", width="large")
def org_dialog() -> None:
    global db
    db = storage.connect()
    current = dict(storage.get_organisation(db, org_id))
    st.caption("Shown on every form under \"Who is asking\".")
    labels = {"address": "Street and number", "postcode": "Postcode", "town": "Town",
              "contact_email": "E-mail", "contact_phone": "Phone"}
    with st.form(wkey("cf_org_form"), border=False):
        values = {key: st.text_input(label, current.get(key) or "", key=wkey(f"cf_org_{key}"))
                  for key, label in labels.items()}
        saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if saved:
        try:
            storage.update_organisation(db, org_id, actor, **values)
            flash("Organisation details saved.")
            st.rerun()
        except ValueError as error:
            st.error(f"Not saved: {error}", icon=":material/error:")


def findings_box(form: dict, found: list) -> None:
    todo = sum(f["level"] == cf.ACTION for f in found)
    with card("findings", "What to check before you approve",
              f"· {todo} to do" if todo else "· nothing blocks the approval",
              expanded=bool(todo)):
        if not found:
            st.markdown(":green[:material/check_circle:] Nothing to check.")
        for number, item in enumerate(found):
            with st.container(key=f"cf_row_find_{number}"):
                badge, text, pencil = st.columns([1.2, 8, 0.6], vertical_alignment="center")
                badge.markdown(LEVEL_BADGES[item["level"]])
                text.markdown(plain(item["text"]))
                text.caption(item["ref"])
                fix = item["fix"]
                if not fix:
                    continue
                if fix[0] == "processors":
                    pencil.page_link("modules/processors.py", label="Open", icon=":material/edit:",
                                     help="Open Processors and transfers")
                elif fix[0] == "form":
                    pencil.markdown(":gray[:material/arrow_downward:]",
                                    help="Answer in Form settings below")
                elif pencil.button("", type="tertiary", icon=":material/edit:",
                                   key=wkey(f"cf_fix_{form['id']}_{number}"),
                                   help="Fill in what is missing"):
                    if fix[0] == "activity":
                        activity_dialog(fix[1])
                    else:
                        org_dialog()


def settings_box(form: dict, found: list) -> None:
    open_settings = any(f["fix"] == ("form",) and f["level"] == cf.ACTION for f in found)
    with card("settings", "Form settings", "· title, activities, questions",
              expanded=open_settings):
        options = sorted({a["id"] for a in consent_acts} | set(form["activity_ids"]))
        names = {a["id"]: f"{a['ref']} · {a['name']}" for a in context["activities"]}
        with st.form(wkey(f"cf_settings_{form['id']}"), border=False):
            title = st.text_input("Title of the form", form["title"], max_chars=cf.MAX_TITLE,
                                  key=wkey(f"cf_title_{form['id']}"))
            ids = st.multiselect("Activities on this form (based on consent in the RoPA)",
                                 options, default=form["activity_ids"],
                                 format_func=lambda i: names.get(i, f"Removed activity {i}"),
                                 key=wkey(f"cf_acts_{form['id']}"),
                                 help="One form can collect several consents, for example a "
                                      "membership form with newsletter and photos.")
            choices = list(cf.VOLUNTARY)
            voluntary = st.radio(
                "Can people say no and still take part or use your service?", choices,
                index=choices.index(form["settings"].get("voluntary") or ""),
                format_func=cf.VOLUNTARY.get, key=wkey(f"cf_vol_{form['id']}"))
            notice_where = st.text_input(
                "Where can people read your privacy notice? (optional)",
                form["settings"].get("notice_where") or "",
                placeholder="e.g. www.example.ch/privacy, or: on request at the office",
                key=wkey(f"cf_notice_{form['id']}"))
            intro = st.text_area(
                "Introduction (optional: leave empty for the standard text)",
                form["settings"].get("intro") or "",
                placeholder=ct.TEXTS["en"]["intro"].format(org=org["name"]),
                key=wkey(f"cf_intro_{form['id']}"))
            saved = st.form_submit_button("Save", type="primary", icon=":material/save:")
        if saved:
            try:
                changed = storage.update_consent_form(
                    db, org_id, form["id"], actor, title=title, activity_ids=ids,
                    settings={"voluntary": voluntary, "notice_where": notice_where,
                              "intro": intro})
                flash("Form saved." if changed else "Nothing changed, so nothing was saved.")
                st.rerun()
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")


def form_detail(form: dict) -> None:
    state = cf.form_state(form, org, context["activities"], context["processors"],
                          context["notice_settings"])
    found = cf.findings(form, org, context["activities"], context["processors"],
                        context["notice_settings"])
    st.markdown(f"#### {plain(form['title'])} {STATE_BADGES[state]}")
    if form["version"]:
        st.caption(f"{form['ref']} · version {form['version']} approved by "
                   f"{form['approved_by']} on {form['approved_at'][:10]}")
    else:
        st.caption(f"{form['ref']} · not approved yet")
    if state == cf.UPDATE:
        changed = cf.changed_since(form, org, context["activities"], context["processors"])
        if changed:
            st.warning("Changed since the approval: " + ", ".join(changed) + ". Read the "
                       "text and approve a new version.", icon=":material/update:")
    if state == cf.RETIRED:
        st.info("This form is no longer handed out. Its approved versions stay below.",
                icon=":material/inventory_2:")
    else:
        findings_box(form, found)
        settings_box(form, found)
    doc = cf.build(form, org, context["activities"], context["processors"],
                   version=form["version"] if state == cf.READY else None)
    draft = state != cf.READY
    with card("preview", "Preview of the form", "· as it will be printed",
              expanded=state != cf.RETIRED):
        with st.container(border=True, key="cf_preview"):
            st.markdown(ce.to_markdown(doc, draft=draft))
    if state != cf.RETIRED:
        left, middle, _ = st.columns([2, 2.4, 3], vertical_alignment="bottom")
        left.download_button(
            "Download PDF" + (" (draft)" if draft else ""), ce.to_pdf(doc, draft=draft),
            file_name=f"{form['ref']}_{'draft' if draft else 'v' + str(form['version'])}.pdf",
            mime="application/pdf", icon=":material/download:", key=wkey("cf_pdf"),
            on_click=ui.log_export, args=(f"consent form {form['ref']} PDF",))
        if state in (cf.IN_DRAFT, cf.UPDATE):
            blocked = not cf.can_approve(found)
            if middle.button(f"Approve as {accounts.who(db, actor)}", type="primary",
                             icon=":material/verified:", disabled=blocked,
                             key=wkey("cf_approve"),
                             help="Fix the points marked \"To do\" first." if blocked else
                             "Keeps this text as a new numbered version."):
                try:
                    version = storage.approve_consent_form(db, org_id, form["id"], actor)
                    flash(f"Version {version} approved. Download the PDF and print it.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error), icon=":material/error:")
    versions = storage.list_consent_form_versions(db, org_id, form["id"])
    if versions:
        with card("versions", "Approved versions", f"· {len(versions)}"):
            for item in versions:
                text_col, button_col = st.columns([6, 2], vertical_alignment="center")
                text_col.markdown(f"**Version {item['version']}** :gray[· approved by "
                                  f"{plain(item['approved_by'])} on "
                                  f"{item['approved_at'][:10]}]")
                button_col.download_button(
                    "PDF", ce.to_pdf(item["body"]), file_name=f"{form['ref']}_v"
                    f"{item['version']}.pdf", mime="application/pdf",
                    icon=":material/download:", key=wkey(f"cf_vpdf_{item['version']}"),
                    on_click=ui.log_export, args=(f"consent form {form['ref']} v{item['version']} PDF",))
    if state != cf.RETIRED:
        if form["version"]:
            if st.button("No longer used", type="tertiary", icon=":material/inventory_2:",
                         key=wkey("cf_retire"), help="Keeps the approved versions."):
                storage.retire_consent_form(db, org_id, form["id"], actor)
                flash("The form is set to no longer used.")
                st.rerun()
        elif st.button("Delete this draft", type="tertiary", icon=":material/delete:",
                       key=wkey("cf_delete")):
            storage.delete_consent_form(db, org_id, form["id"], actor)
            st.session_state.pop(wkey("cf_pick"), None)
            flash("Draft deleted.")
            st.rerun()


def forms_tab() -> None:
    with card("new", "New form", "· from activities based on consent",
              expanded=not forms and bool(consent_acts)):
        if not consent_acts:
            st.markdown("No activity in the RoPA is based on consent yet (RoPA, section 6).")
        else:
            with st.form(wkey("cf_new_form"), border=False):
                title = st.text_input("Title", placeholder="e.g. Membership form",
                                      max_chars=cf.MAX_TITLE, key=wkey("cf_new_title"))
                ids = st.multiselect("Activities", [a["id"] for a in consent_acts],
                                     format_func=lambda i: next(
                                         f"{a['ref']} · {a['name']}" for a in consent_acts
                                         if a["id"] == i), key=wkey("cf_new_acts"))
                created = st.form_submit_button("Create", type="primary", icon=":material/add:")
            if created:
                try:
                    form_id = storage.add_consent_form(db, org_id, actor, title, ids)
                    flash("Form created from the RoPA.")
                    go_to(TAB_FORMS, cf_pick=form_id)
                except ValueError as error:
                    st.error(f"Not created: {error}", icon=":material/error:")
    if not forms:
        return
    states = {f["id"]: cf.form_state(f, org, context["activities"], context["processors"],
                                     context["notice_settings"]) for f in forms}
    order = {cf.UPDATE: 0, cf.IN_DRAFT: 1, cf.READY: 2, cf.RETIRED: 3}
    listed = sorted(forms, key=lambda f: (order[states[f["id"]]], f["ref"]))
    names = {a["id"]: a["name"] for a in context["activities"]}
    with card("list", "Your forms", f"· {len(forms)}", expanded=True):
        with st.container(key="cf_head_forms"):
            for column, header in zip(st.columns(FORM_WIDTHS), (
                    "Ref", "Title", "Activities", "Status", "Version", "")):
                column.markdown(header)
        for form in listed:
            muted = "_muted" if states[form["id"]] in (cf.READY, cf.RETIRED) else ""
            with st.container(key=f"cf_row{muted}_form_{form['id']}"):
                cols = st.columns(FORM_WIDTHS, vertical_alignment="center")
                cols[0].markdown(form["ref"])
                cols[1].markdown(f"**{plain(form['title'])}**")
                cols[2].markdown(plain(", ".join(names.get(i, "?") for i in
                                                 form["activity_ids"])))
                cols[3].markdown(STATE_BADGES[states[form["id"]]])
                cols[4].markdown(f"v{form['version']} · {form['approved_at'][:10]}"
                                 if form["version"] else ":gray[not approved]")
                if cols[5].button("", type="tertiary", icon=":material/edit:",
                                  key=wkey(f"cf_open_{form['id']}"), help="Open this form"):
                    st.session_state[wkey("cf_pick")] = form["id"]
                    st.rerun()
    ids = [f["id"] for f in listed]
    if st.session_state.get(wkey("cf_pick")) not in ids:
        st.session_state[wkey("cf_pick")] = ids[0]
    picked = st.selectbox("Form", ids, key=wkey("cf_pick"),
                          format_func=lambda i: next(f"{f['ref']} · {f['title']}"
                                                     for f in forms if f["id"] == i))
    form_detail(next(f for f in forms if f["id"] == picked))


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Consent forms</div>', unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    actor = ui.current_user()
    message = st.session_state.pop("cf_flash", None)
    if message:
        st.toast(message, icon=":material/check_circle:")

    context = storage.consent_context(db, org_id)
    org = context["org"]
    consent_acts = cf.consent_activities(context["activities"], context["notice_settings"])
    forms = storage.list_consent_forms(db, org_id)
    rows = cf.overview(org, context["activities"], context["processors"], forms,
                       context["notice_settings"])

    st.markdown(f"Data controller: **{plain(org['name'])}**")
    st.markdown("When you ask people for their consent, give them a clear form: one box per "
                "purpose, nothing ticked in advance, and an express box for sensitive data. "
                "The forms are built from your RoPA; you approve them and print them. Keep "
                "the signed forms where the RoPA says (FADP art. 6 para. 6 and 7).")
    st.markdown(STYLE, unsafe_allow_html=True)

    goto = st.session_state.pop("cf_goto", None)
    if goto:  # a button asked for another tab (and maybe a preselection there)
        st.session_state[wkey("cf_tab")] = goto[0]
        for name, value in goto[1].items():
            st.session_state[wkey(name)] = value
    tab_overview, tab_forms, tab_faq = st.tabs([TAB_OVERVIEW, TAB_FORMS, TAB_FAQ],
                                               key=wkey("cf_tab"), on_change="rerun")
    with tab_overview:
        overview_tab()
    with tab_forms:
        forms_tab()
    with tab_faq:
        st.markdown("Short answers for people who look after data protection in an "
                    "association or a small company. They explain the law; they are not "
                    "legal advice for your case.")
        for question, answer, source in ct.FAQ:
            with st.expander(question):
                st.markdown(answer)
                st.caption(f"Source: {source}")
