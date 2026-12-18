"""DPIA page: data protection impact assessment (FADP art. 22 and 23, OPDo art. 14; GDPR
art. 35 and 36 where it applies).

Four parts, as in the Streamlit page: the overview (where each RoPA activity stands), the check
(is a DPIA needed?), the assessments (eight sections, risks, approval, consultation) and the
questions and answers. The rules are in dpia.py; storage checks the role, locks approved
versions and writes the journal. These routes only read, translate and pass the person's input
on. A named person confirms every check and approves every assessment.
"""
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

import access
import accounts
import dpia as dp
import dpia_catalogue as dc
import dpia_export
import i18n
import security_catalogue as sc
import storage
import support

from api import deps

router = APIRouter(prefix="/api/orgs/{org_id}/dpia", tags=["dpia"])
READ = deps.org_access("read", "dpia")
EDIT = deps.org_access("edit", "dpia")
N_ = i18n.N_
ACTIONS = {"dpia": {dp.IN_PROGRESS: N_("Continue"), dp.REVIEW_STATE: N_("Review"),
                    dp.DONE_STATE: N_("Open")},
           "check": {dp.NOT_CHECKED: N_("Check now")}}
SECTION_SHORT = {"risks": N_("4. Risks")}
RESULT_TEXTS = {dp.RESIDUAL_HIGH: N_("Residual risk high"),
                dp.RESIDUAL_REDUCED: N_("Residual risk reduced"),
                dp.INCOMPLETE: N_("Residual risk not assessed yet")}


def _t(request: Request):
    lang = deps.request_language(request)
    return lambda value: i18n.translated(value, lang)


class Choice(BaseModel):
    key: str
    label: str


def _choices(options: dict, t) -> list[Choice]:
    return [Choice(key=str(k), label=t(v)) for k, v in options.items()]


# --- Page: overview, assessments, questions and answers -----------------------------------------

class OverviewLine(BaseModel):
    activity_id: int
    ref: str
    name: str
    draft_in_ropa: bool
    state: str
    state_label: str
    sentence: str
    action: str
    target: str  # "check" or "dpia"
    dpia_id: int | None


class Tile(BaseModel):
    key: str
    title: str
    count: int
    state: str  # "open", "partly" or "done"
    members: list[str]


class AssessmentRow(BaseModel):
    id: int
    ref: str
    title: str
    version: int
    status: str
    status_label: str
    result: str
    result_label: str


class Faq(BaseModel):
    question: str
    answer: str
    source: str


class DpiaPage(BaseModel):
    organisation: str
    intro: str
    score: int
    in_order: int
    total: int
    next_steps: list[OverviewLine]
    serious_gap: str
    tiles: list[Tile]
    lines: list[OverviewLine]
    assessments: list[AssessmentRow]
    activities: list[Choice]
    faq: list[Faq]
    can_edit: bool


def _lines(conn, org_id: str, org: dict, t) -> list:
    """(row, state, sentence, action, target) per RoPA activity, as dp.explain gives them."""
    lines = []
    for row in storage.dpia_overview(conn, org_id, date.today()):
        gaps = 0
        if row["dpia"] and row["status"] == dp.DRAFT:
            gaps = len(dp.missing(row["dpia"], storage.dpia_risk_rows(
                conn, org_id, row["dpia"]["id"]), org))
        lines.append((row, *dp.explain(row, gaps)))
    return lines


def _line_out(line, t) -> OverviewLine:
    row, state, sentence, action, target = line
    activity = row["activity"]
    label = ACTIONS.get(target, {}).get(state, action)
    return OverviewLine(activity_id=activity["id"], ref=activity["ref"], name=activity["name"],
                        draft_in_ropa=activity.get("status") == "draft", state=state,
                        state_label=t(dp.STATE_LABELS[state]), sentence=t(sentence),
                        action=t(label), target=target,
                        dpia_id=row["dpia"]["id"] if row["dpia"] else None)


@router.get("", response_model=DpiaPage)
def get_page(org_id: str, request: Request, role: str = Depends(READ),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> DpiaPage:
    """Where every activity stands, the list of assessments and the questions and answers."""
    t = _t(request)
    org = dict(storage.get_organisation(conn, org_id))
    lines = _lines(conn, org_id, org, t)
    states = [line[1] for line in lines]
    activities = [a for a in storage.list_activities(conn, org_id) if a.get("status") != "retired"]
    today = date.today()
    assessments = []
    for item in storage.list_dpias(conn, org_id):
        state = dp.status(item, activities, today)
        result = item["result"] if item["status"] == dp.APPROVED else dp.residual(
            storage.dpia_risk_rows(conn, org_id, item["id"]))
        assessments.append(AssessmentRow(
            id=item["id"], ref=item["ref"], title=item["title"], version=item["version"],
            status=state, status_label=t(dp.STATUS_LABELS[state]), result=result,
            result_label=t(RESULT_TEXTS[result])))
    return DpiaPage(
        organisation=org["name"],
        intro=t(N_("A data protection impact assessment (DPIA) is needed before a processing that "
                   "is likely to carry a high risk for the people concerned. Check each activity "
                   "first; if a DPIA is needed, describe the processing, rate the risks, link the "
                   "measures and decide whether what remains is acceptable (FADP art. 22 and "
                   "23).")),
        score=dp.score(states), in_order=sum(s in (dp.DONE_STATE, dp.NO_DPIA) for s in states),
        total=len(states), next_steps=[_line_out(line, t) for line in dp.next_steps(lines)],
        serious_gap=t(dp.serious_gap(lines)),
        tiles=[Tile(key=tile["key"], title=t(tile["title"]), count=tile["count"],
                    state=tile["state"], members=list(tile["members"]))
               for tile in dp.tiles(states)],
        lines=[_line_out(line, t) for line in lines], assessments=assessments,
        activities=[Choice(key=str(a["id"]), label=f"{a['ref']} · {a['name']}")
                    for a in activities],
        faq=[Faq(question=t(q), answer=t(a), source=t(s)) for q, a, s in dc.FAQ],
        can_edit=role in access.NEEDS["edit"])


# --- Check: is a DPIA needed? --------------------------------------------------------------------

class Question(BaseModel):
    key: str
    text: str
    help: str
    reference: str
    suggested: str
    source: str


class Reason(BaseModel):
    text: str
    reference: str


class CheckView(BaseModel):
    absolute: list[Question]
    notable: list[Question]
    overall: Question
    exemptions: list[Question]
    show_exemptions: bool
    hints: list[str]
    answers: dict[str, str]
    result: str
    result_label: str
    reasons: list[Reason]
    gdpr_note: str
    answer_choices: list[Choice]
    signer: str


class CheckIn(BaseModel):
    activity_ids: list[int] = Field(min_length=1, max_length=100)
    answers: dict[str, str] | None = None


def _picked(context: dict, ids: list[int]) -> list:
    own = {a["id"]: a for a in context["activities"] if a.get("status") != "retired"}
    if not ids or set(ids) - set(own):
        raise deps.ApiError(400, N_("Choose at least one RoPA activity of this organisation"),
                            "bad_request")
    return [own[i] for i in ids]


@router.post("/check/evaluate", response_model=CheckView)
def evaluate(org_id: str, body: CheckIn, request: Request, user=Depends(deps.current_user),
             _role: str = Depends(READ),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> CheckView:
    """The questions with the answers suggested from the RoPA, Processors and setup wizard, and
    the result of the rules for the answers given. Nothing is saved."""
    t = _t(request)
    context = storage.dpia_context(conn, org_id)
    picked = _picked(context, body.activity_ids)
    suggested = dp.prefill(picked, context["processors"], context)
    if body.answers is None:
        answers = {key: value for key, (value, _source) in suggested.items()}
    else:
        unknown = set(body.answers) - set(dc.ALL_QUESTIONS)
        if unknown or any(v and v not in dc.ANSWERS for v in body.answers.values()):
            raise deps.ApiError(400, N_("Unknown question or answer"), "bad_request")
        answers = {k: v for k, v in body.answers.items() if v}
    asked = dp.questions(context["gdpr"])

    def question(q) -> Question:
        value, source = suggested.get(q.key, ("", ""))
        return Question(key=q.key, text=t(q.text), help=t(q.help), reference=t(q.ref),
                        suggested=value or "", source=t(source))

    result = dp.evaluate(answers, context["gdpr"])
    return CheckView(
        absolute=[question(q) for q in asked["absolute"]],
        notable=[question(q) for q in asked["notable"]], overall=question(dc.OVERALL),
        exemptions=[question(q) for q in asked["exemptions"]],
        show_exemptions=dp.evaluate({k: v for k, v in answers.items()
                                     if k not in {q.key for q in dc.EXEMPTIONS}},
                                    context["gdpr"]).result == dp.REQUIRED,
        hints=[t(h) for h in dp.hints(picked, context["needs"])], answers=answers,
        result=result.result, result_label=t(dp.RESULT_LABELS[result.result]),
        reasons=[Reason(text=t(text), reference=t(ref)) for text, ref in result.reasons],
        gdpr_note=t(result.gdpr_note), answer_choices=_choices(dc.ANSWERS, t),
        signer=accounts.who(conn, user["id"]))


class Decision(BaseModel):
    activity_ids: list[int] = Field(min_length=1, max_length=100)
    answers: dict[str, str]
    decision: str
    reason: str = Field("", max_length=4000)


class Confirmed(BaseModel):
    check_id: int
    dpia_id: int | None


@router.post("/check", response_model=Confirmed, status_code=201)
def confirm_check(org_id: str, body: Decision, user=Depends(deps.current_user),
                  _role: str = Depends(EDIT),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Confirmed:
    """A named person confirms the result and decides; "do" starts the DPIA at once."""
    context = storage.dpia_context(conn, org_id)
    picked = _picked(context, body.activity_ids)
    answers = {k: v for k, v in body.answers.items() if v}
    check_id = storage.save_dpia_check(conn, org_id, user["id"], body.activity_ids, answers,
                                       body.decision, body.reason)
    dpia_id = None
    if body.decision == dp.DO:
        title = "DPIA: " + ", ".join(a["name"] for a in picked)
        dpia_id = storage.start_dpia(conn, org_id, user["id"], title[:dp.MAX_TEXT],
                                     body.activity_ids, check_id)
    return Confirmed(check_id=check_id, dpia_id=dpia_id)


class Planned(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    purpose: str = Field("", max_length=1000)


class Created(BaseModel):
    id: int


@router.post("/planned", response_model=Created, status_code=201)
def add_planned(org_id: str, body: Planned, user=Depends(deps.current_user),
                _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Created:
    """A planned processing that is not in the RoPA yet becomes a draft RoPA activity."""
    return Created(id=storage.add_planned_activity(conn, org_id, user["id"], body.name,
                                                   body.purpose))


# --- One assessment ------------------------------------------------------------------------------

class Field_(BaseModel):
    key: str
    label: str
    required: bool
    value: str


class Section(BaseModel):
    key: str
    title: str
    fields: list[Field_]
    missing: int


class Principle(BaseModel):
    key: str
    text: str
    reference: str
    value: str


class MeasureRow(BaseModel):
    key: str
    text: str
    status_label: str
    in_place: bool


class RiskOut(BaseModel):
    id: int
    number: int
    risk_key: str
    title: str
    example: str
    likelihood: int | None
    severity: int | None
    res_likelihood: int | None
    res_severity: int | None
    before: str
    before_label: str
    after: str
    after_label: str
    measures: list[str]
    measure_rows: list[MeasureRow]
    weak: int
    suggested_measures: list[str]
    other_measures: str
    cannot_influence: bool
    note: str


class Cell(BaseModel):
    severity: int
    likelihood: int
    level: str
    before: list[int]
    after: list[int]


class Advice(BaseModel):
    level: str
    title: str
    text: str
    reference: str
    appoint: str


class Duty(BaseModel):
    key: str
    text: str
    reference: str
    sent: str
    due: str


class Consultation(BaseModel):
    required: bool
    has_adviser: bool
    gdpr: bool
    adviser_hint: bool
    adviser_help: str
    duties: list[Duty]
    adviser_consulted: bool
    adviser_date: str
    fdpic_sent: str
    fdpic_extended: bool
    fdpic_answer: str
    eu_sent: str
    eu_extended: bool


class Version(BaseModel):
    version: int
    approved_by: str
    approved_at: str
    result_label: str


class AssessmentChoices(BaseModel):
    likelihood: list[Choice]
    severity: list[Choice]
    severity_help: str
    levels: list[Choice]
    principle_answers: list[Choice]
    acceptable: list[Choice]
    measures: list[Choice]
    areas: list[Choice]
    risks: list[Choice]


class Assessment(BaseModel):
    id: int
    ref: str
    title: str
    version: int
    status: str
    status_label: str
    locked: bool
    activities: list[str]
    changed_activities: list[str]
    result: str
    result_label: str
    advice: Advice
    percent: int
    done: int
    total: int
    missing: list[str]
    warnings: list[str]
    sections: list[Section]
    principles: list[Principle]
    risks: list[RiskOut]
    matrix: list[Cell]
    consultation: Consultation
    approved_by: str
    approved_on: str
    acceptable_label: str
    decision_reason: str
    review_date: str
    ended_at: str
    keep_until: str
    versions: list[Version]
    can_delete: bool
    delete_note: str
    signer: str
    choices: AssessmentChoices
    can_edit: bool  # the role may edit and this version is not locked
    may_edit: bool  # the role may edit (new version, end date, delete)


def _get(conn, org_id: str, dpia_id: int) -> dict:
    try:
        return storage.get_dpia(conn, org_id, dpia_id)
    except ValueError:
        raise deps.ApiError(404, N_("Not found"), "not_found") from None


@router.get("/{dpia_id}", response_model=Assessment)
def get_assessment(org_id: str, dpia_id: int, request: Request, user=Depends(deps.current_user),
                   role: str = Depends(READ),
                   conn: sqlite3.Connection = Depends(deps.get_db)) -> Assessment:
    """One assessment: sections, risks and both heat maps, what the result means, what is still
    missing before approval, the consultation and the approved versions."""
    t = _t(request)
    lang = deps.request_language(request)
    today = date.today()
    item = _get(conn, org_id, dpia_id)
    org = dict(storage.get_organisation(conn, org_id))
    risks = storage.dpia_risk_rows(conn, org_id, dpia_id)
    activities = storage.list_activities(conn, org_id)
    security = storage.security_rows(conn, org_id)
    state = dp.status(item, activities, today)
    locked = item["status"] == dp.APPROVED
    result = item["result"] if locked else dp.residual(risks)
    gaps = [] if locked else dp.missing(item, risks, org)
    progress = dp.progress(item, risks, org) if not locked else {
        "percent": 100, "done": 0, "total": 0, "by_section": {}}
    advice = dp.result_advice(result, org)
    titles = dict(dc.SECTIONS)
    sections = []
    for key, title in dc.SECTIONS:
        if key not in dc.FIELDS:
            continue
        values = item["sections"].get(key, {})
        sections.append(Section(
            key=key, title=t(title), missing=progress["by_section"].get(key, 0),
            fields=[Field_(key=f, label=t(label), required=required, value=values.get(f, ""))
                    for f, label, required in dc.FIELDS[key]]))
    principles = item["sections"].get("principles", {})
    levels = {k: t(v) for k, v in dc.LEVEL_LABELS.items()}
    known = {row["key"] for row in security}
    risk_out = []
    for number, risk in enumerate(risks, 1):
        catalogue = dc.RISK_BY_KEY.get(risk["risk_key"])
        risk_out.append(RiskOut(
            id=risk["id"], number=number, risk_key=risk["risk_key"], title=t(risk["title"]),
            example=t(catalogue.example) if catalogue else "",
            likelihood=risk["likelihood"], severity=risk["severity"],
            res_likelihood=risk["res_likelihood"], res_severity=risk["res_severity"],
            before=risk["before"], before_label=levels.get(risk["before"], t(N_("Not rated"))),
            after=risk["after"], after_label=levels.get(risk["after"], t(N_("Not rated"))),
            measures=risk["measures"],
            measure_rows=[MeasureRow(key=m["key"], text=t(m["text"]),
                                     status_label=t(m.get("status_label", "")),
                                     in_place=m["in_place"]) for m in risk["measure_rows"]],
            weak=len(risk["weak_measures"]),
            suggested_measures=[k for k in (catalogue.measures if catalogue else ()) if k in known],
            other_measures=risk["other_measures"], cannot_influence=bool(risk["cannot_influence"]),
            note=risk["note"]))
    before, after = dp.matrix_cells(risks), dp.matrix_cells(risks, after=True)
    matrix = [Cell(severity=s, likelihood=lk, level=dc.MATRIX[s][lk], before=before.get((s, lk), []),
                   after=after.get((s, lk), []))
              for s in (4, 3, 2, 1) for lk in (1, 2, 3, 4)]
    data = item["consultation"]
    duties = dp.consultation(result, org, data)
    names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    chosen = {r["risk_key"] for r in risks}
    appoint = ""
    if advice["appoint"]:
        appoint = t(dp.APPOINT_TEXT).format(email=support.SUPPORT_EMAIL)
    allowed, why = dp.can_delete(item, today)
    return Assessment(
        id=item["id"], ref=item["ref"], title=item["title"], version=item["version"],
        status=state, status_label=t(dp.STATUS_LABELS[state]), locked=locked,
        activities=[names[i] for i in item["activity_ids"] if i in names],
        changed_activities=[a["name"] for a in dp.changed_activities(item, activities)]
        if locked else [],
        result=result, result_label=t(RESULT_TEXTS.get(result, dp.RESIDUAL_LABELS.get(result, ""))),
        advice=Advice(level=advice["level"], title=t(advice["title"]), text=t(advice["text"]),
                      reference=t(advice["ref"]), appoint=appoint),
        percent=progress["percent"], done=progress["done"], total=progress["total"],
        missing=[t(text) for _section, text in gaps],
        warnings=[t(text) for text in dp.warnings(risks)],
        sections=sections,
        principles=[Principle(key=k, text=t(text), reference=t(ref), value=principles.get(k, ""))
                    for k, text, ref in dc.PRINCIPLES],
        risks=risk_out, matrix=matrix,
        consultation=Consultation(
            required=result == dp.RESIDUAL_HIGH,
            has_adviser=bool((org.get("adviser_name") or "").strip()),
            gdpr=(org.get("gdpr_applies") or "") == dc.YES,
            adviser_hint=any(key == "adviser_hint" for key, _x, _y in duties),
            adviser_help=t(i18n.fmt(N_("The adviser must be {conditions} (FADP art. 23 para. 4; "
                                       "FADP art. 10 para. 3 let. a to d). Enter the adviser in "
                                       "the organisation details first."),
                                    conditions=dp.ADVISER_CONDITIONS)),
            duties=[Duty(key=key, text=t(text), reference=t(ref),
                         sent=data.get(f"{key}_sent", ""),
                         due=dp.answer_due(key, data.get(f"{key}_sent", ""),
                                           bool(data.get(f"{key}_extended"))))
                    for key, text, ref in duties],
            adviser_consulted=bool(data.get("adviser_consulted")),
            adviser_date=data.get("adviser_date", ""), fdpic_sent=data.get("fdpic_sent", ""),
            fdpic_extended=bool(data.get("fdpic_extended")),
            fdpic_answer=data.get("fdpic_answer", ""), eu_sent=data.get("eu_sent", ""),
            eu_extended=bool(data.get("eu_extended"))),
        approved_by=item["approved_by"] if locked else "",
        approved_on=i18n.format_date(item["approved_at"], lang) if locked else "",
        acceptable_label=t(dc.RESULT_ACCEPTABLE.get(item["acceptable"], "")),
        decision_reason=item["decision_reason"], review_date=item["review_date"],
        ended_at=item["ended_at"], keep_until=dp.retain_until(item),
        versions=[Version(version=v["version"], approved_by=v["approved_by"],
                          approved_at=i18n.format_date(v["approved_at"], lang),
                          result_label=t(RESULT_TEXTS.get(v["snapshot"].get("result"), "")))
                  for v in storage.list_dpia_versions(conn, org_id, dpia_id)],
        can_delete=allowed, delete_note=t(why), signer=accounts.who(conn, user["id"]),
        choices=AssessmentChoices(
            likelihood=_choices(dc.LIKELIHOOD, t), severity=_choices(dc.SEVERITY, t),
            severity_help=t(dc.SEVERITY_HELP), levels=_choices(dc.LEVEL_LABELS, t),
            principle_answers=_choices(dc.PRINCIPLE_ANSWERS, t),
            acceptable=_choices(dc.RESULT_ACCEPTABLE, t),
            measures=[Choice(key=row["key"], label=f"{row['key']} · {t(row['question'])} "
                                                   f"({t(row['status_label'])})")
                      for row in security],
            areas=_choices(sc.AREAS, t),
            risks=[Choice(key=r.key, label=t(r.title)) for r in dc.RISKS if r.key not in chosen]),
        can_edit=role in access.NEEDS["edit"] and not locked,
        may_edit=role in access.NEEDS["edit"])


class SectionIn(BaseModel):
    values: dict[str, str]


@router.put("/{dpia_id}/sections/{section}", status_code=204)
def save_section(org_id: str, dpia_id: int, section: str, body: SectionIn,
                 user=Depends(deps.current_user), _role: str = Depends(EDIT),
                 conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The text fields of one section, or the principle answers ("principles")."""
    _get(conn, org_id, dpia_id)
    storage.save_dpia_sections(conn, org_id, dpia_id, user["id"], section, body.values)
    return Response(status_code=204)


@router.post("/{dpia_id}/refill", status_code=204)
def refill(org_id: str, dpia_id: int, user=Depends(deps.current_user),
           _role: str = Depends(EDIT), conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Fill empty fields again from the RoPA and Processors (never overwrites)."""
    _get(conn, org_id, dpia_id)
    storage.refresh_dpia_prefill(conn, org_id, dpia_id, user["id"])
    return Response(status_code=204)


class RiskNew(BaseModel):
    risk_key: str = Field("", max_length=50)
    title: str = Field("", max_length=300)


@router.post("/{dpia_id}/risks", response_model=Created, status_code=201)
def add_risk(org_id: str, dpia_id: int, body: RiskNew, user=Depends(deps.current_user),
             _role: str = Depends(EDIT),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> Created:
    """A risk from the catalogue (risk_key) or described by the person (title)."""
    _get(conn, org_id, dpia_id)
    return Created(id=storage.add_dpia_risk(conn, org_id, dpia_id, user["id"], body.risk_key,
                                            body.title))


class RiskIn(BaseModel):
    title: str = Field(max_length=300)
    likelihood: int | None = None
    severity: int | None = None
    measures: list[str] = Field([], max_length=200)
    other_measures: str = Field("", max_length=4000)
    res_likelihood: int | None = None
    res_severity: int | None = None
    cannot_influence: bool = False
    note: str = Field("", max_length=4000)


def _risk(conn, org_id: str, dpia_id: int, risk_id: int) -> dict:
    _get(conn, org_id, dpia_id)
    risk = next((r for r in storage.list_dpia_risks(conn, org_id, dpia_id) if r["id"] == risk_id),
                None)
    if risk is None:
        raise deps.ApiError(404, N_("Not found"), "not_found")
    return risk


@router.put("/{dpia_id}/risks/{risk_id}", status_code=204)
def update_risk(org_id: str, dpia_id: int, risk_id: int, body: RiskIn, request: Request,
                user=Depends(deps.current_user), _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Rate a risk before and after the measures and link the measures (sections 4 to 6)."""
    risk = _risk(conn, org_id, dpia_id, risk_id)
    fields = body.model_dump()
    if fields["title"].strip() == _t(request)(risk["title"]):
        fields["title"] = risk["title"]  # shown translated: keep the catalogue's English key
    storage.update_dpia_risk(conn, org_id, dpia_id, risk_id, user["id"], **fields)
    return Response(status_code=204)


@router.delete("/{dpia_id}/risks/{risk_id}", status_code=204)
def delete_risk(org_id: str, dpia_id: int, risk_id: int, user=Depends(deps.current_user),
                _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    _risk(conn, org_id, dpia_id, risk_id)
    storage.delete_dpia_risk(conn, org_id, dpia_id, risk_id, user["id"])
    return Response(status_code=204)


class PlanIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    area: str = Field(max_length=5)
    owner: str = Field(max_length=200)
    due: str = Field("", max_length=10)


class Planned_(BaseModel):
    key: str


@router.post("/{dpia_id}/risks/{risk_id}/plan", response_model=Planned_, status_code=201)
def plan_measure(org_id: str, dpia_id: int, risk_id: int, body: PlanIn,
                 user=Depends(deps.current_user), _role: str = Depends(EDIT),
                 conn: sqlite3.Connection = Depends(deps.get_db)) -> Planned_:
    """A new measure goes to Security as planned (answer No) and is linked to the risk."""
    _risk(conn, org_id, dpia_id, risk_id)
    if body.area not in sc.AREAS:
        raise deps.ApiError(400, N_("Unknown choice"), "bad_request")
    if body.due:
        date.fromisoformat(body.due)
    return Planned_(key=storage.plan_security_measure(conn, org_id, dpia_id, risk_id, user["id"],
                                                      body.title, body.area, body.owner,
                                                      body.due))


class ConsultationIn(BaseModel):
    adviser_consulted: bool = False
    adviser_date: str = Field("", max_length=10)
    fdpic_sent: str = Field("", max_length=10)
    fdpic_extended: bool = False
    fdpic_answer: str = Field("", max_length=4000)
    eu_sent: str = Field("", max_length=10)
    eu_extended: bool = False


@router.put("/{dpia_id}/consultation", status_code=204)
def save_consultation(org_id: str, dpia_id: int, body: ConsultationIn,
                      user=Depends(deps.current_user), _role: str = Depends(EDIT),
                      conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Adviser consulted, dates the DPIA was sent, answer received (FADP art. 23)."""
    _get(conn, org_id, dpia_id)
    storage.save_dpia_consultation(conn, org_id, dpia_id, user["id"], **body.model_dump())
    return Response(status_code=204)


class ApprovalIn(BaseModel):
    acceptable: str = Field(max_length=30)
    reason: str = Field(max_length=4000)
    review_date: str = Field("", max_length=10)


@router.post("/{dpia_id}/approve", status_code=204)
def approve(org_id: str, dpia_id: int, body: ApprovalIn, user=Depends(deps.current_user),
            _role: str = Depends(EDIT),
            conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """A named person approves: the version is locked and a snapshot kept."""
    _get(conn, org_id, dpia_id)
    storage.approve_dpia(conn, org_id, dpia_id, user["id"], body.acceptable, body.reason,
                         body.review_date)
    return Response(status_code=204)


@router.post("/{dpia_id}/new-version", status_code=204)
def new_version(org_id: str, dpia_id: int, user=Depends(deps.current_user),
                _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Reopen an approved DPIA as a new draft (the approved version stays read-only)."""
    _get(conn, org_id, dpia_id)
    storage.new_dpia_version(conn, org_id, dpia_id, user["id"])
    return Response(status_code=204)


class EndedIn(BaseModel):
    ended: str = Field(min_length=10, max_length=10)


@router.post("/{dpia_id}/ended", status_code=204)
def processing_ended(org_id: str, dpia_id: int, body: EndedIn, user=Depends(deps.current_user),
                     _role: str = Depends(EDIT),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The processing has ended: the DPIA is kept two more years (OPDo art. 14)."""
    _get(conn, org_id, dpia_id)
    storage.end_dpia_processing(conn, org_id, dpia_id, user["id"], body.ended)
    return Response(status_code=204)


@router.delete("/{dpia_id}", status_code=204)
def delete(org_id: str, dpia_id: int, user=Depends(deps.current_user),
           _role: str = Depends(EDIT), conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """A never-approved draft, or an approved DPIA two years after the processing ended."""
    _get(conn, org_id, dpia_id)
    storage.delete_dpia(conn, org_id, dpia_id, user["id"])
    return Response(status_code=204)


@router.get("/{dpia_id}/export.md")
def export(org_id: str, dpia_id: int, user=Depends(deps.current_user), _role: str = Depends(READ),
           conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """The assessment as Markdown, in the document language; audited."""
    item = _get(conn, org_id, dpia_id)
    org = dict(storage.get_organisation(conn, org_id))
    content = dpia_export.to_markdown(item, storage.dpia_risk_rows(conn, org_id, dpia_id), org,
                                      storage.list_activities(conn, org_id),
                                      storage.document_language(org))
    deps.audit_export(conn, org_id, user, f"DPIA {item['ref']}")
    name = f"{item['ref']}_v{item['version']}.md"
    return Response(content.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
