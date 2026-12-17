"""Castrum DPO, dashboard: where the organisation stands and the one next step.

Computed from the existing modules' data (no separate task list in v1). collect() reads the
database; areas() and next_step() are pure functions. No Streamlit here.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import consent_forms as cf
import dpia as dp
import incidents as inc
import library as lib
import notices
import processors as pr
import security as sec
import storage
import i18n
from i18n import N_

TODO, CHECK, DONE, SOON = "todo", "check", "done", "soon"
STATUS_LABELS = {TODO: N_("To do"), CHECK: N_("To check"), DONE: N_("In order"), SOON: N_("Coming soon")}
STATUS_ORDER = {TODO: 0, CHECK: 1, DONE: 2, SOON: 3}
DUE_SOON_DAYS = 7
NOT_COUNTED = ("gap", "flows")  # cards kept out of the dashboard % (gap: own score; flows:
# a picture of the RoPA and Processors areas, which are counted already)

PAGES = {"wizard": "modules/wizard.py", "ropa": "modules/ropa.py",
         "processors": "modules/processors.py", "notices": "modules/privacy_notices.py",
         "requests": "modules/requests.py", "incidents": "modules/incidents.py",
         "security": "modules/security.py", "dpia": "modules/dpia.py",
         "consent": "modules/consent_forms.py", "library": "modules/documents.py",
         "gap": "modules/gap_analysis.py", "flows": "modules/data_flow.py"}


@dataclass
class Area:
    key: str
    title: str
    status: str
    detail: str
    page: str


@dataclass
class Step:
    text: str
    page: str
    reason: str = ""


def collect(conn, org_id: str) -> dict:
    """Everything the dashboard needs, read once."""
    org = dict(storage.get_organisation(conn, org_id))
    incidents = [i for i in storage.list_incidents(conn, org_id) if i.get("status") != "closed"]
    return {
        "org": org,
        "wizard": storage.get_wizard(conn, org_id),
        "check": storage.latest_register_check(conn, org_id),
        "activities": storage.list_activities(conn, org_id),
        "processors": storage.list_processors(conn, org_id),
        "privacy_versions": storage.list_notice_versions(conn, org_id, notices.PRIVACY),
        "cookie_versions": storage.list_notice_versions(conn, org_id, notices.COOKIES),
        "cookie_settings": storage.get_notice_settings(conn, org_id, notices.COOKIES),
        "cases": [dict(c) for c in storage.list_cases(conn, org_id)],
        "incidents": incidents,
        "incident_notices": {i["id"]: storage.list_notices(conn, org_id, i["id"])
                             for i in incidents},
        "security": storage.security_rows(conn, org_id),
        "dpia": storage.dpia_overview(conn, org_id),
        "consent": storage.consent_overview(conn, org_id),
        "members": storage.list_members(conn, org_id),
        "library": storage.library_context(conn, org_id),
        "template_items": storage.list_template_items(conn, org_id),
        "gap": storage.latest_gap_check(conn, org_id),
    }


def _wizard_results(data: dict) -> list:
    wizard = data.get("wizard") or {}
    return wizard.get("results") or []


def open_dpo_results(data: dict) -> list:
    """Titles of confirmed wizard results that wait for the DPO."""
    return [r["title"] for r in _wizard_results(data) if r.get("status") == "to_review"]


def _result(data: dict, key: str):
    return next((r for r in _wizard_results(data) if r.get("key") == key), None)


def open_cases(data: dict) -> list:
    return [c for c in data["cases"] if c.get("status") != "closed"]


def incident_deadlines(data: dict, now: datetime) -> list:
    """(due, incident) of open incidents that still have a notice to send, soonest first."""
    found = []
    for incident in data["incidents"]:
        due = inc.next_deadline(incident, data["org"], data["incident_notices"].get(
            incident["id"], []), now)
        if due:
            found.append((due, incident))
    return sorted(found, key=lambda item: item[0])


def areas(data: dict, now: datetime = None) -> list:
    now = now or datetime.now()
    today = now.date()
    result = []
    wizard = data.get("wizard")

    # Organisation profile (setup wizard)
    if not wizard:
        result.append(Area("profile", N_("Organisation profile"), TODO,
                           N_("Answer the setup wizard (about one hour)."), PAGES["wizard"]))
    elif wizard["status"] != "confirmed":
        result.append(Area("profile", N_("Organisation profile"), TODO,
                           N_("Finish the setup wizard and confirm the results."), PAGES["wizard"]))
    else:
        waiting = open_dpo_results(data)
        result.append(Area("profile", N_("Organisation profile"), CHECK if waiting else DONE,
                           i18n.fmt(N_('Waiting for your DPO: {join}.'), join=', '.join(waiting)) if waiting else
                           i18n.fmt(N_('Confirmed by {confirmed_by} on {value}.'), confirmed_by=wizard['confirmed_by'], value=(wizard['confirmed_at'] or '')[:10]), PAGES["wizard"]))

    # RoPA
    activities = data["activities"]
    drafts = [a for a in activities if a.get("status") == "draft"]
    if not data["check"] and not activities:
        result.append(Area("ropa", N_("Record of processing activities"), TODO,
                           N_("No activity recorded yet."), PAGES["ropa"]))
    elif drafts:
        sensitive = [a for a in drafts if a.get("sensitive")]
        result.append(Area("ropa", N_("Record of processing activities"), TODO,
                           i18n.fmt(N_("{drafts} draft activity(ies) to review, {sensitive} with sensitive "
                              "data."), drafts=len(drafts), sensitive=len(sensitive))
                           if sensitive else
                           i18n.fmt(N_("{drafts} draft activity(ies) to review."),
                                    drafts=len(drafts)), PAGES["ropa"]))
    else:
        result.append(Area("ropa", N_("Record of processing activities"), DONE,
                           i18n.fmt(N_("{activities} activity in the record.") if len(activities) == 1
                                    else N_("{activities} activities in the record."),
                                    activities=len(activities)), PAGES["ropa"]))

    # Processors and transfers
    levels = [pr.summary(pr.assess(p, data["org"].get("gdpr_applies") or "unsure"))
              for p in data["processors"]]
    actions, checks = levels.count(pr.ACTION), levels.count(pr.CHECK)
    if not data["processors"]:
        result.append(Area("processors", N_("Processors and transfers"), CHECK,
                           N_("No data processor recorded. Most organisations use at least an "
                           "e-mail or cloud service."), PAGES["processors"]))
    else:
        status = TODO if actions else (CHECK if checks else DONE)
        detail = (i18n.fmt(N_('{actions} need action, {checks} to check.'), actions=actions, checks=checks) if actions or checks else
                  i18n.fmt(N_('{processors} data processors in order.'), processors=len(data['processors'])))
        result.append(Area("processors", N_("Processors and transfers"), status, detail,
                           PAGES["processors"]))

    # Privacy notice
    versions = data["privacy_versions"]
    if not versions:
        result.append(Area("privacy_notice", N_("Privacy notice"), TODO,
                           N_("No approved version yet."), PAGES["notices"]))
    else:
        changed = notices.changed_since(versions[0]["approved_at"], activities,
                                        data["processors"])
        result.append(Area("privacy_notice", N_("Privacy notice"), CHECK if changed else DONE,
                           i18n.fmt(N_('{changed} change(s) since version {version}.'), changed=len(changed), version=versions[0]['version'])
                           if changed else f"Version {versions[0]['version']} approved.",
                           PAGES["notices"]))

    # Cookie notice
    cookie = _result(data, "cookie_notice")
    needed = (cookie or {}).get("status") in ("required", "recommended", "to_review") or bool(
        (data["cookie_settings"] or {}).get("website"))
    if data["cookie_versions"]:
        result.append(Area("cookie_notice", N_("Cookie notice"), DONE,
                           f"Version {data['cookie_versions'][0]['version']} approved.",
                           PAGES["notices"]))
    elif needed:
        result.append(Area("cookie_notice", N_("Cookie notice"), TODO,
                           N_("Your website needs a cookie notice."), PAGES["notices"]))

    # Requests and incidents: deadlines running
    cases = open_cases(data)
    soon = [c for c in cases if c.get("due") and
            date.fromisoformat(c["due"]) <= today + timedelta(days=DUE_SOON_DAYS)]
    result.append(Area("requests", N_("Requests from people"), TODO if soon else DONE,
                       i18n.fmt(N_('{cases} open, {soon} due within {due_soon_days} days.'), cases=len(cases), soon=len(soon), due_soon_days=DUE_SOON_DAYS)
                       if cases else N_("No open request."), PAGES["requests"]))
    deadlines = incident_deadlines(data, now)
    if deadlines:
        due, incident = deadlines[0]
        detail = i18n.fmt(N_('{title}: next notice {countdown}.'), title=incident['title'], countdown=inc.countdown(due, now))
    else:
        detail = (i18n.fmt(N_('{incidents} open incident(s), no notice due.'), incidents=len(data['incidents']))
                  if data["incidents"] else N_("No open incident."))
    result.append(Area("incidents", "Incidents", TODO if deadlines else
                       (CHECK if data["incidents"] else DONE), detail, PAGES["incidents"]))

    # Later modules: show what the wizard found
    area = dpia_area(data)
    if area:
        result.append(area)
    if data.get("security") is not None:  # Security module (FADP art. 8, OPDo art. 1 to 5)
        status, detail = sec.dashboard_status(data["security"])
        result.append(Area("security", N_("Security measures"), status, detail, PAGES["security"]))
    if data.get("consent"):  # only when an activity relies on consent (FADP art. 6 para. 6)
        status, detail = cf.dashboard_status(data["consent"])
        result.append(Area("consent", N_("Consent forms"), status, detail, PAGES["consent"]))
    rows = library_rows(data, today)
    if rows is not None:  # Document library (OPDo art. 5; FADP art. 9 para. 1)
        status, detail = lib.dashboard_status(rows)
        result.append(Area("library", N_("Document library"), status, detail, PAGES["library"]))
    if "gap" in data:  # yearly gap analysis; its own score, not counted in the dashboard %
        import gap  # gap reads dashboard.collect, so it is imported here
        status, detail = gap.dashboard_status(data["gap"], today)
        result.append(Area("gap", N_("Gap analysis"), status, detail, PAGES["gap"]))
    if any(a.get("status") != "retired" for a in data.get("activities") or []):
        import dataflow  # data flow map: drawn from the RoPA and the processor list
        status, detail = dataflow.dashboard_status(dataflow.build(
            data["activities"], data.get("processors") or [],
            (data.get("org") or {}).get("gdpr_applies") == "yes"))
        result.append(Area("flows", N_("Data flow map"), status, detail, PAGES["flows"]))
    return sorted(result, key=lambda area: STATUS_ORDER[area.status])


def library_rows(data: dict, today: date):
    """The Document library table (library.Row list), or None when the data has none."""
    context = data.get("library")
    if context is None:
        return None
    return lib.rows(context, context["documents"], context["sessions"], today)


def dpia_area(data: dict):
    """Impact assessments (FADP art. 22): from the DPIA tab; the wizard result says whether
    the area matters before any check is made."""
    rows = data.get("dpia")
    if rows is None:
        return None
    wizard = _result(data, "dpia")
    flagged = bool(wizard and wizard.get("status") in ("required", "to_review"))
    started = any(r["check"] or r["dpia"] for r in rows)
    if not started and not flagged:
        return None
    status, detail = dp.dashboard_status(rows)
    if not started:
        status, detail = TODO, N_("The setup wizard found a possible high risk: check which "
                                "activities need an impact assessment.")
    return Area("dpia", N_("Impact assessment"), status, detail, PAGES["dpia"])


def next_step(data: dict, now: datetime = None) -> Step:
    """The single most important open item, in the order of the design."""
    now = now or datetime.now()
    today = now.date()
    deadlines = incident_deadlines(data, now)
    if deadlines:
        due, incident = deadlines[0]
        return Step(i18n.fmt(N_('Send the notice for the incident "{title}" ({countdown}).'), title=incident['title'], countdown=inc.countdown(due, now)), PAGES["incidents"], N_("A legal deadline runs."))
    cases = sorted((c for c in open_cases(data) if c.get("due")), key=lambda c: c["due"])
    if cases and date.fromisoformat(cases[0]["due"]) <= today + timedelta(days=DUE_SOON_DAYS):
        return Step(i18n.fmt(N_('Answer the request of {requester} (due {due}).'), requester=cases[0]['requester'], due=cases[0]['due']),
                    PAGES["requests"], N_("A legal deadline runs."))
    wizard = data.get("wizard")
    if not wizard or wizard["status"] != "confirmed":
        return Step(N_("Answer the setup wizard and confirm the results."), PAGES["wizard"],
                    N_("It drafts your record, processors and privacy notice."))
    waiting = open_dpo_results(data)
    if waiting:
        return Step(i18n.fmt(N_('Ask your DPO about: {value}.'), value=waiting[0]), PAGES["wizard"],
                    N_("A rule could not decide this on its own."))
    drafts = sorted((a for a in data["activities"] if a.get("status") == "draft"),
                    key=lambda a: not a.get("sensitive"))
    if drafts:
        return Step(i18n.fmt(N_('Review the draft activity "{name}" in the RoPA.'), name=drafts[0]['name']),
                    PAGES["ropa"], N_("Sensitive data first.") if drafts[0].get("sensitive")
                    else N_("Drafts become your record once you set them to Active."))
    gdpr = data["org"].get("gdpr_applies") or "unsure"
    for level in (pr.ACTION, pr.CHECK):
        for processor in data["processors"]:
            findings = pr.assess(processor, gdpr)
            if pr.summary(findings) == level:
                return Step(f"{processor['name']}: {findings[0][1]}", PAGES["processors"],
                            findings[0][2])
    if not data["privacy_versions"]:
        return Step(N_("Read and approve your privacy notice."), PAGES["notices"],
                    N_("FADP art. 19 para. 1 and 2"))
    area = next((a for a in areas(data, now) if a.key == "cookie_notice"
                 and a.status == TODO), None)
    if area:
        return Step(N_("Read and approve your cookie notice."), PAGES["notices"], N_("LTC art. 45c"))
    security_rows = data.get("security")
    if security_rows is not None:
        status, detail = sec.dashboard_status(security_rows)
        if status == TODO:
            return Step(N_("Complete the security checklist."), PAGES["security"],
                        i18n.fmt(N_("{detail} (FADP art. 8)"), detail=detail))
    area = dpia_area(data)
    if area and area.status == TODO:
        return Step(area.detail, PAGES["dpia"], N_("FADP art. 22 para. 1"))
    if data.get("consent"):
        status, detail = cf.dashboard_status(data["consent"])
        if status == TODO:
            return Step(detail, PAGES["consent"], N_("FADP art. 6 para. 6 and 7"))
    return Step(N_("Everything in order for now. Check again when something changes."),
                PAGES["ropa"])


def score(area_list: list) -> tuple:
    """(areas in order, areas counted); "coming soon" areas are not counted."""
    counted = [a for a in area_list if a.status != SOON and a.key not in NOT_COUNTED]
    return sum(a.status == DONE for a in counted), len(counted)
