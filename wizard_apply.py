"""Castrum DPO, setup wizard: turn confirmed results into drafts in the existing modules.

The RoPA, Processors and transfers and Privacy notices stay the single source of truth: the
wizard only writes through their storage functions. It adds what is missing (matched by name)
and never changes or deletes an activity or a data processor that already exists, so running
the wizard again proposes only the new items. With a sector template (sector_templates.py) it
also prepares the template's drafts: legal bases in the privacy notice, consent forms and
Document library drafts, each recorded for review. No Streamlit here.
"""
from dataclasses import asdict
from datetime import date

import library_export
import notices
import sector_templates as stpl
import storage
import support
import wizard_flow as wf
import wizard_rules as wr
import i18n
from i18n import N_

ADVISER_NAME = N_("Castrum DPO")
TEMPLATE_NOTE = N_("Draft from the Swiss association template: complete it, then upload the "
                  "final version for approval.")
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


def plan(answers: dict, activities: list, processors: list, lang: str = i18n.DEFAULT,
         dismissed: set = frozenset()) -> dict:
    """What "Create my drafts" will add: new activities and new data processors, and the
    ones skipped because they already exist. Draft texts are in `lang`, the language of the
    organisation's documents (storage.document_language); the catalogue keys stay as they are.
    With the sector template, activities marked "not for us" (`dismissed`) are left out and
    the template's extra fields are set."""
    known_activities, known_processors = _names(activities), _names(processors)
    template = wf.template_for(answers) if wf.uses_template(answers) else None
    drafts = []
    for draft in wr.activity_drafts(answers):
        key = draft["catalogue_key"]
        if template and key in dismissed:
            continue
        fields = stpl.activity_fields(template, key) if template else {}
        drafts.append(dict(i18n.translated(draft, lang), catalogue_key=key,
                           english_name=draft["name"], **fields))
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


def preview(conn, org_id: str, answers: dict) -> dict:
    """What the check-and-confirm step shows before "Create my drafts": plan() for this
    organisation, and the name of the sector template used ("" without one)."""
    lang = storage.document_language(storage.get_organisation(conn, org_id))
    template = wf.template_for(answers) if wf.uses_template(answers) else None
    dismissed = storage.dismissed_template_keys(conn, org_id, template.key, stpl.ACTIVITY) \
        if template else set()
    todo = plan(answers, storage.list_activities(conn, org_id),
                storage.list_processors(conn, org_id), lang, dismissed)
    todo["template"] = template.name if template else ""
    return todo


def _template_drafts(conn, org_id: str, actor: str, template: stpl.Template, created: dict,
                     lang: str) -> dict:
    """The template's other drafts, for the activities it just created (`created`: catalogue
    key -> activity id): legal bases in the privacy notice where none is chosen yet, consent
    forms and Document library drafts. Every draft is recorded for review; nothing that exists
    is changed, and a draft marked "not for us" is not made again."""
    for key, activity_id in created.items():
        storage.add_template_item(conn, org_id, actor, template.key, stpl.ACTIVITY, key,
                                  activity_id)
    settings = storage.get_notice_settings(conn, org_id, notices.PRIVACY)
    bases = dict(settings.get("legal_bases") or {})
    for key, activity_id in created.items():
        choice = stpl.legal_basis(template, key, lang)
        if choice and not bases.get(str(activity_id)):
            bases[str(activity_id)] = choice
    if bases != (settings.get("legal_bases") or {}):
        storage.save_notice_settings(conn, org_id, notices.PRIVACY, actor,
                                     dict(settings, legal_bases=bases),
                                     N_("legal bases from the association template"))

    existing = {(i["kind"], i["item_key"]) for i in storage.list_template_items(conn, org_id)
                if i["exists"] or i["status"] == stpl.DISMISSED}
    forms, documents = [], []
    for title, key, activity_id in stpl.consent_form_drafts(template, created):
        if (stpl.CONSENT_FORM, key) in existing:
            continue
        text = i18n.gettext(title, lang)
        form_id = storage.add_consent_form(conn, org_id, actor, text, [activity_id])
        storage.add_template_item(conn, org_id, actor, template.key, stpl.CONSENT_FORM, key,
                                  form_id)
        forms.append(text)
    have_types = {d["doc_type"] for d in storage.list_library_documents(conn, org_id)}
    data = storage.library_template_data(conn, org_id)
    for doc_type in template.library_drafts:
        if (stpl.LIBRARY, doc_type) in existing or doc_type in have_types:
            continue
        doc = library_export.build(doc_type, data["org"], data["activities"], data["processors"],
                                   lang)
        document_id = storage.add_library_document(
            conn, org_id, actor, doc_type, doc["title"], library_export.filename(doc),
            library_export.to_docx(doc), note=i18n.gettext(TEMPLATE_NOTE, lang))
        storage.add_template_item(conn, org_id, actor, template.key, stpl.LIBRARY, doc_type,
                                  document_id)
        documents.append(doc["title"])
    return {"consent_forms": forms, "library": documents}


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
    template = wf.template_for(answers) if wf.uses_template(answers) else None
    dismissed = storage.dismissed_template_keys(conn, org_id, template.key, stpl.ACTIVITY) \
        if template else set()
    todo = plan(answers, storage.list_activities(conn, org_id),
                storage.list_processors(conn, org_id), lang, dismissed)
    for fiche in todo["activities"]:
        fields = {k: v for k, v in fiche.items() if k not in ("catalogue_key", "english_name")}
        storage.add_activity(conn, org_id, actor, **fields)
    ids = {a["name"].casefold(): a["id"] for a in storage.list_activities(conn, org_id)}
    key_to_id = {}
    for draft in plan(answers, [], [], lang, dismissed)["activities"]:
        key_to_id[draft["catalogue_key"]] = (ids.get(draft["name"].casefold())
                                             or ids.get(draft["english_name"].casefold()))
    new_keys = {draft["catalogue_key"] for draft in todo["activities"]}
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
    extra = {"consent_forms": [], "library": []}
    if template:
        created = {key: key_to_id[key] for key in template.activities
                   if key in new_keys and key_to_id.get(key)}
        extra = _template_drafts(conn, org_id, actor, template, created, lang)
    storage.save_wizard(conn, org_id, actor, answers, wf.LAST_QUESTION_STEP + 1)
    storage.confirm_wizard(conn, org_id, actor, [asdict(f) for f in findings], wr.RULE_VERSION)
    return {"activities": [d["name"] for d in todo["activities"]],
            "processors": [t["name"] for t in todo["processors"]],
            "skipped": todo["existing_activities"] + todo["existing_processors"], **extra}
