"""Castrum DPO, security measures: the rules (no AI, no Streamlit, no database).

Security is the single place where an organisation records its technical and organisational
measures (FADP art. 8, OPDo art. 1 to 5). RoPA, the privacy notice, Incidents and the dashboard
read from here. Rules only say what is essential or open; whether the level of protection is
"appropriate" (FADP art. 8 para. 1) stays a human judgement, with the DPO as help.

Inputs are plain dicts:
- answers: measure key -> {"answer", "owner", "review_date", "activity_ids", "imported",
  "reason", "evidence", "evidence_link", "note", "updated_at", "updated_by"}
- context: {"org", "activities", "processors", "large_scale", "profiling"} where large_scale
  and profiling are "yes", "no" or "unsure" (register check or setup wizard).
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

import registre_check as rc
import security_catalogue as sc
import i18n
from i18n import N_, pgettext

VERSION = sc.VERSION
YES, NO, UNSURE = rc.YES, rc.NO, rc.UNSURE

# Status of a measure for this organisation
DONE, PARTLY, OPEN, REVIEW, CONFIRM, NOT_RELEVANT, NOT_NEEDED = (
    "done", "partly", "open", "review_due", "to_confirm", "not_relevant", "not_needed")
STATUS_LABELS = {DONE: N_("In place"), PARTLY: N_("Partly"), OPEN: pgettext("status", "Open"), REVIEW: N_("Review due"),
                 CONFIRM: N_("Imported, to confirm"), NOT_RELEVANT: N_("Not relevant"),
                 NOT_NEEDED: N_("Not needed for you")}
STATUS_ORDER = {OPEN: 0, REVIEW: 1, CONFIRM: 2, PARTLY: 3, DONE: 4, NOT_RELEVANT: 5,
                NOT_NEEDED: 6}
OPEN_STATUSES = (OPEN, REVIEW, CONFIRM, PARTLY)

# Effective importance for this organisation
REQUIRED, LAW_CHECK = "required", "law_check"
EFFECTIVE_LABELS = {sc.ESSENTIAL: N_("Essential"), REQUIRED: N_("Required by law"),
                    LAW_CHECK: N_("Maybe required by law: ask your DPO"),
                    sc.RECOMMENDED: N_("Recommended")}
COUNTED = (sc.ESSENTIAL, REQUIRED, LAW_CHECK)  # what the progress box counts

# Protection need per activity (OPDo art. 1 para. 2)
NORMAL, HIGH, VERY_HIGH = "normal", "high", "very_high"
NEED_LABELS = {NORMAL: N_("Normal"), HIGH: N_("High"), VERY_HIGH: N_("Very high")}
NEED_ORDER = (NORMAL, HIGH, VERY_HIGH)
VULNERABLE_SUBJECTS = ("minors", "patients", "beneficiaries")
CUSTOM_PREFIX = "X"
MAX_TEXT = 300
MAX_NOTE = 2000


# --- The situation of the organisation ----------------------------------------------------------

@dataclass
class Situation:
    sensitive: list = field(default_factory=list)   # activities with sensitive data
    vulnerable: list = field(default_factory=list)  # activities with minors, patients...
    large_scale: str = NO                           # yes / no / unsure (OPDo art. 4 and 5)
    gdpr: bool = False
    processors_total: int = 0
    processors_unchecked: list = field(default_factory=list)

    @property
    def law_applies(self) -> str:
        return self.large_scale


def situation(context: dict) -> Situation:
    activities = [a for a in context.get("activities", []) if a.get("status") != "retired"]
    large = context.get("large_scale") or UNSURE
    profiling = context.get("profiling") or NO
    law = YES if YES in (large, profiling) else (UNSURE if UNSURE in (large, profiling) else NO)
    processors = context.get("processors", [])
    org = dict(context.get("org") or {})
    return Situation(
        sensitive=[a for a in activities if a.get("sensitive")],
        vulnerable=[a for a in activities
                    if set(a.get("data_subjects", [])) & set(VULNERABLE_SUBJECTS)],
        large_scale=law,
        gdpr=(org.get("gdpr_applies") or UNSURE) == YES,
        processors_total=len(processors),
        processors_unchecked=[p for p in processors if p.get("security_checked") != YES])


def effective_level(measure: sc.Measure, sit: Situation) -> str:
    """Rules S2 to S5: how important a measure is for this organisation."""
    if measure.level == sc.SENSITIVE:  # S2, S4
        return sc.ESSENTIAL if (sit.sensitive or sit.vulnerable) else sc.RECOMMENDED
    if measure.level == sc.BY_LAW:  # S3
        return {YES: REQUIRED, UNSURE: LAW_CHECK}.get(sit.law_applies, sc.RECOMMENDED)
    if measure.key == "D3" and sit.gdpr:  # S5: GDPR art. 32 para. 1 let. c and d
        return sc.ESSENTIAL
    return measure.level


def references(measure: sc.Measure, sit: Situation) -> str:
    return f"{measure.ref}; {measure.gdpr_ref}" if sit.gdpr and measure.gdpr_ref else measure.ref


# --- Answers --------------------------------------------------------------------------------------

def default_review(today: date) -> str:
    return (today + timedelta(days=round(sc.REVIEW_MONTHS * 365 / 12))).isoformat()


def clean_answer(key: str, fields: dict, sit: Situation, known_activities=None) -> dict:
    """Check one answer before it is saved (rules S10 and the length limits)."""
    measure = sc.BY_KEY.get(key)
    if measure is None and not key.startswith(CUSTOM_PREFIX):
        raise ValueError(N_("Unknown measure"))
    if measure is not None and measure.computed:
        raise ValueError(N_("This measure is answered in Processors and transfers"))
    answer = fields.get("answer")
    if answer not in sc.ANSWERS:
        raise ValueError(N_("Choose an answer"))
    clean = {"answer": answer}
    for name, limit in (("owner", MAX_TEXT), ("evidence", MAX_NOTE), ("evidence_link", MAX_TEXT),
                        ("note", MAX_NOTE), ("reason", MAX_NOTE)):
        value = (fields.get(name) or "").strip()
        if len(value) > limit:
            raise ValueError(i18n.fmt(N_('{capitalize} is too long'), capitalize=name.replace('_', ' ').capitalize()))
        clean[name] = value
    if clean["evidence_link"] and not clean["evidence_link"].startswith(("https://", "http://")):
        raise ValueError(N_("The evidence link must start with https://"))
    if answer == sc.NOT_RELEVANT:
        if not clean["reason"]:
            raise ValueError(N_("Say in a few words why this measure is not relevant"))
        if measure is not None and effective_level(measure, sit) == REQUIRED:
            raise ValueError(i18n.fmt(N_("Required by law for your organisation ({ref}): it cannot "
                                         "be marked as not relevant"), ref=measure.ref))
    review = (fields.get("review_date") or "").strip()
    if review:
        try:
            date.fromisoformat(review)
        except ValueError:
            raise ValueError(N_("Review date must be a date (YYYY-MM-DD)")) from None
    clean["review_date"] = review
    ids = [int(i) for i in fields.get("activity_ids") or []]
    if known_activities is not None and set(ids) - set(known_activities):
        raise ValueError(N_("Unknown activity"))
    clean["activity_ids"] = sorted(set(ids))
    return clean


def measure_status(measure, answer: dict | None, sit: Situation, today: date) -> str:
    """Rules S1, S8, S9 and the computed G5 (S6)."""
    if measure is not None and measure.computed:  # G5 from Processors (FADP art. 9 para. 2)
        if not sit.processors_total:
            return NOT_RELEVANT
        return OPEN if sit.processors_unchecked else DONE
    level = effective_level(measure, sit) if measure is not None else sc.RECOMMENDED
    if not answer or not answer.get("answer"):
        return NOT_NEEDED if (measure is not None and measure.level == sc.BY_LAW
                              and level == sc.RECOMMENDED) else OPEN
    value = answer["answer"]
    if answer.get("imported"):
        return CONFIRM
    if value == sc.NOT_RELEVANT:
        return NOT_RELEVANT
    if value in (sc.NO, sc.UNKNOWN):
        return OPEN
    review = answer.get("review_date")
    if review and date.fromisoformat(review) < today:
        return REVIEW
    if value == sc.PARTLY:
        return PARTLY
    return DONE if (answer.get("owner") or "").strip() else PARTLY


def _custom_measure(custom: dict) -> sc.Measure:
    return sc.Measure(custom["key"], custom["area"], custom["title"], N_("Added by your "
                      "organisation."), (), sc.RECOMMENDED, "", N_("FADP art. 8 para. 1"))


def rows(context: dict, answers: dict, custom: list | None = None,
         today: date | None = None) -> list:
    """One row per measure, with everything a screen or an export needs."""
    today = today or date.today()
    sit = situation(context)
    result = []
    measures = list(sc.MEASURES) + [_custom_measure(c) for c in custom or []]
    for measure in measures:
        answer = answers.get(measure.key) or {}
        status = measure_status(measure, answer, sit, today)
        level = effective_level(measure, sit)
        result.append({
            "key": measure.key, "area": measure.area, "question": measure.question,
            "why": measure.why, "how": list(measure.how), "level": level,
            "level_label": EFFECTIVE_LABELS.get(level, level),
            "goals": measure.goals, "reference": references(measure, sit),
            "computed": measure.computed, "custom": measure.key.startswith(CUSTOM_PREFIX),
            "answer": answer.get("answer", ""), "owner": answer.get("owner", ""),
            "review_date": answer.get("review_date", ""), "evidence": answer.get("evidence", ""),
            "evidence_link": answer.get("evidence_link", ""), "note": answer.get("note", ""),
            "reason": answer.get("reason", ""), "activity_ids": answer.get("activity_ids", []),
            "imported": bool(answer.get("imported")), "status": status,
            "status_label": STATUS_LABELS[status],
            "updated_by": answer.get("updated_by", ""), "updated_at": answer.get("updated_at", ""),
        })
    return sorted(result, key=lambda r: (STATUS_ORDER[r["status"]],
                                         r["level"] not in COUNTED, r["key"]))


def progress(row_list: list) -> dict:
    """Counts for the progress box: essential and legally required measures only."""
    counted = [r for r in row_list if r["level"] in COUNTED and r["status"] != NOT_NEEDED]
    return {"done": sum(r["status"] in (DONE, NOT_RELEVANT) for r in counted),
            "total": len(counted),
            "open": sum(r["status"] == OPEN for r in counted),
            "partly": sum(r["status"] == PARTLY for r in counted),
            "review": sum(r["status"] == REVIEW for r in counted),
            "confirm": sum(r["status"] == CONFIRM for r in row_list)}


def _names(activities: list) -> str:
    names = [f"\"{a['name']}\"" for a in activities[:3]]
    more = len(activities) - len(names)
    if more > 0:
        return i18n.fmt(N_("{names} and {more} more"), names=", ".join(names), more=more)
    return ", ".join(names)


def warnings(context: dict, row_list: list) -> list:
    """Plain-language warnings, most serious first: (level, text, measure key or "")."""
    sit = situation(context)
    by_key = {r["key"]: r for r in row_list}
    found = []

    def missing(key: str) -> bool:
        return by_key[key]["status"] not in (DONE, NOT_RELEVANT)

    if sit.law_applies == YES:
        for key, what in (("F4", N_("access logging")), ("G4", N_("a processing regulation"))):
            if missing(key):
                found.append(("action", i18n.fmt(N_('You process sensitive data on a large scale or do high-risk profiling: {what} is required by law ({ref}).'), what=what, ref=sc.BY_KEY[key].ref), key))
    elif sit.law_applies == UNSURE:
        found.append(("check", N_("It is not clear whether you process sensitive data on a large "
                      "scale or do high-risk profiling. If yes, logging and a processing "
                      "regulation are required (OPDo art. 4 and 5): ask your DPO."), "F4"))
    risky = sit.sensitive or sit.vulnerable
    if risky:
        names = _names(list({a["id"]: a for a in sit.sensitive + sit.vulnerable}.values()))
        what = N_("sensitive data") if sit.sensitive else N_("data about vulnerable people")
        gaps = [(key, f"{text} ({STATUS_LABELS[by_key[key]['status']].lower()})")
                for key, text in (("B3", N_("encrypted laptops and phones")),
                                  ("E1", N_("encrypted sending")),
                                  ("A6", N_("access limited to a named group")))
                if missing(key)]
        if gaps:  # one line per situation, not one per measure
            found.append(("action", i18n.fmt(N_("You keep {what} in {names}. Still needed: {gaps}."),
                                   what=what, names=names,
                                   gaps=i18n.Joined(", ", [text for _, text in gaps])), gaps[0][0]))
    if sit.processors_unchecked:
        found.append(("check", i18n.fmt(N_('{processors_unchecked} processor(s) not checked for security: {join} (FADP art. 9 para. 2).'), processors_unchecked=len(sit.processors_unchecked), join=', '.join((p['name'] for p in sit.processors_unchecked[:3]))), "G5"))
    confirm = [r for r in row_list if r["status"] == CONFIRM]
    if confirm:
        found.append(("check", i18n.fmt(N_('{confirm} measure(s) were taken over from your RoPA: confirm each one (answer, owner, review date).'), confirm=len(confirm)), confirm[0]["key"]))
    return found


# --- Protection need per activity (OPDo art. 1 para. 2) ------------------------------------------

def protection_need(activity: dict, context: dict) -> tuple:
    """(level, reasons) computed by rules; a person can change it with a reason."""
    sit = situation(context)
    reasons = []
    level = NORMAL
    if activity.get("sensitive"):
        level = HIGH
        reasons.append(N_("sensitive data (FADP art. 5 let. c)"))
    subjects = set(activity.get("data_subjects", [])) & set(VULNERABLE_SUBJECTS)
    if subjects:
        level = HIGH
        reasons.append(i18n.fmt(N_("vulnerable people: {people}"), people=i18n.Joined(
            ", ", [rc.DATA_SUBJECTS[s] for s in sorted(subjects)], lower=True)))
    if activity.get("transfers"):
        reasons.append(N_("data sent abroad"))
    if activity.get("sensitive") and sit.law_applies == YES:
        level = VERY_HIGH
        reasons.append(N_("sensitive data on a large scale or high-risk profiling "
                       "(OPDo art. 4 and 5)"))
    return level, reasons or [N_("no sensitive data and no vulnerable people recorded")]


def needs(context: dict, overrides: dict) -> list:
    """One row per activity: computed level, the person's override if any, and the result."""
    result = []
    for activity in context.get("activities", []):
        level, reasons = protection_need(activity, context)
        override = overrides.get(activity["id"])
        result.append({"activity": activity, "computed": level, "reasons": reasons,
                       "override": override,
                       "level": override["level"] if override else level})
    return sorted(result, key=lambda r: (-NEED_ORDER.index(r["level"]),
                                         r["activity"].get("ref", "")))


def clean_override(level: str, reason: str) -> tuple:
    if level not in NEED_LABELS:
        raise ValueError(N_("Unknown protection level"))
    reason = (reason or "").strip()
    if not reason:
        raise ValueError(N_("Say why you change the protection level"))
    if len(reason) > MAX_NOTE:
        raise ValueError(N_("Reason is too long"))
    return level, reason


# --- What other modules read ----------------------------------------------------------------------

def applies_to(row: dict, activity_id: int) -> bool:
    return not row["activity_ids"] or activity_id in row["activity_ids"]


def activity_measures(row_list: list, activity_id: int) -> list:
    """RoPA: measures in place (Yes or Partly) that protect one activity."""
    return [r for r in row_list if r["answer"] in (sc.YES, sc.PARTLY) and not r["computed"]
            and applies_to(r, activity_id)]


def notice_areas(row_list: list) -> list:
    """Privacy notice: area keys with at least one measure answered Yes (areas only, never
    details or weaknesses)."""
    return sorted({r["area"] for r in row_list if r["answer"] == sc.YES and not r["imported"]})


def ropa_text(row_list: list, activity_id: int, lang: str = i18n.DEFAULT) -> str:
    """RoPA export, column "Security measures" (FADP art. 12 para. 2 let. f), in lang."""
    return "; ".join(i18n.gettext(r["question"], lang).rstrip("?").rstrip("\u00a0\u202f ")
                     for r in activity_measures(row_list, activity_id))


def encryption_hint(row_list: list) -> str:
    """Incidents: what Security says about encryption. Never answers the incident question."""
    by_key = {r["key"]: r for r in row_list}
    parts = []
    for key, what in (("B3", N_("laptops and phones are encrypted")),
                      ("E1", N_("sensitive data is sent encrypted"))):
        row = by_key.get(key)
        if row and row["answer"]:
            parts.append(i18n.fmt(N_("{what}: {answer}"), what=what,
                                  answer=sc.ANSWER_WORDS[row['answer']]))
    if not parts:
        return ""
    return i18n.fmt(N_("Security records say {parts}. Check that this was true for the data in "
                       "this incident before you answer."), parts=i18n.Joined("; ", parts))


def readiness(row_list: list) -> list:
    """Incidents: open readiness measures (F2 reporting, F3 procedure)."""
    return [r for r in row_list if r["key"] in ("F2", "F3")
            and r["status"] not in (DONE, NOT_RELEVANT)]


def dashboard_status(row_list: list) -> tuple:
    """(status, detail) for the dashboard: "todo", "check" or "done"."""
    counts = progress(row_list)
    if not any(r["answer"] for r in row_list if not r["computed"]):
        return "todo", N_("Answer the security checklist (34 short questions).")
    if counts["open"]:
        return "todo", i18n.fmt(N_('{done} of {total} essential measures in place, {open} open.'), done=counts['done'], total=counts['total'], open=counts['open'])
    if counts["partly"] or counts["review"] or counts["confirm"]:
        return "check", i18n.fmt(N_('{done} of {total} essential measures in place; some are partly done, imported or due for review.'), done=counts['done'], total=counts['total'])
    return "done", i18n.fmt(N_('All {total} essential measures in place.'), total=counts['total'])


# --- One-time import of the old RoPA tick boxes ------------------------------------------------

def import_plan(activities: list) -> tuple:
    """(answers, custom) to create from the RoPA tick boxes. Imported answers are "Partly"
    and marked imported, so a person confirms each one (decision D1)."""
    planned, custom = {}, []
    for activity in activities:
        for old in activity.get("security", []):
            for key in sc.ROPA_IMPORT.get(old, ()):
                entry = planned.setdefault(key, {"answer": sc.PARTLY, "imported": 1,
                                                 "activity_ids": set(), "note": ""})
                entry["activity_ids"].add(activity["id"])
        note = (activity.get("security_note") or "").strip()
        if note or "other" in activity.get("security", []):
            custom.append({"title": (note or "Other measure")[:MAX_TEXT],
                           "area": "G", "activity_id": activity["id"]})
    all_ids = {a["id"] for a in activities}
    for entry in planned.values():  # every activity ticked it: organisation-wide
        ids = entry["activity_ids"]
        entry["activity_ids"] = [] if ids == all_ids else sorted(ids)
        entry["note"] = N_("Taken over from the RoPA tick boxes.")
    return planned, custom


# --- CSV export ----------------------------------------------------------------------------------

CSV_HEADER = (N_("Key"), N_("Area"), N_("Measure"), N_("Importance"), N_("Answer"), N_("Status"), N_("Owner"),
              N_("Review date"), N_("Evidence"), N_("Evidence link"), N_("Applies to"), N_("Reason (not relevant)"),
              N_("Note"), N_("Reference"), N_("Last change"))


def csv_rows(row_list: list, activities: list) -> list:
    names = {a["id"]: f"{a.get('ref', '')} {a['name']}".strip() for a in activities}
    out = []
    for r in sorted(row_list, key=lambda r: (r["area"], r["key"])):
        out.append((r["key"], sc.AREAS.get(r["area"], r["area"]), r["question"],
                    r["level_label"], sc.ANSWERS.get(r["answer"], ""), r["status_label"],
                    r["owner"], r["review_date"], r["evidence"], r["evidence_link"],
                    "; ".join(names.get(i, str(i)) for i in r["activity_ids"])
                    or N_("Whole organisation"), r["reason"], r["note"], r["reference"],
                    f"{r['updated_at'][:10]} {r['updated_by']}".strip()))
    return out


# --- Overview at a glance ------------------------------------------------------------------------

def area_summary(row_list: list) -> list:
    """One line per area for the overview tiles: done/total of the measures that count
    (essential or required; all measures if an area has none), and a colour state:
    "done" (all in place), "open" (something open, red) or "partly" (orange)."""
    result = []
    for area, title in sc.AREAS.items():
        in_area = [r for r in row_list if r["area"] == area and r["status"] != NOT_NEEDED]
        counted = [r for r in in_area if r["level"] in COUNTED] or in_area
        done = sum(r["status"] in (DONE, NOT_RELEVANT) for r in counted)
        open_ = sum(r["status"] in (OPEN, REVIEW) for r in counted)
        partly = sum(r["status"] in (PARTLY, CONFIRM) for r in counted)
        state = "done" if done == len(counted) else ("open" if open_ else "partly")
        result.append({"area": area, "title": title, "done": done, "total": len(counted),
                       "open": open_, "partly": partly, "state": state,
                       "law_gap": any(r["level"] == REQUIRED and r["status"] != DONE
                                      for r in in_area)})
    return result


ACTION_ORDER = {OPEN: 0, REVIEW: 1, CONFIRM: 2, PARTLY: 3}
LEVEL_RANK = {REQUIRED: 0, sc.ESSENTIAL: 1, LAW_CHECK: 2, sc.RECOMMENDED: 3}


def next_actions(row_list: list, count: int = 3) -> list:
    """The most important open measures: required by law first, then essential; open before
    review due, to confirm and partly."""
    candidates = [r for r in row_list if r["status"] in ACTION_ORDER
                  and r["level"] in LEVEL_RANK]
    candidates.sort(key=lambda r: (LEVEL_RANK[r["level"]], ACTION_ORDER[r["status"]], r["key"]))
    return candidates[:count]


def score(row_list: list) -> int:
    """Share of essential and required measures in place, in per cent (0 to 100)."""
    counts = progress(row_list)
    return round(100 * counts["done"] / counts["total"]) if counts["total"] else 100
