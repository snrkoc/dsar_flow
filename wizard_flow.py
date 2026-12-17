"""Castrum DPO, setup wizard: the questions, when they show, and the progress.

Pure Python, no Streamlit and no database, so the frontend can be replaced. Answers are a dict
question id -> value. Yes/no questions take "yes", "no" or "unsure" ("I don't know"); an
"I don't know" never blocks the wizard: it becomes a question for the human DPO.
"""
from dataclasses import dataclass, field
from typing import Callable

import localities
import registre_catalogue as cat
import registre_check as rc
import sector_templates as stpl
import tools_catalogue as tc
import i18n
from i18n import N_

YES, NO, UNSURE = rc.YES, rc.NO, rc.UNSURE
YES_NO = {YES: N_("Yes"), NO: N_("No"), UNSURE: N_("I don't know")}

STEPS = {
    1: N_("Your organisation"),
    2: N_("How many people work with you"),
    3: N_("Whose data you keep"),
    4: N_("Sensitive information"),
    5: N_("Your tools and service providers"),
    6: N_("Links with other countries"),
    7: N_("Website and communication"),
    8: N_("Who looks after data protection"),
    9: N_("Check and confirm"),
}
LAST_QUESTION_STEP = 8

LEGAL_FORMS = {key: rc.LEGAL_FORMS[key] for key in
               ("association", "foundation", "cooperative", "sarl", "sa", "sole_trader")}
SECTORS = {
    "social_health": N_("Social or health help, advice or care"),
    "youth": N_("Children and young people"),
    "culture_sport": N_("Culture, sport or leisure"),
    "environment": N_("Environment or animals"),
    "religious": N_("Religious or philosophical community"),
    "political": N_("Political party, union or advocacy group"),
    "development": N_("Development or humanitarian aid abroad"),
    "business": N_("A business that sells goods or services"),
    "other": N_("Other"),
}
# Sectors where being a member already shows a person's views (FADP art. 5 let. c no. 1)
BELIEF_SECTORS = ("religious", "political")
SITE_FEATURES = {
    "statistics": N_("Visitor statistics (Google Analytics, Matomo or similar)"),
    "videos_maps": N_("Embedded videos or maps (YouTube, Vimeo, Google Maps)"),
    "social": N_("Social media buttons or feeds (Facebook, Instagram, LinkedIn)"),
    "ads": N_("Advertising or tracking pixels"),
    "none": N_("None of these"),
    "unsure": N_("I don't know"),
}
LANGUAGES = {"fr": "French", "en": "English"}
# Canton of the seat; "abroad" for a seat outside Switzerland. Codes are shown as they are.
CANTON_CHOICES = {**{code: code for code in localities.CANTONS},
                  "abroad": N_("Outside Switzerland")}

# Groups of people (step 3): catalogue key -> plain question. Order = order on screen.
GROUP_QUESTIONS = {
    "members": N_("Do you keep a list of members?"),
    "board_assembly": N_("Do you have a board and a general assembly with minutes?"),
    "donors": N_("Do you receive donations from private people?"),
    "volunteers": N_("Do volunteers help you?"),
    "staff": N_("Do you employ staff (paid employees)?"),
    "beneficiaries": N_("Do you help, advise or care for people?"),
    "customers": N_("Do you have customers (orders, invoices, support)?"),
    "suppliers": N_("Do you work with suppliers and keep their contact persons?"),
    "events": N_("Do you organise events with registrations?"),
    "newsletter": N_("Do you send a newsletter or mailing?"),
    "website": N_("Do you have a website or a contact form?"),
    "accounting": N_("Do you keep accounts with names in them (invoices, payments)?"),
    "recruitment": N_("Do you recruit staff or volunteers through applications?"),
    "youth_activities": N_("Do you run activities with children or young people (camps, courses)?"),
    "criminal_records": N_("Do you ask the people who work with children for a criminal record "
                        "extract?"),
    "photos_media": N_("Do you publish photos or videos of people (website, social media)?"),
    "grants_reporting": N_("Do you apply for grants or report to the canton, a commune or a "
                        "foundation with names of people in it?"),
}


@dataclass
class Question:
    id: str
    step: int
    text: str
    kind: str  # yn, choice, multi, text, headcount
    options: dict = field(default_factory=dict)
    help: str = ""
    show_if: Callable = None  # answers -> bool; None = always shown
    optional: bool = False  # a text that may stay empty

    def shown(self, answers: dict) -> bool:
        return self.show_if is None or bool(self.show_if(answers))


def is_yes(answers: dict, qid: str) -> bool:
    return answers.get(qid) == YES


def nonprofit(answers: dict) -> bool:
    return rc.is_nonprofit(answers.get("legal_form") or "association")


def groups(answers: dict) -> list:
    """Catalogue keys the person answered yes to in step 3, in catalogue order."""
    return [key for key in GROUP_QUESTIONS if group_shown(answers, key)
            and is_yes(answers, f"group_{key}")]


def group_shown(answers: dict, key: str) -> bool:
    if key == "criminal_records" and not is_yes(answers, "group_youth_activities"):
        return False
    return key in cat.entries_for(answers.get("legal_form") or "association")


def template_for(answers: dict):
    """The sector template offered for the legal form chosen, or None."""
    return stpl.for_legal_form(answers.get("legal_form") or "")


def uses_template(answers: dict) -> bool:
    """The organisation starts from its sector template (a yes in step 1)."""
    return template_for(answers) is not None and is_yes(answers, "use_template")


def staff_count(answers: dict) -> int:
    counts = answers.get("headcount") or {}
    return sum(int(counts.get(k) or 0) for k in ("full_time", "part_time", "apprentices",
                                                 "temporary", "interns"))


def any_sensitive(answers: dict) -> bool:
    return any(is_yes(answers, q) for q in ("sens_health", "sens_beliefs", "sens_social_aid",
                                            "sens_prosecution", "sens_biometric"))


def _group_options(answers: dict) -> dict:
    return {key: cat.CATALOGUE[key]["name"] for key in groups(answers)}


def _questions() -> list:
    q = []
    # Step 1
    q.append(Question("legal_form", 1, N_("What kind of organisation is it?"), "choice", LEGAL_FORMS))
    q.append(Question(
        "use_template", 1, N_("Start from the Swiss association template? Typical activities "
        "are ticked in advance and drafts are prepared for you to review."), "yn", YES_NO,
        help=N_("You can untick what you do not do, and remove any draft later."),
        show_if=lambda a: template_for(a) is not None))
    q.append(Question("sector", 1, N_("What does your organisation mainly do?"), "choice", SECTORS))
    q.append(Question("canton", 1, N_("In which canton is your seat?"), "choice", CANTON_CHOICES))
    q.append(Question(
        "public_task", 1, N_("Does the Confederation, a canton or a commune give you a public task "
        "to carry out for them (for example running a public service under a mandate)?"), "yn",
        YES_NO,
        help=N_("A subsidy alone is not a public task. For that task only, other data protection "
             "rules may apply as well.")))
    q.append(Question(
        "public_funding", 1, N_("Do the canton or communes pay at least half of your running "
        "costs (and at least CHF 50,000 a year)?"), "yn", YES_NO,
        help=N_("In Geneva, the cantonal law on information and data protection (LIPAD) also "
             "covers private bodies funded this way."),
        show_if=lambda a: a.get("canton") == "GE"))
    # Step 2
    q.append(Question(
        "headcount", 2, N_("On 1 January, how many people worked with you? Count every person once, "
        "whatever their working time."), "headcount",
        {key: label for key, label, *_ in rc.HEADCOUNT_TYPES},
        help=N_("Volunteers count too. This decides whether a record of processing activities is "
             "required (threshold 250).")))
    # Step 3: one yes/no per group of people
    for key, text in GROUP_QUESTIONS.items():
        q.append(Question(f"group_{key}", 3, text, "yn", YES_NO,
                          help=cat.CATALOGUE[key]["hint"].capitalize() + ".",
                          show_if=lambda a, key=key: group_shown(a, key)))
    # Step 4: sensitive information
    has_groups = lambda a: bool(groups(a))  # noqa: E731
    q.append(Question(
        "sens_health", 4, N_("Do you note anything about people's health? (allergies at a camp, "
        "disability, illness, medical certificates)"), "yn", YES_NO, show_if=has_groups))
    q.append(Question("sens_health_groups", 4, N_("About which people?"), "multi",
                      show_if=lambda a: is_yes(a, "sens_health")))
    q.append(Question(
        "sens_beliefs", 4, N_("Does being a member, donor or user of your organisation show a "
        "person's religion, political or union views?"), "yn", YES_NO, show_if=has_groups,
        help=N_("For a church, a party or a union, the membership itself is sensitive.")))
    q.append(Question(
        "sens_social_aid", 4, N_("Do you help people who receive social assistance, or note that "
        "they do?"), "yn", YES_NO, show_if=has_groups))
    q.append(Question("sens_social_aid_groups", 4, N_("About which people?"), "multi",
                      show_if=lambda a: is_yes(a, "sens_social_aid")))
    q.append(Question(
        "sens_prosecution", 4, N_("Do you ask for criminal record extracts, or note criminal "
        "proceedings (for example for volunteers who work with children)?"), "yn", YES_NO,
        show_if=has_groups))
    q.append(Question("sens_prosecution_groups", 4, N_("About which people?"), "multi",
                      show_if=lambda a: is_yes(a, "sens_prosecution")))
    q.append(Question(
        "sens_biometric", 4, N_("Do you use fingerprints, face recognition or genetic (DNA) data?"),
        "yn", YES_NO, show_if=has_groups))
    q.append(Question(
        "sens_large_scale", 4, N_("Do you keep this sensitive information about many people, "
        "regularly, and not only in a few single cases?"), "yn", YES_NO,
        show_if=any_sensitive,
        help=N_("Swiss law gives no number. A health or social help service that keeps files all "
             "year is usually concerned; a few allergy notes for one event are not.")))
    q.append(Question(
        "profiling", 4, N_("Do you rate or sort people automatically, using data from several "
        "sources (for example scoring donors by their wealth)?"), "yn", YES_NO,
        show_if=has_groups))
    # Step 5: tools
    for group, text in tc.GROUPS.items():
        q.append(Question(f"tools_{group}", 5, i18n.fmt(N_('{text}: which of these do you use?'), text=text), "multi",
                          tc.tools_in(group), optional=True))
    q.append(Question("tools_other", 5, N_("Other online services that hold people's data "
                      "(names, separated by commas)"), "text", optional=True))
    q.append(Question("web_host", 5, N_("Who hosts your website? (company name)"), "text",
                      optional=True, show_if=lambda a: is_yes(a, "group_website")))
    q.append(Question("it_support", 5, N_("Does a company or a person outside your organisation "
                      "look after your computers (IT support)?"), "yn", YES_NO))
    q.append(Question("it_support_name", 5, N_("Name of the IT support company or person"), "text",
                      optional=True, show_if=lambda a: is_yes(a, "it_support")))
    # Step 6
    q.append(Question("eu_office", 6, N_("Do you have an office, branch or legal seat in an EU "
                      "country?"), "yn", YES_NO))
    q.append(Question(
        "eu_target", 6, N_("Do you actively address people who live in the EU (events, services "
        "or fundraising aimed at them, prices in euros, pages written for them)?"), "yn", YES_NO,
        help=N_("People in the EU being able to see your website is not enough.")))
    q.append(Question("eu_tracking", 6, N_("Does your website or app follow what visitors do "
                      "(advertising pixels, profiling tools)?"), "yn", YES_NO))
    q.append(Question("partners_abroad", 6, N_("Do you send people's data to partners abroad "
                      "(an international federation, project partners)?"), "yn", YES_NO))
    q.append(Question("partner_countries", 6, N_("To which countries? (separated by commas)"),
                      "text", optional=True, show_if=lambda a: is_yes(a, "partners_abroad")))
    # Step 7
    has_site = lambda a: is_yes(a, "group_website")  # noqa: E731
    q.append(Question("website_url", 7, N_("What is your website address?"), "text",
                      optional=True, show_if=has_site))
    q.append(Question("site_features", 7, N_("Does your website use any of these?"), "multi",
                      SITE_FEATURES, show_if=has_site))
    q.append(Question("privacy_contact", 7, N_("Which e-mail address should people write to about "
                      "their data?"), "text", optional=True))
    q.append(Question("notice_language", 7, N_("In which language should your privacy notice be?"),
                      "choice", LANGUAGES))
    # Step 8
    q.append(Question("responsible_name", 8, N_("Who in your organisation is responsible for data "
                      "protection? (name)"), "text", optional=True))
    q.append(Question("acts_as_processor", 8, N_("Do you handle personal data for other "
                      "organisations, as a service (bookkeeping, IT, hosting for them)?"), "yn",
                      YES_NO))
    q.append(Question("castrum_adviser", 8, N_("Should Castrum DPO be named as your data "
                      "protection adviser in your documents?"), "yn", YES_NO))
    return q


QUESTIONS = _questions()
BY_ID = {question.id: question for question in QUESTIONS}


def options_for(question: Question, answers: dict) -> dict:
    """Choices of a question; the "about which people" lists depend on step 3."""
    if question.id.endswith("_groups"):
        return _group_options(answers)
    return question.options


def visible(answers: dict, step: int = None) -> list:
    return [q for q in QUESTIONS if (step is None or q.step == step) and q.shown(answers)]


def is_answered(question: Question, answers: dict) -> bool:
    value = answers.get(question.id)
    if question.optional:
        return question.id in answers
    if question.kind == "headcount":
        return isinstance(value, dict)
    if question.kind == "multi":
        return question.id in answers
    return value not in (None, "")


def progress(answers: dict) -> tuple:
    """(answered, total) over the questions that apply."""
    shown = visible(answers)
    return sum(is_answered(q, answers) for q in shown), len(shown)


def missing(answers: dict, step: int = None) -> list:
    return [q for q in visible(answers, step) if not is_answered(q, answers)]


def first_open_step(answers: dict) -> int:
    for step in range(1, LAST_QUESTION_STEP + 1):
        if missing(answers, step):
            return step
    return LAST_QUESTION_STEP + 1


MAX_TEXT = 300


def clean_answers(answers: dict) -> dict:
    """Check every answer against its question; unknown ids or values are refused."""
    if not isinstance(answers, dict):
        raise ValueError(N_("Answers must be a dictionary"))
    clean = {}
    for qid, value in answers.items():
        question = BY_ID.get(qid)
        if question is None:
            raise ValueError(i18n.fmt(N_('Unknown question: {qid}'), qid=qid))
        if question.kind in ("yn", "choice"):
            if value is None:
                continue
            if value not in question.options:
                raise ValueError(f"Unknown answer for {qid}: {value!r}")
        elif question.kind == "multi":
            value = list(value or [])
            allowed = set(question.options) if question.options else set(GROUP_QUESTIONS)
            if set(value) - allowed:
                raise ValueError(i18n.fmt(N_('Unknown choice for {qid}'), qid=qid))
        elif question.kind == "headcount":
            value = {key: int(value.get(key) or 0) for key in question.options} \
                if isinstance(value, dict) else None
            if value is None or any(v < 0 for v in value.values()):
                raise ValueError(N_("Head counts must be zero or more"))
        else:  # text
            value = (value or "").strip()
            if len(value) > MAX_TEXT or any(ord(c) < 32 for c in value):
                raise ValueError(i18n.fmt(N_('The answer to {qid} is too long or contains control characters'), qid=qid))
        clean[qid] = value
    return clean


def defaults(org: dict) -> dict:
    """Answers taken from what the organisation already recorded, so nobody types twice."""
    org = dict(org or {})
    answers = {}
    if org.get("legal_form") in LEGAL_FORMS:
        answers["legal_form"] = org["legal_form"]
    if org.get("canton") in CANTON_CHOICES:
        answers["canton"] = org["canton"]
    if org.get("responsible_name"):
        answers["responsible_name"] = org["responsible_name"]
    if org.get("contact_email"):
        answers["privacy_contact"] = org["contact_email"]
    return answers


def suggested(question: Question, answers: dict):
    """Pre-filled answer when the earlier answers already say it (the person can change it).
    With the sector template, its typical activities are ticked in advance."""
    if question.id == "use_template":
        return YES
    if question.id.startswith("group_") and uses_template(answers):
        if question.id[len("group_"):] in stpl.preticked(template_for(answers),
                                                       staff_count(answers)):
            return YES
    if question.id == "group_volunteers" and (answers.get("headcount") or {}).get("volunteers"):
        return YES
    if question.id == "group_staff" and staff_count(answers):
        return YES
    if question.id == "sens_beliefs" and answers.get("sector") in BELIEF_SECTORS:
        return YES
    if question.id == "sens_prosecution" and is_yes(answers, "group_criminal_records"):
        return YES
    if question.id == "group_youth_activities" and answers.get("sector") == "youth":
        return YES
    if question.id == "group_beneficiaries" and answers.get("sector") == "social_health":
        return YES
    if question.id == "notice_language":
        return "fr"
    return None
