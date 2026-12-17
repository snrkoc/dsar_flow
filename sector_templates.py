"""Castrum DPO, sector templates: ready starter packs of drafts for one kind of organisation.

The first template is for Swiss associations (all cantons). It says which RoPA activities of
registre_catalogue.py are proposed and ticked in advance, the legal basis suggested for each
(used in the privacy notice when the GDPR applies), what to look at for sensitive data, which
activities rely on consent, and which consent forms and Document library drafts are created.
Everything here is fixed text, no AI. The organisation reviews every draft and keeps, changes
or removes it; a person confirms. Retention periods stay suggestions in the catalogue.

Legal references checked on 17 December 2026: FADP art. 2 para. 1 let. a and art. 5 let. c
(Fedlex); GDPR art. 6 para. 1 (EUR-Lex); CC art. 69a and CO art. 958f para. 1 (Fedlex).
No Streamlit here.
"""
from dataclasses import dataclass, field

import registre_catalogue as cat
import i18n
from i18n import N_

VERSION = "2026-12-17"
SWISS_ASSOCIATION = "swiss_association"

# Review of a template draft
TO_REVIEW, KEPT, DISMISSED = "to_review", "kept", "dismissed"
REVIEW_STATUSES = (TO_REVIEW, KEPT, DISMISSED)
# What a template creates
ACTIVITY, CONSENT_FORM, LIBRARY = "activity", "consent_form", "library"
ITEM_KINDS = (ACTIVITY, CONSENT_FORM, LIBRARY)
ITEM_KIND_LABELS = {ACTIVITY: N_("RoPA activity"), CONSENT_FORM: N_("Consent form"),
                    LIBRARY: N_("Document library")}


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    description: str
    legal_forms: tuple
    core: tuple          # ticked in advance
    if_staff: tuple      # ticked in advance when the organisation has paid staff
    optional: tuple      # proposed, not ticked
    only_with: dict = field(default_factory=dict)  # activity -> activity it needs
    legal_bases: dict = field(default_factory=dict)  # activity -> (basis, interest)
    consent: tuple = ()  # activities that rely on consent (ticked "yes" in the RoPA)
    sensitive_hints: dict = field(default_factory=dict)  # activity -> what to look at
    consent_forms: tuple = ()  # (title, activity) drafts
    library_drafts: tuple = ()  # Document library template types created as drafts

    @property
    def activities(self) -> tuple:
        return self.core + self.if_staff + self.optional


ASSOCIATION = Template(
    key=SWISS_ASSOCIATION,
    name=N_("Swiss association template"),
    description=N_("Ready drafts for a typical association in Switzerland: members, board, "
                   "donors, volunteers, events, newsletter, website, accounting and photos. "
                   "You review each draft and keep, change or remove it."),
    legal_forms=("association",),
    core=("members", "board_assembly", "donors", "volunteers", "events", "newsletter",
          "website", "accounting", "photos_media"),
    if_staff=("staff", "recruitment"),
    optional=("beneficiaries", "youth_activities", "grants_reporting", "criminal_records"),
    only_with={"criminal_records": "youth_activities"},
    legal_bases={
        "members": ("contract", ""),
        "board_assembly": ("legal_obligation", ""),
        "donors": ("legitimate_interests",
                   N_("thanking donors, issuing receipts and asking them to support us again")),
        "volunteers": ("contract", ""),
        "events": ("contract", ""),
        "newsletter": ("consent", ""),
        "website": ("legitimate_interests", N_("answering the messages people send us")),
        "accounting": ("legal_obligation", ""),
        "photos_media": ("consent", ""),
        "staff": ("contract", ""),
        "recruitment": ("contract", ""),
        "beneficiaries": ("contract", ""),
        "youth_activities": ("consent", ""),
        "grants_reporting": ("legitimate_interests",
                             N_("reporting to our funders on the use of their money")),
        "criminal_records": ("consent", ""),
    },
    consent=("newsletter", "photos_media", "youth_activities"),
    sensitive_hints={
        "members": N_("If being a member shows a person's religion, political or union views, "
                      "the member list is sensitive data."),
        "volunteers": N_("Notes on health (fitness, allergies) are sensitive data."),
        "events": N_("Diet or health information asked at registration is sensitive data."),
        "staff": N_("Medical certificates and the religion used for church tax are sensitive "
                    "data."),
        "beneficiaries": N_("Health, social aid or a person's private situation are often "
                            "noted: these are sensitive data."),
        "youth_activities": N_("Health information about children is sensitive data; ask the "
                               "parents."),
        "criminal_records": N_("Data on criminal proceedings are sensitive data. Look at the "
                               "extract, note the date, keep no copy."),
        "grants_reporting": N_("Prefer anonymised figures in reports to funders."),
    },
    consent_forms=((N_("Newsletter subscription"), "newsletter"),
                   (N_("Photos and videos"), "photos_media"),
                   (N_("Parents' consent for activities with children"), "youth_activities")),
    library_drafts=("dp_policy", "confidentiality"),
)

TEMPLATES = {ASSOCIATION.key: ASSOCIATION}


def for_legal_form(legal_form: str):
    """The template offered for this legal form, or None."""
    return next((t for t in TEMPLATES.values() if legal_form in t.legal_forms), None)


def get(key: str) -> Template:
    if key not in TEMPLATES:
        raise ValueError(i18n.fmt(N_("Unknown template: {key}"), key=key))
    return TEMPLATES[key]


def preticked(template: Template, staff: int) -> tuple:
    """Activities ticked in advance: the core ones, and staff ones when there is paid staff."""
    return template.core + (template.if_staff if staff > 0 else ())


def proposed(template: Template, chosen: list) -> list:
    """Activities the template proposes, in order; one that needs another is proposed only
    when that other one is chosen (criminal record extracts only with children)."""
    return [key for key in template.activities
            if template.only_with.get(key) in (None, *chosen)]


def legal_basis(template: Template, key: str, lang: str = i18n.DEFAULT) -> dict:
    """Suggested GDPR legal basis for an activity, as stored in the privacy notice settings
    ({"basis", "interest"}), or {} when the template has none."""
    if key not in template.legal_bases:
        return {}
    basis, interest = template.legal_bases[key]
    choice = {"basis": basis}
    if interest:
        choice["interest"] = i18n.gettext(interest, lang)
    return choice


def activity_fields(template: Template, key: str) -> dict:
    """Extra RoPA fields the template sets on a new draft activity."""
    return {"consent": "yes"} if key in template.consent else {}


def sensitive_hint(template: Template, key: str) -> str:
    """What to look at for sensitive data in this activity (msgid), or ""."""
    return template.sensitive_hints.get(key, "")


def consent_form_drafts(template: Template, activity_ids: dict) -> list:
    """(title msgid, activity key, activity id) for each consent form whose activity exists."""
    return [(title, key, activity_ids[key]) for title, key in template.consent_forms
            if activity_ids.get(key)]


def check_review(status: str) -> str:
    if status not in REVIEW_STATUSES:
        raise ValueError(i18n.fmt(N_("Unknown review status: {status}"), status=status))
    return status


def check_kind(kind: str) -> str:
    if kind not in ITEM_KINDS:
        raise ValueError(i18n.fmt(N_("Unknown template item: {kind}"), kind=kind))
    return kind


def review_counts(items: list) -> dict:
    """{status: count} over the template items of an organisation."""
    return {status: sum(item["status"] == status for item in items) for status in REVIEW_STATUSES}


def open_items(items: list) -> list:
    """Items still to review, activities first, then by name."""
    order = {kind: i for i, kind in enumerate(ITEM_KINDS)}
    return sorted((i for i in items if i["status"] == TO_REVIEW),
                  key=lambda i: (order[i["kind"]], (i.get("name") or "").casefold()))


def _check_catalogue() -> None:
    """Every template activity exists in the catalogue (checked at import)."""
    for template in TEMPLATES.values():
        for key in (*template.activities, *template.legal_bases, *template.consent,
                    *template.sensitive_hints, *(k for _, k in template.consent_forms)):
            if key not in cat.CATALOGUE:
                raise ValueError(f"{template.key}: {key} is not in the catalogue")


_check_catalogue()
