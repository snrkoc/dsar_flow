"""Castrum DPO, progress: the onboarding checklist, urgent deadlines, the wizard result summary
and recent activity, shared by the Home, Dashboard and Setup wizard screens.

Pure functions over the data that dashboard.collect() reads (plus the audit log for recent
activity). No Streamlit here, so another frontend can reuse it.
"""
from dataclasses import dataclass
from datetime import date, datetime

import audit
import dashboard
import incidents as inc
import library as lib
import sector_templates as stpl
import wizard_rules as wr
import i18n
from i18n import N_, pgettext

MEMBERS_PAGE = "modules/members.py"
ORG_PAGE = "modules/ropa.py"


@dataclass
class OnboardingStep:
    key: str
    title: str
    hint: str
    page: str
    done: bool
    optional: bool = False


@dataclass
class Urgent:
    text: str
    countdown: str
    page: str
    overdue: bool = False


@dataclass
class ResultRow:
    key: str
    title: str
    status: str
    sentence: str
    reasons: list  # (sentence, full legal reference)
    action_label: str = ""
    action_page: str = ""
    ask_dpo: bool = False


@dataclass
class TemplateRow:
    id: int
    kind: str
    kind_label: str
    name: str
    hint: str  # what to look at for sensitive data ("" if nothing)
    page: str


TEMPLATE_PAGES = {stpl.ACTIVITY: dashboard.PAGES["ropa"],
                  stpl.CONSENT_FORM: dashboard.PAGES["consent"],
                  stpl.LIBRARY: dashboard.PAGES["library"]}
DASHBOARD_PAGE = "modules/dashboard.py"


def template_review(items: list) -> list:
    """Template drafts still to review (keep, change or not for us), activities first. A draft
    deleted elsewhere in the meantime is not listed."""
    rows = []
    for item in stpl.open_items([i for i in items if i.get("exists", True)]):
        template = stpl.TEMPLATES.get(item["template"])
        hint = stpl.sensitive_hint(template, item["item_key"]) \
            if template and item["kind"] == stpl.ACTIVITY else ""
        rows.append(TemplateRow(item["id"], item["kind"], stpl.ITEM_KIND_LABELS[item["kind"]],
                                item["name"], hint, TEMPLATE_PAGES[item["kind"]]))
    return rows


# --- Onboarding checklist ----------------------------------------------------------------------

def _org_details_done(org: dict) -> bool:
    return all((org.get(field) or "").strip() for field in ("name", "legal_form", "address",
                                                            "town"))


def onboarding_steps(data: dict, now: datetime = None) -> list:
    """The steps a new organisation goes through, in order. Each step is done when the data
    shows it (never a separate tick box), so the list cannot go out of date."""
    now = now or datetime.now()
    by_key = {area.key: area for area in dashboard.areas(data, now)}
    org = data["org"]
    wizard = data.get("wizard")
    ropa = by_key.get("ropa")
    processors = by_key.get("processors")
    privacy = by_key.get("privacy_notice")
    cookie = by_key.get("cookie_notice")
    security = by_key.get("security")
    steps = [
        OnboardingStep("org", N_("Enter your organisation's details"),
                       N_("Name, legal form and address, in RoPA, tab Organisation."), ORG_PAGE,
                       _org_details_done(org)),
        OnboardingStep("wizard", N_("Answer the setup wizard"),
                       N_("Simple yes/no questions; it drafts your record, processors and notice."),
                       dashboard.PAGES["wizard"],
                       bool(wizard) and wizard.get("status") == "confirmed"),
        OnboardingStep("ropa", N_("Review your record (RoPA)"),
                       ropa.detail if ropa else "", dashboard.PAGES["ropa"],
                       bool(data["activities"]) and bool(ropa) and ropa.status == dashboard.DONE),
        OnboardingStep("processors", N_("Check your data processors"),
                       processors.detail if processors else "", dashboard.PAGES["processors"],
                       bool(data["processors"]) and bool(processors)
                       and processors.status != dashboard.TODO),
        OnboardingStep("notice", N_("Approve your privacy notice"),
                       privacy.detail if privacy else "", dashboard.PAGES["notices"],
                       bool(data["privacy_versions"])
                       and not (cookie and cookie.status == dashboard.TODO)),
    ]
    items = data.get("template_items") or []
    if items:  # right after the wizard, which created the drafts
        left = len(template_review(items))
        steps.insert(2, OnboardingStep(
            "template", N_("Review the template drafts"),
            i18n.fmt(N_("{count} draft(s) to keep, change or remove, on the Dashboard."),
                     count=left) if left else N_("Every draft reviewed."),
            DASHBOARD_PAGE, left == 0))
    if security is not None:
        steps.append(OnboardingStep("security", N_("Fill in the security checklist"),
                                    security.detail, dashboard.PAGES["security"],
                                    security.status != dashboard.TODO))
    dpia = by_key.get("dpia")
    if dpia is not None:  # only when the wizard found a possible high risk or a check exists
        steps.append(OnboardingStep("dpia", N_("Check which activities need an impact assessment"),
                                    dpia.detail, dashboard.PAGES["dpia"],
                                    dpia.status != dashboard.TODO))
    steps.append(OnboardingStep("team", N_("Invite your team"),
                                N_("Optional: colleagues who help with data protection."),
                                MEMBERS_PAGE, len(data.get("members") or []) > 1,
                                optional=True))
    return steps


def onboarding_progress(steps: list) -> tuple:
    """(required steps done, required steps). Optional steps are not counted."""
    required = [step for step in steps if not step.optional]
    return sum(step.done for step in required), len(required)


def onboarding_complete(steps: list) -> bool:
    done, total = onboarding_progress(steps)
    return done == total


def current_step(steps: list):
    """The first open required step, or None."""
    return next((step for step in steps if not step.done and not step.optional), None)


# --- Dashboard numbers ---------------------------------------------------------------------------

def percent_in_order(area_list: list) -> int:
    """Share of counted areas in order, 0 to 100 ("coming soon" areas not counted)."""
    in_order, counted = dashboard.score(area_list)
    return round(100 * in_order / counted) if counted else 0


def status_counts(area_list: list) -> dict:
    counted = [a for a in area_list if a.key not in dashboard.NOT_COUNTED]
    return {status: sum(area.status == status for area in counted)
            for status in (dashboard.TODO, dashboard.CHECK, dashboard.DONE)}


def _days_text(days: int) -> str:
    if days < 0:
        return i18n.fmt(N_("{days} day overdue") if days == -1 else N_("{days} days overdue"),
                        days=-days)
    if days == 0:
        return N_("due today")
    return i18n.fmt(N_("{days} day left") if days == 1 else N_("{days} days left"), days=days)


def urgent_items(data: dict, now: datetime = None) -> list:
    """Legal deadlines that run now: incident notices still to send, then requests due within
    dashboard.DUE_SOON_DAYS days (or overdue), soonest first within each kind."""
    now = now or datetime.now()
    today = now.date()
    items = []
    for due, incident in dashboard.incident_deadlines(data, now):
        countdown = inc.countdown(due, now)
        items.append(Urgent(i18n.fmt(N_('Incident "{title}": notice to send'), title=incident['title']), countdown,
                            dashboard.PAGES["incidents"], overdue=due < now))
    cases = sorted((c for c in dashboard.open_cases(data) if c.get("due")),
                   key=lambda case: case["due"])
    for case in cases:
        days = (date.fromisoformat(case["due"]) - today).days
        if days <= dashboard.DUE_SOON_DAYS:
            items.append(Urgent(i18n.fmt(N_('Request from {requester}'), requester=case['requester']), _days_text(days),
                                dashboard.PAGES["requests"], overdue=days < 0))
    for row in lib.urgent(dashboard.library_rows(data, today) or []):
        items.append(Urgent(i18n.fmt(N_('Document: {label}'), label=row.label),
                            pgettext("urgent", "review overdue"),
                            dashboard.PAGES["library"], overdue=True))
    return items


# --- Recent activity -----------------------------------------------------------------------------

def ago(moment: str, now: datetime = None) -> str:
    """"just now", "5 minutes ago", "3 hours ago", "yesterday", "4 days ago" or the date."""
    try:
        then = datetime.fromisoformat(moment)
    except (TypeError, ValueError):
        return moment or ""
    now = now or datetime.now(then.tzinfo)
    if then.tzinfo is None and now.tzinfo is not None:
        now = now.replace(tzinfo=None)
    seconds = (now - then).total_seconds()
    if seconds < 60:
        return N_("just now")
    if seconds < 3600:
        return i18n.fmt(N_('{int} min ago'), int=int(seconds // 60))
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    days = (now.date() - then.date()).days
    if days <= 1:
        return "yesterday"
    if days < 14:
        return i18n.fmt(N_('{days} days ago'), days=days)
    return then.date().isoformat()


def recent_activity(conn, org_id: str, who, limit: int = 5, now: datetime = None) -> list:
    """The organisation's last audit entries as (when, what, by whom), newest first.
    who: function that turns an account id into the name to show (accounts.who)."""
    return [(ago(row["at"], now), row["action"][:1].upper() + row["action"][1:],
             who(conn, row["user_id"]) if row["user_id"] else "")
            for row in audit.entries(conn, org_id=org_id, limit=limit)]


# --- Setup wizard result page --------------------------------------------------------------------

LAW_KEYS = ("fadp", "gdpr", "canton", "vaud")  # "vaud": results confirmed before 17 Dec 2026
LAW_SHORT = {"fadp": N_("FADP"), "gdpr": N_("GDPR"), "canton": N_("Cantonal law"),
             "vaud": N_("Vaud LPrD")}

REQUIRED, TO_CHECK, GOOD_TO_KNOW, NOT_NEEDED = "required", "to_check", "good_to_know", "not_needed"
GROUPS = [(REQUIRED, N_("Required")), (TO_CHECK, N_("To check with your DPO")),
          (GOOD_TO_KNOW, N_("Recommended or good to know")), (NOT_NEEDED, N_("Not needed"))]
_GROUP_OF = {wr.REQUIRED: REQUIRED, wr.TO_REVIEW: TO_CHECK, wr.RECOMMENDED: GOOD_TO_KNOW,
             wr.APPLIES: GOOD_TO_KNOW}

# Where the user acts on each result: (button label, page)
ACTIONS = {
    "ropa_fadp": (N_("Open RoPA"), dashboard.PAGES["ropa"]),
    "ropa_gdpr": (N_("Open RoPA"), dashboard.PAGES["ropa"]),
    "sensitive": (N_("Open RoPA"), dashboard.PAGES["ropa"]),
    "dpia": (N_("Open DPIA"), dashboard.PAGES["dpia"]),
    "processors": (N_("Open Processors"), dashboard.PAGES["processors"]),
    "privacy_notice": (N_("Open Privacy notices"), dashboard.PAGES["notices"]),
    "cookie_notice": (N_("Open Privacy notices"), dashboard.PAGES["notices"]),
    "children": (N_("Open Consent forms"), dashboard.PAGES["consent"]),
}


def group_of(status: str) -> str:
    return _GROUP_OF.get(status, NOT_NEEDED)


def law_badges(findings: list) -> list:
    """(short name, status) for the FADP, the GDPR and the cantonal law, in that order."""
    found = wr.by_key(findings)
    return [(LAW_SHORT[key], found[key].status) for key in LAW_KEYS if key in found]


def result_rows(findings: list) -> dict:
    """Results grouped for the page: {group: [ResultRow]}, every group present, in GROUPS
    order. Laws that apply are shown as badges only; a law "to check" is also listed under
    To check so the user can ask the DPO."""
    grouped = {key: [] for key, _ in GROUPS}
    for finding in findings:
        if finding.key in LAW_KEYS and finding.status != wr.TO_REVIEW:
            continue
        label, page = ACTIONS.get(finding.key, ("", ""))
        group = group_of(finding.status)
        grouped[group].append(ResultRow(
            finding.key, finding.title, finding.status,
            finding.reasons[0][0] if finding.reasons else "", list(finding.reasons),
            label if group != NOT_NEEDED else "", page if group != NOT_NEEDED else "",
            ask_dpo=finding.needs_dpo))
    return grouped


def summary_counts(findings: list) -> dict:
    """{group: count} over the rows of result_rows()."""
    return {group: len(rows) for group, rows in result_rows(findings).items()}


def dpo_question(row: ResultRow) -> str:
    """The text sent to the DPO chat when the user clicks "Ask your DPO" on a result."""
    return f"{row.title}: {row.sentence}" if row.sentence else row.title


def unsure_questions(answers: dict, findings: list) -> list:
    """The "I don't know" answers only (results to check have their own button)."""
    from_results = {f"{f.title}: {f.reasons[0][0] if f.reasons else ''}"
                    for f in findings if f.needs_dpo}
    return [q for q in wr.dpo_questions(answers, findings) if q not in from_results]

