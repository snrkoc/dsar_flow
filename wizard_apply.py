"""Castrum DPO, setup wizard: turn confirmed results into drafts in the existing modules.

The RoPA, Processors and transfers and Privacy notices stay the single source of truth: the
wizard only writes through their storage functions. It adds what is missing (matched by name)
and never changes or deletes an activity or a data processor that already exists, so running
the wizard again proposes only the new items. No Streamlit here.
"""
from dataclasses import asdict
from datetime import date

import notices
import storage
import support
import wizard_flow as wf
import wizard_rules as wr
import i18n
from i18n import N_

ADVISER_NAME = N_("Castrum DPO")
PROCESSOR_NOTE = N_("Added by the setup wizard. Check where the data is stored (hosting country), "
                  "the contract and the activities linked.")


def _names(rows: list) -> set:
    return {(row.get("name") or "").strip().casefold() for row in rows}


def org_fields(answers: dict, findings: dict, org: dict) -> dict:
    """Organisation fields the wizard fills in; empty answers leave the field as it is."""
    fields = {"legal_form": answers.get("legal_form") or org.get("legal_form"),
              "gdpr_applies": wr.gdpr_answer(findings["gdpr"])}
    if answers.get("acts_as_processor") == wf.YES:
        fields["role"] = "both"
    elif answers.get("acts_as_processor") == wf.NO and org.get("role") == "both":
        fields["role"] = "controller"
    if (answers.get("responsible_name") or "").strip():
        fields["responsible_name"] = answers["responsible_name"].strip()
    contact = (answers.get("privacy_contact") or "").strip()
    if contact and storage.EMAIL.match(contact):
        fields["contact_email"] = contact
    if answers.get("castrum_adviser") == wf.YES:
        fields.update(adviser_name=ADVISER_NAME, adviser_email=support.SUPPORT_EMAIL)
    return {k: v for k, v in fields.items() if v}


def _known(draft: dict, known: set) -> bool:
    """An entry already exists under the English name or the name in the documents' language."""
    return draft["name"].casefold() in known or draft["english_name"].casefold() in known


def plan(answers: dict, activities: list, processors: list, lang: str = i18n.DEFAULT) -> dict:
    """What "Create my drafts" will add: new activities and new data processors, and the
    ones skipped because they already exist. Draft texts are in `lang`, the language of the
    organisation's documents (storage.document_language); the catalogue keys stay as they are."""
    known_activities, known_processors = _names(activities), _names(processors)
    drafts = [dict(i18n.translated(draft, lang), catalogue_key=draft["catalogue_key"],
                   english_name=draft["name"]) for draft in wr.activity_drafts(answers)]
    tools = wr.chosen_tools(answers)
    return {
        "activities": [d for d in drafts if not _known(d, known_activities)],
        "existing_activities": [d["name"] for d in drafts if _known(d, known_activities)],
        "processors": [t for t in tools if t["name"].casefold() not in known_processors],
        "existing_processors": [t["name"] for t in tools
                                if t["name"].casefold() in known_processors],
    }


def _notice_settings(conn, org_id: str, kind: str, answers: dict) -> dict:
    """Stored settings with the wizard's answers added where the field is still empty."""
    stored = storage.get_notice_settings(conn, org_id, kind)
    settings = dict(stored)
    website = (answers.get("website_url") or "").strip()
    if website and not settings.get("website"):
        settings["website"] = website
    if answers.get("notice_language") and not stored.get("language"):
        settings["language"] = answers["notice_language"]
    if kind == notices.PRIVACY:
        contact = (answers.get("privacy_contact") or "").strip()
        if contact and not settings.get("contact"):
            settings["contact"] = contact
    return settings


def apply(conn, org_id: str, actor: str, answers: dict, today: date = None) -> dict:
    """Confirm the results and create the drafts. Returns what was created."""
    actor = storage._require_actor(actor)
    today = today or date.today()
    answers = wf.clean_answers(answers)
    missing = wf.missing(answers)
    if missing:
        raise ValueError(i18n.fmt(N_('{missing} question(s) are not answered yet'), missing=len(missing)))
    findings = wr.evaluate(answers)
    found = wr.by_key(findings)
    org = dict(storage.get_organisation(conn, org_id))

    storage.update_organisation(conn, org_id, actor, **org_fields(answers, found, org))
    art9, occasional, risk = wr.gdpr_inputs(answers)
    storage.save_register_check(
        conn, org_id, actor, today.year, answers.get("headcount") or {},
        wr.sensitive_large_scale(answers), answers.get("profiling") or wf.UNSURE,
        gdpr_art9_art10=art9, gdpr_occasional_only=occasional, gdpr_likely_risk=risk,
        note=N_("Answers from the setup wizard"))

    lang = storage.document_language(storage.get_organisation(conn, org_id))
    todo = plan(answers, storage.list_activities(conn, org_id),
                storage.list_processors(conn, org_id), lang)
    for fiche in todo["activities"]:
        fields = {k: v for k, v in fiche.items() if k not in ("catalogue_key", "english_name")}
        storage.add_activity(conn, org_id, actor, **fields)
    ids = {a["name"].casefold(): a["id"] for a in storage.list_activities(conn, org_id)}
    key_to_id = {}
    for draft in plan(answers, [], [], lang)["activities"]:
        key_to_id[draft["catalogue_key"]] = (ids.get(draft["name"].casefold())
                                             or ids.get(draft["english_name"].casefold()))
    for tool in todo["processors"]:
        storage.add_processor(
            conn, org_id, actor, tool["name"], service_type=tool["service_type"],
            provider_country=tool["provider_country"], contract_status="missing",
            activity_ids=[key_to_id[k] for k in tool["activities"] if key_to_id.get(k)],
            note=i18n.gettext(PROCESSOR_NOTE, lang))

    storage.save_notice_settings(conn, org_id, notices.PRIVACY, actor,
                                 _notice_settings(conn, org_id, notices.PRIVACY, answers),
                                 N_("from the setup wizard"))
    if wf.is_yes(answers, "group_website"):
        storage.save_notice_settings(conn, org_id, notices.COOKIES, actor,
                                     _notice_settings(conn, org_id, notices.COOKIES, answers),
                                     N_("from the setup wizard"))
    storage.save_wizard(conn, org_id, actor, answers, wf.LAST_QUESTION_STEP + 1)
    storage.confirm_wizard(conn, org_id, actor, [asdict(f) for f in findings], wr.RULE_VERSION)
    return {"activities": [d["name"] for d in todo["activities"]],
            "processors": [t["name"] for t in todo["processors"]],
            "skipped": todo["existing_activities"] + todo["existing_processors"]}
