"""Castrum DPO, audit-ready report: one PDF that shows where an organisation stands.

The report gathers what the other modules already hold (organisation profile, RoPA, data
processors, privacy notices, security measures, DPIA, consent forms, requests, incidents and
the audit log) so that a board, an auditor or the FDPIC can read it without the tool.

Why it exists:
- GDPR art. 5 para. 2 and art. 24 para. 1: the controller must be able to demonstrate
  compliance;
- FADP art. 49 para. 3 and art. 50 para. 1 let. a: in an investigation the FDPIC can ask for
  all information, documents and records of processing activities;
- FADP art. 12 para. 1 and GDPR art. 30 para. 4: the record must exist and be shown on request.

Design (approved 16 December 2026):
- collect() reads the database once; build() is a pure function; to_pdf() draws the PDF with
  fpdf2 and the bundled DejaVu Sans font (Unicode, so French texts will work later).
- A report is a draft until a named Org Admin or DPO / Editor approves it; approve() stores the
  approved PDF with its SHA-256 fingerprint (storage.add_audit_report), drafts are not stored.
- Data minimisation: no name or contact detail of a data subject or of a staff reporter. Requests
  and incidents appear as numbers and references only; names appear only for the persons who
  confirmed or approved something.
No Streamlit here, so another frontend can reuse it.
"""
import hashlib
import i18n
from i18n import N_, pgettext
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

import access
import accounts
import audit
import consent_forms as cf
import dashboard
import dataflow as df
import dataflow_export as dx
import deadlines
import dpia as dp
import gap
import gap_catalogue as gc
import incidents as inc
import library as lib
import notices
import processors as pr
import progress
import registre_check as rc
import registre_export as rx
import security as sec
import security_catalogue as sc
import storage
import wizard_rules as wr

REPORT_VERSION = "2026-12-16"
DEFAULT_MONTHS = 12
DRAFT, APPROVED = "draft", "approved"
TITLE = N_("Data protection compliance report")
FONT_DIR = Path(__file__).parent / "fonts"
FONT = "DejaVu"
LOG_LIST_LIMIT = 20

# Colours (RGB), the same meaning as on the screens: red = to do, orange = to check,
# green = in order, grey = not counted.
COLOURS = {dashboard.TODO: (185, 28, 28), dashboard.CHECK: (194, 65, 12),
           dashboard.DONE: (21, 128, 61), dashboard.SOON: (107, 114, 128)}
TINTS = {dashboard.TODO: (254, 242, 242), dashboard.CHECK: (255, 247, 237),
         dashboard.DONE: (240, 253, 244), dashboard.SOON: (249, 250, 251)}
INK, MUTED, RULE, BRAND = (17, 24, 39), (107, 114, 128), (229, 231, 235), (30, 58, 95)

# Which dashboard areas give the status of which report section.
SECTION_AREAS = {"profile": ("profile",), "ropa": ("ropa",), "processors": ("processors",),
                 "notices": ("privacy_notice", "cookie_notice"), "security": ("security",),
                 "dpia": ("dpia",), "consent": ("consent",), "requests": ("requests",),
                 "incidents": ("incidents",), "library": ("library",), "gap": ("gap",),
                 "flows": ("flows",)}

REQUEST_TYPES = {"access": N_("Access"), "rectification": N_("Rectification"),
                 "erasure": N_("Erasure"), "objection": N_("Objection"),
                 "portability": N_("Data portability")}

REFERENCES = [
    (N_("GDPR art. 5 para. 2; art. 24 para. 1"), N_("Accountability: being able to demonstrate "
     "compliance (where the GDPR applies)")),
    (N_("FADP art. 49 para. 3; art. 50 para. 1 let. a"), N_("The FDPIC may ask for all information, "
     "documents and records of processing activities in an investigation")),
    (N_("FADP art. 12 para. 1 and 2; OPDo art. 24; GDPR art. 30 para. 1 and 4"),
     N_("Record of processing activities, exemption for small organisations, shown on request")),
    (N_("FADP art. 9; art. 16 and 17; OPDo art. 7 and 8"), N_("Data processors and disclosure abroad")),
    (N_("FADP art. 19 para. 1 and 2; GDPR art. 13 and 14"), N_("Duty to inform (privacy notice)")),
    (N_("LTC art. 45c"), N_("Cookies and similar techniques on websites")),
    (N_("FADP art. 8; OPDo art. 1 to 5"), N_("Data security (technical and organisational measures)")),
    (N_("FADP art. 22 and 23; OPDo art. 14; GDPR art. 35 and 36"),
     N_("Data protection impact assessment and consultation")),
    (N_("FADP art. 6 para. 6 and 7; GDPR art. 7"), N_("Consent")),
    (N_("OPDo art. 5 para. 1 to 3; GDPR art. 24 para. 2"),
     N_("Processing regulation and internal data protection policies")),
    (N_("FADP art. 25 para. 7; GDPR art. 12 para. 3"), N_("Deadline to answer a request (30 days, "
     "one month under the GDPR)")),
    (N_("FADP art. 24; OPDo art. 15; GDPR art. 33 and 34"), N_("Data security breaches: notice and "
     "documentation")),
    (N_("OPDo art. 4 para. 4 and 5"), N_("Logging (applied by choice to this tool's audit log)")),
]


@dataclass
class Table:
    header: tuple
    rows: list
    widths: tuple


@dataclass
class Section:
    key: str
    title: str
    status: str = ""             # a dashboard status, or "" when the section has none
    basis: str = ""              # legal references, written in full
    facts: list = field(default_factory=list)       # (label, value)
    paragraphs: list = field(default_factory=list)  # plain sentences
    bullets: list = field(default_factory=list)     # short list items
    tables: list = field(default_factory=list)      # Table
    empty: str = ""              # shown when there is nothing else


@dataclass
class Report:
    org_id: str
    org_name: str
    start: date
    end: date
    generated_at: datetime
    generated_by: str
    status: str = DRAFT
    number: str = ""
    approved_by: str = ""
    approved_at: str = ""
    percent: int = 0
    in_order: int = 0
    counted: int = 0
    counts: dict = field(default_factory=dict)
    urgent: list = field(default_factory=list)       # sentences
    open_items: list = field(default_factory=list)   # (area title, status, detail)
    sections: list = field(default_factory=list)     # Section
    fiches: list = field(default_factory=list)       # (heading, [(label, value)])
    flow_map: object = None                          # dataflow.FlowMap, drawn as an appendix
    lang: str = i18n.DEFAULT                         # the organisation's document language

    @property
    def approved(self) -> bool:
        return self.status == APPROVED


# --- Period ------------------------------------------------------------------------------------

def default_period(today: date = None) -> tuple:
    """(start, end): the last 12 months up to today."""
    today = today or date.today()
    return deadlines.add_months(today, -DEFAULT_MONTHS), today


def check_period(start: date, end: date) -> tuple:
    if start > end:
        raise ValueError(N_("The start of the period must be before its end"))
    return start, end


def in_period(moment: str, start: date, end: date) -> bool:
    """True when an ISO date or date-time string falls in the period (both days included)."""
    try:
        day = date.fromisoformat((moment or "")[:10])
    except ValueError:
        return False
    return start <= day <= end


# --- Reading the database ----------------------------------------------------------------------

def collect(conn, org_id: str, start: date, end: date, include_fiches: bool = False) -> dict:
    """Everything the report needs, read once. Account ids are turned into names here."""
    check_period(start, end)
    data = dashboard.collect(conn, org_id)
    for activity in data["activities"]:
        activity["updated_by"] = accounts.who(conn, activity.get("updated_by"))
    all_incidents = storage.list_incidents(conn, org_id)
    entries = [dict(row) for row in audit.entries(conn, org_id=org_id, limit=1_000_000)]
    for entry in entries:
        entry["who"] = accounts.who(conn, entry["user_id"]) if entry["user_id"] else ""
        entry["action"] = accounts.humanize(conn, entry["action"])
    data.update({
        "start": start, "end": end, "include_fiches": include_fiches,
        "all_incidents": all_incidents,
        "all_notices": {i["id"]: storage.list_notices(conn, org_id, i["id"])
                        for i in all_incidents},
        "all_cases": [dict(c) for c in storage.list_cases(conn, org_id)],
        "dpias": storage.list_dpias(conn, org_id),
        "consent_forms": storage.list_consent_forms(conn, org_id),
        "security_context": storage.security_context(conn, org_id),
        "audit": entries,
        "chain_break": audit.verify_chain(conn),
        "logging": access.enforced(conn),
        "member_roles": [m["role"] for m in data["members"] if m["active"]],
    })
    data["answers"] = {c["id"]: storage.answer_summary(conn, c["id"]) for c in data["all_cases"]}
    if include_fiches:
        rows = data["security"]
        data["fiches"] = [dict(a, security_text=sec.ropa_text(
            rows, a["id"], storage.document_language(data["org"])))
                          for a in data["activities"] if a.get("status") != "retired"]
    return data


# --- Building the report (pure) -----------------------------------------------------------------

def _worst(statuses) -> str:
    statuses = [s for s in statuses if s]
    return min(statuses, key=lambda s: dashboard.STATUS_ORDER[s]) if statuses else ""


def _plural(count: int, word: str, plural: str = None) -> str:
    return f"{count} {word if count == 1 else (plural or word + 's')}"


def _area_detail(area, data: dict, now: datetime) -> str:
    """The dashboard sentence, without anything that could name a person (incident titles)."""
    if area.key == "incidents":
        deadlines_ = dashboard.incident_deadlines(data, now)
        if deadlines_:
            due, incident = deadlines_[0]
            return i18n.fmt(N_('{ref}: next notice {countdown}.'), ref=incident['ref'], countdown=inc.countdown(due, now))
    return area.detail


def _urgent(data: dict, now: datetime) -> list:
    """Legal deadlines running, with references only (no names)."""
    found = []
    for due, incident in dashboard.incident_deadlines(data, now):
        found.append(i18n.fmt(N_('Incident {ref}: a notice is due {countdown}.'), ref=incident['ref'], countdown=inc.countdown(due, now)))
    today = now.date()
    for case in sorted(dashboard.open_cases(data), key=lambda c: c.get("due") or ""):
        if not case.get("due"):
            continue
        days = (date.fromisoformat(case["due"]) - today).days
        if days <= dashboard.DUE_SOON_DAYS:
            when = (i18n.fmt(N_('overdue by {plural}'), plural=_plural(-days, 'day')) if days < 0 else
                    N_("due today") if days == 0 else i18n.fmt(N_('due in {plural}'), plural=_plural(days, 'day')))
            found.append(i18n.fmt(N_('Request no. {id}: the answer is {when} ({due}).'), id=case['id'], when=when, due=case['due']))
    return found


def _profile(data: dict) -> Section:
    org, wizard = data["org"], data.get("wizard")
    section = Section("profile", N_("Organisation profile"),
                      basis=N_("FADP art. 12 para. 2 let. a; GDPR art. 30 para. 1 let. a"))
    section.facts = list(rx.controller_rows(org))
    if not wizard:
        section.facts.append((N_("Setup wizard"), N_("Not answered yet")))
    elif wizard["status"] != "confirmed":
        section.facts.append((N_("Setup wizard"), N_("Answered, results not confirmed yet")))
    else:
        section.facts.append((N_("Setup wizard"), i18n.fmt(N_('Results confirmed by {confirmed_by} on {value} (rules {value2})'), confirmed_by=wizard['confirmed_by'], value=(wizard['confirmed_at'] or '')[:10], value2=wizard.get('rule_version') or '-')))
        results = {r.get("key"): r for r in wizard.get("results") or []}
        for key in progress.LAW_KEYS:
            if key in results:
                section.facts.append((progress.LAW_SHORT[key], wr.STATUS_LABELS.get(
                    results[key]["status"], results[key]["status"])))
        waiting = dashboard.open_dpo_results(data)
        if waiting:
            section.bullets = [i18n.fmt(N_('Waiting for the DPO: {title}'), title=title) for title in waiting]
    roles = data.get("member_roles") or []
    if roles:
        section.facts.append((N_("Team"), ", ".join(
            f"{roles.count(key)} {label}" for key, label in access.ROLES.items()
            if roles.count(key))))
    return section


def _ropa(data: dict) -> Section:
    activities = [a for a in data["activities"] if a.get("status") != "retired"]
    section = Section("ropa", N_("Record of processing activities (RoPA)"),
                      basis=N_("FADP art. 12 para. 1 and 2; OPDo art. 24; GDPR art. 30 para. 1 "
                            "and 4"))
    drafts = [a for a in activities if a.get("status") == "draft"]
    section.facts = [
        (N_("Activities"), str(len(activities))),
        (N_("Active / draft"), f"{len(activities) - len(drafts)} / {len(drafts)}"),
        (N_("With sensitive data"), str(sum(bool(a.get("sensitive")) for a in activities))),
        (N_("Disclosed abroad"), str(sum(bool(a.get("transfers")) for a in activities))),
    ] + rx.check_rows(data.get("check"))  # translated with the rest of the report
    if not activities:
        section.empty = N_("No processing activity recorded yet.")
        return section
    rows = [(a["ref"], a["name"], N_("yes") if a.get("sensitive") else N_("no"),
             ", ".join(t["country"] for t in a.get("transfers") or []) or N_("no"),
             rc.ACTIVITY_STATUSES.get(a["status"], a["status"]), a["updated_at"][:10])
            for a in activities]
    section.tables.append(Table((N_("Ref"), N_("Activity"), N_("Sensitive"), N_("Abroad"), N_("Status"), N_("Updated")),
                                rows, (18, 68, 20, 34, 22, 24)))
    if data.get("include_fiches"):
        section.paragraphs.append(N_("The full record of each activity is in Appendix B."))
    return section


def _processors(data: dict) -> Section:
    section = Section("processors", N_("Processors and transfers"),
                      basis=N_("FADP art. 9, art. 16 and 17; OPDo art. 7 and 8"))
    processors = data["processors"]
    if not processors:
        section.empty = N_("No data processor recorded yet.")
        return section
    gdpr = data["org"].get("gdpr_applies") or rc.UNSURE
    rows, todo = [], []
    levels = []
    for p in processors:
        findings = pr.assess(p, gdpr)
        level = pr.summary(findings)
        levels.append(level)
        abroad = pr.abroad_status(p)
        service = pr.SERVICE_TYPES.get(p["service_type"], p["service_type"])
        rows.append((p["ref"], p["name"], service,
                     pr.ABROAD_LABELS[abroad],
                     pr.CONTRACT_STATUS.get(p["contract_status"], p["contract_status"]),
                     pr.SUMMARY_LABELS[level]))
        if level == pr.ACTION:
            todo.append(f"{p['name']}: {findings[0][1]} ({findings[0][2]})")
    section.facts = [(N_("Data processors"), str(len(processors))),
                     (N_("Action needed"), str(levels.count(pr.ACTION))),
                     (N_("To check"), str(levels.count(pr.CHECK))),
                     (N_("In order"), str(levels.count("ok"))),
                     (N_("Disclosed or possibly disclosed abroad"), str(sum(
                         pr.abroad_status(p) in (pr.ABROAD, pr.POSSIBLY_ABROAD)
                         for p in processors)))]
    section.tables.append(Table((N_("Ref"), N_("Name"), N_("Service"), N_("Where the data goes"), N_("Agreement"),
                                 N_("Status")), rows, (15, 30, 37, 34, 44, 26)))
    section.bullets = todo[:8]
    return section


def _notices(data: dict) -> Section:
    section = Section("notices", N_("Privacy notices"),
                      basis=N_("FADP art. 19 para. 1 and 2; GDPR art. 13 and 14; LTC art. 45c"))
    for label, versions in ((N_("Privacy notice"), data["privacy_versions"]),
                            (N_("Cookie notice"), data["cookie_versions"])):
        if versions:
            latest = versions[0]
            text = i18n.fmt(N_('Version {version} approved by {approved_by} on {value}'), version=latest['version'], approved_by=latest['approved_by'], value=latest['approved_at'][:10])
            if latest.get("effective_date"):
                text += i18n.fmt(N_(', applies from {effective_date}'), effective_date=latest['effective_date'])
        else:
            text = N_("No approved version yet")
        section.facts.append((label, text))
    if data["privacy_versions"]:
        changed = notices.changed_since(data["privacy_versions"][0]["approved_at"],
                                        data["activities"], data["processors"])
        if changed:
            section.paragraphs.append(i18n.fmt(N_('{plural} in the RoPA or the data processors since the last approved privacy notice: check whether the notice needs a new version.'), plural=_plural(len(changed), 'change')))
    return section


def _security(data: dict) -> Section:
    section = Section("security", N_("Security measures (TOMs)"),
                      basis=N_("FADP art. 8; OPDo art. 1 to 5"))
    rows = data.get("security") or []
    if not rows:
        section.empty = N_("The security checklist has not been started.")
        return section
    counts = sec.progress(rows)
    section.facts = [(N_("Essential and legally required measures in place"),
                      i18n.fmt(N_("{done} of {total}"), done=counts["done"], total=counts["total"])),
                     (N_("Partly in place"), str(counts["partly"])),
                     (pgettext("status", "Open"), str(counts["open"])), (N_("Review due"), str(counts["review"]))]
    table = []
    for key, title in sc.AREAS.items():
        mine = [r for r in rows if r["area"] == key and r["status"] != sec.NOT_NEEDED]
        if mine:
            table.append((title, *(str(sum(r["status"] == s for r in mine))
                                   for s in (sec.DONE, sec.PARTLY, sec.OPEN, sec.REVIEW))))
    section.tables.append(Table((N_("Area"), N_("In place"), N_("Partly"), pgettext("status", "Open"), N_("Review due")),
                                table, (74, 28, 28, 28, 28)))
    section.bullets = [text for _level, text, _key in
                       sec.warnings(data["security_context"], rows)][:6]
    return section


def _dpia(data: dict) -> Section:
    section = Section("dpia", N_("Data protection impact assessment (DPIA)"),
                      basis=N_("FADP art. 22 and 23; OPDo art. 14; GDPR art. 35 and 36"))
    rows = data.get("dpia") or []
    if not rows:
        section.empty = N_("No RoPA activity to check yet.")
        return section
    table, states = [], []
    for row in rows:
        state = dp.explain(row)[0]
        states.append(state)
        item = row["dpia"]
        if item:
            detail = i18n.fmt(N_("{ref} version {version}, {status}"), ref=item["ref"],
                              version=item["version"],
                              status=i18n.Joined("", [dp.STATUS_LABELS.get(row["status"],
                                                                           row["status"])],
                                                 lower=True))
            if item.get("result"):
                detail = i18n.fmt(N_("{detail}, remaining risk {risk}"), detail=detail,
                                  risk=i18n.Joined("", [dp.RESIDUAL_LABELS.get(item["result"], "")],
                                                   lower=True))
            if item.get("review_date"):
                detail = i18n.fmt(N_("{detail}, review {date}"), detail=detail,
                                  date=item["review_date"])
            if item.get("result") == dp.RESIDUAL_HIGH:
                detail = i18n.fmt(N_("{detail}. High remaining risk: consult the FDPIC or your "
                                     "data protection adviser (FADP art. 23 para. 1 and 4)"),
                                  detail=detail)
        elif row["check"]:
            detail = i18n.fmt(N_("Checked by {who} on {date}: {result}"),
                              who=row["check"]["confirmed_by"],
                              date=row["check"]["confirmed_at"][:10],
                              result=i18n.Joined("", [dp.RESULT_LABELS[row["check"]["result"]]],
                                                 lower=True))
        else:
            detail = N_("Not checked yet")
        table.append((f"{row['activity']['ref']} {row['activity']['name']}",
                      dp.STATE_LABELS[state], detail))
    counts = dp.summary(rows, states)
    section.facts = [(N_("In order"), str(counts["done"])), (pgettext("status", "Open"), str(counts["open"])),
                     (N_("Not checked yet"), str(counts["to_check"]))]
    section.tables.append(Table((N_("Activity"), N_("State"), N_("Detail")), table, (58, 34, 88)))
    return section


def _consent(data: dict):
    rows = data.get("consent") or []
    forms = data.get("consent_forms") or []
    if not rows and not forms:
        return None
    section = Section("consent", N_("Consent forms"), basis=N_("FADP art. 6 para. 6 and 7; GDPR art. 7"))
    section.facts = [(label, str(sum(f["status"] == key for f in forms)))
                     for key, label in cf.STATUSES.items()]
    table = [(f"{r['activity']['ref']} {r['activity']['name']}",
              cf.STATE_LABELS.get(r["state"], r["state"]),
              i18n.fmt(N_("{ref} {title}, version {version}"), ref=r["form"]["ref"],
                       title=r["form"]["title"], version=r["form"]["version"])
              if r["form"] else "-") for r in rows]
    if table:
        section.tables.append(Table((N_("Activity based on consent"), N_("State"), N_("Form")), table,
                                    (62, 34, 84)))
    return section


def _library(data: dict):
    """Internal documents: what is needed and in order, approved versions with their
    fingerprint, training sessions in the period. Titles typed by people are left out (they
    could name someone): type, reference and provider only."""
    rows = dashboard.library_rows(data, data["now"].date())
    if rows is None:
        return None
    section = Section("library", N_("Document library"),
                      basis=N_("OPDo art. 5 para. 1 to 3; FADP art. 9 para. 1; "
                               "GDPR art. 24 para. 2"))
    done, total = lib.score(rows)
    numbers = lib.counts(rows)
    start, end = data["start"], data["end"]
    sessions = [s for s in data["library"]["sessions"] if in_period(s["day"], start, end)]
    section.facts = [(N_("Needed documents in order"),
                      i18n.fmt(N_("{done} of {total}"), done=done, total=total)),
                     (N_("Reviews due or overdue"), str(numbers["review"])),
                     (N_("Training sessions in the period"),
                      i18n.fmt(N_("{sessions} ({people} people)"), sessions=len(sessions),
                               people=sum(s["participants"] for s in sessions)))]
    table = []
    for row in rows:
        current = (row.document or {}).get("current")
        if not current:
            continue
        kind = lib.BY_KEY.get(row.doc_type, lib.BY_KEY["other"])
        name = (i18n.fmt(N_("{label}: {name}"), label=kind.label, name=row.processor["name"])
                if row.processor else kind.label)
        table.append((row.document["ref"], name, f"v{current['version_no']}",
                      current["approved_at"][:10], row.document.get("next_review") or "-",
                      current["sha256"][:12]))
    if table:
        section.tables.append(Table((N_("Ref"), N_("Document"), N_("Version"), N_("Approved"),
                                     N_("Next review"), N_("SHA-256")), table,
                                    (20, 62, 14, 26, 26, 32)))
    else:
        section.empty = N_("No approved document in the library yet.")
    section.bullets = [i18n.fmt(N_("Missing: {label}"), label=r.label) for r in rows
                       if r.status == lib.MISSING and r.need in (lib.REQUIRED, lib.TO_CHECK)][:8]
    return section


def _gap(data: dict):
    """The latest approved gap analysis: score, gaps by priority, open Critical items."""
    if "gap" not in data:
        return None
    section = Section("gap", N_("Gap analysis"),
                      basis=N_("Good practice under the FADP; GDPR art. 24 para. 1"))
    latest = data["gap"]
    if not latest:
        section.empty = N_("No gap analysis approved yet.")
        return section
    counts = latest.get("counts") or {}
    section.facts = [
        (N_("Latest check"), i18n.fmt(N_("{ref}, approved by {who} on {day}"), ref=latest["ref"],
                                      who=latest["approved_by"],
                                      day=(latest["approved_at"] or "")[:10])),
        (N_("Gap score"), f"{latest['score']}%"),
        (N_("Critical gaps"), str(counts.get("critical", 0))),
        (N_("Important gaps"), str(counts.get("important", 0))),
        (N_("To check with the DPO"), str(counts.get("to_check", 0))),
        (N_("Next check due"), str(gap.next_due(latest["approved_at"]) or "-"))]
    results = gap.from_snapshot(latest.get("snapshot") or [])
    section.bullets = [i18n.fmt(N_("Critical: {title}"), title=r.item.title)
                       for r in gap.action_plan(results)
                       if r.priority == gc.CRITICAL and r.result in gap.GAPS][:8]
    section.paragraphs.append(N_("The score and the gaps are those of the day of approval; the "
                                 "other sections show the state on the day of the report."))
    return section


FLOW_STATUS = {df.NO_SAFEGUARD: N_("No safeguard recorded"), df.TO_CHECK: N_("To check"),
               "": N_("Adequate country or safeguard recorded")}


def _flows(data: dict):
    """Data flows: a summary of the data flow map (the map itself is an appendix)."""
    flow = data.get("flow_map")
    if flow is None:
        return None
    section = Section("flows", N_("Data flows"),
                      basis=N_("FADP art. 12 para. 2 let. c, d and g; FADP art. 16 and 17"))
    if not flow.column(df.ACTIVITY):
        section.empty = N_("No activity in the RoPA yet, so no data flow to draw.")
        return section
    numbers = df.counts(flow)
    section.facts = [(N_("Activities on the map"), str(numbers["activities"])),
                     (N_("Flows abroad"), str(numbers["abroad"])),
                     (N_("Flows abroad without a safeguard"), str(numbers["no_safeguard"])),
                     (N_("Activities with sensitive data"), str(numbers["sensitive"])),
                     (N_("Items to check or fill in"), str(numbers["to_check"]))]
    rows = []
    for edge in flow.edges:
        place = flow.nodes[edge.target]
        if place.column != df.PLACE or df.ABROAD not in edge.flags:
            continue
        status = next((k for k in (df.NO_SAFEGUARD, df.TO_CHECK) if k in edge.flags), "")
        rows.append((flow.nodes[edge.source].label,
                     place.sub if place.id == df.ADEQUATE_ID else place.label,
                     FLOW_STATUS[status]))
    if rows:
        section.tables.append(Table((N_("Recipient"), N_("Country"), N_("Status")), rows,
                                    (60, 60, 60)))
    section.bullets = [i18n.fmt(N_("{level}: {text}"), level=df.LEVEL_LABELS[f.level],
                                text=f.text) for f in flow.fixes[:8]]
    section.paragraphs.append(N_("The map itself is in the appendix."))
    return section


def _requests(data: dict) -> Section:
    start, end = data["start"], data["end"]
    section = Section("requests", N_("Requests from people (DSAR)"),
                      basis=N_("FADP art. 25 para. 7; GDPR art. 12 para. 3"))
    received = [c for c in data["all_cases"] if in_period(c["received"], start, end)]
    answered = [data["answers"][c["id"]] for c in received if data["answers"].get(c["id"])]
    on_time = sum(a["on_time"] for a in answered)
    section.facts = [(N_("Received in the period"), str(len(received))),
                     (N_("Answered within the deadline"), str(on_time)),
                     (N_("Answered after the deadline"), str(len(answered) - on_time))]
    if answered:
        section.facts.append((N_("Average days to answer"),
                              f"{sum(a['days'] for a in answered) / len(answered):.1f}"))
    types = {}
    for case in received:
        label = REQUEST_TYPES.get(case.get("request_type"), "Other")
        types[label] = types.get(label, 0) + 1
    if types:
        section.facts.append(("By type", ", ".join(f"{n} {t.lower()}" for t, n in types.items())))
    still_open = [c for c in data["all_cases"] if c["status"] in storage.OPEN]
    today = data["now"].date()
    section.facts.append((N_("Open now"), str(len(still_open))))
    if still_open:
        table = [(str(c["id"]), REQUEST_TYPES.get(c.get("request_type"), N_("Other")),
                  c["received"], c["due"],
                  N_("Overdue") if date.fromisoformat(c["due"]) < today else N_("Running"))
                 for c in sorted(still_open, key=lambda c: c["due"])]
        section.tables.append(Table((N_("Request no."), N_("Type"), N_("Received"), N_("Due"), N_("Deadline")),
                                    table, (26, 40, 36, 36, 42)))
    section.paragraphs.append(N_("Requests are shown by number only: this report contains no "
                              "name or contact detail of the people who asked."))
    return section


def _duty_text(incident: dict, org: dict, notices_sent: list, kinds: tuple, now: datetime) -> str:
    states = [inc.duty_state(d, notices_sent, now) for d in inc.duties(incident, org, now)
              if d["kind"] in kinds and d["requirement"] != inc.NOT_NEEDED]
    if not states:
        return N_("Not needed")
    for state in ("overdue", "open"):
        if state in states:
            return inc.STATE_LABELS[state]
    return inc.STATE_LABELS["done"] if "done" in states else "-"


def _incidents(data: dict) -> Section:
    start, end, now = data["start"], data["end"], data["now"]
    section = Section("incidents", N_("Incidents (data security breaches)"),
                      basis=N_("FADP art. 24; OPDo art. 15; GDPR art. 33 and 34"))
    shown = [i for i in data["all_incidents"]
             if in_period(i["discovered_at"], start, end) or i.get("status") != "closed"]
    in_period_ = [i for i in shown if in_period(i["discovered_at"], start, end)]
    levels = [inc.risk_level(i) for i in in_period_]
    section.facts = [(N_("Recorded in the period"), str(len(in_period_)))] + [
        (label, str(levels.count(key))) for key, label in inc.RISK_LEVELS.items()] + [
        (N_("Open now"), str(sum(i.get("status") != "closed" for i in data["all_incidents"])))]
    if not shown:
        section.empty = N_("No incident in the period.")
        return section
    table = []
    for i in sorted(shown, key=lambda i: i["discovered_at"]):
        sent = data["all_notices"].get(i["id"], [])
        table.append((i["ref"], i["discovered_at"][:10],
                      inc.CAUSES.get(i.get("cause"), i.get("cause") or ""),
                      inc.RISK_LEVELS.get(inc.risk_level(i), "-") if i.get("risk_confirmed")
                      else i18n.fmt(N_("{risk} (not confirmed)"),
                                    risk=inc.RISK_LEVELS.get(inc.risk_level(i), "-")),
                      _duty_text(i, data["org"], sent, (inc.FDPIC, inc.EU), now),
                      _duty_text(i, data["org"], sent, (inc.PEOPLE,), now),
                      inc.STATUSES.get(i.get("status"), i.get("status") or "")))
    section.tables.append(Table((N_("Ref"), N_("Discovered"), N_("Cause"), N_("Risk"), N_("Authority notice"),
                                 N_("People informed"), N_("Status")), table,
                                (17, 22, 37, 30, 27, 27, 20)))
    section.paragraphs.append(N_("Incidents are shown by reference only. Each one is documented in "
                              "the incident register and kept at least two years "
                              "(OPDo art. 15 para. 4)."))
    return section


LOG_GROUPS = ((N_("Approvals and confirmations"), ("approved", "confirmed")),
              (N_("Exports and downloads"), ("export",)),
              (N_("Deletions"), ("deleted", "removed", "purged")),
              (N_("Team and access changes"), ("member", "role", "support", "invit", "left")))


def log_group(action: str) -> str:
    """The group of an audit entry for the report, or "" for other changes."""
    text = (action or "").lower()
    for title, words in LOG_GROUPS:
        if any(word in text for word in words):
            return title
    return ""


def _activity_log(data: dict) -> Section:
    section = Section("log", N_("Activity log"),
                      basis=N_("OPDo art. 4 para. 4 and 5 (applied by choice); GDPR art. 5 para. 2"))
    if not data.get("logging"):
        section.empty = N_(("Sign-in with personal accounts is not switched on, so no audit log is "
                         "written yet."))
        return section
    start, end = data["start"], data["end"]
    entries = [e for e in data["audit"] if in_period(e["at"], start, end)]
    section.facts = [(N_("Entries in the period"), str(len(entries)))]
    for title, _words in LOG_GROUPS:
        section.facts.append((title, str(sum(log_group(e["action"]) == title for e in entries))))
    if data.get("chain_break") is None:
        section.facts.append((N_("Log intact"), N_("Yes: each entry is linked to the one before by a "
                              "SHA-256 fingerprint, and none was changed or removed")))
    else:
        section.facts.append((N_("Log intact"), i18n.fmt(N_('No: entry {chain_break} does not match. Contact Castrum DPO support'), chain_break=data['chain_break'])))
    # Only organisation-level entries are listed: entries about a request or an incident can
    # hold a person's details and are counted above, not shown.
    notable = [e for e in entries if log_group(e["action"]) and not e.get("object")]
    if notable:
        section.tables.append(Table(
            ("When", "What", "Who"),
            [(e["at"][:16].replace("T", " "), e["action"][:1].upper() + e["action"][1:],
              e["who"] + (" (support)" if e.get("support") else ""))
             for e in notable[:LOG_LIST_LIMIT]], (30, 110, 40)))
    return section


def _action_plan(open_items: list) -> Section:
    section = Section("plan", N_("Action plan"))
    if not open_items:
        section.empty = N_("Nothing open: every area is in order.")
        return section
    section.tables.append(Table((N_("Area"), N_("Status"), N_("What to do")),
                                [(title, dashboard.STATUS_LABELS[status], detail)
                                 for title, status, detail in open_items], (50, 25, 105)))
    return section


def _method(data: dict, report: Report) -> Section:
    wizard = data.get("wizard") or {}
    section = Section("method", N_("How this report was made"))
    section.facts = [
        (N_("Source"), N_("The data recorded in Castrum DPO by the organisation")),
        (N_("Generated"), i18n.fmt(N_("{time} by {who}"),
                                   time=f"{report.generated_at:%Y-%m-%d %H:%M}",
                                   who=report.generated_by)),
        (N_("Period"), i18n.fmt(N_('{start} to {end} (requests, incidents, activity log); the other sections show the state on the day of the report'), start=report.start, end=report.end)),
        (N_("Rules"), i18n.fmt(N_('Report {report_version}, setup wizard {value}, incidents {rule_version}, security catalogue {version}'), report_version=REPORT_VERSION, value=wizard.get('rule_version') or "-", rule_version=inc.RULE_VERSION, version=sec.VERSION)),
        (N_("Status"), i18n.fmt(N_('Approved by {approved_by} on {value}'), approved_by=report.approved_by, value=report.approved_at[:10])
         if report.approved else N_("Draft, not approved")),
    ]
    if report.approved:
        section.paragraphs.append(N_("The SHA-256 fingerprint of this PDF is kept in Castrum DPO "
                                  "and in the activity log, so any later change to the file "
                                  "can be detected."))
    section.paragraphs.append(N_("Legal yes/no checks are made by fixed rules; the persons named "
                              "above confirmed the results. Questions that need judgement go "
                              "to the data protection adviser."))
    return section


def build(data: dict, generated_by: str, now: datetime = None, status: str = DRAFT,
          number: str = "", approved_by: str = "", approved_at: str = "",
          lang: str = i18n.DEFAULT) -> Report:
    """The report as data: sections, rows and statuses, with its texts in the language lang
    (the organisation's document language). Pure: no database, no Streamlit."""
    now = now or datetime.now()
    data = dict(data, now=now)
    area_list = dashboard.areas(data, now)
    in_order, counted = dashboard.score(area_list)
    report = Report(org_id=data["org"]["id"], org_name=data["org"]["name"],
                    start=data["start"], end=data["end"], generated_at=now,
                    generated_by=generated_by, status=status, number=number,
                    approved_by=approved_by, approved_at=approved_at,
                    percent=progress.percent_in_order(area_list), in_order=in_order,
                    counted=counted, counts=progress.status_counts(area_list),
                    urgent=_urgent(data, now), lang=lang)
    report.open_items = [(a.title, a.status, _area_detail(a, data, now)) for a in area_list
                         if a.status in (dashboard.TODO, dashboard.CHECK)]
    status_of = {a.key: a.status for a in area_list}
    if data.get("activities") is not None:
        data["flow_map"] = df.build(data["activities"], data.get("processors") or [],
                                    data["org"].get("gdpr_applies") == "yes")
        report.flow_map = data["flow_map"]
    sections = [_profile(data), _ropa(data), _processors(data), _notices(data),
                _security(data), _dpia(data), _consent(data), _library(data), _gap(data), _flows(data), _requests(data),
                _incidents(data), _activity_log(data), _action_plan(report.open_items)]
    for section in sections:
        if section is not None:
            section.status = _worst(status_of.get(k, "") for k in
                                    SECTION_AREAS.get(section.key, ()))
            report.sections.append(section)
    report.sections.append(_method(data, report))
    if data.get("include_fiches"):
        report.fiches = [(f"{a['ref']} {a['name']}", rx.fiche_rows(a, lang)[2:])
                         for a in data.get("fiches", [])]
    return _in_language(report, lang)


def _in_language(report: Report, lang: str) -> Report:
    """Translate the texts of the report (titles, labels, sentences, table cells), never its
    codes (status, keys) or dates."""
    t = lambda value: i18n.translated(value, lang)  # noqa: E731
    report.urgent = t(report.urgent)
    report.open_items = [(t(title), status, t(detail)) for title, status, detail in report.open_items]
    for section in report.sections:
        section.title, section.basis, section.empty = (t(section.title), t(section.basis),
                                                       t(section.empty))
        section.facts = t(section.facts)
        section.paragraphs, section.bullets = t(section.paragraphs), t(section.bullets)
        section.tables = [Table(t(table.header), t(table.rows), table.widths)
                          for table in section.tables]
    report.fiches = t(report.fiches)
    return report


# --- PDF -------------------------------------------------------------------------------------

class _ReportPDF(FPDF):
    def __init__(self, report: Report):
        super().__init__(format="A4")
        self.report = report
        for style, name in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"),
                            ("I", "DejaVuSans-Oblique.ttf")):
            self.add_font(FONT, style, str(FONT_DIR / name))
        self.set_auto_page_break(True, margin=18)
        self.set_margins(15, 16, 15)
        self.alias_nb_pages()
        self.set_title(f"{self.t(TITLE)} - {report.org_name}")
        self.set_author("Castrum DPO")
        self.set_creator("Castrum DPO")

    def t(self, text):
        """A text of the PDF in the report's language (other values stay as they are)."""
        return i18n.gettext(text, self.report.lang) if isinstance(text, str) else text

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font(FONT, "", 8)
        self.set_text_color(*MUTED)
        label = self.report.number if self.report.approved else self.t(N_("DRAFT"))
        self.cell(0, 5, f"{self.report.org_name} · {self.t(TITLE)} · {label}", align="R",
                  new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*RULE)
        self.line(15, self.get_y() + 1, 195, self.get_y() + 1)
        self.ln(5)
        self.set_text_color(*INK)

    def footer(self):
        self.set_y(-13)
        self.set_font(FONT, "", 8)
        self.set_text_color(*MUTED)
        template = (N_("Castrum DPO · generated {time} · page {page} of {pages}")
                    if self.report.approved else
                    N_("Castrum DPO · generated {time} · draft, not approved · page {page} of "
                       "{pages}"))
        self.cell(0, 5, self.t(template).format(
            time=f"{self.report.generated_at:%Y-%m-%d %H:%M}", page=self.page_no(),
            pages="{nb}"), align="C")
        self.set_text_color(*INK)


def _badge(pdf: FPDF, status: str) -> None:
    """A small coloured status label at the current position."""
    if not status:
        return
    label = pdf.t(dashboard.STATUS_LABELS[status])
    pdf.set_font(FONT, "B", 8)
    width = pdf.get_string_width(label) + 6
    pdf.set_fill_color(*TINTS[status])
    pdf.set_text_color(*COLOURS[status])
    pdf.cell(width, 5.5, label, fill=True, align="C")
    pdf.set_text_color(*INK)


def _heading(pdf: FPDF, number: str, section: Section) -> None:
    if pdf.get_y() > 240:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_fill_color(*BRAND)
    pdf.rect(15, pdf.get_y() + 0.8, 1.6, 6.5, style="F")
    pdf.set_x(19)
    pdf.set_font(FONT, "B", 13)
    pdf.set_text_color(*BRAND)
    title = f"{number}. {pdf.t(section.title)}" if number else pdf.t(section.title)
    pdf.cell(pdf.get_string_width(title) + 4, 8, title)
    pdf.set_text_color(*INK)
    if section.status:
        x, y = pdf.get_x(), pdf.get_y()
        pdf.set_xy(x, y + 1.2)
        _badge(pdf, section.status)
        pdf.set_xy(15, y)
    pdf.ln(9)
    if section.basis:
        pdf.set_font(FONT, "I", 8)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(0, 4.5, pdf.t(N_("Legal basis: {basis}")).format(basis=pdf.t(section.basis)),
                       align="L", new_x="LMARGIN",
                       new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.ln(1)


def _facts(pdf: FPDF, rows: list) -> None:
    if not rows:
        return
    pdf.set_font(FONT, "", 9)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_draw_color(*RULE)
    with pdf.table(col_widths=(62, 118), first_row_as_headings=False, line_height=5,
                   borders_layout="HORIZONTAL_LINES", padding=(1, 2),
                   text_align="LEFT") as table:
        for label, value in rows:
            row = table.row()
            row.cell(str(pdf.t(label)), style=FontFace(emphasis="BOLD"))
            row.cell(str(pdf.t(value)))
    pdf.ln(2)


def _table(pdf: FPDF, table: Table) -> None:
    pdf.set_font(FONT, "", 8)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_draw_color(*RULE)
    heading = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=BRAND)
    with pdf.table(col_widths=table.widths, line_height=4.6, headings_style=heading,
                   borders_layout="SINGLE_TOP_LINE", cell_fill_color=(248, 250, 252),
                   cell_fill_mode="ROWS", padding=(1, 1.5),
                   text_align="LEFT") as grid:
        grid.row([str(pdf.t(h)) for h in table.header])
        for values in table.rows:
            grid.row([str(pdf.t(v)) for v in values])
    pdf.ln(3)


def _text(pdf: FPDF, text: str, size: float = 9, style: str = "") -> None:
    pdf.set_font(FONT, style, size)
    pdf.multi_cell(0, 5, pdf.t(text), align="L", new_x="LMARGIN", new_y="NEXT")


def _bullets(pdf: FPDF, items: list) -> None:
    pdf.set_font(FONT, "", 9)
    for item in items:
        pdf.set_x(18)
        pdf.multi_cell(0, 5, f"•  {pdf.t(item)}", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


def _tiles(pdf: FPDF, items: list) -> None:
    """Count tiles in one row: (number, label, status)."""
    gap, width = 4, (180 - 4 * (len(items) - 1)) / len(items)
    top = pdf.get_y()
    for index, (number, label, status) in enumerate(items):
        x = 15 + index * (width + gap)
        pdf.set_fill_color(*TINTS[status])
        pdf.set_draw_color(*RULE)
        pdf.rect(x, top, width, 19, style="DF", round_corners=True, corner_radius=2)
        pdf.set_xy(x, top + 2)
        pdf.set_font(FONT, "B", 16)
        pdf.set_text_color(*COLOURS[status])
        pdf.cell(width, 8, str(number), align="C")
        pdf.set_xy(x, top + 11)
        pdf.set_font(FONT, "", 8)
        pdf.set_text_color(*INK)
        pdf.cell(width, 5, pdf.t(label), align="C")
    pdf.set_y(top + 23)


def _bar(pdf: FPDF, percent: int, caption: str) -> None:
    percent = max(0, min(100, int(percent)))
    status = (dashboard.DONE if percent >= 80 else dashboard.CHECK if percent >= 40
              else dashboard.TODO)
    top = pdf.get_y()
    pdf.set_font(FONT, "B", 22)
    pdf.set_text_color(*COLOURS[status])
    pdf.cell(32, 12, f"{percent}%")
    pdf.set_font(FONT, "", 10)
    pdf.set_text_color(*INK)
    pdf.cell(0, 12, pdf.t(N_("in order · {caption}")).format(caption=pdf.t(caption)),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_fill_color(*RULE)
    pdf.rect(15, top + 14, 180, 4, style="F", round_corners=True, corner_radius=2)
    if percent:
        pdf.set_fill_color(*COLOURS[status])
        pdf.rect(15, top + 14, 180 * percent / 100, 4, style="F", round_corners=True,
                 corner_radius=2)
    pdf.set_y(top + 23)


def _cover(pdf: FPDF, report: Report) -> None:
    pdf.add_page()
    pdf.set_fill_color(*BRAND)
    pdf.rect(0, 0, 210, 52, style="F")
    pdf.set_xy(15, 14)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(FONT, "", 10)
    pdf.cell(0, 6, pdf.t(N_("Castrum DPO · Swiss data protection")), new_x="LMARGIN",
             new_y="NEXT")
    pdf.set_font(FONT, "B", 20)
    pdf.cell(0, 12, pdf.t(TITLE), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "", 13)
    pdf.cell(0, 8, report.org_name, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.set_y(60)
    facts = [(N_("Period"), i18n.fmt(N_("{start} to {end}"), start=report.start, end=report.end)),
             (N_("Generated"), i18n.fmt(N_("{time} by {who}"),
                                        time=f"{report.generated_at:%Y-%m-%d %H:%M}",
                                        who=report.generated_by))]
    if report.approved:
        facts = [(N_("Report number"), report.number)] + facts + [
            (N_("Approved"), i18n.fmt(N_("by {who} on {date}"), who=report.approved_by,
                                      date=report.approved_at[:10]))]
    _facts(pdf, facts)
    if not report.approved:
        pdf.set_fill_color(*TINTS[dashboard.CHECK])
        pdf.set_text_color(*COLOURS[dashboard.CHECK])
        pdf.set_font(FONT, "B", 10)
        pdf.multi_cell(0, 7, pdf.t(N_("DRAFT: not approved yet. A named Org Admin or DPO / "
                                      "Editor approves the report in Castrum DPO.")), fill=True,
                       new_x="LMARGIN", new_y="NEXT", padding=(1, 3))
        pdf.set_text_color(*INK)
    pdf.ln(4)
    pdf.set_font(FONT, "B", 13)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 8, pdf.t(N_("Summary")), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    _bar(pdf, report.percent, i18n.fmt(N_("{done} of {total} areas"), done=report.in_order,
                                       total=report.counted))
    _tiles(pdf, [(len(report.urgent), N_("Urgent"),
                  dashboard.TODO if report.urgent else dashboard.SOON),
                 (report.counts.get(dashboard.TODO, 0), N_("To do"), dashboard.TODO),
                 (report.counts.get(dashboard.CHECK, 0), N_("To check"), dashboard.CHECK),
                 (report.counts.get(dashboard.DONE, 0), N_("In order"), dashboard.DONE)])
    if report.urgent:
        _text(pdf, N_("Urgent: legal deadlines running"), 10, "B")
        _bullets(pdf, report.urgent)
    if report.open_items:
        _text(pdf, N_("Most important open items"), 10, "B")
        _bullets(pdf, [pdf.t(N_("{title}: {detail}")).format(title=title, detail=detail)
                       for title, _status, detail in report.open_items[:5]])
    else:
        _text(pdf, N_("Every area is in order on the day of this report."))


def to_pdf(report: Report) -> bytes:
    pdf = _ReportPDF(report)
    _cover(pdf, report)
    pdf.add_page()
    numbered = [s for s in report.sections if s.key != "method"]
    for number, section in enumerate(numbered, 1):
        _heading(pdf, str(number), section)
        _facts(pdf, section.facts)
        for paragraph in section.paragraphs:
            _text(pdf, paragraph)
            pdf.ln(1)
        if section.bullets:
            _bullets(pdf, section.bullets)
        for table in section.tables:
            _table(pdf, table)
        if section.empty:
            _text(pdf, section.empty, style="I")
    pdf.add_page()
    _heading(pdf, "", Section("appendix", N_("Appendix A: Legal references and method")))
    _table(pdf, Table((N_("Reference"), N_("Subject")), REFERENCES, (72, 108)))
    method = next(s for s in report.sections if s.key == "method")
    _text(pdf, method.title, 10, "B")
    _facts(pdf, method.facts)
    for paragraph in method.paragraphs:
        _text(pdf, paragraph)
    if report.fiches:
        pdf.add_page()
        _heading(pdf, "", Section("fiches", N_("Appendix B: Record of processing activities")))
        for heading, rows in report.fiches:
            if pdf.get_y() > 235:
                pdf.add_page()
            _text(pdf, heading, 11, "B")
            _facts(pdf, rows)
    if report.flow_map is not None and report.flow_map.column(df.ACTIVITY):
        pdf.add_page(orientation="L")
        title = i18n.fmt(N_("Appendix {letter}: Data flow map"),
                         letter="C" if report.fiches else "B")
        _heading(pdf, "", Section("flow_map", title))
        dx.draw_map(pdf, df.layout(report.flow_map), 15, pdf.get_y() + 2, 267, 150,
                    report.lang)
    return bytes(pdf.output())


def fingerprint(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()


def file_name(report: Report) -> str:
    label = report.number if report.approved else "draft"
    return f"compliance_report_{report.end}_{label}.pdf"


# --- Draft and approval ----------------------------------------------------------------------

def may_generate(conn, org_id: str, user_id: str) -> bool:
    """Org Admin and DPO / Editor generate and approve (any user while sign-in is off)."""
    return not access.enforced(conn) or access.can(conn, org_id, user_id, "edit")


def may_download(conn, org_id: str, user_id: str) -> bool:
    """Viewers may also download approved copies."""
    return not access.enforced(conn) or access.role(conn, org_id, user_id) in (
        "admin", "editor", "viewer")


def draft(conn, org_id: str, actor: str, start: date, end: date,
          include_fiches: bool = False, now: datetime = None) -> tuple:
    """(Report, PDF bytes) of a draft. Nothing is stored; the download is logged by the
    screen when the person clicks it."""
    access.check(conn, org_id, actor, "edit")
    data = collect(conn, org_id, start, end, include_fiches)
    report = build(data, accounts.who(conn, actor), now,
                   lang=storage.document_language(data["org"]))
    return report, to_pdf(report)


def approve(conn, org_id: str, actor: str, start: date, end: date,
            include_fiches: bool = False, now: datetime = None) -> dict:
    """Build the report as approved by `actor`, store the PDF and its fingerprint, write the
    audit entry. Returns the stored row (storage.get_audit_report)."""
    access.check(conn, org_id, actor, "edit")
    now = now or datetime.now()
    data = collect(conn, org_id, start, end, include_fiches)
    number = storage.next_audit_report_number(conn, org_id, now.year)
    report = build(data, accounts.who(conn, actor), now, APPROVED, number,
                   accounts.signature(conn, actor, org_id),
                   now.astimezone().isoformat(timespec="seconds"),
                   lang=storage.document_language(data["org"]))
    pdf_bytes = to_pdf(report)
    report_id = storage.add_audit_report(
        conn, org_id, actor, number=number, period_start=start.isoformat(),
        period_end=end.isoformat(), approved_by=report.approved_by,
        approved_at=report.approved_at, sha256=fingerprint(pdf_bytes), pdf=pdf_bytes,
        rule_version=REPORT_VERSION, with_fiches=include_fiches)
    return storage.get_audit_report(conn, org_id, report_id)
