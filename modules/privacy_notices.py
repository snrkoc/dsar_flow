"""Castrum DPO, module Privacy notices: the privacy notice (FADP art. 19 to 21, GDPR art. 13
and 14) and the website cookie notice (LTC art. 45c, FADP).

The drafts are filled from the organisation's details, its RoPA activities and its data
processors, with fixed templates (notices.py). Missing information shows in the draft and in
"What is missing". A person edits the settings, reads the draft and approves a version; the
tool publishes nothing. The internal data protection policy is not here (module Documents).
Learning prototype, synthetic data only. The tool is in English; each notice can be written in
English or French (notice_texts.py), chosen per notice.
"""
import re
from datetime import date

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import notice_texts as nx
import notices as nt
import registre_check as rc
import storage
import ui

db = storage.connect()

# "[To complete: ...]" or "[À compléter : ...]", as escaped by plain()
TODO = re.compile(r"\\\[(To complete|À compléter) ?\\: (.*?)\\\]")


def plain(text) -> str:
    """User text shown inside markdown: escape markdown characters so it stays plain text."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>:~$])", r"\\\1", str(text))


def marked(text) -> str:
    """Plain text, with the "[To complete: ...]" placeholders highlighted."""
    def highlight(m):
        colon = " :" if m.group(1) == "À compléter" else ":"  # French spacing
        return f":orange-background[**{m.group(1)}{colon}** {m.group(2)}]"
    return TODO.sub(highlight, plain(text))


def wkey(name: str) -> str:
    """Widget key per organisation, so no value typed for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def card(key: str, title: str, note: str = "", expanded: bool = True):
    """Expander styled as a card. A link in a table can open it: the key then gets a new
    number, so the card shows open and keeps its state afterwards."""
    opened = st.session_state.setdefault("nt_opened", {})
    if st.session_state.get("nt_focus") == key:
        opened[key] = opened.get(key, 0) + 1
        expanded = True
    label = f"**{plain(title)}**" + (f" :gray[{plain(note)}]" if note else "")
    suffix = f"_{opened[key]}" if key in opened else ""
    return st.expander(label, expanded=expanded, key=f"reg_card_nt_{key}{suffix}")


def scroll_to_focus() -> None:
    """Scroll the page to the card a link opened (once)."""
    key = st.session_state.pop("nt_focus", None)
    if not key:
        return
    number = st.session_state.get("nt_opened", {}).get(key)
    css = f"st-key-reg_card_nt_{key}" + (f"_{number}" if number else "")
    components.html(f"""<script>
      const find = () => window.parent.document.querySelector(".{css}");
      let tries = 0;
      const go = () => {{ const el = find();
        if (el) {{ el.scrollIntoView({{behavior: "smooth", block: "start"}}); }}
        else if (tries++ < 20) {{ setTimeout(go, 100); }} }};
      go();
    </script>""", height=0)


def flash(area: str, text: str) -> None:
    st.session_state["nt_flash"] = {"area": area, "text": text}


FLASH = st.session_state.pop("nt_flash", None)
if FLASH:
    st.toast(FLASH["text"], icon=":material/check_circle:")


def show_flash(area: str) -> None:
    if FLASH and FLASH["area"] == area:
        st.success(FLASH["text"], icon=":material/check_circle:")


def date_value(text: str):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def show_findings(kind: str, findings: list) -> None:
    if findings:
        findings_table(kind, findings)
    else:
        st.markdown(":green-badge[In order] Nothing missing according to the rules of this tool.")


def show_draft(notice: dict) -> None:
    st.markdown(f"#### {plain(notice['title'])}")
    for section in notice["sections"]:
        st.markdown(f"##### {plain(section['title'])}")
        for kind, content in section["blocks"]:
            if kind == "ul":
                st.markdown("\n".join(f"- {marked(item)}" for item in content))
            elif kind == "h3":
                st.markdown(f"**{plain(content)}**")
            else:
                st.markdown(marked(content))


def save(kind: str, settings: dict, area: str, log_note: str = "") -> None:
    try:
        changed = storage.save_notice_settings(db, org_id, kind, actor, settings, log_note)
        flash(area, "Settings saved. The draft below is updated." if changed
              else "Nothing changed, so nothing was saved.")
        st.rerun()
    except ValueError as error:
        st.error(f"Not saved: {error}", icon=":material/error:")


def draft_and_approval(kind: str, notice: dict, effective_date: str) -> None:
    """Preview, export and approval of one notice."""
    versions = storage.list_notice_versions(db, org_id, kind)
    body = nt.to_markdown(notice)
    with card(f"draft_{kind}", "Draft", "check and adapt before you publish it"):
        if versions:
            latest = versions[0]
            changed = nt.changed_since(latest["approved_at"], activities, processors) \
                if kind == nt.PRIVACY else []
            if latest["body"] == body:
                st.markdown(f":green-badge[Approved] Same text as version {latest['version']}, "
                            f"approved by {plain(latest['approved_by'])} on "
                            f"{latest['approved_at'][:10]}.")
            else:
                st.markdown(f":orange-badge[Changed] The draft differs from version "
                            f"{latest['version']} (approved {latest['approved_at'][:10]}). "
                            "Review it and approve a new version.")
            if changed:
                st.warning("Changed in the RoPA or in Processors and transfers since the last "
                           "approved version: " + plain(", ".join(changed)),
                           icon=":material/sync_problem:")
        else:
            st.markdown(":gray-badge[Not approved yet]")
        with st.container(border=True):
            show_draft(notice)
        slug = re.sub(r"[^a-z0-9]+", "-", f"{kind}-notice-{org['name']}".lower()).strip("-")
        left, middle, right, last = st.columns(4)
        left.download_button("Markdown", body, f"{slug}.md", "text/markdown",
                             icon=":material/download:", key=wkey(f"nt_md_{kind}"))
        middle.download_button("HTML (for the website)", nt.to_html(notice), f"{slug}.html",
                               "text/html", icon=":material/download:",
                               key=wkey(f"nt_html_{kind}"))
        right.download_button("PDF", nt.to_pdf(notice), f"{slug}.pdf", "application/pdf",
                              icon=":material/download:", key=wkey(f"nt_pdf_{kind}"))
        with last.popover("Approve this version", icon=":material/verified:"):
            st.markdown("You confirm that you have read this draft and that it matches what "
                        "your organisation does. The text is kept as a numbered version; "
                        "earlier versions stay in the history.")
            if nt.TODO_PATTERN.search(body):
                st.warning("The draft still has parts to complete.", icon=":material/warning:")
            note = st.text_input("Note (optional)", key=wkey(f"nt_note_{kind}"),
                                 placeholder="e.g. published on the website on ...")
            if st.button("Approve", type="primary", key=wkey(f"nt_approve_{kind}")):
                try:
                    number = storage.approve_notice(db, org_id, kind, actor, body, note,
                                                    effective_date)
                    flash(f"draft_{kind}", f"Version {number} approved. Publish it yourself, "
                          "for example on your website.")
                    st.rerun()
                except ValueError as error:
                    st.error(f"Not saved: {error}", icon=":material/error:")
        show_flash(f"draft_{kind}")


def language_choice(settings: dict, kind: str) -> str:
    """Notice language, inside the settings form of one notice."""
    languages = list(nx.LANGUAGES)
    return st.selectbox(
        "Language of the notice", languages, index=languages.index(nt.notice_language(settings)),
        format_func=nx.LANGUAGES.get, key=wkey(f"nt_lang_{kind}"),
        help="The tool stays in English. The fixed wording and the choice lists (categories, "
             "legal bases, countries) are written in this language. Texts you typed, in the "
             "RoPA or on this page, are used as typed: give their wording below, under Texts "
             "in the notice language.")


def texts_card(kind: str, notice: dict, settings: dict) -> None:
    """Texts typed in another language than the notice: the person gives the wording for the
    notice. Kept with the notice settings, per language; the RoPA is not changed."""
    lang = notice["lang"]
    stored = nt.overrides_for(settings, lang)
    flagged = notice["foreign_texts"]
    with card(f"texts_{kind}", "Texts in the notice language",
              f"{len(flagged)} to check" if flagged else nx.LANGUAGES[lang],
              expanded=bool(flagged)):
        st.caption(f"The notice is in {nx.LANGUAGES[lang]}. Texts typed in the RoPA, in "
                   "Processors and transfers or on this page are used as typed. Write here how "
                   "each one should read in the notice; the RoPA keeps its own text. The tool "
                   "flags texts that seem to be in another language; it does not translate.")
        show_all = st.toggle("Show all typed texts, not only the flagged ones",
                             key=wkey(f"nt_all_texts_{kind}"))
        originals = list(dict.fromkeys(
            (notice["free_texts"] if show_all else flagged) + list(stored)))
        if not originals:
            st.markdown(":green-badge[In order] No typed text seems to be in another language.")
            return
        rows = pd.DataFrame([{"Text as typed": o, "Text in the notice": stored.get(o, "")}
                             for o in originals],
                            columns=["Text as typed", "Text in the notice"])
        with st.form(wkey(f"nt_texts_form_{kind}"), border=False):
            edited = st.data_editor(
                rows, hide_index=True, width="stretch", key=wkey(f"nt_texts_{kind}"),
                disabled=["Text as typed"], num_rows="fixed")
            submitted = st.form_submit_button("Save texts", type="primary",
                                              icon=":material/save:")
        show_flash(f"texts_{kind}")
        if submitted:
            pairs = [{"original": str(row["Text as typed"]).strip(),
                      "text": "" if row["Text in the notice"] is None
                      else str(row["Text in the notice"]).strip()}
                     for row in edited.to_dict("records")]
            # Keep the wording of texts not shown now (e.g. when only flagged texts are shown).
            kept = [{"original": o, "text": t} for o, t in stored.items() if o not in originals]
            overrides = dict(settings.get("text_overrides") or {})
            overrides[lang] = kept + [p for p in pairs if p["original"] and p["text"]]
            save(kind, {**settings, "text_overrides": overrides}, f"texts_{kind}")


ROW_STYLE = """<style>
[class*="st-key-nt_row"] {border-bottom:1px solid #eef2f7; padding:.3rem 0 .45rem;}
[class*="st-key-nt_row"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {gap:.1rem;}
[class*="st-key-nt_head_"] {border-bottom:2px solid #e2e8f0; padding-bottom:.2rem;}
[class*="st-key-nt_head_"] p {font-weight:600; color:#475569; font-size:.88rem;}
[class*="st-key-nt_row"] [data-testid="stButton"] button {min-height:0; padding:0;
    justify-content:flex-start; text-align:left; color:#1d4ed8;}
[class*="st-key-nt_row"] [data-testid="stButton"] button p {font-size:.9rem;}
[class*="st-key-nt_rowm_"] [data-testid="stButton"] button {color:#9ca3af;}
</style>"""
WIDTHS = [5, 2.6, 1.4]


def open_where(where: str, kind: str) -> None:
    """Go to the place where a point is answered: another page, a tab or a card of this page.
    Another page keeps the session (st.switch_page), so the organisation stays selected."""
    if where == nt.WHERE_ROPA_ORG:
        st.session_state["reg_open_org"] = True
        st.switch_page("modules/ropa.py")
    elif where == nt.WHERE_ROPA:
        st.session_state["reg_from_link"] = True
        st.switch_page("modules/ropa.py")
    elif where == nt.WHERE_PROCESSORS:
        st.switch_page("modules/processors.py")
    elif where == "Tab Cookie notice":
        st.session_state["nt_tab"] = nt.COOKIES
    else:
        st.session_state["nt_focus"] = {nt.WHERE_HERE: f"settings_{kind}",
                                        nt.WHERE_TEXTS: f"texts_{kind}",
                                        nt.WHERE_ADD: "add_activity"}.get(where, "")
        st.session_state["nt_tab"] = kind
    st.rerun()


def status_rows(name: str, kind: str, headers: tuple, rows: list) -> None:
    """A table whose "where" cell is a link. rows: (title, detail, where, status, muted);
    muted rows (done, notes) go last in grey."""
    st.markdown(ROW_STYLE, unsafe_allow_html=True)
    with st.container(key=f"nt_head_{name}"):
        for column, header in zip(st.columns(WIDTHS), headers):
            column.markdown(header)
    for number, (title, detail, where, status, muted) in enumerate(
            sorted(rows, key=lambda row: row[4])):  # stable sort: keeps the order otherwise
        with st.container(key=f"nt_row{'m' if muted else ''}_{name}_{number}"):
            left, middle, right = st.columns(WIDTHS)
            left.markdown(f":gray[{plain(title)}]" if muted else f"**{plain(title)}**")
            if detail:
                left.caption(plain(detail))
            if where:
                if middle.button(where, key=wkey(f"nt_go_{name}_{number}"), type="tertiary",
                                 icon=":material/arrow_outward:",
                                 help="Open the place where you can enter this"):
                    open_where(where, kind)
            else:
                middle.markdown(":gray[-]")
            right.markdown(status)


def guided_table(rows: list) -> None:
    """The course questions: open ones first with what is missing, answered ones below."""
    status_rows("guided", nt.PRIVACY, ("Question", "Where to answer it", "Status"), [
        (r["question"], r["detail"] if r["status"] == "open" else "", r["where"],
         ":orange-badge[Open]" if r["status"] == "open" else ":green[:material/check: Answered]",
         r["status"] != "open") for r in rows])


FINDING_BADGES = {nt.ACTION: ":red-badge[Action needed]", nt.CHECK: ":orange-badge[To check]",
                  nt.INFO: ":gray-badge[Note]"}


def findings_table(kind: str, findings: list) -> None:
    """What is missing: actions, then points to check, then notes in grey."""
    status_rows(f"missing_{kind}", kind, ("What is missing", "Where to fix it", "Status"), [
        (f["text"], f["reference"], f["where"], FINDING_BADGES[f["level"]],
         f["level"] == nt.INFO) for f in findings])


def add_activity_card(has_activities: bool) -> None:
    """Short entry for organisations that keep no full RoPA (it may not be required, OPDo
    art. 24): only what a notice needs. It is saved as a RoPA activity, so nothing is typed
    twice and the entry can be completed in the RoPA later."""
    with card("add_activity", "Add a processing activity", "only what the notice needs",
              expanded=not has_activities):
        st.caption("No full record needed? Describe each activity here in a few words. It is "
                   "saved in the RoPA as a draft entry, where you can complete it later. "
                   "Data processors and countries abroad go in Processors and transfers.")
        with st.form(wkey("nt_add_form"), border=False, clear_on_submit=True):
            left, right = st.columns(2)
            name = left.text_input("Activity", placeholder="e.g. Member management")
            purpose = right.text_input("Purpose (why you use the data)",
                                       placeholder="e.g. manage memberships and fees")
            subjects = left.multiselect("People concerned", rc.subject_order(org["legal_form"]),
                                        format_func=rc.DATA_SUBJECTS.get)
            categories = right.multiselect("Data", list(rc.DATA_CATEGORIES),
                                           format_func=rc.DATA_CATEGORIES.get)
            recipients = left.multiselect(
                "Who receives the data", [k for k in rc.RECIPIENTS if k != "abroad"],
                format_func=rc.RECIPIENTS.get)
            retention = right.text_input("How long you keep it",
                                         placeholder="e.g. membership, then 2 years")
            added = st.form_submit_button("Add activity", icon=":material/add:")
        show_flash("add_activity")
        if added:
            try:
                activity_id = storage.add_activity(
                    db, org_id, actor, name.strip(), purpose.strip(),
                    data_subjects=subjects,
                    data_categories=[{"category": c, "description": "",
                                      "retention": retention.strip()} for c in categories],
                    recipients=[{"type": r, "detail": ""} for r in recipients])
                ref = storage.get_activity(db, org_id, activity_id)["ref"]
                flash("add_activity", f"Activity saved in the RoPA as {ref}. The draft below "
                      "is updated.")
                st.rerun()
            except ValueError as error:
                st.error(f"Not saved: {error}", icon=":material/error:")


with st.container(border=True, key="reg_box"):
    st.markdown('<div class="casebar">Privacy notices</div>', unsafe_allow_html=True)

    if not ui.get_started(db, storage, rc.LEGAL_FORMS):
        st.stop()

    org_id = ui.current_org()
    org = dict(storage.get_organisation(db, org_id))
    actor = ui.current_user()
    activities = storage.list_activities(db, org_id)
    processors = storage.list_processors(db, org_id)
    included = nt.included_activities(activities)
    gdpr = nt.gdpr_applies(org)

    st.markdown(f"Data controller: **{plain(org['name'])}** · GDPR: "
                f"**{nt.ANSWERS.get(org['gdpr_applies'], 'Not sure')}** :gray[(change in RoPA, "
                "tab Organisation)]")
    st.markdown("When you collect personal data, you must tell people who you are, why you "
                "use the data, who receives it and to which countries it goes (FADP art. 19). "
                "These drafts are filled from your **RoPA** and your list of **data "
                "processors**, so the notice matches what you record. Fill in what is missing, "
                "read the draft, approve it, then publish it yourself.")

    privacy_settings = nt.settings_with_defaults(
        nt.PRIVACY, storage.get_notice_settings(db, org_id, nt.PRIVACY))
    cookie_settings = nt.cookie_settings_for(
        org, storage.get_notice_settings(db, org_id, nt.COOKIES))
    privacy = nt.privacy_notice(org, activities, processors, privacy_settings)
    cookie = nt.cookie_notice(org, cookie_settings)

    metrics = st.columns(4)
    metrics[0].metric("Activities in the notice", len(included))
    metrics[1].metric("Data processors", len(processors))
    metrics[2].metric("Privacy notice: action needed",
                      sum(f["level"] == nt.ACTION for f in privacy["findings"]))
    metrics[3].metric("Cookie notice: action needed",
                      sum(f["level"] == nt.ACTION for f in cookie["findings"]))

    tab_names = [":material/policy: Privacy notice", ":material/cookie: Cookie notice",
                 ":material/history: Approved versions"]
    # A link in a table can open the cookie tab: a new key number makes the default apply.
    wanted = st.session_state.pop("nt_tab", None)
    if wanted:
        st.session_state["nt_tab_n"] = st.session_state.get("nt_tab_n", 0) + 1
    tab_privacy, tab_cookie, tab_versions = st.tabs(
        tab_names, default=tab_names[1] if wanted == nt.COOKIES else tab_names[0],
        key=wkey(f"nt_tabs_{st.session_state.get('nt_tab_n', 0)}"))

    with tab_privacy:
        with card("missing_privacy", "What is missing",
                  f"{len(privacy['findings'])} point(s)"):
            show_findings(nt.PRIVACY, privacy["findings"])

        guided = nt.guided_checklist(privacy, privacy_settings)
        answered = sum(r["status"] == "answered" for r in guided)
        with card("guided_privacy", "Questions to answer before writing the notice",
                  f"{answered} of {len(guided)} answered", expanded=answered < len(guided)):
            guided_table(guided)

        with card("settings_privacy", "Notice settings", "what the RoPA does not hold"):
            s = privacy_settings
            with st.form(wkey("nt_privacy_form"), border=False):
                language = language_choice(s, nt.PRIVACY)
                st.markdown("**Scope of the notice**")
                audience = st.text_input(
                    "Who is this notice for?", s["audience"],
                    placeholder="e.g. members, donors, volunteers and visitors of our website")
                activity_names = {a["id"]: f"{a['ref']} · {a['name']}"
                                  for a in nt.included_activities(activities)}
                scope = st.multiselect(
                    "Activities covered", list(activity_names),
                    default=[i for i in s["scope_ids"] if i in activity_names],
                    format_func=activity_names.get, placeholder="All activities of the RoPA",
                    help="Leave empty to cover every activity. Choose some if you publish "
                         "several notices, e.g. one for staff and one for members.")
                st.markdown("**Other information**")
                left, right = st.columns(2)
                website = left.text_input("Website (optional)", s["website"],
                                          placeholder="e.g. www.association.ch")
                contact = right.text_input(
                    "Contact for data protection requests", s["contact"],
                    placeholder=org["contact_email"] or "e-mail or postal address",
                    help="Empty: the e-mail of the organisation is used.")
                keys = list(nt.ANSWERS)
                other = st.radio("Do you also receive data about people from others (a "
                                 "partner, an authority, a public source)?", keys,
                                 index=keys.index(s["other_sources"]), horizontal=True,
                                 format_func=nt.ANSWERS.get,
                                 help="FADP art. 19 para. 3 and 5.")
                sources = st.text_input("If yes, which sources", s["sources_text"],
                                        placeholder="e.g. the social services of the commune")
                automated = st.radio("Is any decision about a person taken solely by a computer, "
                                     "without a person checking it?", keys,
                                     index=keys.index(s["automated"]), horizontal=True,
                                     format_func=nt.ANSWERS.get, help="FADP art. 21.")
                automated_text = st.text_input("If yes, which decisions and how they work",
                                               s["automated_text"])
                law_forum = st.text_area(
                    "Applicable law and place of jurisdiction (optional)", s["law_forum"],
                    height=70, placeholder="e.g. This notice is governed by Swiss law.",
                    help="Optional section. Have a lawyer check any place of jurisdiction: it "
                         "may not bind consumers or employees.")
                effective = st.date_input("Entry into force (date from which this version "
                                          "applies)", date_value(s["effective_date"]),
                                          format="DD.MM.YYYY", help="Empty: today's date.")
                bases = {}
                if gdpr:
                    st.markdown("**Legal basis of each activity (GDPR art. 6 para. 1)**")
                    st.caption("The GDPR asks the notice to give the legal basis of each "
                               "activity (art. 13 para. 1 let. c). The Swiss law does not.")
                    basis_keys = [""] + list(nt.LEGAL_BASES)
                    for activity in included:
                        current = s["legal_bases"].get(str(activity["id"])) or {}
                        left, right = st.columns(2)
                        basis = left.selectbox(
                            f"{activity['ref']} · {activity['name']}", basis_keys,
                            index=basis_keys.index(current.get("basis", "")) if current.get(
                                "basis", "") in basis_keys else 0,
                            format_func=lambda k: nt.LEGAL_BASES.get(k, "Choose"),
                            key=wkey(f"nt_basis_{activity['id']}"))
                        interest = right.text_input(
                            "Legitimate interest (only for let. f)", current.get("interest", ""),
                            key=wkey(f"nt_interest_{activity['id']}"),
                            placeholder="e.g. improve our services, defend our rights")
                        if basis:
                            bases[str(activity["id"])] = {"basis": basis,
                                                          "interest": interest.strip()}
                submitted = st.form_submit_button("Save settings", type="primary",
                                                  icon=":material/save:")
            show_flash("privacy")
            if submitted:
                save(nt.PRIVACY, {
                    **s, "language": language, "website": website.strip(), "contact": contact.strip(),
                    "other_sources": other, "sources_text": sources.strip(),
                    "automated": automated, "automated_text": automated_text.strip(),
                    "legal_bases": bases if gdpr else s["legal_bases"],
                    "effective_date": effective.isoformat() if effective else "",
                    "scope_ids": scope, "audience": audience.strip(),
                    "law_forum": law_forum.strip()}, "privacy")

        texts_card(nt.PRIVACY, privacy, privacy_settings)
        add_activity_card(bool(included))
        draft_and_approval(nt.PRIVACY, privacy, privacy_settings["effective_date"])

    with tab_cookie:
        st.markdown("If your website uses cookies or similar tools (statistics, maps, videos, "
                    "social media buttons), visitors must be told what they do and that they "
                    "can refuse them (LTC art. 45c let. b). Essential cookies need no choice.")
        with card("missing_cookies", "What is missing", f"{len(cookie['findings'])} point(s)"):
            show_findings(nt.COOKIES, cookie["findings"])

        with card("settings_cookies", "Notice settings", "your website and its cookies"):
            s = cookie_settings
            with st.form(wkey("nt_cookie_form"), border=False):
                language = language_choice(s, nt.COOKIES)
                website = st.text_input("Website", s["website"] or privacy_settings["website"],
                                        placeholder="e.g. www.association.ch")
                st.markdown("**Cookies and tools of the website**")
                st.caption("One row per cookie or tool. Find them with your web agency, a "
                           "cookie scanner or the developer tools of your browser.")
                rows = pd.DataFrame([{
                    "Name": c["name"], "Provider": c["provider"],
                    "Category": nt.COOKIE_CATEGORIES.get(c["category"], ""),
                    "Purpose": c["purpose"], "Kept for": c["duration"],
                    "Provider country": c["country"]}
                    for c in nt.clean_cookie_rows(s["cookies"])],
                    columns=["Name", "Provider", "Category", "Purpose", "Kept for",
                             "Provider country"])
                edited = st.data_editor(
                    rows, num_rows="dynamic", hide_index=True, width="stretch",
                    key=wkey("nt_cookie_rows"),
                    column_config={"Category": st.column_config.SelectboxColumn(
                        options=list(nt.COOKIE_CATEGORIES.values()), required=True)})
                refuse = st.multiselect("How visitors can refuse non-essential cookies",
                                        list(nt.REFUSE_METHODS),
                                        default=[k for k in s["refuse"]
                                                 if k in nt.REFUSE_METHODS],
                                        format_func=nt.REFUSE_METHODS.get)
                models = list(nt.CONSENT_MODELS)
                model = st.radio("Non-essential cookies", models,
                                 index=models.index(s["consent_model"]),
                                 format_func=nt.CONSENT_MODELS.get)
                if gdpr:
                    st.markdown(":blue-badge[GDPR applies] Opt-in is preselected. You can still "
                                "choose opt-out, with a reason that is kept in the journal.")
                opt_out_reason = st.text_input(
                    "Reason for opt-out" + (" (required, the GDPR applies)" if gdpr
                                            else " (optional)"), s["opt_out_reason"],
                    placeholder="e.g. the website does not address visitors in the EU")
                st.info(nt.CONSENT_HELP, icon=":material/info:")
                keys = list(nt.ANSWERS)
                left, right = st.columns(2)
                sensitive_site = left.radio(
                    "Does the website deal with health, religion, politics, trade unions or "
                    "social aid?", keys, index=keys.index(s["sensitive_site"]), horizontal=True,
                    format_func=nt.ANSWERS.get, help="Sensitive data, FADP art. 5 let. c.")
                profiling = right.radio(
                    "Do cookies of other providers follow visitors across websites (advertising "
                    "profiles)?", keys, index=keys.index(s["profiling"]), horizontal=True,
                    format_func=nt.ANSWERS.get, help="High-risk profiling, FADP art. 5 let. g.")
                effective = st.date_input("Version date shown in the notice",
                                          date_value(s["effective_date"]), format="DD.MM.YYYY",
                                          help="Empty: today's date.")
                submitted = st.form_submit_button("Save settings", type="primary",
                                                  icon=":material/save:")
            show_flash("cookies")
            if submitted:
                by_label = {label: key for key, label in nt.COOKIE_CATEGORIES.items()}
                cookies = nt.clean_cookie_rows([{
                    "name": row["Name"], "provider": row["Provider"],
                    "category": by_label.get(row["Category"], ""), "purpose": row["Purpose"],
                    "duration": row["Kept for"], "country": row["Provider country"]}
                    for row in edited.to_dict("records")])
                error = nt.opt_out_error(org, model, opt_out_reason)
                reason = opt_out_reason.strip() if model == "opt_out" else ""
                if error:
                    st.error(f"Not saved: {error}", icon=":material/error:")
                else:
                    save(nt.COOKIES, {
                        **s, "language": language, "website": website.strip(), "cookies": cookies, "refuse": refuse,
                        "consent_model": model, "opt_out_reason": reason,
                        "sensitive_site": sensitive_site, "profiling": profiling,
                        "effective_date": effective.isoformat() if effective else ""},
                        "cookies", f"opt-out chosen although the GDPR applies, reason: {reason}"
                        if gdpr and reason else "")

        texts_card(nt.COOKIES, cookie, cookie_settings)
        draft_and_approval(nt.COOKIES, cookie, cookie_settings["effective_date"])
        with card("faq_cookies", "Questions and answers on cookies", expanded=False):
            for question, answer, source in nt.COOKIE_FAQ:
                st.markdown(f"**{question}**")
                st.markdown(answer)
                st.caption(f"Source: {source}")
        st.caption("Swiss rules: LTC art. 45c (telecommunications act, SR 784.10) and the FADP, "
                   "as explained in the FDPIC guide on cookies, version 1.1 of 6 October 2025.")

    with tab_versions:
        st.markdown("Each approved version is kept with its date and the person who approved "
                    "it, so you can show what people were told and when. Versions are never "
                    "changed or deleted; a new approval adds a version.")
        for kind, label in nt.KINDS.items():
            versions = storage.list_notice_versions(db, org_id, kind)
            st.markdown(f"**{label}**")
            if not versions:
                st.caption("No approved version yet.")
                continue
            st.dataframe(pd.DataFrame([{
                "Version": v["version"],
                "Status": "Current" if i == 0 else f"Replaced by version {versions[i - 1]['version']}",
                "Applies from": nt._date_text(v["effective_date"] or v["approved_at"][:10],
                                              date.today()),
                "Approved on": v["approved_at"][:16].replace("T", " "),
                "Approved by": v["approved_by"], "Note": v["note"] or "",
            } for i, v in enumerate(versions)]), hide_index=True, width="stretch")
            for version in versions:
                title = (f"Version {version['version']} · approved {version['approved_at'][:10]}"
                         f" by {version['approved_by']}")
                with st.expander(plain(title)):
                    if version["note"]:
                        st.caption(f"Note: {plain(version['note'])}")
                    st.download_button("Markdown", version["body"],
                                       f"{kind}-notice-v{version['version']}.md",
                                       "text/markdown", icon=":material/download:",
                                       key=wkey(f"nt_v_{kind}_{version['version']}"))
                    st.code(version["body"], language="markdown", wrap_lines=True)
        st.caption(rc.LEGAL_REFERENCES)

scroll_to_focus()
