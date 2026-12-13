"""Castrum DPO, dashboard: where the organisation stands and the one next step.

Computed from the existing modules' data (no separate task list in v1). collect() reads the
database; areas() and next_step() are pure functions. No Streamlit here.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import consent_forms as cf
import dpia as dp
import incidents as inc
import notices
import processors as pr
import security as sec
import storage

TODO, CHECK, DONE, SOON = "todo", "check", "done", "soon"
STATUS_LABELS = {TODO: "To do", CHECK: "To check", DONE: "In order", SOON: "Coming soon"}
STATUS_ORDER = {TODO: 0, CHECK: 1, DONE: 2, SOON: 3}
DUE_SOON_DAYS = 7

PAGES = {"wizard": "modules/wizard.py", "ropa": "modules/ropa.py",
         "processors": "modules/processors.py", "notices": "modules/privacy_notices.py",
         "requests": "modules/requests.py", "incidents": "modules/incidents.py",
         "security": "modules/security.py", "dpia": "modules/dpia.py",
         "consent": "modules/consent_forms.py"}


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
        result.append(Area("profile", "Organisation profile", TODO,
                           "Answer the setup wizard (about one hour).", PAGES["wizard"]))
    elif wizard["status"] != "confirmed":
        result.append(Area("profile", "Organisation profile", TODO,
                           "Finish the setup wizard and confirm the results.", PAGES["wizard"]))
    else:
        waiting = open_dpo_results(data)
        result.append(Area("profile", "Organisation profile", CHECK if waiting else DONE,
                           f"Waiting for your DPO: {', '.join(waiting)}." if waiting else
                           f"Confirmed by {wizard['confirmed_by']} on "
                           f"{(wizard['confirmed_at'] or '')[:10]}.", PAGES["wizard"]))

    # RoPA
    activities = data["activities"]
    drafts = [a for a in activities if a.get("status") == "draft"]
    if not data["check"] and not activities:
        result.append(Area("ropa", "Record of processing activities", TODO,
                           "No activity recorded yet.", PAGES["ropa"]))
    elif drafts:
        sensitive = [a for a in drafts if a.get("sensitive")]
        result.append(Area("ropa", "Record of processing activities", TODO,
                           f"{len(drafts)} draft activit{'y' if len(drafts) == 1 else 'ies'} "
                           "to review" + (f", {len(sensitive)} with sensitive data"
                                          if sensitive else "") + ".", PAGES["ropa"]))
    else:
        result.append(Area("ropa", "Record of processing activities", DONE,
                           f"{len(activities)} activit{'y' if len(activities) == 1 else 'ies'} "
                           "in the record.", PAGES["ropa"]))

    # Processors and transfers
    levels = [pr.summary(pr.assess(p, data["org"].get("gdpr_applies") or "unsure"))
              for p in data["processors"]]
    actions, checks = levels.count(pr.ACTION), levels.count(pr.CHECK)
    if not data["processors"]:
        result.append(Area("processors", "Processors and transfers", CHECK,
                           "No data processor recorded. Most organisations use at least an "
                           "e-mail or cloud service.", PAGES["processors"]))
    else:
        status = TODO if actions else (CHECK if checks else DONE)
        detail = (f"{actions} need action, {checks} to check." if actions or checks else
                  f"{len(data['processors'])} data processors in order.")
        result.append(Area("processors", "Processors and transfers", status, detail,
                           PAGES["processors"]))

    # Privacy notice
    versions = data["privacy_versions"]
    if not versions:
        result.append(Area("privacy_notice", "Privacy notice", TODO,
                           "No approved version yet.", PAGES["notices"]))
    else:
        changed = notices.changed_since(versions[0]["approved_at"], activities,
                                        data["processors"])
        result.append(Area("privacy_notice", "Privacy notice", CHECK if changed else DONE,
                           f"{len(changed)} change(s) since version {versions[0]['version']}."
                           if changed else f"Version {versions[0]['version']} approved.",
                           PAGES["notices"]))

    # Cookie notice
    cookie = _result(data, "cookie_notice")
    needed = (cookie or {}).get("status") in ("required", "recommended", "to_review") or bool(
        (data["cookie_settings"] or {}).get("website"))
    if data["cookie_versions"]:
        result.append(Area("cookie_notice", "Cookie notice", DONE,
                           f"Version {data['cookie_versions'][0]['version']} approved.",
                           PAGES["notices"]))
    elif needed:
        result.append(Area("cookie_notice", "Cookie notice", TODO,
                           "Your website needs a cookie notice.", PAGES["notices"]))

    # Requests and incidents: deadlines running
    cases = open_cases(data)
    soon = [c for c in cases if c.get("due") and
            date.fromisoformat(c["due"]) <= today + timedelta(days=DUE_SOON_DAYS)]
    result.append(Area("requests", "Requests from people", TODO if soon else DONE,
                       f"{len(cases)} open, {len(soon)} due within {DUE_SOON_DAYS} days."
                       if cases else "No open request.", PAGES["requests"]))
    deadlines = incident_deadlines(data, now)
    if deadlines:
        due, incident = deadlines[0]
        detail = f"{incident['title']}: next notice {inc.countdown(due, now)}."
    else:
        detail = (f"{len(data['incidents'])} open incident(s), no notice due."
                  if data["incidents"] else "No open incident.")
    result.append(Area("incidents", "Incidents", TODO if deadlines else
                       (CHECK if data["incidents"] else DONE), detail, PAGES["incidents"]))

    # Later modules: show what the wizard found
    area = dpia_area(data)
    if area:
        result.append(area)
    if data.get("security") is not None:  # Security module (FADP art. 8, OPDo art. 1 to 5)
        status, detail = sec.dashboard_status(data["security"])
        result.append(Area("security", "Security measures", status, detail, PAGES["security"]))
    if data.get("consent"):  # only when an activity relies on consent (FADP art. 6 para. 6)
        status, detail = cf.dashboard_status(data["consent"])
        result.append(Area("consent", "Consent forms", status, detail, PAGES["consent"]))
    return sorted(result, key=lambda area: STATUS_ORDER[area.status])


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
        status, detail = TODO, ("The setup wizard found a possible high risk: check which "
                                "activities need an impact assessment.")
    return Area("dpia", "Impact assessment", status, detail, PAGES["dpia"])


def next_step(data: dict, now: datetime = None) -> Step:
    """The single most important open item, in the order of the design."""
    now = now or datetime.now()
    today = now.date()
    deadlines = incident_deadlines(data, now)
    if deadlines:
        due, incident = deadlines[0]
        return Step(f"Send the notice for the incident \"{incident['title']}\" "
                    f"({inc.countdown(due, now)}).", PAGES["incidents"], "A legal deadline runs.")
    cases = sorted((c for c in open_cases(data) if c.get("due")), key=lambda c: c["due"])
    if cases and date.fromisoformat(cases[0]["due"]) <= today + timedelta(days=DUE_SOON_DAYS):
        return Step(f"Answer the request of {cases[0]['requester']} (due {cases[0]['due']}).",
                    PAGES["requests"], "A legal deadline runs.")
    wizard = data.get("wizard")
    if not wizard or wizard["status"] != "confirmed":
        return Step("Answer the setup wizard and confirm the results.", PAGES["wizard"],
                    "It drafts your record, processors and privacy notice.")
    waiting = open_dpo_results(data)
    if waiting:
        return Step(f"Ask your DPO about: {waiting[0]}.", PAGES["wizard"],
                    "A rule could not decide this on its own.")
    drafts = sorted((a for a in data["activities"] if a.get("status") == "draft"),
                    key=lambda a: not a.get("sensitive"))
    if drafts:
        return Step(f"Review the draft activity \"{drafts[0]['name']}\" in the RoPA.",
                    PAGES["ropa"], "Sensitive data first." if drafts[0].get("sensitive")
                    else "Drafts become your record once you set them to Active.")
    gdpr = data["org"].get("gdpr_applies") or "unsure"
    for level in (pr.ACTION, pr.CHECK):
        for processor in data["processors"]:
            findings = pr.assess(processor, gdpr)
            if pr.summary(findings) == level:
                return Step(f"{processor['name']}: {findings[0][1]}", PAGES["processors"],
                            findings[0][2])
    if not data["privacy_versions"]:
        return Step("Read and approve your privacy notice.", PAGES["notices"],
                    "FADP art. 19 para. 1 and 2")
    area = next((a for a in areas(data, now) if a.key == "cookie_notice"
                 and a.status == TODO), None)
    if area:
        return Step("Read and approve your cookie notice.", PAGES["notices"], "LTC art. 45c")
    security_rows = data.get("security")
    if security_rows is not None:
        status, detail = sec.dashboard_status(security_rows)
        if status == TODO:
            return Step("Complete the security checklist.", PAGES["security"],
                        detail + " (FADP art. 8)")
    area = dpia_area(data)
    if area and area.status == TODO:
        return Step(area.detail, PAGES["dpia"], "FADP art. 22 para. 1")
    if data.get("consent"):
        status, detail = cf.dashboard_status(data["consent"])
        if status == TODO:
            return Step(detail, PAGES["consent"], "FADP art. 6 para. 6 and 7")
    return Step("Everything in order for now. Check again when something changes.",
                PAGES["ropa"])


def score(area_list: list) -> tuple:
    """(areas in order, areas counted); "coming soon" areas are not counted."""
    counted = [a for a in area_list if a.status != SOON]
    return sum(a.status == DONE for a in counted), len(counted)
