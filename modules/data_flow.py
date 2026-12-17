"""Castrum DPO, module Data flow map: where personal data comes from and where it goes.

Drawn from the RoPA and the list of data processors; nothing is entered here. A click on a box
(or the "Selected" list) shows its details and a button to open the record.

Screen only: the graph, flags and layout are in dataflow.py, the drawing in dataflow_svg.py,
the PDF and SVG downloads in dataflow_export.py.
"""
import html
from datetime import date

import streamlit as st

import dataflow as df
import dataflow_export as dx
import dataflow_svg as sv
import storage
import ui
import ui_lang
from ui_lang import _

db = storage.connect()

LEVEL_TONES = {df.ACTION: "red", df.CHECK: "orange", df.MISSING: "orange"}
PAGES = {"ropa": "modules/ropa.py", "processors": "modules/processors.py"}


def wkey(name: str) -> str:
    """Widget key per organisation, so no choice made for one client shows for another."""
    return f"{name}__{ui.current_org()}"


def open_record(link: tuple) -> None:
    """Go to the record behind a box: a RoPA activity or a data processor (or a new one)."""
    page, record = link
    if page == "ropa":
        st.session_state["reg_activity_next"] = record
        st.session_state["reg_from_link"] = True
    else:
        st.session_state["dp_open_next"] = record
    st.switch_page(PAGES[page])


def link_label(link: tuple) -> str:
    page, record = link
    if page == "ropa":
        return _("Open in the RoPA")
    if record == "new":
        return _("Add to Processors and transfers")
    return _("Open in Processors and transfers")


def text(value) -> str:
    """A text of the map in the session's language, escaped for st.markdown."""
    return html.escape(str(ui_lang.tr(value)))


org_id = ui.current_org()
if not org_id:
    st.info(_("Choose or create an organisation in the top bar first."), icon=":material/info:")
    st.stop()

org = dict(storage.get_organisation(db, org_id))
lang = ui_lang.lang()
st.markdown(_('<div class="casebar">Data flow map<span class="casebar-note">Where personal data comes from and where it goes, drawn from your RoPA and processor list.</span></div>'), unsafe_allow_html=True)

activities = storage.list_activities(db, org_id)
processors = storage.list_processors(db, org_id)
flow = df.build(activities, processors, org.get("gdpr_applies") == "yes")
if not flow.column(df.ACTIVITY):
    st.info(_("Nothing to draw yet. The map is drawn from the activities in your RoPA: add your "
              "first activity there."), icon=":material/info:")
    st.page_link("modules/ropa.py", label=_("Open the RoPA"), icon=":material/menu_book:")
    st.stop()

numbers = df.counts(flow)
ui.stat_tiles([
    (numbers["activities"], _("activities on the map"), "blue"),
    (numbers["no_safeguard"], _("flow(s) abroad without a safeguard"),
     "red" if numbers["no_safeguard"] else "green"),
    (numbers["sensitive"], _("activity(ies) with sensitive data"),
     "orange" if numbers["sensitive"] else "gray"),
    (numbers["to_check"], _("item(s) to check or fill in"),
     "orange" if numbers["to_check"] else "green")])

# --- Filters (decision F5) and big maps (F8) ------------------------------------------------------
activity_ids = [n.id for n in flow.column(df.ACTIVITY)]
names = {n.id: ui_lang.tr(n.label) for n in flow.column(df.ACTIVITY)}
refs = {f"activity:{a['id']}": a["ref"] for a in activities}
big = len(activity_ids) > df.LARGE_MAP
if big and wkey("dfm_flagged") not in st.session_state:
    st.session_state[wkey("dfm_flagged")] = True

row = st.columns([2.2, 2.2, 1.4, 1.4, 1.2, 1.2], vertical_alignment="bottom")
chosen_activity = row[0].selectbox(
    _("Activity"), [""] + activity_ids, key=wkey("dfm_activity"),
    format_func=lambda k: _("All activities") if not k else f"{refs.get(k, '')} {names[k]}")
categories = df.categories_in(flow)
chosen_category = row[1].selectbox(
    _("Data"), [""] + categories, key=wkey("dfm_category"),
    format_func=lambda k: _("All data categories") if not k else _(df.ALL_CATEGORIES[k]))
only_abroad = row[2].toggle(_("Only flows abroad"), key=wkey("dfm_abroad"))
only_sensitive = row[3].toggle(_("Only sensitive data"), key=wkey("dfm_sensitive"))
only_flagged = st.session_state.get(wkey("dfm_flagged"), False)
filters = df.Filters(chosen_activity, chosen_category, only_abroad, only_sensitive, only_flagged)
shown = df.apply(flow, filters)

stamp = date.today()
row[4].download_button(
    _("PDF"), dx.to_pdf(org["name"], shown, storage.document_language(org)),
    file_name=dx.file_name(stamp), mime="application/pdf", key="dfm_pdf", width="stretch",
    icon=":material/picture_as_pdf:", on_click=ui.log_export, args=("Data flow map PDF",),
    help=_("The map as shown, with the list of things to fix (A4 landscape)."))
row[5].download_button(
    _("SVG"), dx.to_svg(df.layout(shown), storage.document_language(org)),
    file_name=dx.file_name(stamp, "svg"), mime="image/svg+xml", key="dfm_svg", width="stretch",
    icon=":material/image:", on_click=ui.log_export, args=("Data flow map SVG",),
    help=_("The map as a picture, to put in a presentation or a document."))

if only_flagged:
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.info(_("Showing {shown} of {total} activities: only those with something to fix.").format(
        shown=len(shown.column(df.ACTIVITY)), total=len(activity_ids)), icon=":material/filter_alt:")
    if right.button(_("Show all"), key=wkey("dfm_show_all"), width="stretch"):
        st.session_state[wkey("dfm_flagged")] = False
        st.rerun()

# --- The map and the details panel (F4) -----------------------------------------------------------
node_ids = list(shown.nodes)
pick = wkey("dfm_selected")
if "dfm_next" in st.session_state:  # a click on the map, from the run before
    st.session_state[pick] = st.session_state.pop("dfm_next")
if st.session_state.get(pick) not in node_ids:
    first = next((f.node for f in shown.fixes if f.node in node_ids), None)
    st.session_state[pick] = first or (shown.column(df.ACTIVITY)[0].id if node_ids else None)
selected = st.session_state.get(pick)

main, side = st.columns([3.2, 1.1])
with main:
    with st.container(border=True, key="dfm_map"):
        st.markdown(_('<div class="casebar">Map<span class="casebar-note">click a box to see the details</span></div>'), unsafe_allow_html=True)
        if not node_ids:
            st.info(_("No activity matches these filters."), icon=":material/filter_alt_off:")
        else:
            svg = sv.render(df.layout(shown), lang, selected)
            clicked = ui.clickable_svg(svg, key=f"dfm_svg_map_{org_id}".replace("__", "_"))
            if clicked and clicked in node_ids and clicked != selected:
                st.session_state["dfm_next"] = clicked
                st.rerun()

with side:
    with st.container(border=True, key="dfm_side"):
        if not node_ids:
            st.caption(_("Nothing selected."))
        else:
            column_names = {key: _(title) for key, title in df.COLUMN_TITLES.items()}
            st.selectbox(_("Selected"), node_ids, key=pick,
                         format_func=lambda k: _("{column}: {label}").format(
                             column=column_names[shown.nodes[k].column],
                             label=ui_lang.tr(shown.nodes[k].label)))
            node = shown.nodes[selected]
            pills = []
            if df.NO_SAFEGUARD in node.flags:
                pills.append(ui.pill(_("No safeguard"), "red"))
            elif df.ABROAD in node.flags and df.SAFE not in node.flags:
                pills.append(ui.pill(_("Abroad"), "orange"))
            if df.SENSITIVE in node.flags:
                pills.append(ui.pill(_("Sensitive data"), "orange"))
            if df.NOT_LISTED in node.flags:
                pills.append(ui.pill(_("Not in processor list"), "orange"))
            if df.NO_RETENTION in node.flags:
                pills.append(ui.pill(_("Retention missing"), "orange"))
            st.markdown(f"**{text(node.label)}** " + " ".join(pills), unsafe_allow_html=True)
            if node.sub:
                st.caption(text(node.sub))
            for label, value in node.details:
                st.markdown(f"<div class='dfm-k'>{text(label)}</div><div class='dfm-v'>"
                            f"{text(value) or '–'}</div>", unsafe_allow_html=True)
            if node.column == df.PEOPLE:
                linked = [shown.nodes[e.target] for e in shown.edges_from(node.id)]
                st.markdown(f"<div class='dfm-k'>{text(_('Activities'))}</div><div class='dfm-v'>"
                            + ", ".join(text(n.label) for n in linked) + "</div>",
                            unsafe_allow_html=True)
            if node.column == df.PLACE:
                linked = [shown.nodes[e.source] for e in shown.edges_to(node.id)]
                st.markdown(f"<div class='dfm-k'>{text(_('Who keeps data here'))}</div>"
                            f"<div class='dfm-v'>" + ", ".join(text(n.label) for n in linked)
                            + "</div>", unsafe_allow_html=True)
            for fix in (f for f in shown.fixes if f.node == node.id):
                box = st.error if fix.level == df.ACTION else st.warning
                box(f"**{_(df.LEVEL_LABELS[fix.level])}.** {ui_lang.tr(fix.text)}  \n"
                    + " · ".join(_(r) for r in fix.refs))
            if node.link:
                if st.button(link_label(node.link), key=wkey("dfm_open"), type="primary",
                             icon=":material/open_in_new:", width="stretch"):
                    open_record(node.link)

# --- To fix (open items first) ---------------------------------------------------------------------
with st.container(border=True, key="dfm_fix"):
    st.markdown(_('<div class="casebar">To fix before the map is complete<span class="casebar-note">most urgent first</span></div>'), unsafe_allow_html=True)
    if not shown.fixes:
        st.success(_("Nothing to fix on this map."), icon=":material/check_circle:")
    for index, fix in enumerate(shown.fixes):
        left, right = st.columns([4, 1.3], vertical_alignment="center")
        left.markdown(ui.pill(_(df.LEVEL_LABELS[fix.level]), LEVEL_TONES[fix.level])
                      + f" {text(fix.text)}<span class='dfm-ref'>"
                      + html.escape(" · ".join(_(r) for r in fix.refs)) + "</span>",
                      unsafe_allow_html=True)
        if fix.link and right.button(link_label(fix.link), key=wkey(f"dfm_fix_{index}"),
                                     width="stretch"):
            open_record(fix.link)
