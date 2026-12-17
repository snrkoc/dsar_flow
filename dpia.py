"""Castrum DPO, data protection impact assessment (DPIA): the rules (no AI, no Streamlit, no
database).

Rules decide the legal yes/no points; a named person confirms every result.
- Check (is a DPIA needed?), rules D1 to D6: FADP art. 22 para. 1, 2, 4 and 5; GDPR art. 35
  para. 3 and 4; FDPIC fact sheet (August 2023), annex 1.
- Risk level from a fixed 4 x 4 matrix; residual risk high when any risk stays high after the
  measures (FADP art. 23 para. 1; GDPR art. 36 para. 1).
- Consultation: FDPIC within 2 months, +1 (FADP art. 23 para. 2), unless the private
  controller consulted its adviser (art. 23 para. 4); EU authority within 8 weeks, +6 (GDPR
  art. 36 para. 2).
- Keep at least two years after the processing ends (OPDo art. 14).

Inputs are plain dicts as returned by storage.py.
"""
import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

import dpia_catalogue as dc
import registre_check as rc
import security as sec
import i18n
from i18n import N_

VERSION = dc.VERSION
YES, NO, UNSURE = dc.YES, dc.NO, dc.UNSURE

# Check results
REQUIRED, RECOMMENDED, NOT_NEEDED, TO_REVIEW = "required", "recommended", "not_needed", "to_review"
RESULT_LABELS = {REQUIRED: N_("Required"), RECOMMENDED: N_("Recommended"), NOT_NEEDED: N_("Not needed"),
                 TO_REVIEW: N_("Ask your DPO")}
# What the person decides after the check
DO, DONT = "do", "dont"

# DPIA status
DRAFT, APPROVED, REVIEW_DUE = "draft", "approved", "review_due"
STATUS_LABELS = {DRAFT: N_("Draft"), APPROVED: N_("Approved"), REVIEW_DUE: N_("Review due")}

# Result of the assessment
RESIDUAL_HIGH, RESIDUAL_REDUCED, INCOMPLETE = "high", "reduced", "incomplete"
RESIDUAL_LABELS = {RESIDUAL_HIGH: N_("High"), RESIDUAL_REDUCED: N_("Reduced"),
                   INCOMPLETE: N_("Not assessed yet")}

MAX_TEXT = 300
MAX_NOTE = 4000
STAFF_SUBJECTS = ("staff", "applicants", "volunteers")


# --- Check: is a DPIA needed? -------------------------------------------------------------------

@dataclass
class Check:
    result: str
    reasons: list = field(default_factory=list)  # (text, reference)
    gdpr_note: str = ""

    @property
    def label(self) -> str:
        return RESULT_LABELS[self.result]


def questions(gdpr: bool) -> dict:
    """The questions to show, by step."""
    return {"absolute": [q for q in dc.ABSOLUTE if gdpr or not q.gdpr_only],
            "notable": list(dc.NOTABLE), "overall": [dc.OVERALL],
            "exemptions": list(dc.EXEMPTIONS)}


def _is(answers: dict, key: str, value: str) -> bool:
    return (answers.get(key) or "") == value


def evaluate(answers: dict, gdpr: bool) -> Check:
    """Rules D1 to D6. An unanswered question counts as "don't know"."""
    asked = questions(gdpr)
    absolute = asked["absolute"]
    filled = {q.key: answers.get(q.key) or UNSURE for q in absolute + asked["notable"]
              + asked["overall"]}
    reasons = []
    gdpr_note = N_("The GDPR applies: also check the list of the competent EU authority "
                 "(GDPR art. 35 para. 4). Check this with your DPO.") if gdpr else ""
    hits = [q for q in absolute if filled[q.key] == YES]
    overall = filled[dc.OVERALL.key]
    if hits or overall == YES:  # D1, D3
        reasons += [(q.text, q.ref if q.gdpr_only else
                     i18n.fmt(N_("{ref}; GDPR art. 35 para. 3"), ref=q.ref)) for q in hits]
        if overall == YES:
            reasons.append((N_("You consider that the processing could seriously harm the people "
                            "concerned."), dc.OVERALL.ref))
        claimed = [q for q in dc.EXEMPTIONS if _is(answers, q.key, YES)]
        if claimed:  # exemption claimed: the DPO checks it
            reasons += [(i18n.fmt(N_('Possible exemption: {lower}. Your DPO checks whether it applies.'), lower=q.text[:-1].lower()), q.ref) for q in claimed]
            return Check(TO_REVIEW, reasons, gdpr_note)
        return Check(REQUIRED, reasons, gdpr_note)
    unsure = [q for q in absolute + [dc.OVERALL] if filled[q.key] == UNSURE]
    if unsure:  # D5
        reasons += [(i18n.fmt(N_('Not answered or "don\'t know": {text}'), text=q.text), q.ref) for q in unsure]
        return Check(TO_REVIEW, reasons, gdpr_note)
    notable = [q for q in asked["notable"] if filled[q.key] == YES]
    if notable:  # D2
        reasons += [(q.text, q.ref) for q in notable]
        reasons.append((N_("At least one notable risk factor: in case of doubt, do a DPIA."),
                        dc.FACT_SHEET + ", step 2"))
        return Check(RECOMMENDED, reasons, gdpr_note)
    doubtful = [q for q in asked["notable"] if filled[q.key] == UNSURE]
    if doubtful:
        reasons += [(f"\"Don't know\": {q.text}", q.ref) for q in doubtful]
        return Check(TO_REVIEW, reasons, gdpr_note)
    return Check(NOT_NEEDED, [(N_("No sign of a high risk in your answers. The check is kept as "
                               "evidence."), N_("FADP art. 22 para. 1"))])  # D4


def clean_decision(check: Check, decision: str, reason: str) -> tuple:
    """What the person decides. A DPIA that is required cannot be refused here; refusing a
    recommended one needs a written reason."""
    reason = (reason or "").strip()
    if decision not in (DO, DONT):
        raise ValueError(N_("Choose whether you will do a DPIA"))
    if len(reason) > MAX_NOTE:
        raise ValueError(N_("The reason is too long"))
    if decision == DONT and check.result == REQUIRED:
        raise ValueError(i18n.fmt(N_("A DPIA is required for this processing ({refs})"),
                                  refs=i18n.Joined("; ", [ref for _, ref in check.reasons[:2]])))
    if decision == DONT and check.result in (RECOMMENDED, TO_REVIEW) and not reason:
        raise ValueError(N_("Say in a few words why you do not do a DPIA"))
    return decision, reason


def prefill(activities: list, processors: list, context: dict) -> dict:
    """Suggested answers with where each comes from: {key: (answer, source)}. The person
    checks and changes them."""
    found = {}
    if any(a.get("sensitive") for a in activities):
        large = context.get("large_scale") or UNSURE
        found["sens_large"] = (large, N_("RoPA: sensitive data; your answer on the scale "
                               "(register check or setup wizard)"))
    elif activities:
        found["sens_large"] = (NO, N_("RoPA: no sensitive data recorded"))
    profiling = context.get("profiling")
    if profiling in (YES, NO):
        found["profiling"] = (profiling, N_("Register check or setup wizard"))
    types = {r.get("type") for a in activities for r in a.get("recipients", [])}
    if types & {"partners", "abroad"}:
        found["third_parties"] = (YES, "RoPA: recipients")
    ids = {a["id"] for a in activities}
    linked = [p for p in processors if ids & set(p.get("activity_ids") or [])]
    if any(_abroad(p) for p in linked) or any(a.get("transfers") for a in activities):
        found["long_or_wide"] = (YES, N_("Data stored or accessed abroad"))
    return found


def _abroad(processor: dict) -> bool:
    home = (processor.get("hosting_country") or "").strip()
    return bool(home) and rc.adequacy(home)[0] != "switzerland" or any(
        rc.adequacy(c)[0] != "switzerland" for c in processor.get("access_countries") or [])


def hints(activities: list, needs: list) -> list:
    """Facts that help the person answer the overall question (step 3)."""
    found = []
    subjects = {s for a in activities for s in a.get("data_subjects", [])}
    vulnerable = sorted(subjects & set(sec.VULNERABLE_SUBJECTS))
    if vulnerable:
        found.append(i18n.fmt(N_("Vulnerable people concerned: {people}."), people=i18n.Joined(
            ", ", [rc.DATA_SUBJECTS[s] for s in vulnerable], lower=True)))
    dependent = sorted(subjects & set(STAFF_SUBJECTS))
    if dependent:
        found.append(i18n.fmt(N_("People who depend on you (subordination): {people}."),
                              people=i18n.Joined(", ", [rc.DATA_SUBJECTS[s] for s in dependent],
                                                 lower=True)))
    ids = {a["id"] for a in activities}
    for line in needs:
        if line["activity"]["id"] in ids and line["level"] in (sec.HIGH, sec.VERY_HIGH):
            found.append(i18n.fmt(N_('Security protection need of {name}: {lower}.'), name=line['activity']['name'], lower=sec.NEED_LABELS[line['level']].lower()))
    return found


# --- Prefilled description (sections 1 and 3) ----------------------------------------------------

def _join(items) -> str:
    return "; ".join(i for i in items if i)


def describe(org: dict, activities: list, processors: list) -> dict:
    """Section texts prefilled from the organisation, RoPA and Processors."""
    ids = {a["id"] for a in activities}
    linked = [p for p in processors if ids & set(p.get("activity_ids") or [])]
    adviser = _join([org.get("adviser_name"), org.get("adviser_company"),
                     org.get("adviser_email")])
    subjects = sorted({s for a in activities for s in a.get("data_subjects", [])})
    categories = sorted({(c.get("category") if isinstance(c, dict) else c)
                         for a in activities for c in a.get("data_categories", [])} - {None})
    sensitive = sorted({s for a in activities for s in a.get("sensitive", [])})
    recipients = []
    for a in activities:
        for r in a.get("recipients", []):
            text = rc.RECIPIENTS.get(r.get("type"), r.get("type") or "")
            if r.get("detail"):
                text += f" ({r['detail']})"
            if text not in recipients:
                recipients.append(text)
    countries = []
    for p in linked:
        for country in [p.get("hosting_country")] + list(p.get("access_countries") or []):
            if country and country not in countries:
                countries.append(country)
    data = _join([", ".join(rc.DATA_CATEGORIES.get(c, c) for c in categories),
                  ("sensitive: " + ", ".join(rc.SENSITIVE_CATEGORIES.get(s, s).lower()
                                             for s in sensitive)) if sensitive else ""])
    return {
        "responsible": {
            "controller": _join([org.get("name"), org.get("responsible_name")]),
            "adviser": adviser,
            "processors": ", ".join(p["name"] for p in linked),
            "joint": ", ".join(sorted({j if isinstance(j, str) else j.get("name", "")
                                       for a in activities
                                       for j in a.get("joint_controllers", [])})),
        },
        "processing": {
            "purpose": _join(a.get("purpose") for a in activities),
            "subjects": ", ".join(rc.DATA_SUBJECTS.get(s, s) for s in subjects),
            "data": data,
            "recipients": _join(recipients),
            "countries": ", ".join(countries),
        },
    }


def merge_prefill(sections: dict, prefilled: dict) -> dict:
    """Fill only empty fields; never overwrite what a person wrote."""
    merged = {k: dict(v) for k, v in (sections or {}).items()}
    for section, values in prefilled.items():
        target = merged.setdefault(section, {})
        for key, value in values.items():
            if value and not (target.get(key) or "").strip():
                target[key] = value
    return merged


def clean_sections(sections: dict) -> dict:
    clean = {}
    for section, values in (sections or {}).items():
        if section not in dict(dc.SECTIONS) and section != "principles":
            raise ValueError(N_("Unknown section"))
        allowed = {k for k, _, _ in dc.FIELDS.get(section, [])}
        if section == "principles":
            allowed = {k for k, _, _ in dc.PRINCIPLES}
        clean[section] = {}
        for key, value in (values or {}).items():
            if key not in allowed:
                raise ValueError(i18n.fmt(N_('Unknown field {key}'), key=key))
            value = (value or "").strip()
            if len(value) > MAX_NOTE:
                raise ValueError(i18n.fmt(N_('{key} is too long'), key=key))
            if section == "principles" and value and value not in dc.PRINCIPLE_ANSWERS:
                raise ValueError(N_("Answer Yes, Partly or No"))
            clean[section][key] = value
    return clean


# --- Risks ---------------------------------------------------------------------------------------

def level(likelihood, severity) -> str:
    """Risk level from the fixed 4 x 4 matrix; "" while not rated."""
    if not likelihood or not severity:
        return ""
    return dc.MATRIX[int(severity)][int(likelihood)]


def suggest_risks(activities: list, processors: list, answers: dict) -> list:
    """Risk keys preselected by rules from the RoPA, Processors and the check answers."""
    found = ["unauthorised_access", "misuse", "loss", "disclosure", "rights_blocked"]
    ids = {a["id"] for a in activities}
    linked = [p for p in processors if ids & set(p.get("activity_ids") or [])]
    if any(_abroad(p) for p in linked) or any(a.get("transfers") for a in activities):
        found.append("foreign_access")
    if linked:
        found.append("provider_failure")
    if YES in (answers.get("profiling"), answers.get("automated_decision"),
               answers.get("gdpr_evaluation")):
        found.append("discrimination")
    if YES in (answers.get("monitoring"), answers.get("public_monitoring"),
               answers.get("secret_collection")):
        found.append("surveillance")
    if YES in (answers.get("matching"), answers.get("large_volume")):
        found.append("reidentification")
    if answers.get("long_or_wide") == YES:
        found.append("over_retention")
    if answers.get("exclusion") == YES:
        found.append("wrong_data")
    return [r.key for r in dc.RISKS if r.key in found]


def clean_risk(fields: dict) -> dict:
    clean = {}
    for name in ("likelihood", "severity", "res_likelihood", "res_severity"):
        value = fields.get(name)
        if value in (None, "", 0):
            clean[name] = None
            continue
        value = int(value)
        if value not in dc.LIKELIHOOD:
            raise ValueError(N_("Ratings go from 1 to 4"))
        clean[name] = value
    title = (fields.get("title") or "").strip()
    if not title:
        raise ValueError(N_("Describe the risk"))
    if len(title) > MAX_TEXT:
        raise ValueError(N_("Risk text is too long"))
    clean["title"] = title
    for name in ("note", "other_measures"):
        value = (fields.get(name) or "").strip()
        if len(value) > MAX_NOTE:
            raise ValueError(i18n.fmt(N_('{capitalize} is too long'), capitalize=name.replace('_', ' ').capitalize()))
        clean[name] = value
    keys = [str(k) for k in fields.get("measures") or []]
    clean["measures"] = sorted(set(keys))
    clean["cannot_influence"] = 1 if fields.get("cannot_influence") else 0
    return clean


def risk_rows(risks: list, security_rows: list) -> list:
    """Risks with their levels and the live status of the Security measures they rely on."""
    by_key = {r["key"]: r for r in security_rows}
    result = []
    for risk in risks:
        measures = []
        for key in risk.get("measures", []):
            row = by_key.get(key)
            if row is None:
                measures.append({"key": key, "text": N_("Measure no longer in Security"),
                                 "status": sec.OPEN, "in_place": False})
                continue
            measures.append({"key": key, "text": row["question"], "status": row["status"],
                             "status_label": row["status_label"],
                             "in_place": row["status"] == sec.DONE})
        before = level(risk.get("likelihood"), risk.get("severity"))
        after = level(risk.get("res_likelihood"), risk.get("res_severity"))
        weak = [m for m in measures if not m["in_place"]]
        result.append(dict(risk, before=before, after=after, measure_rows=measures,
                           weak_measures=weak))
    return sorted(result, key=lambda r: (-dc.LEVEL_ORDER.index(r["after"] or r["before"] or
                                                                dc.LOW), r["id"]))


def residual(risk_list: list) -> str:
    """Rule: high when any risk stays high or very high after the measures."""
    if not risk_list or any(not r["after"] or not r["before"] for r in risk_list):
        return INCOMPLETE
    if any(r["after"] in (dc.HIGH, dc.VERY_HIGH) for r in risk_list):
        return RESIDUAL_HIGH
    return RESIDUAL_REDUCED


def warnings(risk_list: list) -> list:
    """Plain warnings: a measure counted on is not in place, or the residual rating is lower
    than before without any measure."""
    found = []
    for risk in risk_list:
        if risk["weak_measures"]:
            names = ", ".join(f"{m['key']} ({m.get('status_label', 'open').lower()})"
                              for m in risk["weak_measures"])
            found.append(i18n.fmt(N_('"{title}" relies on measures not fully in place: {names}.'), title=risk['title'], names=names))
        lowered = risk["before"] and risk["after"] and (
            dc.LEVEL_ORDER.index(risk["after"]) < dc.LEVEL_ORDER.index(risk["before"]))
        if lowered and not risk["measure_rows"] and not risk.get("other_measures"):
            found.append(i18n.fmt(N_('"{title}" is rated lower after the measures, but no measure is recorded.'), title=risk['title']))
    return found


# --- Consultation (section 8) ----------------------------------------------------------------------

def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


ADVISER_CONDITIONS = N_("independent from your organisation and takes no instructions from it, "
                      "has no tasks that conflict with the role, has the needed expertise, and "
                      "your organisation has published the adviser's contact details and "
                      "notified them to the FDPIC")


def consultation(result: str, org: dict, consultation_data: dict) -> list:
    """Who must or should be consulted: [(key, text, reference)]. A high residual risk means
    consulting the FDPIC before the processing starts, unless the private controller
    consulted its data protection adviser (FADP art. 23 para. 1 and 4, art. 10 para. 3)."""
    data = consultation_data or {}
    adviser = (org.get("adviser_name") or "").strip()
    gdpr = (org.get("gdpr_applies") or "") == YES
    duties = []
    if gdpr and adviser:
        duties.append(("dpo_gdpr", i18n.fmt(N_('Ask your data protection officer ({adviser}) for advice while you carry out the DPIA.'), adviser=adviser), N_("GDPR art. 35 para. 2")))
    if result != RESIDUAL_HIGH:
        return duties
    if adviser and data.get("adviser_consulted"):
        duties.append(("adviser", i18n.fmt(N_('Your data protection adviser ({adviser}) was consulted instead of the FDPIC. This is possible only if the adviser is {adviser_conditions}.'), adviser=adviser, adviser_conditions=ADVISER_CONDITIONS), N_("FADP art. 23 para. 4; FADP art. 10 para. 3 "
                       "let. a to d")))
    else:
        if adviser:
            duties.append(("adviser_hint", i18n.fmt(N_("The remaining risk is high. You have a data protection adviser ({adviser}): consult them on this DPIA before you start. Their consultation replaces the FDPIC's if the adviser is {adviser_conditions}."), adviser=adviser, adviser_conditions=ADVISER_CONDITIONS),
                           N_("FADP art. 23 para. 4; FADP art. 10 para. 3 let. a to d")))
        duties.append(("fdpic", N_("Otherwise consult the FDPIC before you start the "
                                   "processing. It answers within 2 months (3 for complex "
                                   "processing) and charges a fee.") if adviser else
                       N_("Consult the FDPIC before you start the processing. It answers within "
                          "2 months (3 for complex processing) and charges a fee."),
                       N_("FADP art. 23 para. 1 and 2")))
    if gdpr:
        duties.append(("eu", N_("Consult the competent EU supervisory authority before you start. "
                       "It gives written advice within 8 weeks (+6 for complex processing)."),
                       N_("GDPR art. 36 para. 1 and 2")))
    return duties


def answer_due(kind: str, sent: str, extended: bool = False) -> str:
    """Date by which the authority should answer, from the day the DPIA was sent."""
    if not sent:
        return ""
    day = date.fromisoformat(sent)
    if kind == "fdpic":
        return add_months(day, 3 if extended else 2).isoformat()
    if kind == "eu":
        return (day + timedelta(weeks=14 if extended else 8)).isoformat()
    return ""


# --- Approval, review and keeping -------------------------------------------------------------------

def missing(dpia: dict, risk_list: list, org: dict) -> list:
    """What still has to be filled in before a person can approve: [(section, text)]."""
    found = []
    sections = dpia.get("sections") or {}
    for section, title in dc.SECTIONS:
        for key, label, required in dc.FIELDS.get(section, []):
            if required and not (sections.get(section, {}).get(key) or "").strip():
                found.append((section, f"{title}: {label.lower()}"))
    principles = sections.get("principles", {})
    unanswered = [text for key, text, _ in dc.PRINCIPLES if not principles.get(key)]
    if unanswered:
        found.append(("processing", i18n.fmt(N_('3. The processing: {unanswered} principle question(s) not answered'), unanswered=len(unanswered))))
    if not risk_list:
        found.append(("risks", N_("4. Risks before measures: no risk selected")))
    for risk in risk_list:
        if not risk["before"]:
            found.append(("risks", i18n.fmt(N_('4. Rate the risk "{title}"'), title=risk['title'])))
        if not risk["measure_rows"] and not risk.get("other_measures"):
            found.append(("measures", i18n.fmt(N_('5. Measures for "{title}"'), title=risk['title'])))
        if not risk["after"]:
            found.append(("residual", i18n.fmt(N_('6. Rate the residual risk "{title}"'), title=risk['title'])))
    result = residual(risk_list)
    if result == RESIDUAL_HIGH:
        data = dpia.get("consultation") or {}
        for key, _, _ in consultation(result, org, data):
            if key in ("fdpic", "eu") and not data.get(f"{key}_sent"):
                found.append(("consultation",
                              N_("8. Record the date the DPIA was sent to the FDPIC")
                              if key == "fdpic" else
                              N_("8. Record the date the DPIA was sent to the EU authority")))
    return found


def clean_approval(dpia: dict, risk_list: list, org: dict, acceptable: str,
                   reason: str) -> tuple:
    gaps = missing(dpia, risk_list, org)
    if gaps:
        raise ValueError(i18n.fmt(N_('{gaps} item(s) still missing, e.g. {value}'), gaps=len(gaps), value=gaps[0][1]))
    if acceptable not in dc.RESULT_ACCEPTABLE:
        raise ValueError(N_("Say whether the remaining risk is acceptable"))
    reason = (reason or "").strip()
    if not reason:
        raise ValueError(N_("Give the reason for your decision"))
    if len(reason) > MAX_NOTE:
        raise ValueError(N_("The reason is too long"))
    return acceptable, reason


def default_review(today: date) -> str:
    return add_months(today, dc.REVIEW_MONTHS).isoformat()


def status(dpia: dict, activities: list, today: date) -> str:
    """Draft, approved, or review due (review date passed, or a linked RoPA activity changed
    after approval: GDPR art. 35 para. 11)."""
    if dpia.get("status") != APPROVED:
        return DRAFT
    if dpia.get("review_date") and dpia["review_date"] < today.isoformat():
        return REVIEW_DUE
    approved = dpia.get("approved_at") or ""
    ids = set(dpia.get("activity_ids") or [])
    if any(a["id"] in ids and (a.get("updated_at") or "") > approved for a in activities):
        return REVIEW_DUE
    return APPROVED


def changed_activities(dpia: dict, activities: list) -> list:
    approved = dpia.get("approved_at") or ""
    ids = set(dpia.get("activity_ids") or [])
    return [a for a in activities if a["id"] in ids and (a.get("updated_at") or "") > approved]


def retain_until(dpia: dict) -> str:
    """OPDo art. 14: two years after the processing ends; "" while it has not ended."""
    ended = dpia.get("ended_at") or ""
    if not ended:
        return ""
    day = date.fromisoformat(ended[:10])
    return add_months(day, 12 * dc.KEEP_YEARS).isoformat()


def can_delete(dpia: dict, today: date) -> tuple:
    """(allowed, reason). A never-approved draft can be deleted; an approved DPIA only two
    years after the processing ended."""
    if not dpia.get("approved_at"):
        return True, ""
    until = retain_until(dpia)
    if not until:
        return False, N_("An approved DPIA is kept while the processing lasts and two years "
                       "after it ends (OPDo art. 14).")
    if until > today.isoformat():
        return False, i18n.fmt(N_('Keep it until {until} (OPDo art. 14).'), until=until)
    return True, ""


# --- Overview and dashboard ----------------------------------------------------------------------

def overview(activities: list, checks: list, dpias: list, today: date) -> list:
    """One row per active or draft RoPA activity: latest check, DPIA, next step. Open items
    first."""
    rows = []
    for activity in activities:
        if activity.get("status") == "retired":
            continue
        check = next((c for c in checks if activity["id"] in c["activity_ids"]), None)
        dpia = next((d for d in dpias if activity["id"] in d["activity_ids"]), None)
        state = status(dpia, activities, today) if dpia else ""
        if dpia:
            if state == DRAFT:
                step, open_ = f"Complete {dpia['ref']}", True
            elif state == REVIEW_DUE:
                step, open_ = f"Review {dpia['ref']}", True
            else:
                step, open_ = "", False
        elif not check:
            step, open_ = N_("Check whether a DPIA is needed"), True
        elif check["decision"] == DO:
            step, open_ = N_("Start the DPIA"), True
        elif check["result"] == TO_REVIEW and check["decision"] != DONT:
            step, open_ = N_("Ask your DPO"), True
        else:
            step, open_ = "", False
        rows.append({"activity": activity, "check": check, "dpia": dpia, "status": state,
                     "step": step, "open": open_})
    return sorted(rows, key=lambda r: (not r["open"], r["activity"].get("ref", "")))


def dashboard_status(rows: list) -> tuple:
    """(status, detail): "todo", "check" or "done"."""
    if not rows:
        return "check", N_("No RoPA activity to check yet.")
    unchecked = [r for r in rows if not r["check"] and not r["dpia"]]
    todo = [r for r in rows if r["open"] and (r["check"] or r["dpia"])]
    if todo:
        return "todo", i18n.fmt(N_('{todo} DPIA step(s) open: {lower} for "{name}".'), todo=len(todo), lower=todo[0]['step'].lower(), name=todo[0]['activity']['name'])
    if unchecked:
        return "check", i18n.fmt(N_('{unchecked} activity(ies) not checked yet.'), unchecked=len(unchecked))
    return "done", N_("Every activity is checked; approved DPIAs are up to date.")


# --- Plain-language overview -----------------------------------------------------------------------
# (state, sentence, action, target) per overview row; target is "check" or "dpia".
NOT_CHECKED, NO_DPIA, IN_PROGRESS, DONE_STATE, REVIEW_STATE, TO_START = (
    "not_checked", "no_dpia", "in_progress", "approved", "review", "to_start")
STATE_LABELS = {NOT_CHECKED: N_("Not checked yet"), NO_DPIA: N_("No DPIA needed"),
                TO_START: N_("DPIA to start"), IN_PROGRESS: N_("DPIA in progress"),
                DONE_STATE: N_("DPIA approved"), REVIEW_STATE: N_("Review needed")}


def explain(row: dict, missing_count: int = 0) -> tuple:
    """One overview row in plain words: (state, sentence, action label, target)."""
    check, item = row["check"], row["dpia"]
    if item:
        if row["status"] == DRAFT:
            left = (i18n.fmt(N_('{missing_count} item(s) still missing before approval.'), missing_count=missing_count) if missing_count
                    else N_("Everything is filled in: it can be approved."))
            return (IN_PROGRESS, i18n.fmt(N_('{ref} (version {version}) is being prepared. {left}'), ref=item['ref'], version=item['version'], left=left), "Continue", "dpia")
        if row["status"] == REVIEW_DUE:
            return (REVIEW_STATE, i18n.fmt(N_('{ref} must be reviewed: its review date has passed or the activity changed in the RoPA since approval.'), ref=item['ref']), "Review", "dpia")
        return (DONE_STATE, i18n.fmt(N_('{ref} approved by {approved_by} on {value}. Remaining risk {lower}; next review {review_date}.'), ref=item['ref'], approved_by=item['approved_by'], value=item['approved_at'][:10], lower=RESIDUAL_LABELS.get(item['result'], '').lower(), review_date=item['review_date']), "Open", "dpia")
    if not check:
        return (NOT_CHECKED, N_("We do not know yet whether this activity needs a DPIA. The "
                "check takes a few minutes."), N_("Check now"), "check")
    who = f"{check['confirmed_by']} on {check['confirmed_at'][:10]}"
    if check["decision"] == DO:
        return (TO_START, i18n.fmt(N_('Checked by {who}: a DPIA is {lower}. It has not been started yet.'), who=who, lower=RESULT_LABELS[check['result']].lower()), N_("Check again"), "check")
    if check["result"] == NOT_NEEDED:
        return (NO_DPIA, i18n.fmt(N_('Checked by {who}: no sign of a high risk, no DPIA needed.'), who=who),
                N_("Check again"), "check")
    reason = f" Reason: {check['decision_reason']}" if check["decision_reason"] else ""
    return (NO_DPIA, i18n.fmt(N_('Checked by {who}: result "{value}", decided not to do a DPIA.{reason}'), who=who, value=RESULT_LABELS[check['result']], reason=reason), N_("Check again"), "check")


def summary(rows: list, states: list) -> dict:
    """Counts for the three tiles at the top of the overview."""
    return {"to_check": states.count(NOT_CHECKED),
            "open": sum(s in (IN_PROGRESS, REVIEW_STATE, TO_START) for s in states),
            "done": sum(s in (DONE_STATE, NO_DPIA) for s in states)}


STEP_ORDER = {REVIEW_STATE: 0, TO_START: 1, IN_PROGRESS: 2, NOT_CHECKED: 3}
# Overview tiles: (key, title, states, colour state)
TILES = [("not_checked", N_("Not checked yet"), (NOT_CHECKED,), "open"),
         ("todo", N_("DPIA to do"), (TO_START, IN_PROGRESS), "partly"),
         ("review", N_("Review needed"), (REVIEW_STATE,), "open"),
         ("in_order", N_("In order"), (DONE_STATE, NO_DPIA), "done")]


def score(states: list) -> int:
    """Share of activities in order (DPIA approved, or checked and no DPIA), in per cent."""
    if not states:
        return 100
    return round(100 * sum(s in (DONE_STATE, NO_DPIA) for s in states) / len(states))


def next_steps(lines: list, count: int = 3) -> list:
    """The most urgent rows: review needed, DPIA to start, in progress, then unchecked.
    lines: (row, state, sentence, action, target)."""
    open_lines = [line for line in lines if line[1] in STEP_ORDER]
    return sorted(open_lines, key=lambda line: (STEP_ORDER[line[1]],
                                                line[0]["activity"].get("ref", "")))[:count]


def serious_gap(lines: list) -> str:
    """One sentence for the red strip: a DPIA is required but not approved, or due for
    review (FADP art. 22 para. 1)."""
    names = [line[0]["activity"]["name"] for line in lines
             if line[1] == REVIEW_STATE or (line[1] in (TO_START, IN_PROGRESS)
                                            and line[0]["check"]
                                            and line[0]["check"]["result"] == REQUIRED)]
    if not names:
        return ""
    shown = ", ".join(f"\"{n}\"" for n in names[:3]) + (
        f" and {len(names) - 3} more" if len(names) > 3 else "")
    return i18n.fmt(N_('A DPIA is required but not approved, or must be reviewed, for {shown}. Finish it before the processing starts or continues (FADP art. 22 para. 1).'), shown=shown)


def tiles(states: list) -> list:
    return [{"key": key, "title": title, "count": sum(s in members for s in states),
             "state": colour if any(s in members for s in states) else "done",
             "members": members} for key, title, members, colour in TILES]


def matrix_cells(risk_list: list, after: bool = False) -> dict:
    """Where each rated risk sits in the 4 x 4 matrix: {(severity, likelihood): [numbers]}.
    Numbers are the risks' positions in risk_list, from 1."""
    cells = {}
    for number, risk in enumerate(risk_list, 1):
        likelihood = risk.get("res_likelihood" if after else "likelihood")
        severity = risk.get("res_severity" if after else "severity")
        if likelihood and severity:
            cells.setdefault((int(severity), int(likelihood)), []).append(number)
    return cells


# --- Result at a glance (top of an assessment) -------------------------------------------------
APPOINT_TEXT = N_("To appoint a data protection adviser (DPO), contact Alpine Legal Cyber: "
                "{email}.")


def result_advice(result: str, org: dict) -> dict:
    """What the result means and who must be consulted, in plain words.
    FADP only: consulting the own data protection adviser replaces the FDPIC (art. 23 para. 4,
    if art. 10 para. 3 is met). GDPR: no such exception, the EU authority must be consulted
    (art. 36 para. 1)."""
    adviser = (org.get("adviser_name") or "").strip()
    gdpr = (org.get("gdpr_applies") or "") == YES
    if result == INCOMPLETE:
        return {"level": "info", "title": N_("Not assessed yet"),
                "text": N_("Rate every risk before and after the measures to see the result."),
                "ref": N_("FADP art. 22 para. 3"), "appoint": False}
    if result == RESIDUAL_REDUCED:
        return {"level": "done", "title": N_("Remaining risk reduced"),
                "text": N_("No authority needs to be consulted. Approve the DPIA and review it "
                        "when the processing changes."),
                "ref": N_("FADP art. 23 para. 1; GDPR art. 36 para. 1") if gdpr
                else N_("FADP art. 23 para. 1"),
                "appoint": False}
    if gdpr:
        swiss = (i18n.fmt(N_("For the Swiss side, consulting your data protection adviser "
                             "({adviser}) replaces the FDPIC."), adviser=adviser) if adviser else
                 N_("For the Swiss side, consult the FDPIC, or a data protection adviser you "
                    "appoint."))
        text = i18n.fmt(N_("The GDPR applies: consult the competent EU supervisory authority before "
                           "you start; under the GDPR, consulting your own DPO does not replace it. "
                           "{swiss}"), swiss=swiss)
        return {"level": "high", "title": N_("Remaining risk high: consult the authority"),
                "text": text, "ref": N_("GDPR art. 36 para. 1; FADP art. 23 para. 1 and 4"),
                "appoint": not adviser}
    if adviser:
        text = i18n.fmt(N_('Consult your data protection adviser ({adviser}) before you start. Under Swiss law this is enough: you do not need to consult the FDPIC, provided the adviser is {conditions}.'), adviser=adviser, conditions=ADVISER_CONDITIONS)
        return {"level": "high", "title": N_("Remaining risk high: consult your DPO"),
                "text": text, "ref": N_("FADP art. 23 para. 4; FADP art. 10 para. 3 let. a to d"),
                "appoint": False}
    return {"level": "high", "title": N_("Remaining risk high: consult the FDPIC or a DPO"),
            "text": N_("Consult the FDPIC before you start (answer within 2 months, with a fee). "
                    "Under Swiss law, consulting a data protection adviser you have appointed "
                    "is enough instead."),
            "ref": N_("FADP art. 23 para. 1, 2 and 4; FADP art. 10 para. 3"), "appoint": True}


def progress(item: dict, risk_list: list, org: dict) -> dict:
    """Completion of an assessment for the ring: items done out of all items needed for
    approval, and what is missing per section."""
    gaps = missing(item, risk_list, org)
    total = sum(required for fields in dc.FIELDS.values() for _, _, required in fields)
    total += len(dc.PRINCIPLES) + max(len(risk_list), 1) * 3
    principles = (item.get("sections") or {}).get("principles", {})
    open_principles = sum(not principles.get(k) for k, _, _ in dc.PRINCIPLES)
    missing_count = len(gaps) - (1 if open_principles else 0) + open_principles
    if not risk_list:
        missing_count += 2  # no risk: rating and measures cannot be done either
    if residual(risk_list) == RESIDUAL_HIGH:
        total += sum(1 for key, _, _ in consultation(RESIDUAL_HIGH, org,
                                                     item.get("consultation") or {})
                     if key in ("fdpic", "eu"))
    by_section = {}
    for section, _ in gaps:
        by_section[section] = by_section.get(section, 0) + 1
    if open_principles:
        by_section["processing"] = by_section.get("processing", 0) - 1 + open_principles
    done = max(total - missing_count, 0)
    return {"done": done, "total": total,
            "percent": round(100 * done / total) if total else 100, "by_section": by_section}
