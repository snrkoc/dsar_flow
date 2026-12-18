"""Overview pages: Home, Dashboard and Data flow map.

Every number, status and sentence comes from the core (dashboard.py, progress.py, dataflow.py,
dataflow_svg.py, dataflow_export.py); these routes only translate the texts into the language
of the request and turn Streamlit page files into url paths.
"""
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

import access
import accounts
import dashboard
import dataflow as df
import dataflow_export as dx
import dataflow_svg as sv
import i18n
import progress
import storage

from api import deps

router = APIRouter(prefix="/api/orgs/{org_id}", tags=["overview"])


def _t(request: Request):
    """Translator for this request: catalogue texts into the user's language."""
    lang = deps.request_language(request)
    return lambda value: i18n.translated(value, lang)


# --- Dashboard -------------------------------------------------------------------------------

class NextStep(BaseModel):
    text: str
    reason: str
    page: str


class UrgentItem(BaseModel):
    text: str
    countdown: str
    page: str
    overdue: bool


class OnboardingStep(BaseModel):
    key: str
    title: str
    hint: str
    page: str
    done: bool
    optional: bool


class Onboarding(BaseModel):
    steps: list[OnboardingStep]
    done: int
    total: int
    complete: bool


class TemplateItem(BaseModel):
    id: int
    kind: str
    kind_label: str
    name: str
    hint: str
    page: str


class AreaCard(BaseModel):
    key: str
    title: str
    status: str  # todo, check, done, soon
    status_label: str
    detail: str
    page: str


class Activity(BaseModel):
    when: str
    what: str
    who: str


class Dashboard(BaseModel):
    organisation: str
    percent: int
    in_order: int
    counted: int
    counts: dict[str, int]
    next_step: NextStep
    urgent: list[UrgentItem]
    onboarding: Onboarding
    template_review: list[TemplateItem]
    areas: list[AreaCard]
    recent: list[Activity]
    can_edit: bool


def _onboarding(steps: list, t) -> Onboarding:
    done, total = progress.onboarding_progress(steps)
    return Onboarding(steps=[OnboardingStep(key=s.key, title=t(s.title), hint=t(s.hint),
                                            page=deps.page_path(s.page), done=s.done,
                                            optional=s.optional) for s in steps],
                      done=done, total=total, complete=done == total)


@router.get("/dashboard", response_model=Dashboard)
def get_dashboard(org_id: str, request: Request, role: str = Depends(deps.org_access("read", "dashboard")),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Dashboard:
    """Where the organisation stands: progress, next step, urgent deadlines, first steps,
    template drafts to review, one card per area and recent activity."""
    t = _t(request)
    data = dashboard.collect(conn, org_id)
    area_list = dashboard.areas(data)
    step = dashboard.next_step(data)
    in_order, counted = dashboard.score(area_list)
    counts = progress.status_counts(area_list)
    return Dashboard(
        organisation=data["org"]["name"],
        percent=progress.percent_in_order(area_list), in_order=in_order, counted=counted,
        counts={key: counts[key] for key in (dashboard.TODO, dashboard.CHECK, dashboard.DONE)},
        next_step=NextStep(text=t(step.text), reason=t(step.reason or ""),
                           page=deps.page_path(step.page)),
        urgent=[UrgentItem(text=t(u.text), countdown=t(u.countdown), page=deps.page_path(u.page),
                           overdue=u.overdue) for u in progress.urgent_items(data)],
        onboarding=_onboarding(progress.onboarding_steps(data), t),
        template_review=[TemplateItem(id=r.id, kind=r.kind, kind_label=t(r.kind_label),
                                      name=r.name, hint=t(r.hint), page=deps.page_path(r.page))
                         for r in progress.template_review(data["template_items"])],
        areas=[AreaCard(key=a.key, title=t(a.title), status=a.status,
                        status_label=t(dashboard.STATUS_LABELS[a.status]), detail=t(a.detail),
                        page=deps.page_path(a.page)) for a in area_list],
        recent=[Activity(when=t(when), what=t(what), who=who)
                for when, what, who in progress.recent_activity(conn, org_id, accounts.who)],
        can_edit=role in access.NEEDS["edit"],
    )


class Review(BaseModel):
    decision: str  # "kept" or "dismissed" (sector_templates.check_review)


@router.post("/template-items/{item_id}", status_code=204)
def review_template_item(org_id: str, item_id: int, body: Review,
                         user=Depends(deps.current_user),
                         _role: str = Depends(deps.org_access("edit", "dashboard")),
                         conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Keep a template draft, or mark it "not for us" (storage checks the role again)."""
    storage.review_template_item(conn, org_id, item_id, user["id"], body.decision)
    return Response(status_code=204)


class Home(BaseModel):
    organisation: str
    onboarding: Onboarding


@router.get("/home", response_model=Home)
def get_home(org_id: str, request: Request, _role: str = Depends(deps.org_access("read", "home")),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> Home:
    """The first steps for the Home page (the module cards are fixed texts in the app)."""
    data = dashboard.collect(conn, org_id)
    return Home(organisation=data["org"]["name"],
                onboarding=_onboarding(progress.onboarding_steps(data), _t(request)))


# --- Data flow map ---------------------------------------------------------------------------

class Choice(BaseModel):
    key: str
    label: str


class Applied(BaseModel):
    activity: str
    category: str
    only_abroad: bool
    only_sensitive: bool
    only_flagged: bool


class Column(BaseModel):
    key: str
    title: str
    note: str
    x: float
    w: float


class Look(BaseModel):
    fill: str
    border: str
    width: float
    dashed: bool


class Pill(BaseModel):
    label: str
    background: str
    ink: str


class MapBox(BaseModel):
    id: str
    x: float
    y: float
    w: float
    h: float
    label: str
    sub: str
    look: Look
    pill: Pill | None


class Line(BaseModel):
    d: str  # SVG path of the S-shaped curve
    colour: str
    width: float
    dashed: bool


class LegendItem(BaseModel):
    colour: str
    dashed: bool
    label: str


class MapLayout(BaseModel):
    width: float
    height: float
    columns: list[Column]
    boxes: list[MapBox]
    lines: list[Line]
    legend: list[LegendItem]
    selected_look: Look


class Link(BaseModel):
    page: str  # url path: "ropa" or "processors"
    record: str
    label: str


class NodeDetails(BaseModel):
    id: str
    column: str
    column_title: str
    label: str
    sub: str
    flags: list[str]
    details: list[tuple[str, str]]
    linked_title: str
    linked: list[str]
    link: Link | None


class FixItem(BaseModel):
    level: str
    level_label: str
    text: str
    refs: list[str]
    node: str
    link: Link | None


class DataFlow(BaseModel):
    empty: bool
    counts: dict[str, int]
    activities: list[Choice]
    categories: list[Choice]
    applied: Applied
    total_activities: int
    shown_activities: int
    layout: MapLayout | None
    nodes: list[NodeDetails]
    fixes: list[FixItem]
    first_selected: str


def _link(link, t) -> Link | None:
    if not link:
        return None
    page, record = link
    if page == "ropa":
        label = t(i18n.N_("Open in the RoPA"))
    elif record == "new":
        label = t(i18n.N_("Add to Processors and transfers"))
    else:
        label = t(i18n.N_("Open in Processors and transfers"))
    return Link(page=page, record=str(record), label=label)


def _look(style: tuple) -> Look:
    fill, border, width, dashed = style
    return Look(fill=fill, border=border, width=width, dashed=dashed)


def _flow(conn, org_id: str, filters: df.Filters | None):
    """The whole map and the map with the filters applied (big maps: only flagged first)."""
    org = dict(storage.get_organisation(conn, org_id))
    flow = df.build(storage.list_activities(conn, org_id), storage.list_processors(conn, org_id),
                    org.get("gdpr_applies") == "yes")
    return org, flow, df.apply(flow, filters) if filters else flow


def _filters(activity: str, category: str, only_abroad: bool, only_sensitive: bool,
             only_flagged: bool | None, flow: df.FlowMap) -> df.Filters:
    if only_flagged is None:  # not chosen yet: big maps open on what needs fixing (F8)
        only_flagged = len(flow.column(df.ACTIVITY)) > df.LARGE_MAP
    return df.Filters(activity, category, only_abroad, only_sensitive, only_flagged)


@router.get("/data-flow", response_model=DataFlow)
def get_data_flow(org_id: str, request: Request,
                  activity: str = Query("", max_length=100),
                  category: str = Query("", max_length=100),
                  only_abroad: bool = False, only_sensitive: bool = False,
                  only_flagged: bool | None = None,
                  _role: str = Depends(deps.org_access("read", "data-flow")),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> DataFlow:
    """The map drawn from the RoPA and the processor list, with the filters applied: boxes and
    lines placed by dataflow.layout, colours from dataflow_svg (one style table)."""
    t = _t(request)
    _org, flow, _ = _flow(conn, org_id, None)
    filters = _filters(activity, category, only_abroad, only_sensitive, only_flagged, flow)
    shown = df.apply(flow, filters)
    refs = {f"activity:{a['id']}": a["ref"] for a in storage.list_activities(conn, org_id)}
    activities = [Choice(key=n.id, label=f"{refs.get(n.id, '')} {t(n.label)}".strip())
                  for n in flow.column(df.ACTIVITY)]
    applied = Applied(activity=filters.activity, category=filters.category,
                      only_abroad=filters.only_abroad, only_sensitive=filters.only_sensitive,
                      only_flagged=filters.only_flagged)
    base = dict(counts=df.counts(flow), activities=activities,
                categories=[Choice(key=k, label=t(df.ALL_CATEGORIES[k]))
                            for k in df.categories_in(flow)],
                applied=applied, total_activities=len(activities),
                shown_activities=len(shown.column(df.ACTIVITY)))
    if not activities:
        return DataFlow(empty=True, layout=None, nodes=[], fixes=[], first_selected="", **base)
    plan = df.layout(shown)
    boxes = []
    for node_id, box in plan.boxes.items():
        node = box.node
        pill = sv.pill_of(node)
        boxes.append(MapBox(
            id=node_id, x=box.x, y=box.y, w=box.w, h=box.h, label=t(node.label),
            sub=t(node.sub) if node.sub else "", look=_look(sv.node_style(node.flags)),
            pill=Pill(label=t(sv.PILL_LABELS[pill]), background=sv.STYLE["pill"][pill][0],
                      ink=sv.STYLE["pill"][pill][1]) if pill else None))
    lines = []
    for edge, start, end in sorted(plan.lines, key=lambda line: sv.edge_style(line[0].flags)[1]):
        colour, width, dashed = sv.edge_style(edge.flags)
        a, b, c, d = sv.curve(start, end)
        lines.append(Line(d=f"M{a[0]:.1f},{a[1]:.1f} C{b[0]:.1f},{b[1]:.1f} {c[0]:.1f},"
                            f"{c[1]:.1f} {d[0]:.1f},{d[1]:.1f}", colour=colour, width=width,
                          dashed=dashed))
    layout = MapLayout(
        width=plan.width + 10, height=plan.height,
        columns=[Column(key=k, title=t(df.COLUMN_TITLES[k]), note=t(df.COLUMN_NOTES[k]), x=x, w=w)
                 for k, x, w in plan.columns],
        boxes=boxes, lines=lines,
        legend=[LegendItem(colour=style[0], dashed=style[2], label=t(text))
                for style, text in sv.LEGEND],
        selected_look=_look(sv.STYLE["node"][df.SELECTED]))
    nodes = []
    for node in shown.nodes.values():
        linked_title, linked = "", []
        if node.column == df.PEOPLE:
            linked_title = t(i18n.N_("Activities"))
            linked = [t(shown.nodes[e.target].label) for e in shown.edges_from(node.id)]
        elif node.column == df.PLACE:
            linked_title = t(i18n.N_("Who keeps data here"))
            linked = [t(shown.nodes[e.source].label) for e in shown.edges_to(node.id)]
        nodes.append(NodeDetails(
            id=node.id, column=node.column, column_title=t(df.COLUMN_TITLES[node.column]),
            label=t(node.label), sub=t(node.sub) if node.sub else "", flags=sorted(node.flags),
            details=[(t(label), str(t(value) or "")) for label, value in node.details],
            linked_title=linked_title, linked=linked, link=_link(node.link, t)))
    fixes = [FixItem(level=f.level, level_label=t(df.LEVEL_LABELS[f.level]), text=t(f.text),
                     refs=[t(r) for r in f.refs], node=f.node, link=_link(f.link, t))
             for f in shown.fixes]
    first = next((f.node for f in shown.fixes if f.node in shown.nodes), None)
    activity_column = shown.column(df.ACTIVITY)
    return DataFlow(empty=False, layout=layout, nodes=nodes, fixes=fixes,
                    first_selected=first or (activity_column[0].id if activity_column else ""),
                    **base)


@router.get("/data-flow/export.{kind}")
def export_data_flow(org_id: str, kind: str,
                     activity: str = Query("", max_length=100),
                     category: str = Query("", max_length=100),
                     only_abroad: bool = False, only_sensitive: bool = False,
                     only_flagged: bool | None = None,
                     user=Depends(deps.current_user),
                     _role: str = Depends(deps.org_access("read", "data-flow")),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The map as shown, as PDF (A4 landscape, with the list of things to fix) or SVG, in the
    organisation's document language; written to the audit log."""
    if kind not in ("pdf", "svg"):
        raise deps.ApiError(404, i18n.N_("Not found"), "not_found")
    org, flow, _ = _flow(conn, org_id, None)
    shown = df.apply(flow, _filters(activity, category, only_abroad, only_sensitive,
                                    only_flagged, flow))
    lang = storage.document_language(org)
    if kind == "pdf":
        content, media = dx.to_pdf(org["name"], shown, lang), "application/pdf"
    else:
        content, media = dx.to_svg(df.layout(shown), lang), "image/svg+xml"
    deps.audit_export(conn, org_id, user, f"Data flow map {kind.upper()}")
    name = dx.file_name(date.today(), kind)
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
