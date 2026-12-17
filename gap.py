"""Castrum DPO, gap analysis: the rules (no Streamlit, no database).

Reads what the other modules already know (the data of dashboard.collect), adds the answers to
the few questions only a person can answer, and computes a result per item, a score, counts per
priority and theme, and an action plan. Rules only, no AI. A named Org Admin or Editor approves
a check; storage.py keeps the approved check as a frozen snapshot.

Rules (design v1, approved 17 December 2026):
- G-PR priority: fixed per item in gap_catalogue.py; items marked `upgrade` become Critical when
  any RoPA activity holds sensitive data (FADP art. 5 let. c).
- G-RES item result: Yes or an automatic OK = in place; Partly = gap, half credit; No or an
  automatic gap = gap; Not sure = "to check", no credit; Not relevant = left out of the score.
- G-SC score: weights Critical 3, Important 2, Good practice 1; points earned / points
  possible, whole per cent.
- G-ORD action plan: Critical, Important, Good practice; within a priority automatic gaps first
  (they have a direct fix button), then theme order.
- G-RUN: next check due 12 months after approval.
"""
from dataclasses import dataclass, field
from datetime import date, datetime

import dashboard
import gap_catalogue as gc
import i18n
import library as lib
import notices
import processors as pr
import registre_check as rc
import security as sec
from i18n import N_, pgettext

RULE_VERSION = gc.VERSION
REPEAT_MONTHS = 12
DUE_SOON_DAYS = 30

# Result of one item
OK, PARTLY, GAP, TO_CHECK, NOT_RELEVANT, OPEN = (
    "ok", "partly", "gap", "to_check", "not_relevant", "open")
RESULT_LABELS = {OK: N_("In place"), PARTLY: pgettext("gap", "Partly"),
                 GAP: N_("Missing"), TO_CHECK: N_("To check"),
                 NOT_RELEVANT: N_("Not relevant"), OPEN: N_("Not answered")}
CREDIT = {OK: 1.0, PARTLY: 0.5}
GAPS = (GAP, PARTLY)
IN_PLAN = (GAP, PARTLY, TO_CHECK)
ANSWER_RESULT = {gc.YES: OK, gc.PARTLY: PARTLY, gc.NO: GAP, gc.UNSURE: TO_CHECK,
                 gc.NOT_RELEVANT: NOT_RELEVANT}
MAX_REASON = 300

DRAFT, APPROVED = "draft", "approved"


@dataclass
class Result:
    """One item of a check, as shown on the page and kept in an approved snapshot."""
    key: str
    theme: str
    kind: str
    priority: str
    result: str
    detail: str = ""     # automatic checks: what was found (English, translatable LazyText)
    answer: str = ""     # questions: the answer given
    reason: str = ""     # questions answered "Not relevant": why
    refs: tuple = field(default_factory=tuple)

    @property
    def item(self) -> gc.Item:
        return gc.BY_KEY[self.key]

    @property
    def weight(self) -> int:
        return gc.WEIGHTS[self.priority]


# --- What the other modules already know ------------------------------------------------------

def _security(data: dict) -> dict:
    return {row["key"]: row for row in data.get("security") or []}


def _from_measure(rows: dict, key: str) -> tuple:
    """(result, detail) of an item answered in Security measures."""
    row = rows.get(key)
    if row is None:
        return GAP, N_("Not answered yet in Security measures.")
    status = row["status"]
    if status == sec.DONE:
        return OK, i18n.fmt(N_("Security measure {key}: in place."), key=key)
    if status in (sec.NOT_RELEVANT, sec.NOT_NEEDED):
        return NOT_RELEVANT, i18n.fmt(N_("Security measure {key}: not relevant for you."),
                                      key=key)
    if status in (sec.PARTLY, sec.REVIEW, sec.CONFIRM):
        return PARTLY, i18n.fmt(N_("Security measure {key}: partly done, to confirm or due "
                                   "for review."), key=key)
    if not row.get("answer"):
        return GAP, i18n.fmt(N_("Security measure {key}: not answered yet."), key=key)
    return GAP, i18n.fmt(N_("Security measure {key}: not in place."), key=key)


def _library_row(rows: list, doc_type: str):
    found = [r for r in rows or [] if r.doc_type == doc_type]
    return next((r for r in found if r.in_order), found[0] if found else None)


def _from_library(rows, doc_type: str) -> tuple:
    if rows is None:
        return GAP, N_("Not found in the Document library.")
    row = _library_row(rows, doc_type)
    if row is None or row.status == lib.MISSING:
        return GAP, N_("Not in the Document library yet.")
    if row.status == lib.NONE:
        return NOT_RELEVANT, N_("Not needed for you.")
    if row.status == lib.DRAFT:
        return PARTLY, N_("A draft waits for approval in the Document library.")
    if row.status == lib.OVERDUE:
        return PARTLY, N_("Approved, but the review is overdue.")
    return OK, N_("Approved in the Document library.")


def _names(items: list, limit: int = 3) -> str:
    names = [str(i) for i in items]
    shown = ", ".join(names[:limit])
    return shown + (f" (+{len(names) - limit})" if len(names) > limit else "")


def _has_retention(activity: dict) -> bool:
    return any((c.get("retention") or "").strip()
               for c in activity.get("data_categories") or [] if isinstance(c, dict))


def facts(data: dict, now: datetime = None) -> dict:
    """{item key: (result, detail)} for every automatic check, from dashboard.collect data."""
    now = now or datetime.now()
    today = now.date()
    found = {}
    measures = _security(data)
    library_rows = dashboard.library_rows(data, today)
    activities = data.get("activities") or []
    processors = data.get("processors") or []

    # Governance and staff
    if library_rows is None:
        found["gov_training"] = (GAP, N_("No training session logged yet."))
    else:
        status, last = lib.training_status((data.get("library") or {}).get("sessions"), today)
        found["gov_training"] = (
            (GAP, N_("No session logged in the last 12 months."))
            if status == lib.MISSING else
            (OK, i18n.fmt(N_("Last session: {day}."), day=i18n.format_date(last))))
    found["gov_confidentiality"] = _from_measure(measures, "G1")

    # Records and retention
    drafts = [a for a in activities if a.get("status") == "draft"]
    if not activities:
        found["rec_ropa"] = (GAP, N_("No activity recorded yet."))
    elif drafts:
        found["rec_ropa"] = (PARTLY, i18n.fmt(N_("{count} draft activity(ies) to review."),
                                              count=len(drafts)))
    else:
        found["rec_ropa"] = (OK, i18n.fmt(N_("{count} activity(ies) in the record."),
                                          count=len(activities)))
    missing = [a["name"] for a in activities if not _has_retention(a)]
    if not activities:
        found["rec_retention"] = (NOT_RELEVANT, N_("No activity recorded yet."))
    elif not missing:
        found["rec_retention"] = (OK, N_("Every activity has a retention period."))
    else:
        found["rec_retention"] = (
            GAP if len(missing) == len(activities) else PARTLY,
            i18n.fmt(N_("{count} of {total} activity(ies) without a retention period: "
                        "{names}."), count=len(missing), total=len(activities),
                     names=_names(missing)))

    # Transparency
    versions = data.get("privacy_versions") or []
    if not versions:
        found["tr_notice"] = (GAP, N_("No approved privacy notice yet."))
    else:
        changed = notices.changed_since(versions[0]["approved_at"], activities, processors)
        found["tr_notice"] = (
            (PARTLY, i18n.fmt(N_("{count} change(s) since version {version}."),
                              count=len(changed), version=versions[0]["version"]))
            if changed else
            (OK, i18n.fmt(N_("Version {version} approved."), version=versions[0]["version"])))

    # People's rights
    overdue = [c for c in data.get("cases") or [] if c.get("status") != "closed"
               and c.get("due") and date.fromisoformat(c["due"]) < today]
    found["rt_on_time"] = (
        (GAP, i18n.fmt(N_("{count} open request(s) past the deadline."), count=len(overdue)))
        if overdue else (OK, N_("No open request is past its deadline.")))
    found["rt_procedure"] = _from_library(library_rows, "access_procedure")

    # Processors and abroad
    if not processors:
        for key in ("pr_dpa", "pr_security", "pr_abroad"):
            found[key] = (NOT_RELEVANT, N_("No data processor recorded."))
    else:
        no_dpa = [p["name"] for p in processors
                  if (p.get("contract_status") or "missing") in ("missing", "in_progress")]
        found["pr_dpa"] = (
            (GAP, i18n.fmt(N_("{count} of {total} without an agreement: {names}."),
                           count=len(no_dpa), total=len(processors), names=_names(no_dpa)))
            if no_dpa else (OK, i18n.fmt(N_("All {total} have an agreement."),
                                         total=len(processors))))
        unchecked = [p["name"] for p in processors if p.get("security_checked") != rc.YES]
        found["pr_security"] = (
            (GAP, i18n.fmt(N_("{count} of {total} not checked: {names}."), count=len(unchecked),
                           total=len(processors), names=_names(unchecked)))
            if unchecked else (OK, i18n.fmt(N_("All {total} checked."), total=len(processors))))
        without, unclear = [], []
        for processor in processors:
            status = pr.abroad_status(processor)
            if status == pr.ABROAD:
                levels = [pr.country_status(c, processor.get("safeguard") or "")[0]
                          for c in pr.foreign_countries(processor)]
                if pr.ACTION in levels:
                    without.append(processor["name"])
                elif pr.CHECK in levels:
                    unclear.append(processor["name"])
            elif status in (pr.POSSIBLY_ABROAD, pr.UNKNOWN):
                unclear.append(processor["name"])
        if without:
            found["pr_abroad"] = (GAP, i18n.fmt(N_("Disclosed abroad without a safeguard: "
                                                   "{names}."), names=_names(without)))
        elif unclear:
            found["pr_abroad"] = (PARTLY, i18n.fmt(N_("To check (country not known or foreign "
                                                      "provider): {names}."),
                                                   names=_names(unclear)))
        else:
            found["pr_abroad"] = (OK, N_("No disclosure abroad without a safeguard."))

    # Security
    rows = data.get("security")
    if rows is None:
        found["sec_essential"] = (GAP, N_("Security measures not answered yet."))
    else:
        status, detail = sec.dashboard_status(rows)
        found["sec_essential"] = ({"done": OK, "check": PARTLY}.get(status, GAP), detail)
    found["sec_backup"] = _from_measure(measures, "D3")

    # Data breaches
    found["br_staff"] = _from_measure(measures, "F2")
    found["br_procedure"] = _from_library(library_rows, "breach_procedure")
    late = [i for due, i in dashboard.incident_deadlines(data, now) if due < now]
    found["br_notices"] = (
        (GAP, i18n.fmt(N_("{count} incident(s) with a notice past its deadline."),
                       count=len(late)))
        if late else (OK, N_("No breach notice is overdue.")))

    # New projects and DPIA
    found["pj_default"] = _from_measure(measures, "G6")
    area = dashboard.dpia_area(data)
    if area is None:
        found["pj_dpia"] = (NOT_RELEVANT, N_("No activity was found to need an impact "
                                             "assessment."))
    else:
        found["pj_dpia"] = ({"done": OK, "check": PARTLY}.get(area.status, GAP), area.detail)
    return found


# --- The organisation's situation ---------------------------------------------------------------

def sensitive(data: dict) -> bool:
    """True when any RoPA activity holds sensitive data (FADP art. 5 let. c)."""
    return any(a.get("sensitive") for a in data.get("activities") or [])


def gdpr_applies(data: dict) -> bool:
    """GDPR references are shown unless the organisation said the GDPR does not apply."""
    return (dict(data.get("org") or {}).get("gdpr_applies") or rc.UNSURE) != rc.NO


def priority(item: gc.Item, data: dict) -> str:
    """Rule G-PR, including the register exemption (OPDo art. 24: the record is then good
    practice)."""
    if item.upgrade and sensitive(data):
        return gc.CRITICAL
    if item.key == "rec_ropa" and (data.get("check") or {}).get("decision") == rc.EXEMPT:
        return gc.GOOD
    return item.priority


def references(item: gc.Item, with_gdpr: bool) -> tuple:
    return tuple(item.fadp) + (tuple(item.gdpr) if with_gdpr else ())


# --- Answers ------------------------------------------------------------------------------------

def check_answer(key: str, answer: str, reason: str = "") -> tuple:
    """(key, answer, reason) cleaned; refuses unknown questions and answers. Not relevant needs
    a short reason."""
    item = gc.BY_KEY.get(key)
    if item is None or item.kind != gc.QUESTION:
        raise ValueError(N_("Unknown question"))
    if answer not in gc.ANSWER_LABELS:
        raise ValueError(N_("Unknown answer"))
    reason = " ".join((reason or "").split())[:MAX_REASON]
    if answer == gc.NOT_RELEVANT and not reason:
        raise ValueError(N_("Say in a few words why this question is not relevant"))
    return key, answer, reason if answer == gc.NOT_RELEVANT else ""


def evaluate(data: dict, answers: dict, now: datetime = None) -> list:
    """One Result per catalogue item, in catalogue order. answers: {key: {"answer", "reason"}}."""
    found = facts(data, now)
    with_gdpr = gdpr_applies(data)
    results = []
    for item in gc.ITEMS:
        level = priority(item, data)
        refs = references(item, with_gdpr)
        if item.kind == gc.AUTO:
            result, detail = found.get(item.key, (GAP, ""))
            results.append(Result(item.key, item.theme, item.kind, level, result, detail,
                                  refs=refs))
        else:
            given = answers.get(item.key) or {}
            value = given.get("answer") or ""
            results.append(Result(item.key, item.theme, item.kind, level,
                                  ANSWER_RESULT.get(value, OPEN), answer=value,
                                  reason=given.get("reason") or "", refs=refs))
    return results


# --- Score, counts, themes, plan ------------------------------------------------------------------

def score(results: list) -> int:
    """Rule G-SC: weighted share of the relevant items in place, whole per cent."""
    possible = sum(r.weight for r in results if r.result != NOT_RELEVANT)
    earned = sum(r.weight * CREDIT.get(r.result, 0) for r in results)
    return round(100 * earned / possible) if possible else 100


def counts(results: list) -> dict:
    """Numbers for the four cards and the side panel."""
    return {
        "critical": sum(r.result in GAPS and r.priority == gc.CRITICAL for r in results),
        "important": sum(r.result in GAPS and r.priority == gc.IMPORTANT for r in results),
        "good": sum(r.result in GAPS and r.priority == gc.GOOD for r in results),
        "to_check": sum(r.result == TO_CHECK for r in results),
        "in_place": sum(r.result == OK for r in results),
        "in_place_auto": sum(r.result == OK and r.kind == gc.AUTO for r in results),
        "in_place_answered": sum(r.result == OK and r.kind == gc.QUESTION for r in results),
        "open_questions": sum(r.result == OPEN for r in results),
        "questions": sum(r.kind == gc.QUESTION for r in results),
        "auto": sum(r.kind == gc.AUTO for r in results),
    }


@dataclass
class ThemeSummary:
    key: str
    title: str
    percent: int
    ok: int
    relevant: int
    critical: int
    important: int
    open_questions: int


def themes(results: list) -> list:
    """One summary per theme, in catalogue order."""
    summaries = []
    for theme in gc.THEMES:
        own = [r for r in results if r.theme == theme.key]
        relevant = [r for r in own if r.result != NOT_RELEVANT]
        summaries.append(ThemeSummary(
            theme.key, theme.title, score(own), sum(r.result == OK for r in relevant),
            len(relevant),
            sum(r.result in GAPS and r.priority == gc.CRITICAL for r in own),
            sum(r.result in GAPS and r.priority == gc.IMPORTANT for r in own),
            sum(r.result == OPEN for r in own)))
    return summaries


def action_plan(results: list) -> list:
    """Rule G-ORD: the items still to act on, most important first."""
    theme_rank = {key: n for n, key in enumerate(gc.THEME_KEYS)}
    item_rank = {item.key: n for n, item in enumerate(gc.ITEMS)}
    todo = [r for r in results if r.result in IN_PLAN]
    return sorted(todo, key=lambda r: (gc.PRIORITY_ORDER[r.priority],
                                       r.result == TO_CHECK, r.kind != gc.AUTO,
                                       theme_rank[r.theme], item_rank[r.key]))


def in_place(results: list) -> list:
    return [r for r in results if r.result in (OK, NOT_RELEVANT)]


def questions_for(theme: str) -> list:
    return [i for i in gc.QUESTIONS if i.theme == theme]


def autos_for(results: list, theme: str) -> list:
    return [r for r in results if r.theme == theme and r.kind == gc.AUTO]


def theme_done(results: list, theme: str) -> bool:
    """True when every question of the theme has an answer."""
    return all(r.result != OPEN for r in results if r.theme == theme and r.kind == gc.QUESTION)


def first_open_theme(results: list) -> str:
    return next((t for t in gc.THEME_KEYS if not theme_done(results, t)), gc.THEME_KEYS[-1])


def ready_to_approve(results: list) -> bool:
    """Every question answered (Not sure counts as an answer)."""
    return not any(r.result == OPEN for r in results)


def dpo_question(result: Result) -> str:
    """Text sent to the DPO for a "Not sure" answer, only when the person clicks."""
    item = result.item
    return i18n.fmt(N_('Gap analysis: we are not sure about "{question}" Can you help?'),
                    question=item.question or item.title)


# --- Repeat and dashboard -------------------------------------------------------------------------

def next_due(approved_at) -> date | None:
    """Rule G-RUN: twelve months after the approval."""
    if not approved_at:
        return None
    day = approved_at if isinstance(approved_at, date) else datetime.fromisoformat(
        str(approved_at)).date()
    return lib.add_months(day, REPEAT_MONTHS)


def dashboard_status(latest: dict | None, today: date) -> tuple:
    """(status, detail) for the dashboard from the latest approved check (or None)."""
    if not latest:
        return "check", N_("Run your first gap analysis (about 15 minutes).")
    due = next_due(latest["approved_at"])
    if due and due <= today:
        return "check", i18n.fmt(N_("Gap score {score}%. The yearly check is due."),
                                 score=latest["score"])
    critical = (latest.get("counts") or {}).get("critical", 0)
    if critical:
        return "todo", i18n.fmt(N_("Gap score {score}%, {critical} critical gap(s) open."),
                                score=latest["score"], critical=critical)
    return "done", i18n.fmt(N_("Gap score {score}%. Next check due {due}."),
                            score=latest["score"], due=i18n.format_date(due))


def due_soon(latest: dict | None, today: date) -> bool:
    """For the reminders digest: the yearly check is due within 30 days or overdue."""
    if not latest:
        return False
    due = next_due(latest["approved_at"])
    return bool(due) and (due - today).days <= DUE_SOON_DAYS


# --- Snapshot of an approved check ---------------------------------------------------------------

def _text_to_json(text) -> dict:
    if isinstance(text, i18n.LazyText):
        return {"t": text.template, "v": text.values}
    return {"t": str(text or ""), "v": {}}


def _text_from_json(value) -> str:
    if not isinstance(value, dict):
        return str(value or "")
    return i18n.fmt(value["t"], **value["v"]) if value.get("v") else value.get("t", "")


def to_snapshot(results: list) -> list:
    """JSON-safe list kept with an approved check (frozen, also if the catalogue changes)."""
    return [{"key": r.key, "theme": r.theme, "kind": r.kind, "priority": r.priority,
             "result": r.result, "detail": _text_to_json(r.detail), "answer": r.answer,
             "reason": r.reason, "refs": list(r.refs)} for r in results]


def from_snapshot(snapshot: list) -> list:
    """Results of an approved check; items no longer in the catalogue are skipped."""
    results = []
    for entry in snapshot or []:
        if entry.get("key") not in gc.BY_KEY:
            continue
        results.append(Result(entry["key"], entry["theme"], entry["kind"], entry["priority"],
                              entry["result"], _text_from_json(entry.get("detail")),
                              entry.get("answer", ""), entry.get("reason", ""),
                              tuple(entry.get("refs") or ())))
    return results
