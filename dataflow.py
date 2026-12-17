"""Castrum DPO, data flow map: where personal data comes from and where it goes.

The map is drawn from what the organisation already entered: the RoPA activities (data
subjects, data categories, sensitive data, recipients, transfers abroad, retention) and the
list of data processors (linked activities, countries, safeguard). Nothing is typed twice.

Four fixed columns, read left to right: People -> Activities -> Who receives it -> Where it is
kept. The colours only show the result of rules that exist already (processors.py and
registre_check.py); this module adds no legal decision.

Pure functions, no Streamlit and no database: build() makes the graph, layout() places it,
dataflow_svg.py draws it and dataflow_export.py writes the PDF.

Legal references (Fedlex, FADP SR 235.1 state 7 July 2025, and EUR-Lex, read on
17 December 2026): FADP art. 12 para. 2 let. c, d, e and g; art. 16 para. 1 and 2; art. 17
para. 1; art. 5 let. c; art. 9 para. 1; GDPR art. 30 para. 1 let. e; art. 45 para. 1;
art. 46 para. 1.
"""
from dataclasses import dataclass, field

import i18n
import processors as pr
import registre_check as rc
from i18n import N_, Joined

PEOPLE, ACTIVITY, RECIPIENT, PLACE = "people", "activity", "recipient", "place"
COLUMNS = (PEOPLE, ACTIVITY, RECIPIENT, PLACE)
COLUMN_TITLES = {PEOPLE: N_("People"), ACTIVITY: N_("Activities"),
                 RECIPIENT: N_("Who receives it"), PLACE: N_("Where it is kept")}
COLUMN_NOTES = {PEOPLE: N_("whose data"), ACTIVITY: N_("RoPA"),
                RECIPIENT: N_("internal, processors, partners"), PLACE: N_("country")}

# Flags on nodes and edges. The colour of each is set in dataflow_svg.STYLE.
SENSITIVE = "sensitive"              # sensitive data, FADP art. 5 let. c
ABROAD = "abroad"                    # a country outside Switzerland
NO_SAFEGUARD = "no_safeguard"        # abroad, not in OPDo annex 1 and no safeguard recorded
TO_CHECK = "to_check"                # possibly abroad, adequate under a condition, country unknown
NOT_LISTED = "not_in_processor_list"  # a processor named in the RoPA but not in the list
NO_RETENTION = "no_retention"        # a data category without a retention period
SAFE = "safe"                        # Switzerland or an adequate country
SELECTED = "selected"                # shown in the details panel (set by the page)

# Levels of the "To fix" list, most urgent first.
ACTION, CHECK, MISSING = "action", "check", "missing"
LEVEL_ORDER = {ACTION: 0, CHECK: 1, MISSING: 2}
LEVEL_LABELS = {ACTION: N_("Action needed"), CHECK: N_("To check"), MISSING: N_("Missing")}

# Above this many activities the page first shows only the flagged ones (decision F8).
LARGE_MAP = 15

# Short names of the data categories, for the small text in the boxes.
SHORT_CATEGORIES = {
    "identity": N_("Identity"), "personal_life": N_("Personal life"),
    "financial": N_("Financial"), "connection": N_("Connection data"),
    "location": N_("Location"), "avs": N_("AVS number"), "other": N_("Other data"),
    "beliefs": N_("Beliefs"), "health": N_("Health"), "genetic": N_("Genetic"),
    "biometric": N_("Biometric"), "prosecution": N_("Prosecution"),
    "social_aid": N_("Social aid"),
}
ALL_CATEGORIES = {**rc.DATA_CATEGORIES, **rc.SENSITIVE_CATEGORIES}

SWITZERLAND_ID = "place:switzerland"
ADEQUATE_ID = "place:adequate"
UNKNOWN_ID = "place:unknown"
INTERNAL = N_("Internal")


@dataclass
class Node:
    """A box of the map. label and sub are English texts (msgids, LazyText or Joined) that the
    drawing translates; link says which record opens: ("ropa", activity id),
    ("processors", processor id) or ("processors", "new")."""

    id: str
    column: str
    label: str
    sub: str = ""
    flags: set = field(default_factory=set)
    link: tuple = None
    details: list = field(default_factory=list)  # (label, value) for the details panel
    categories: tuple = ()  # data category keys (people boxes)
    order: float = 0.0


@dataclass
class Edge:
    """A line between two boxes, with the data categories that travel along it."""

    source: str
    target: str
    flags: set = field(default_factory=set)
    categories: tuple = ()


@dataclass
class Fix:
    """One line of the "To fix" list: a gap in the record that the map shows."""

    level: str
    text: str
    refs: tuple
    link: tuple = None
    node: str = ""


@dataclass
class FlowMap:
    nodes: dict = field(default_factory=dict)   # id -> Node, in insertion order
    edges: list = field(default_factory=list)
    fixes: list = field(default_factory=list)

    def column(self, name: str) -> list:
        return sorted((n for n in self.nodes.values() if n.column == name),
                      key=lambda n: n.order)

    def edges_from(self, node_id: str) -> list:
        return [e for e in self.edges if e.source == node_id]

    def edges_to(self, node_id: str) -> list:
        return [e for e in self.edges if e.target == node_id]


# --- Small helpers --------------------------------------------------------------------------------

def _key(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def _add_node(flow: FlowMap, node: Node) -> Node:
    if node.id not in flow.nodes:
        flow.nodes[node.id] = node
    return flow.nodes[node.id]


def _add_edge(flow: FlowMap, source: str, target: str, flags=(), categories=()) -> Edge:
    for edge in flow.edges:
        if edge.source == source and edge.target == target:
            edge.flags |= set(flags)
            edge.categories = tuple(dict.fromkeys(edge.categories + tuple(categories)))
            return edge
    edge = Edge(source, target, set(flags), tuple(dict.fromkeys(categories)))
    flow.edges.append(edge)
    return edge


def categories_of(activity: dict) -> tuple:
    """The data category keys of an activity, ordinary first, then sensitive."""
    keys = [row.get("category") for row in activity.get("data_categories") or []
            if row.get("category")]
    keys += list(activity.get("sensitive") or [])
    return tuple(dict.fromkeys(keys))


def short_list(keys) -> str:
    """'Identity, Financial' as a Joined text, translated where shown."""
    return Joined(", ", [SHORT_CATEGORIES.get(k, k) for k in keys])


def missing_retention(activity: dict) -> list:
    """Data category keys of the activity with no retention period (FADP art. 12 para. 2
    let. e)."""
    return [row.get("category") for row in activity.get("data_categories") or []
            if row.get("category") and not (row.get("retention") or "").strip()]


def place_of(country: str) -> tuple:
    """(node id, label, flags) of the place box for a country."""
    country = (country or "").strip()
    if not country:
        return UNKNOWN_ID, N_("Not known yet"), {TO_CHECK}
    status, _note = rc.adequacy(country)
    if status == "switzerland":
        return SWITZERLAND_ID, pr.SWITZERLAND, {SAFE}
    if status == "adequate":
        return ADEQUATE_ID, N_("Adequate countries"), {ABROAD, SAFE}
    flags = {ABROAD} | ({TO_CHECK} if status == "conditional" else set())
    return f"place:{_key(country)}", country, flags


def transfer_flags(country: str, safeguard: str) -> set:
    """Flags of a flow to a foreign country, from the rule of Processors and transfers."""
    level, _sentence = pr.country_status(country, safeguard or "")
    return {pr.ACTION: {ABROAD, NO_SAFEGUARD}, pr.CHECK: {ABROAD, TO_CHECK}}.get(level, {ABROAD})


# --- Building the graph -----------------------------------------------------------------------

def build(activities: list, processors: list, gdpr: bool = False) -> FlowMap:
    """The whole map of an organisation. Retired activities are left out. gdpr=True adds the
    GDPR references to the "To fix" list."""
    flow = FlowMap()
    by_name = {_key(p.get("name")): p for p in processors}
    shown = [a for a in activities if a.get("status") != "retired"]
    for activity in shown:
        _activity(flow, activity, processors, by_name, gdpr)
    for processor in processors:
        node_id = f"processor:{processor['id']}"
        if node_id in flow.nodes:
            _processor_places(flow, processor, node_id, gdpr)
    _spread_flags(flow)
    _order(flow)
    flow.fixes.sort(key=lambda fix: LEVEL_ORDER[fix.level])
    return flow


def _activity(flow: FlowMap, activity: dict, processors: list, by_name: dict,
              gdpr: bool) -> None:
    node_id = f"activity:{activity['id']}"
    categories = categories_of(activity)
    sensitive = bool(activity.get("sensitive"))
    flags = {SENSITIVE} if sensitive else set()
    no_retention = missing_retention(activity)
    if no_retention:
        flags.add(NO_RETENTION)
    retention = Joined("; ", [
        i18n.fmt(N_("{category}: {retention}"),
                 category=SHORT_CATEGORIES.get(row["category"], row["category"]),
                 retention=row.get("retention") or N_("not entered"))
        for row in activity.get("data_categories") or [] if row.get("category")])
    _add_node(flow, Node(
        node_id, ACTIVITY, activity["name"],
        sub=(i18n.fmt(N_("{ref} · retention missing"), ref=activity["ref"]) if no_retention
             else activity["ref"]),
        flags=flags, link=("ropa", activity["id"]),
        details=[(N_("Purpose"), activity.get("purpose") or ""),
                 (N_("Data"), short_list(categories) if categories else N_("not entered")),
                 (N_("Retention"), retention or N_("not entered"))]))
    if no_retention:
        flow.fixes.append(Fix(MISSING, i18n.fmt(
            N_("{ref} {name}: no retention period for {categories}"), ref=activity["ref"],
            name=activity["name"], categories=Joined(", ", [SHORT_CATEGORIES.get(k, k)
                                                            for k in no_retention], lower=True)),
            (N_("FADP art. 12 para. 2 let. e"),), ("ropa", activity["id"]), node_id))

    subjects = list(activity.get("data_subjects") or [])
    if not subjects:
        flow.fixes.append(Fix(MISSING, i18n.fmt(
            N_("{ref} {name}: no data subjects entered"), ref=activity["ref"],
            name=activity["name"]), (N_("FADP art. 12 para. 2 let. c"),),
            ("ropa", activity["id"]), node_id))
    for subject in subjects:
        if subject == "other" and (activity.get("data_subjects_note") or "").strip():
            label = activity["data_subjects_note"].strip()
            person_id = f"people:other:{_key(label)}"
        else:
            label = rc.DATA_SUBJECTS.get(subject, subject)
            person_id = f"people:{subject}"
        person = _add_node(flow, Node(person_id, PEOPLE, label))
        person.categories = tuple(dict.fromkeys(person.categories + categories))
        person.sub = short_list(person.categories) if person.categories else ""
        if sensitive:
            person.flags.add(SENSITIVE)
        _add_edge(flow, person_id, node_id, flags & {SENSITIVE}, categories)

    linked, _missing = pr.linked_to_activity(processors, activity)
    for processor in linked:
        _processor_node(flow, processor)
        _add_edge(flow, node_id, f"processor:{processor['id']}", flags & {SENSITIVE},
                  processor.get("data_categories") or categories)
    transfer_names = {_key(t.get("recipient")) for t in activity.get("transfers") or []}
    for row in activity.get("recipients") or []:
        kind, name = row.get("type") or "other", (row.get("detail") or "").strip()
        if kind == "processors":
            if not name:
                continue
            processor = by_name.get(_key(name))
            if processor:
                _processor_node(flow, processor)
                _add_edge(flow, node_id, f"processor:{processor['id']}", flags & {SENSITIVE},
                          categories)
                continue
            target = _add_node(flow, Node(
                f"missing:{_key(name)}", RECIPIENT, name, N_("not in processor list"),
                {NOT_LISTED}, link=("processors", "new"),
                details=[(N_("Named in"), activity["ref"])]))
            target.details = _merge_named_in(target.details, activity["ref"])
            _add_edge(flow, node_id, target.id, flags & {SENSITIVE}, categories)
            if not any(f.node == target.id for f in flow.fixes):
                flow.fixes.append(Fix(MISSING, i18n.fmt(
                    N_("\u201c{name}\u201d is named as a recipient in {ref} but is not in your "
                       "processor list"), name=name, ref=activity["ref"]),
                    (N_("FADP art. 12 para. 2 let. d"), N_("FADP art. 9 para. 1")),
                    ("processors", "new"), target.id))
            if not _transfers_cover(activity, name):
                _add_edge(flow, target.id, UNKNOWN_ID, {TO_CHECK})
                _add_node(flow, Node(UNKNOWN_ID, PLACE, N_("Not known yet"), "", {TO_CHECK}))
            continue
        if kind == "abroad" and _key(name) in transfer_names:
            continue  # drawn from the transfer row, with its country
        label = name or rc.RECIPIENTS.get(kind, kind)
        sub = INTERNAL if kind == "internal" else rc.RECIPIENTS.get(kind, kind)
        target = _add_node(flow, Node(f"{kind}:{_key(label)}", RECIPIENT, label, sub,
                                      link=("ropa", activity["id"])))
        _add_edge(flow, node_id, target.id, flags & {SENSITIVE}, categories)
        if kind != "abroad" and _key(label) not in transfer_names:
            _add_node(flow, Node(SWITZERLAND_ID, PLACE, pr.SWITZERLAND, "", {SAFE}))
            _add_edge(flow, target.id, SWITZERLAND_ID)

    for transfer in activity.get("transfers") or []:
        _transfer(flow, activity, node_id, transfer, flags, categories, by_name, gdpr)


def _merge_named_in(details: list, ref: str) -> list:
    refs = []
    for label, value in details:
        if label == N_("Named in"):
            refs = [r for r in str(value).split(", ") if r]
    if ref not in refs:
        refs.append(ref)
    return [(N_("Named in"), ", ".join(refs))]


def _transfers_cover(activity: dict, name: str) -> bool:
    return any(_key(t.get("recipient")) == _key(name) for t in activity.get("transfers") or [])


def _processor_node(flow: FlowMap, processor: dict) -> Node:
    service = pr.SERVICE_TYPES.get(processor.get("service_type") or "other", "")
    return _add_node(flow, Node(
        f"processor:{processor['id']}", RECIPIENT, processor["name"],
        i18n.fmt(N_("Processor · {ref}"), ref=processor["ref"]),
        link=("processors", processor["id"]),
        details=[(N_("Service"), processor.get("service") or service),
                 (N_("Data it receives"), short_list(processor.get("data_categories"))
                  if processor.get("data_categories") else N_("not entered")),
                 (N_("Kept in"), processor.get("hosting_country") or N_("not entered")),
                 (N_("Agreement"), pr.CONTRACT_STATUS.get(processor.get("contract_status")
                                                          or "missing", ""))]))


def _processor_places(flow: FlowMap, processor: dict, node_id: str, gdpr: bool) -> None:
    status = pr.abroad_status(processor)
    name = processor["name"]
    link = ("processors", processor["id"])
    if status == pr.UNKNOWN:
        _add_node(flow, Node(UNKNOWN_ID, PLACE, N_("Not known yet"), "", {TO_CHECK}))
        _add_edge(flow, node_id, UNKNOWN_ID, {TO_CHECK})
        flow.fixes.append(Fix(CHECK, i18n.fmt(
            N_("{name}: the country where the data is kept is not entered"), name=name),
            (N_("FADP art. 12 para. 2 let. g"), N_("FADP art. 16 para. 1")), link, node_id))
        return
    hosting = (processor.get("hosting_country") or "").strip()
    if hosting and pr.is_switzerland(hosting):
        _add_node(flow, Node(SWITZERLAND_ID, PLACE, pr.SWITZERLAND, "", {SAFE}))
        flags = {TO_CHECK} if status == pr.POSSIBLY_ABROAD else set()
        _add_edge(flow, node_id, SWITZERLAND_ID, flags)
        if status == pr.POSSIBLY_ABROAD:
            flow.fixes.append(Fix(CHECK, i18n.fmt(
                N_("{name}: servers in Switzerland but a provider from {country}; ask who can "
                   "access the data from abroad"), name=name,
                country=processor.get("provider_country") or ""),
                (N_("FADP art. 16 para. 1"),), link, node_id))
    for country in pr.foreign_countries(processor):
        _foreign(flow, node_id, name, country, processor.get("safeguard") or "", link, gdpr)


def _transfer(flow: FlowMap, activity: dict, activity_id: str, transfer: dict, flags: set,
              categories: tuple, by_name: dict, gdpr: bool) -> None:
    name = (transfer.get("recipient") or "").strip() or N_("Recipient abroad")
    country = (transfer.get("country") or "").strip()
    processor = by_name.get(_key(name))
    if processor:
        source = _processor_node(flow, processor).id
        link = ("processors", processor["id"])
    else:
        source = _add_node(flow, Node(
            f"transfer:{_key(name)}", RECIPIENT, name, N_("Recipient abroad"),
            link=("ropa", activity["id"]))).id
        link = ("ropa", activity["id"])
    _add_edge(flow, activity_id, source, flags & {SENSITIVE}, categories)
    if country and pr.is_switzerland(country):
        _add_node(flow, Node(SWITZERLAND_ID, PLACE, pr.SWITZERLAND, "", {SAFE}))
        _add_edge(flow, source, SWITZERLAND_ID)
        return
    _foreign(flow, source, name, country, transfer.get("safeguard") or "", link, gdpr)


def _foreign(flow: FlowMap, source: str, name: str, country: str, safeguard: str, link: tuple,
             gdpr: bool) -> None:
    place_id, label, place_flags = place_of(country)
    place = _add_node(flow, Node(place_id, PLACE, label, "", set(place_flags)))
    if place_id == ADEQUATE_ID:
        countries = [c for c in str(place.sub).split(", ") if c] if place.sub else []
        if country not in countries:
            countries.append(country)
        place.sub = ", ".join(countries)
    edge_flags = transfer_flags(country, safeguard)
    _add_edge(flow, source, place_id, edge_flags)
    if NO_SAFEGUARD in edge_flags:
        refs = (N_("FADP art. 16 para. 2"), N_("FADP art. 12 para. 2 let. g"))
        if gdpr:
            refs += (N_("GDPR art. 30 para. 1 let. e"), N_("GDPR art. 46 para. 1"))
        text = i18n.fmt(N_("{name} ({country}): no safeguard recorded"), name=name,
                        country=country)
        if not any(f.text == text for f in flow.fixes):
            flow.fixes.append(Fix(ACTION, text, refs, link, source))
    elif TO_CHECK in edge_flags:
        _status, note = rc.adequacy(country)
        text = i18n.fmt(N_("{name} ({country}): adequate only under a condition. {note}"),
                        name=name, country=country, note=note)
        if not any(f.text == text for f in flow.fixes):
            flow.fixes.append(Fix(CHECK, text, (N_("FADP art. 16 para. 1"),), link, source))


def _spread_flags(flow: FlowMap) -> None:
    """A box takes the worst flag of the lines leaving it: an activity whose processor sends
    data abroad without a safeguard shows a red line up to that processor."""
    for node in flow.nodes.values():
        if node.column == PLACE:
            if any(NO_SAFEGUARD in e.flags for e in flow.edges_to(node.id)):
                node.flags.add(NO_SAFEGUARD)
    for node in flow.nodes.values():
        if node.column != RECIPIENT:
            continue
        out = set().union(*(e.flags for e in flow.edges_from(node.id))) if flow.edges_from(
            node.id) else set()
        node.flags |= out & {NO_SAFEGUARD, TO_CHECK, ABROAD}
        for edge in flow.edges_to(node.id):
            edge.flags |= out & {NO_SAFEGUARD, TO_CHECK}
            if NOT_LISTED in node.flags:
                edge.flags.add(TO_CHECK)


def _order(flow: FlowMap) -> None:
    """Order the boxes of each column to keep lines short: activities by reference, the other
    columns by the mean position of the boxes they are linked to (barycentre)."""
    activities = [n for n in flow.nodes.values() if n.column == ACTIVITY]
    for index, node in enumerate(activities):
        node.order = index
    for column, neighbours in ((RECIPIENT, flow.edges_to), (PEOPLE, flow.edges_from)):
        for node in (n for n in flow.nodes.values() if n.column == column):
            linked = [flow.nodes[e.target if column == PEOPLE else e.source].order
                      for e in neighbours(node.id)]
            node.order = sum(linked) / len(linked) if linked else len(activities)
    fixed = {SWITZERLAND_ID: -2.0, ADEQUATE_ID: -1.0, UNKNOWN_ID: 10_000.0}
    for node in (n for n in flow.nodes.values() if n.column == PLACE):
        if node.id in fixed:
            node.order = fixed[node.id]
            continue
        linked = [flow.nodes[e.source].order for e in flow.edges_to(node.id)]
        node.order = sum(linked) / len(linked) if linked else 0


# --- Filters ------------------------------------------------------------------------------------

@dataclass
class Filters:
    """What the person chose to see. Empty means everything."""

    activity: str = ""        # node id of one activity
    category: str = ""        # a data category key
    only_abroad: bool = False
    only_sensitive: bool = False
    only_flagged: bool = False  # activities with a red or orange flag (big maps, F8)

    @property
    def active(self) -> bool:
        return bool(self.activity or self.category or self.only_abroad or self.only_sensitive
                    or self.only_flagged)


def _goes_abroad(flow: FlowMap, activity_id: str) -> bool:
    return any(ABROAD in e.flags or NO_SAFEGUARD in e.flags or flow.nodes[e.target].flags & {
        ABROAD} for e in _downstream(flow, activity_id))


def _downstream(flow: FlowMap, activity_id: str) -> list:
    edges = flow.edges_from(activity_id)
    return edges + [e for first in edges for e in flow.edges_from(first.target)]


def flagged(flow: FlowMap, activity_id: str) -> bool:
    """True when the activity, or a flow leaving it, has a red or orange flag."""
    node = flow.nodes[activity_id]
    if node.flags & {NO_RETENTION}:
        return True
    return any(e.flags & {NO_SAFEGUARD, TO_CHECK} for e in _downstream(flow, activity_id))


def apply(flow: FlowMap, filters: Filters) -> FlowMap:
    """A smaller map with only what the filters keep. The "To fix" list is kept whole for the
    boxes still shown."""
    if not filters.active:
        return flow
    keep = []
    for node in flow.column(ACTIVITY):
        if filters.activity and node.id != filters.activity:
            continue
        if filters.only_sensitive and SENSITIVE not in node.flags:
            continue
        if filters.only_abroad and not _goes_abroad(flow, node.id):
            continue
        if filters.only_flagged and not flagged(flow, node.id):
            continue
        if filters.category and not any(filters.category in e.categories
                                        for e in flow.edges_to(node.id) + flow.edges_from(node.id)):
            continue
        keep.append(node.id)
    kept = set(keep)
    edges = [e for e in flow.edges if e.target in kept]
    edges += [e for e in flow.edges if e.source in kept]
    if filters.category:
        edges = [e for e in edges if not e.categories or filters.category in e.categories]
    reached = {e.target for e in edges if e.source in kept}
    later = [e for e in flow.edges if e.source in reached]
    if filters.only_abroad:
        later = [e for e in later if e.target != SWITZERLAND_ID or e.flags & {TO_CHECK}]
        abroad_recipients = {e.source for e in later}
        edges = [e for e in edges if e.source not in kept or e.target in abroad_recipients]
    edges += later
    used = kept | {e.source for e in edges} | {e.target for e in edges}
    small = FlowMap()
    small.nodes = {k: v for k, v in flow.nodes.items() if k in used}
    small.edges = [e for e in flow.edges if e in edges]
    small.fixes = [f for f in flow.fixes if f.node in used]
    return small


# --- Summary for the cards and the Dashboard ---------------------------------------------------------

def counts(flow: FlowMap) -> dict:
    """Numbers for the four cards."""
    return {
        "activities": len(flow.column(ACTIVITY)),
        "no_safeguard": sum(1 for e in flow.edges
                            if NO_SAFEGUARD in e.flags and flow.nodes[e.target].column == PLACE),
        "sensitive": sum(1 for n in flow.column(ACTIVITY) if SENSITIVE in n.flags),
        "to_check": sum(1 for f in flow.fixes if f.level != ACTION),
        "abroad": sum(1 for e in flow.edges
                      if flow.nodes[e.target].column == PLACE and ABROAD in e.flags),
    }


def categories_in(flow: FlowMap) -> list:
    """The data category keys found on the map, in catalogue order (for the filter)."""
    found = {c for e in flow.edges for c in e.categories}
    return [k for k in ALL_CATEGORIES if k in found]


# --- Layout -----------------------------------------------------------------------------------------

@dataclass
class Box:
    node: Node
    x: float
    y: float
    w: float
    h: float


@dataclass
class Layout:
    boxes: dict          # node id -> Box
    lines: list          # (Edge, (x1, y1), (x2, y2))
    width: float
    height: float
    columns: list        # (column key, x, width)


COLUMN_X = (0, 260, 530, 810)
COLUMN_W = (210, 225, 225, 210)
BOX_H, GAP, TOP = 54, 18, 50


def layout(flow: FlowMap) -> Layout:
    """Place the boxes: four columns, each centred on the tallest one. Units are pixels of the
    screen drawing; the PDF scales them."""
    columns = [flow.column(name) for name in COLUMNS]
    tallest = max((len(c) for c in columns), default=0)
    full = tallest * BOX_H + max(tallest - 1, 0) * GAP
    boxes = {}
    for index, nodes in enumerate(columns):
        own = len(nodes) * BOX_H + max(len(nodes) - 1, 0) * GAP
        start = TOP + (full - own) / 2
        for row, node in enumerate(nodes):
            boxes[node.id] = Box(node, COLUMN_X[index], start + row * (BOX_H + GAP),
                                 COLUMN_W[index], BOX_H)
    lines = []
    for edge in flow.edges:
        source, target = boxes.get(edge.source), boxes.get(edge.target)
        if source and target:
            lines.append((edge, (source.x + source.w, source.y + source.h / 2),
                          (target.x, target.y + target.h / 2)))
    return Layout(boxes, lines, COLUMN_X[-1] + COLUMN_W[-1], TOP + full + 10,
                  [(name, COLUMN_X[i], COLUMN_W[i]) for i, name in enumerate(COLUMNS)])


def dashboard_status(flow: FlowMap) -> tuple:
    """(status, detail) of the Dashboard card. Status words are those of dashboard.py:
    "todo" (a flow abroad without a safeguard), "check" (something to check or fill in),
    "done"."""
    numbers = counts(flow)
    if numbers["no_safeguard"]:
        return "todo", i18n.fmt(N_("{count} flow(s) abroad without a safeguard."),
                                count=numbers["no_safeguard"])
    if numbers["to_check"]:
        return "check", i18n.fmt(N_("{count} item(s) to check or fill in on the map."),
                                 count=numbers["to_check"])
    return "done", i18n.fmt(N_("{count} activities drawn, no gap found."),
                            count=numbers["activities"])
