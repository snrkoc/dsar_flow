"""RoPA page: record of processing activities (FADP art. 12, OPDo art. 24).

Four parts, as in the Streamlit page: the check whether a record is required, the activities
(one entry each), the organisation's details and the journal. Rules come from
registre_check.py, storage checks the role and writes the journal; these routes only read,
translate and pass the person's input on. Choice lists are sent as keys with labels: the page
sends keys back, never labels.
"""
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

import access
import accounts
import i18n
import localities
import processors as pr
import registre_ai
import registre_catalogue as catalogue
import registre_check as rc
import registre_export
import security as sec
import storage

from api import deps

router = APIRouter(prefix="/api/orgs/{org_id}", tags=["ropa"])
READ = deps.org_access("read", "ropa")
EDIT = deps.org_access("edit", "ropa")
ADMIN = deps.org_access("admin", "ropa")  # organisation details: Org Admins (storage too)
ANSWERS = {rc.NO: i18n.N_("No"), rc.YES: i18n.N_("Yes"), rc.UNSURE: i18n.N_("Not sure")}
DECISIONS = (rc.REQUIRED, rc.EXEMPT, rc.TO_REVIEW, rc.OUT_OF_SCOPE)
DECISION_LABELS = {rc.REQUIRED: i18n.N_("Record required"), rc.EXEMPT: i18n.N_("Exempt"),
                   rc.TO_REVIEW: i18n.N_("To review"), rc.OUT_OF_SCOPE: i18n.N_("Out of scope"),
                   rc.NOT_APPLICABLE: i18n.N_("Not applicable")}
HINT_TEXT = {
    "no": i18n.N_("No sensitive data selected: no large-scale sensitive processing."),
    "unlikely": i18n.N_("Sensitive data only in isolated cases: usually not large scale."),
    "possible": i18n.N_("Sensitive data processed regularly: look at the number of people and "
                        "the volume."),
    "likely": i18n.N_("Health or social aid data processed regularly: probably large scale (the "
                      "FDPIC names health and social action associations)."),
}
ROLE_REFS = {"controller": i18n.N_("FADP art. 12 para. 2 let. a"),
             "processor": i18n.N_("FADP art. 12 para. 3")}
ORG_FIELDS = ("name", "legal_form", "role", "address", "postcode", "town", "canton",
              "contact_email", "contact_phone", "responsible_name", "uid_number", "adviser_name",
              "adviser_company", "adviser_email", "eu_representative", "document_language",
              "gdpr_applies")


def _t(request: Request):
    lang = deps.request_language(request)
    return lambda value: i18n.translated(value, lang)


class Choice(BaseModel):
    key: str
    label: str


def _choices(options: dict, t, keys=None) -> list[Choice]:
    return [Choice(key=key, label=t(options[key])) for key in (keys or options) if key in options]


# --- Page summary and choice lists -----------------------------------------------------------

class ActivityRow(BaseModel):
    id: int
    ref: str
    name: str
    purpose: str
    sensitive: str  # "yes", "to_check" or "no"
    abroad: list[str]
    status: str
    status_label: str
    created: str
    updated: str


class Choices(BaseModel):
    statuses: list[Choice]
    roles: list[Choice]
    subjects: list[Choice]
    data_categories: list[Choice]
    sensitive: list[Choice]
    recipients: list[Choice]
    safeguards: list[Choice]
    consent: list[Choice]
    adequate_countries: str
    not_adequate_help: str
    consent_reference: str
    fiche_help: str
    legal_references: str


class Ropa(BaseModel):
    organisation: str
    org_line: str
    check_label: str
    check_date: str
    counts: dict[str, int]
    activities: list[ActivityRow]
    choices: Choices
    can_edit: bool


@router.get("/ropa", response_model=Ropa)
def get_ropa(org_id: str, request: Request, role: str = Depends(READ),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> Ropa:
    """Key figures, the list of activities and the choice lists of an entry."""
    t = _t(request)
    org = dict(storage.get_organisation(conn, org_id))
    activities = storage.list_activities(conn, org_id)
    last = storage.latest_register_check(conn, org_id)
    line = storage.controller_line(org)
    address = line.split(", ", 1)[1] if ", " in line else t(i18n.N_("address not entered yet"))
    org_line = t(i18n.fmt(i18n.N_("{legal_form} · {address} · {role} ({ref})"),
                          legal_form=rc.LEGAL_FORMS.get(org["legal_form"], org["legal_form"]),
                          address=address,
                          role=t(rc.ROLES[org["role"] or "controller"]).lower(),
                          ref=ROLE_REFS.get(org["role"],
                                            i18n.N_("FADP art. 12 para. 2 let. a and para. 3"))))
    rows = []
    for a in activities:
        abroad = [f"{x['country']} ({t(rc.ADEQUACY_LABELS[rc.adequacy(x['country'])[0]]).lower()})"
                  for x in a["transfers"]]
        rows.append(ActivityRow(
            id=a["id"], ref=a["ref"], name=a["name"], purpose=a["purpose"],
            sensitive="yes" if a["sensitive"] else ("to_check" if registre_ai.open_flags(a)
                                                     else "no"),
            abroad=abroad, status=a["status"], status_label=t(rc.ACTIVITY_STATUSES[a["status"]]),
            created=a["created_at"][:10], updated=a["updated_at"][:10]))
    choices = Choices(
        statuses=_choices(rc.ACTIVITY_STATUSES, t),
        roles=_choices({k: v for k, v in rc.ROLES.items() if k != "both"}, t),
        subjects=_choices(rc.DATA_SUBJECTS, t, rc.subject_order(org["legal_form"])),
        data_categories=_choices(rc.DATA_CATEGORIES, t),
        sensitive=_choices(rc.SENSITIVE_CATEGORIES, t),
        recipients=_choices(rc.RECIPIENTS, t),
        safeguards=_choices(rc.SAFEGUARDS, t),
        consent=[Choice(key=k, label=t(v)) for k, v in rc.CONSENT_CHOICES.items()],
        adequate_countries=t(i18n.fmt(
            i18n.N_("Countries with adequate protection (OPDo annex 1, state 1 December 2025): "
                    "{countries}. United States: only organisations certified under the "
                    "Swiss-US Data Privacy Framework."),
            countries=", ".join(t(c) for c in rc.ADEQUATE_COUNTRIES_EN))),
        not_adequate_help=t(rc.NOT_ADEQUATE_HELP), consent_reference=t(rc.CONSENT_REFERENCE),
        fiche_help=t(rc.FICHE_HELP_EN), legal_references=t(rc.LEGAL_REFERENCES))
    return Ropa(
        organisation=org["name"], org_line=org_line,
        check_label=t(DECISION_LABELS.get(last["decision"], last["decision"])) if last
        else t(i18n.N_("Not checked")),
        check_date=last["confirmed_at"][:10] if last else "",
        counts={"activities": len(activities),
                "active": sum(a["status"] == "active" for a in activities),
                "sensitive": sum(bool(a["sensitive"]) for a in activities),
                "abroad": sum(bool(a["transfers"]) for a in activities)},
        activities=rows, choices=choices, can_edit=role in access.NEEDS["edit"])


# --- One activity ----------------------------------------------------------------------------

class CategoryRow(BaseModel):
    category: str
    description: str = Field("", max_length=1000)
    retention: str = Field("", max_length=1000)


class RecipientRow(BaseModel):
    type: str
    detail: str = Field("", max_length=1000)


class TransferRow(BaseModel):
    recipient: str = Field("", max_length=1000)
    country: str = Field("", max_length=200)
    safeguard: str | None = None
    note: str = Field("", max_length=1000)


class ActivityIn(BaseModel):
    """An entry as the page sends it (keys, not labels). storage checks every field again."""
    name: str = Field(max_length=1000)
    purpose: str = Field(max_length=1000)
    status: str = "draft"
    role: str = "controller"
    controller_name: str = Field("", max_length=1000)
    joint_controllers: list[str] = []
    sub_purposes: list[str] = []
    data_subjects: list[str] = []
    data_subjects_note: str = Field("", max_length=1000)
    data_categories: list[CategoryRow] = []
    sensitive: list[str] = []
    recipients: list[RecipientRow] = []
    recipients_note: str = Field("", max_length=1000)
    transfers: list[TransferRow] = []
    consent: str = ""
    consent_where: str = Field("", max_length=1000)
    consent_withdraw: str = Field("", max_length=1000)
    consent_proof: str = Field("", max_length=1000)
    owner: str = Field("", max_length=1000)

    def fields(self) -> dict:
        """Keyword arguments for storage.add_activity / update_activity (without name, purpose)."""
        data = self.model_dump(exclude={"name", "purpose"})
        data["sub_purposes"] = [s.strip() for s in self.sub_purposes if s.strip()]
        data["joint_controllers"] = [s.strip() for s in self.joint_controllers if s.strip()]
        data["data_categories"] = [row for row in data["data_categories"] if row["category"]]
        data["recipients"] = [row for row in data["recipients"] if row["type"]]
        data["transfers"] = [row for row in data["transfers"]
                             if row["country"].strip() or row["recipient"].strip()]
        return data


class Flag(BaseModel):
    category: str
    label: str
    terms: list[str]


class LinkedProcessor(BaseModel):
    id: int
    ref: str
    name: str
    country: str


class Measure(BaseModel):
    text: str
    note: str  # "to confirm", "partly" or ""


class Adequacy(BaseModel):
    country: str
    status: str
    label: str
    note: str


class ActivityOut(ActivityIn):
    id: int
    ref: str
    updated: str
    updated_by: str
    flags: list[Flag]
    consent_gaps: list[str]
    processors: list[LinkedProcessor]
    missing_processors: list[str]
    protection_need: str
    protection_reason: str
    measures: list[Measure]
    adequacy: list[Adequacy]


def _activity_out(conn, org_id: str, activity: dict, t) -> ActivityOut:
    processors = storage.list_processors(conn, org_id)
    linked, missing = pr.linked_to_activity(processors, activity)
    context = storage.security_context(conn, org_id)
    rows = sec.rows(context, storage.security_answers(conn, org_id),
                    storage.list_security_custom(conn, org_id))
    need = next((n for n in sec.needs(context, storage.protection_overrides(conn, org_id))
                 if n["activity"]["id"] == activity["id"]), None)
    measures = []
    for row in sec.activity_measures(rows, activity["id"]):
        note = "to_confirm" if row["imported"] else ("partly" if row["answer"] == "partly" else "")
        measures.append(Measure(text=t(row["question"]).rstrip("?").rstrip("\u00a0\u202f "),
                                note=note))
    adequacy = []
    for row in activity["transfers"]:
        status, note = rc.adequacy(row["country"])
        adequacy.append(Adequacy(country=row["country"], status=status,
                                 label=t(rc.ADEQUACY_LABELS[status]), note=t(note)))
    flags = registre_ai.open_flags(activity)
    data = {key: activity.get(key) for key in ActivityIn.model_fields}
    for key in ("controller_name", "data_subjects_note", "recipients_note", "consent",
                "consent_where", "consent_withdraw", "consent_proof", "owner"):
        data[key] = data[key] or ""
    data["data_categories"] = [{"category": r["category"], "description": r.get("description") or "",
                                "retention": r.get("retention") or ""}
                               for r in activity["data_categories"]]
    data["recipients"] = [{"type": r["type"], "detail": r.get("detail") or ""}
                          for r in activity["recipients"]]
    data["transfers"] = [{"recipient": r.get("recipient") or "", "country": r.get("country") or "",
                          "safeguard": r.get("safeguard"), "note": r.get("note") or ""}
                         for r in activity["transfers"]]
    return ActivityOut(
        **data, id=activity["id"], ref=activity["ref"],
        updated=activity["updated_at"][:16].replace("T", " "),
        updated_by=accounts.who(conn, activity["updated_by"]),
        flags=[Flag(category=k, label=t(rc.SENSITIVE_CATEGORIES[k]), terms=list(terms))
               for k, terms in flags.items()],
        consent_gaps=[t(rc.CONSENT_FIELDS[g]) for g in rc.consent_gaps(activity)],
        processors=[LinkedProcessor(id=p["id"], ref=p["ref"], name=p["name"],
                                    country=p["hosting_country"] or "") for p in linked],
        missing_processors=missing,
        protection_need=t(sec.NEED_LABELS[need["level"]]) if need else "",
        protection_reason=(need["override"]["reason"] if need["override"]
                           else "; ".join(t(r) for r in need["reasons"])) if need else "",
        measures=measures, adequacy=adequacy)


@router.get("/ropa/activities/{activity_id}", response_model=ActivityOut)
def get_activity(org_id: str, activity_id: int, request: Request, _role: str = Depends(READ),
                 conn: sqlite3.Connection = Depends(deps.get_db)) -> ActivityOut:
    """One entry with what the page shows around it: open sensitive-data hints, consent fields
    still empty, linked data processors, security measures from Security, adequacy per country."""
    return _activity_out(conn, org_id, storage.get_activity(conn, org_id, activity_id),
                         _t(request))


class Saved(BaseModel):
    id: int
    ref: str
    changed: bool = True


@router.post("/ropa/activities", response_model=Saved, status_code=201)
def add_activity(org_id: str, body: ActivityIn, user=Depends(deps.current_user),
                 _role: str = Depends(EDIT), conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    new_id = storage.add_activity(conn, org_id, user["id"], body.name, body.purpose, **body.fields())
    return Saved(id=new_id, ref=storage.get_activity(conn, org_id, new_id)["ref"])


@router.put("/ropa/activities/{activity_id}", response_model=Saved)
def update_activity(org_id: str, activity_id: int, body: ActivityIn,
                    user=Depends(deps.current_user), _role: str = Depends(EDIT),
                    conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    before = storage.get_activity(conn, org_id, activity_id)
    storage.update_activity(conn, org_id, activity_id, user["id"], name=body.name,
                            purpose=body.purpose, **body.fields())
    after = storage.get_activity(conn, org_id, activity_id)
    stamp = ("updated_at", "updated_by")
    changed = {k: v for k, v in after.items() if k not in stamp} != \
        {k: v for k, v in before.items() if k not in stamp}
    return Saved(id=activity_id, ref=after["ref"], changed=changed)


class SensitiveDecision(BaseModel):
    decision: str  # "mark" or "dismiss"


@router.post("/ropa/activities/{activity_id}/sensitive", status_code=204)
def decide_sensitive(org_id: str, activity_id: int, body: SensitiveDecision,
                     user=Depends(deps.current_user), _role: str = Depends(EDIT),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The person decides on the open sensitive-data hints: sensitive, or not (journal)."""
    activity = storage.get_activity(conn, org_id, activity_id)
    flags = registre_ai.open_flags(activity)
    if body.decision == "mark":
        change = {"sensitive": [k for k in rc.SENSITIVE_CATEGORIES
                                if k in activity["sensitive"] or k in flags]}
    elif body.decision == "dismiss":
        change = {"sensitive_dismissed": [k for k in rc.SENSITIVE_CATEGORIES
                                          if k in activity["sensitive_dismissed"] or k in flags]}
    else:
        raise deps.ApiError(400, i18n.N_("Unknown choice"), "bad_choice")
    storage.update_activity(conn, org_id, activity_id, user["id"], **change)
    return Response(status_code=204)


@router.post("/ropa/example", response_model=Saved, status_code=201)
def add_example(org_id: str, user=Depends(deps.current_user), _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    """A fictional example entry to adapt, in the organisation's document language."""
    org = storage.get_organisation(conn, org_id)
    example = i18n.translated(rc.example_activity(org["legal_form"]), storage.document_language(org))
    new_id = storage.add_activity(conn, org_id, user["id"], example.pop("name"),
                                  example.pop("purpose"), **example)
    return Saved(id=new_id, ref=storage.get_activity(conn, org_id, new_id)["ref"])


class ProcessorName(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.post("/ropa/activities/{activity_id}/processors", response_model=Saved, status_code=201)
def add_processor(org_id: str, activity_id: int, body: ProcessorName,
                  user=Depends(deps.current_user), _role: str = Depends(EDIT),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    """A data processor named in the entry but not in the processor list: create it, linked."""
    storage.get_activity(conn, org_id, activity_id)
    new_id = storage.add_processor(conn, org_id, user["id"], body.name.strip(),
                                   activity_ids=[activity_id])
    processor = next(p for p in storage.list_processors(conn, org_id) if p["id"] == new_id)
    return Saved(id=new_id, ref=processor["ref"])


# --- Draft the record from a description (AI suggests, the person ticks) ---------------------

class CatalogueEntry(BaseModel):
    key: str
    name: str
    purpose: str
    present: bool
    check_sensitive: bool


class DraftOptions(BaseModel):
    entries: list[CatalogueEntry]
    max_description: int


@router.get("/ropa/draft", response_model=DraftOptions)
def draft_options(org_id: str, request: Request, _role: str = Depends(EDIT),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> DraftOptions:
    t = _t(request)
    org = storage.get_organisation(conn, org_id)
    existing = {a["name"].casefold() for a in storage.list_activities(conn, org_id)}
    entries = []
    for key in catalogue.entries_for(org["legal_form"]):
        entry = catalogue.CATALOGUE[key]
        names = {entry["name"].casefold(), t(entry["name"]).casefold(),
                 i18n.gettext(entry["name"], storage.document_language(org)).casefold()}
        entries.append(CatalogueEntry(key=key, name=t(entry["name"]), purpose=t(entry["purpose"]),
                                      present=bool(names & existing),
                                      check_sensitive=bool(entry.get("check_sensitive"))))
    return DraftOptions(entries=entries, max_description=registre_ai.MAX_DESCRIPTION)


class Description(BaseModel):
    description: str = Field(max_length=registre_ai.MAX_DESCRIPTION)


class Suggestions(BaseModel):
    ai: list[str]
    rules: list[str]
    note: str


@router.post("/ropa/draft/suggest", response_model=Suggestions)
def suggest(org_id: str, body: Description, request: Request, _role: str = Depends(EDIT),
            conn: sqlite3.Connection = Depends(deps.get_db)) -> Suggestions:
    """Catalogue activities suggested by the local model and by fixed keyword rules. Only a
    suggestion: the person ticks what applies. The model runs locally (Ollama)."""
    if not body.description.strip():
        raise deps.ApiError(400, i18n.N_("Describe the organisation first."), "empty")
    org = storage.get_organisation(conn, org_id)
    rules = registre_ai.keyword_activities(body.description, org["legal_form"])
    try:
        ai_keys, note = registre_ai.suggest_activities(body.description, org["legal_form"]), ""
    except registre_ai.AIUnavailable as error:
        ai_keys = []
        note = _t(request)(i18n.fmt(i18n.N_("{error}. These suggestions come from keyword rules "
                                            "only."), error=str(error)))
    known = set(catalogue.entries_for(org["legal_form"]))
    return Suggestions(ai=[k for k in ai_keys if k in known], rules=[k for k in rules if k in known],
                       note=note)


class DraftKeys(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=50)


@router.post("/ropa/draft/add", response_model=list[Saved], status_code=201)
def add_drafts(org_id: str, body: DraftKeys, user=Depends(deps.current_user),
               _role: str = Depends(EDIT), conn: sqlite3.Connection = Depends(deps.get_db)) -> list[Saved]:
    """The ticked catalogue activities become draft entries, in the document language."""
    org = storage.get_organisation(conn, org_id)
    allowed = set(catalogue.entries_for(org["legal_form"]))
    if not set(body.keys) <= allowed:
        raise deps.ApiError(400, i18n.N_("Unknown activity in the catalogue"), "bad_choice")
    saved = []
    for key in dict.fromkeys(body.keys):
        fiche = i18n.translated(catalogue.draft_fiche(key), storage.document_language(org))
        new_id = storage.add_activity(conn, org_id, user["id"], fiche.pop("name"),
                                      fiche.pop("purpose"), **fiche)
        saved.append(Saved(id=new_id, ref=storage.get_activity(conn, org_id, new_id)["ref"]))
    return saved


# --- Is a record required? -------------------------------------------------------------------

class Headcount(BaseModel):
    key: str
    label: str
    counted: bool
    basis: str
    may_exclude: bool


class Reason(BaseModel):
    text: str
    reference: str


class Suggestion(BaseModel):
    status: str
    label: str
    reasons: list[Reason]
    scope: str


class CheckAnswers(BaseModel):
    year: int = Field(ge=2023, le=2100)
    headcount: dict[str, int] = {}
    excluded: list[str] = []
    sensitive: str = rc.UNSURE
    profiling: str = rc.UNSURE
    gdpr_art9: str = rc.UNSURE
    gdpr_occasional: str = rc.UNSURE
    gdpr_risk: str = rc.UNSURE


class CheckIn(CheckAnswers):
    decision: str
    note: str = Field("", max_length=1000)


class LastCheck(BaseModel):
    year: int
    decision: str
    decision_label: str
    collaborators: int
    by: str
    on: str
    answers: CheckAnswers


class CheckPage(BaseModel):
    help: str
    legal_references: str
    threshold: int
    headcount: list[Headcount]
    answers: list[Choice]
    decisions: list[Choice]
    gdpr_asked: bool
    sensitive_entries: list[str]
    unreviewed: list[str]
    ticked_sensitive: list[str]
    hints: dict[str, str]
    last: LastCheck | None


@router.get("/ropa/check", response_model=CheckPage)
def check_page(org_id: str, request: Request, _role: str = Depends(READ),
               conn: sqlite3.Connection = Depends(deps.get_db)) -> CheckPage:
    """The questions (OPDo art. 24, GDPR art. 30 para. 5) and the last confirmed check."""
    t = _t(request)
    org = storage.get_organisation(conn, org_id)
    activities = storage.list_activities(conn, org_id)
    short = {key: t(label).split(",")[0] for key, label in rc.SENSITIVE_CATEGORIES.items()}
    last = storage.latest_register_check(conn, org_id)
    last_out = None
    if last:
        last_out = LastCheck(
            year=last["reference_year"], decision=last["decision"],
            decision_label=t(DECISION_LABELS.get(last["decision"], last["decision"])),
            collaborators=last["collaborators"], by=last["confirmed_by"],
            on=last["confirmed_at"][:10],
            answers=CheckAnswers(year=last["reference_year"], headcount=last["headcount"],
                                 excluded=last["excluded"], sensitive=last["sensitive_large_scale"],
                                 profiling=last["high_risk_profiling"],
                                 gdpr_art9=last["gdpr_art9_art10"],
                                 gdpr_occasional=last["gdpr_occasional_only"],
                                 gdpr_risk=last["gdpr_likely_risk"]))
    return CheckPage(
        help=t(rc.help_text(org["legal_form"])), legal_references=t(rc.LEGAL_REFERENCES),
        threshold=rc.THRESHOLD,
        headcount=[Headcount(key=k, label=t(label), counted=counted, basis=t(basis),
                             may_exclude=k in rc.DEPENDS)
                   for k, label, counted, basis in rc.HEADCOUNT_TYPES],
        answers=_choices(ANSWERS, t, (rc.NO, rc.YES, rc.UNSURE)),
        decisions=_choices(DECISION_LABELS, t, DECISIONS),
        gdpr_asked=org["gdpr_applies"] != rc.NO,
        sensitive_entries=[f"{a['ref']} ({', '.join(short[k] for k in a['sensitive'])})"
                           for a in activities if a["sensitive"]],
        unreviewed=[a["ref"] for a in activities if registre_ai.open_flags(a)],
        ticked_sensitive=sorted({k for a in activities for k in a["sensitive"]}),
        hints={k: t(v) for k, v in HINT_TEXT.items()},
        last=last_out)


class CheckResult(BaseModel):
    collaborators: int
    nlpd: Suggestion
    gdpr: Suggestion


def _suggestion(result, t) -> Suggestion:
    return Suggestion(status=result.status, label=t(DECISION_LABELS[result.status]),
                      reasons=[Reason(text=t(text), reference=t(ref)) for text, ref in result.reasons],
                      scope=result.scope)


@router.post("/ropa/check/evaluate", response_model=CheckResult)
def evaluate_check(org_id: str, body: CheckAnswers, request: Request, _role: str = Depends(READ),
                   conn: sqlite3.Connection = Depends(deps.get_db)) -> CheckResult:
    """The rules' suggestion for these answers (nothing is saved)."""
    t = _t(request)
    org = storage.get_organisation(conn, org_id)
    total = rc.total_collaborators(body.headcount, set(body.excluded) & rc.DEPENDS)
    return CheckResult(
        collaborators=total,
        nlpd=_suggestion(rc.check_nlpd(org["legal_form"], total, body.sensitive, body.profiling), t),
        gdpr=_suggestion(rc.check_gdpr(org["gdpr_applies"], total, body.gdpr_art9,
                                       body.gdpr_occasional, body.gdpr_risk), t))


class SensitiveHint(BaseModel):
    categories: list[str] = []
    regular: bool = False


@router.post("/ropa/check/hint")
def sensitive_hint(org_id: str, body: SensitiveHint, request: Request, _role: str = Depends(READ)) -> dict:
    """Guidance only: is the processing of sensitive data likely large scale?"""
    key = rc.large_scale_hint(set(body.categories), body.regular)
    return {"hint": key, "text": _t(request)(HINT_TEXT[key])}


@router.post("/ropa/check", status_code=201)
def save_check(org_id: str, body: CheckIn, user=Depends(deps.current_user),
               _role: str = Depends(EDIT), conn: sqlite3.Connection = Depends(deps.get_db)) -> dict:
    """The person confirms the decision; a decision other than the suggestion needs a note."""
    check_id = storage.save_register_check(
        conn, org_id, user["id"], body.year, body.headcount, body.sensitive, body.profiling,
        set(body.excluded) & rc.DEPENDS, body.gdpr_art9, body.gdpr_occasional, body.gdpr_risk,
        body.decision, body.note)
    return {"id": check_id}


# --- Organisation details --------------------------------------------------------------------

class OrganisationOut(BaseModel):
    values: dict[str, str]
    legal_forms: list[Choice]
    roles: list[Choice]
    role_question: str
    role_help: str
    languages: list[Choice]
    answers: list[Choice]
    cantons: list[str]
    localities_source: str
    can_edit: bool


@router.get("/organisation", response_model=OrganisationOut)
def get_organisation(org_id: str, request: Request, role: str = Depends(READ),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> OrganisationOut:
    t = _t(request)
    org = dict(storage.get_organisation(conn, org_id))
    values = {key: str(org.get(key) or "") for key in ORG_FIELDS}
    values["document_language"] = storage.document_language(org)
    values["role"] = values["role"] or "controller"
    values["gdpr_applies"] = values["gdpr_applies"] or rc.UNSURE
    return OrganisationOut(
        values=values, legal_forms=_choices(rc.LEGAL_FORMS, t), roles=_choices(rc.ROLES, t),
        role_question=t(rc.ROLE_QUESTION), role_help=t(rc.ROLE_HELP),
        languages=[Choice(key=k, label=v) for k, v in i18n.LANGUAGES.items()],
        answers=_choices(ANSWERS, t, (rc.NO, rc.YES, rc.UNSURE)),
        cantons=list(localities.CANTONS), localities_source=localities.SOURCE,
        can_edit=role in access.NEEDS["admin"])


class OrganisationIn(BaseModel):
    name: str = Field(max_length=200)
    legal_form: str
    role: str = "controller"
    address: str = Field("", max_length=500)
    postcode: str = Field("", max_length=10)
    town: str = Field("", max_length=200)
    canton: str = Field("", max_length=2)
    contact_email: str = Field("", max_length=200)
    contact_phone: str = Field("", max_length=50)
    responsible_name: str = Field("", max_length=200)
    uid_number: str = Field("", max_length=50)
    adviser_name: str = Field("", max_length=200)
    adviser_company: str = Field("", max_length=200)
    adviser_email: str = Field("", max_length=200)
    eu_representative: str = Field("", max_length=500)
    document_language: str = "en"
    gdpr_applies: str = rc.UNSURE


@router.put("/organisation", status_code=204)
def save_organisation(org_id: str, body: OrganisationIn, user=Depends(deps.current_user),
                      _role: str = Depends(ADMIN),
                      conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Save the details; storage checks the role, the e-mails and the Swiss address."""
    storage.update_organisation(conn, org_id, user["id"], **body.model_dump())
    return Response(status_code=204)


class Locality(BaseModel):
    postcode: str
    town: str
    canton: str
    label: str


@router.get("/localities", response_model=list[Locality])
def find_localities(org_id: str, q: str = Query("", max_length=60), _role: str = Depends(READ)) -> list[Locality]:
    """Swiss postcodes and towns (offline directory) matching what the person types."""
    text = q.strip().casefold()
    if len(text) < 2:
        return []
    found = [row for row in localities.load()
             if row[0].startswith(text) or row[1].casefold().startswith(text)]
    return [Locality(postcode=p, town=town, canton=c, label=localities.label((p, town, c)))
            for p, town, c in found[:30]]


# --- Journal and exports ---------------------------------------------------------------------

class JournalEntry(BaseModel):
    when: str
    who: str
    what: str


@router.get("/ropa/journal", response_model=list[JournalEntry])
def journal(org_id: str, _role: str = Depends(READ),
            conn: sqlite3.Connection = Depends(deps.get_db)) -> list[JournalEntry]:
    """Every change to the record, newest first (account ids shown as names)."""
    return [JournalEntry(when=e["at"], who=accounts.who(conn, e["actor"]),
                         what=accounts.humanize(conn, e["action"]))
            for e in reversed(storage.list_registre_events(conn, org_id))]


@router.get("/ropa/export.{kind}")
def export(org_id: str, kind: str, user=Depends(deps.current_user), _role: str = Depends(READ),
           conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The record as Excel (CNIL layout) or PDF, in the document language; audited."""
    if kind not in ("xlsx", "pdf"):
        raise deps.ApiError(404, i18n.N_("Not found"), "not_found")
    org = storage.get_organisation(conn, org_id)
    lang = storage.document_language(org)
    rows = storage.security_rows(conn, org_id)  # let. f comes from Security
    activities = [dict(a, security_text=sec.ropa_text(rows, a["id"], lang))
                  for a in storage.list_activities(conn, org_id)]
    check = storage.latest_register_check(conn, org_id)
    if kind == "xlsx":
        content = registre_export.to_xlsx(org, activities, check, lang)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content, media = registre_export.to_pdf(org, activities, check, lang), "application/pdf"
    deps.audit_export(conn, org_id, user, f"RoPA {'Excel' if kind == 'xlsx' else 'PDF'}")
    name = f"ropa_{date.today().isoformat()}.{kind}"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
