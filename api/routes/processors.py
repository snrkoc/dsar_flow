"""Processors and transfers page: data processors (FADP art. 9) and disclosures of personal
data abroad (FADP art. 16 and 17).

The rules (processors.py) say what is missing for each data processor; storage checks the role
and writes the journal. These routes only read, translate and pass the person's input on.
Countries are stored as typed or chosen in English (processors.COUNTRIES); the page shows them
translated and sends the English names back.
"""
import sqlite3

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

import access
import accounts
import i18n
import library as lib
import processors as pr
import registre_check as rc
import storage

from api import deps

router = APIRouter(prefix="/api/orgs/{org_id}/processors", tags=["processors"])
READ = deps.org_access("read", "processors")
EDIT = deps.org_access("edit", "processors")
LEVEL_LABELS = {pr.ACTION: i18n.N_("Action needed"), pr.CHECK: i18n.N_("To check"),
                pr.INFO: i18n.N_("Note")}
ROW_LEVEL_LABELS = {pr.ACTION: i18n.N_("Action needed"), pr.CHECK: i18n.N_("To check"),
                    pr.INFO: i18n.N_("In order")}


def _t(request: Request):
    lang = deps.request_language(request)
    return lambda value: i18n.translated(value, lang)


class Choice(BaseModel):
    key: str
    label: str


def _choices(options: dict, t) -> list[Choice]:
    return [Choice(key=k, label=t(v)) for k, v in options.items()]


class Finding(BaseModel):
    level: str
    level_label: str
    text: str
    reference: str


class ProcessorRow(BaseModel):
    id: int
    ref: str
    name: str
    service: str
    stored_in: str
    abroad: str
    abroad_label: str
    contract: str
    contract_label: str
    summary: str
    summary_label: str


class Suggestion(BaseModel):
    name: str
    country: str
    safeguard: str
    activity_ids: list[int]
    activities: list[str]


class Served(BaseModel):
    controller: str
    ref: str
    activity: str
    sub_processors: list[str]
    countries: list[str]


class Disclosure(BaseModel):
    level: str
    level_label: str
    country: str
    recipient: str
    source: str
    safeguard: str
    note: str


class Faq(BaseModel):
    question: str
    answer: str
    source: str


class Choices(BaseModel):
    service_types: list[Choice]
    contract: list[Choice]
    sub_processors: list[Choice]
    answers: list[Choice]
    data_categories: list[Choice]
    safeguards: list[Choice]
    countries: list[Choice]
    activities: list[Choice]


class ProcessorsPage(BaseModel):
    organisation: str
    role: str
    role_label: str
    acts_as_processor: bool
    intro: str
    counts: dict[str, int]
    processors: list[ProcessorRow]
    suggestions: list[Suggestion]
    served: list[Served]
    processor_duties: str
    disclosures: list[Disclosure]
    possibly_abroad: list[str]
    adequate_countries: str
    not_adequate_help: str
    faq: list[Faq]
    legal_references: str
    choices: Choices
    can_edit: bool


@router.get("", response_model=ProcessorsPage)
def get_page(org_id: str, request: Request, role: str = Depends(READ),
             conn: sqlite3.Connection = Depends(deps.get_db)) -> ProcessorsPage:
    """The list, what the RoPA names that is not in it yet, the disclosures abroad, the
    controllers served (for a data processor) and the questions and answers."""
    t = _t(request)
    org = dict(storage.get_organisation(conn, org_id))
    processors = storage.list_processors(conn, org_id)
    activities = storage.list_activities(conn, org_id)
    names = {a["id"]: f"{a['ref']} · {a['name']}" for a in activities}
    assessed = {p["id"]: pr.assess(p, org["gdpr_applies"]) for p in processors}
    org_role = org["role"] or "controller"
    rows = []
    for p in processors:
        status, summary = pr.abroad_status(p), pr.summary(assessed[p["id"]])
        rows.append(ProcessorRow(
            id=p["id"], ref=p["ref"], name=p["name"], service=t(pr.SERVICE_TYPES[p["service_type"]]),
            stored_in=t(p["hosting_country"] or "") or "-", abroad=status,
            abroad_label=t(pr.ABROAD_LABELS[status]), contract=p["contract_status"],
            contract_label=t(pr.CONTRACT_STATUS[p["contract_status"]]), summary=summary,
            summary_label=t(pr.SUMMARY_LABELS[summary])))
    countries = list(pr.COUNTRIES) + sorted(
        {c for p in processors for c in [p["hosting_country"], p["provider_country"],
                                         *p["access_countries"]] if c} - set(pr.COUNTRIES))
    return ProcessorsPage(
        organisation=org["name"], role=org_role, role_label=t(rc.ROLES[org_role]),
        acts_as_processor=org_role in pr.ACTS_AS_PROCESSOR, intro=t(pr.INTRO),
        counts={"processors": len(processors),
                "without_contract": sum(p["contract_status"] in ("missing", "in_progress")
                                        for p in processors),
                "abroad": sum(pr.abroad_status(p) == pr.ABROAD for p in processors),
                "action": sum(pr.summary(f) == pr.ACTION for f in assessed.values())},
        processors=rows,
        suggestions=[Suggestion(**item, activities=[names[i] for i in item["activity_ids"]
                                                     if i in names])
                     for item in pr.ropa_suggestions(activities, processors)],
        served=[Served(**row) for row in pr.controllers_served(activities, processors)],
        processor_duties=t(pr.PROCESSOR_DUTIES),
        disclosures=[Disclosure(level=row["level"], level_label=t(ROW_LEVEL_LABELS[row["level"]]),
                                country=t(row["country"]), recipient=row["recipient"],
                                source=t(row["source"]),
                                safeguard=t(rc.SAFEGUARDS.get(row["safeguard"], "")) or "-",
                                note=t(row["note"]))
                     for row in pr.disclosures_abroad(processors, activities)],
        possibly_abroad=[p["name"] for p in processors
                         if pr.abroad_status(p) == pr.POSSIBLY_ABROAD],
        adequate_countries=t(i18n.fmt(
            i18n.N_("Countries with adequate protection (OPDo annex 1, state 1 December 2025): "
                    "{countries}. United States: only organisations certified under the "
                    "Swiss-US Data Privacy Framework."),
            countries=", ".join(t(c) for c in rc.ADEQUATE_COUNTRIES_EN))),
        not_adequate_help=t(rc.NOT_ADEQUATE_HELP),
        faq=[Faq(question=t(q), answer=t(a), source=t(s)) for q, a, s in pr.FAQ],
        legal_references=t(rc.LEGAL_REFERENCES),
        choices=Choices(
            service_types=_choices(pr.SERVICE_TYPES, t), contract=_choices(pr.CONTRACT_STATUS, t),
            sub_processors=_choices(pr.SUB_PROCESSORS, t), answers=_choices(pr.ANSWERS, t),
            data_categories=_choices(rc.DATA_CATEGORIES, t), safeguards=_choices(rc.SAFEGUARDS, t),
            countries=[Choice(key=c, label=t(c)) for c in countries],
            activities=[Choice(key=str(k), label=v) for k, v in names.items()]),
        can_edit=role in access.NEEDS["edit"])


class ProcessorIn(BaseModel):
    """An entry as the page sends it (keys and English country names)."""
    name: str = Field(max_length=200)
    service_type: str = "other"
    service: str = Field("", max_length=1000)
    contact: str = Field("", max_length=1000)
    data_categories: list[str] = []
    data_other: str = Field("", max_length=1000)
    secrecy: str = rc.NO
    hosting_country: str = Field("", max_length=100)
    provider_country: str = Field("", max_length=100)
    access_countries: list[str] = Field([], max_length=50)
    safeguard: str = ""
    contract_status: str = "missing"
    contract_date: str = Field("", max_length=10)
    review_date: str = Field("", max_length=10)
    security_checked: str = rc.UNSURE
    sub_processors: str = "unknown"
    activity_ids: list[int] = []
    note: str = Field("", max_length=2000)


class Dpa(BaseModel):
    ref: str
    version: int | None
    approved_on: str
    approved_by: str
    waiting: bool
    suggest_signed: bool


class ProcessorOut(ProcessorIn):
    id: int
    ref: str
    updated: str
    updated_by: str
    summary: str
    summary_label: str
    findings: list[Finding]
    dpa: Dpa | None
    may_edit_library: bool


def _processor_out(conn, org_id: str, processor: dict, user, lang: str, t) -> ProcessorOut:
    org = storage.get_organisation(conn, org_id)
    findings = pr.assess(processor, org["gdpr_applies"])
    summary = pr.summary(findings)
    document = storage.library_dpa(conn, org_id, processor["id"])
    dpa = None
    if document is not None:
        current = document["current"]
        dpa = Dpa(ref=document["ref"], version=current["version_no"] if current else None,
                  approved_on=i18n.format_date(current["approved_at"], lang) if current else "",
                  approved_by=current["approved_by"] if current else "",
                  waiting=current is None, suggest_signed=lib.suggest_signed(processor, document))
    data = {key: processor.get(key) for key in ProcessorIn.model_fields}
    for key, value in data.items():
        if value is None:
            data[key] = [] if key in ("data_categories", "access_countries", "activity_ids") else ""
    return ProcessorOut(
        **data, id=processor["id"], ref=processor["ref"],
        updated=processor["updated_at"][:16].replace("T", " "),
        updated_by=accounts.who(conn, processor["updated_by"]),
        summary=summary, summary_label=t(pr.SUMMARY_LABELS[summary]),
        findings=[Finding(level=level, level_label=t(LEVEL_LABELS[level]), text=t(text),
                          reference=t(ref)) for level, text, ref in findings],
        dpa=dpa, may_edit_library=storage.library_may_edit(conn, org_id, user["id"]))


@router.get("/{processor_id}", response_model=ProcessorOut)
def get_processor(org_id: str, processor_id: int, request: Request, user=Depends(deps.current_user),
                  _role: str = Depends(READ),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> ProcessorOut:
    """One data processor with what the rules find missing and its agreement in the library."""
    return _processor_out(conn, org_id, storage.get_processor(conn, org_id, processor_id), user,
                          deps.request_language(request), _t(request))


class Saved(BaseModel):
    id: int
    ref: str
    changed: bool = True


@router.post("", response_model=Saved, status_code=201)
def add_processor(org_id: str, body: ProcessorIn, user=Depends(deps.current_user),
                  _role: str = Depends(EDIT),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    fields = body.model_dump(exclude={"name"})
    new_id = storage.add_processor(conn, org_id, user["id"], body.name, **fields)
    return Saved(id=new_id, ref=storage.get_processor(conn, org_id, new_id)["ref"])


@router.put("/{processor_id}", response_model=Saved)
def update_processor(org_id: str, processor_id: int, body: ProcessorIn,
                     user=Depends(deps.current_user), _role: str = Depends(EDIT),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    changed = storage.update_processor(conn, org_id, processor_id, user["id"], **body.model_dump())
    return Saved(id=processor_id, ref=storage.get_processor(conn, org_id, processor_id)["ref"],
                 changed=bool(changed))


@router.post("/{processor_id}/signed", status_code=204)
def mark_signed(org_id: str, processor_id: int, user=Depends(deps.current_user),
                _role: str = Depends(EDIT),
                conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """An approved agreement is in the Document library: the person sets the status to Signed."""
    processor = storage.get_processor(conn, org_id, processor_id)
    document = storage.library_dpa(conn, org_id, processor_id)
    if not lib.suggest_signed(processor, document):
        raise deps.ApiError(400, i18n.N_("No approved agreement in the Document library"),
                            "no_agreement")
    storage.update_processor(conn, org_id, processor_id, user["id"], contract_status="signed",
                             contract_date=processor["contract_date"]
                             or document["current"]["approved_at"][:10])
    return Response(status_code=204)


@router.delete("/{processor_id}", status_code=204)
def delete_processor(org_id: str, processor_id: int, user=Depends(deps.current_user),
                     _role: str = Depends(EDIT),
                     conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Delete for good; the journal keeps a line that it was deleted."""
    storage.delete_processor(conn, org_id, processor_id, user["id"])
    return Response(status_code=204)


class FromRopa(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.post("/from-ropa", response_model=Saved, status_code=201)
def add_from_ropa(org_id: str, body: FromRopa, user=Depends(deps.current_user),
                  _role: str = Depends(EDIT),
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Saved:
    """A name found in the RoPA: add it with the country, safeguard and activities found there."""
    found = {item["name"].casefold(): item for item in pr.ropa_suggestions(
        storage.list_activities(conn, org_id), storage.list_processors(conn, org_id))}
    item = found.get(body.name.strip().casefold())
    if item is None:
        raise deps.ApiError(404, i18n.N_("Not found"), "not_found")
    new_id = storage.add_processor(conn, org_id, user["id"], item["name"],
                                   hosting_country=item["country"],
                                   safeguard=item["safeguard"] or "",
                                   activity_ids=item["activity_ids"])
    return Saved(id=new_id, ref=storage.get_processor(conn, org_id, new_id)["ref"])
