"""Castrum DPO, module RoPA: is a record of processing activities required?

Pure functions, no Streamlit and no database, so the legal logic can be tested on its own.
The tool only suggests a result with its reasons; a person confirms it.

Legal basis, read on Fedlex and EUR-Lex on 10 December 2026:
- FADP (RS 235.1) art. 12 para. 1 and para. 4; OPDo (RS 235.11) art. 24
- OPDo explanatory report, p. 29 and 49-50: head count regardless of activity rate;
  "large scale" = large quantities of data or many people, isolated cases excluded;
  a body that is not exempt only registers the activities covered by art. 24 let. a or b
- FDPIC, "Protection des données dans les associations": volunteers are counted
- GDPR art. 30 para. 5
Not legal advice. Rows marked "assumption" in HEADCOUNT_TYPES have no official source yet.
"""
from dataclasses import dataclass, field

RULE_VERSION = "2026-12-10"
THRESHOLD = 250

YES, NO, UNSURE = "yes", "no", "unsure"
REQUIRED, EXEMPT, TO_REVIEW, OUT_OF_SCOPE, NOT_APPLICABLE = (
    "required", "exempt", "to_review", "out_of_scope", "not_applicable")

# Person types for the head count on 1 January: (key, label, counted by default, basis)
HEADCOUNT_TYPES = [
    ("full_time", "Full-time staff", True, "explanatory report: regardless of activity rate"),
    ("part_time", "Part-time staff (any rate, also 20 %)", True,
     "explanatory report: regardless of activity rate"),
    ("volunteers", "Volunteers", True, "FDPIC: volunteers included"),
    ("apprentices", "Apprentices", True, "assumption"),
    ("temporary", "Temporary agency staff", True,
     "assumption: depends on the working relationship"),
    ("interns", "Interns", True, "assumption: depends on the working relationship"),
    ("board_working", "Board members who work for the association", True,
     "assumption: depends on role and working relationship"),
    ("consultants", "Independent consultants", False, "assumption: usually not"),
]
DEPENDS = {"temporary", "interns", "board_working"}

# Legal forms (key -> label); federal bodies follow their own rules (FADP art. 12 para. 4).
LEGAL_FORMS = {
    "association": "Association (CC art. 60 ff.)",
    "foundation": "Foundation",
    "cooperative": "Cooperative",
    "sarl": "Limited liability company (Sàrl / GmbH)",
    "sa": "Company limited by shares (SA / AG)",
    "sole_trader": "Sole trader",
    "natural_person": "Natural person",
    "federal_body": "Federal body",
}

# The 6 sensitive data categories of FADP art. 5 let. c.
SENSITIVE_CATEGORIES = {
    "beliefs": "Religious, philosophical, political or trade union views or activities",
    "health": "Health, intimate sphere, racial or ethnic origin",
    "genetic": "Genetic data",
    "biometric": "Biometric data that uniquely identify a person",
    "prosecution": "Criminal or administrative prosecution or sanctions",
    "social_aid": "Social assistance measures",
}

# The laws behind the short references used in the page and in the exports.
# What to do when the country is not on the adequacy list (checked on the FADP text,
# SR 235.1, art. 16 para. 2, art. 17 and art. 19 para. 4).
NOT_ADEQUATE_HELP = (
    "**Country not on this list?** Disclose the data only with one of these safeguards "
    "(FADP art. 16 para. 2):\n"
    "- standard data protection clauses approved, issued or recognised by the FDPIC (let. d);\n"
    "- binding corporate rules approved by the FDPIC or by the data protection authority of a "
    "country with adequate protection (let. e);\n"
    "- data protection clauses in your contract with the recipient, sent to the FDPIC "
    "beforehand (let. b);\n"
    "- an international treaty (let. a).\n\n"
    "Without a safeguard, only the exceptions of FADP art. 17 apply, for example the person's "
    "express consent, a contract with the person, or the defence of a right before a court. "
    "Some of these must be reported to the FDPIC on request (art. 17 para. 2).\n\n"
    "In every case, tell the people concerned the country and the safeguard or exception used "
    "(FADP art. 19 para. 4).")

LEGAL_REFERENCES = ("FADP: Federal Act on Data Protection (LPD, SR 235.1). "
                    "OPDo: Ordinance on Data Protection (SR 235.11; in English also \"DPO\"). "
                    "GDPR: EU General Data Protection Regulation.")


def help_text(legal_form: str) -> str:
    """Plain-language help: the association text, or its company version (English for now)."""
    return HELP_EN if is_nonprofit(legal_form) else HELP_EN_COMPANY


# English versions of the help texts Koc approved in French (10 December 2026). The French
# texts below are kept for the French version of the app.
HELP_EN = """**Do we have to keep a record?** Associations with fewer than 250 collaborators on \
1 January are, as a rule, not required to keep a record of processing activities. Count every \
person who works for the association, whatever their working time: full-time or part-time \
employees, apprentices and volunteers. Members who only pay a membership fee do not count.

**Exception:** even with fewer than 250 collaborators, the association must keep a record if it \
regularly processes sensitive data about many people (for example health or social aid data of \
its beneficiaries), or if it carries out high-risk profiling. In that case, the record must cover \
at least those processing activities.

**Tip:** even without a duty, a record helps you know which data you hold, where it is and who \
has access to it. Castrum DPO also uses it to answer access requests and to draft your privacy \
notice."""

HELP_EN_COMPANY = """**Do we have to keep a record?** Companies and other private-law bodies with \
fewer than 250 collaborators on 1 January are, as a rule, not required to keep a record of \
processing activities. Count every person who works for the company, whatever their activity \
rate: full-time or part-time employees and apprentices. Customers and suppliers do not count.

**Exception:** even with fewer than 250 collaborators, the company must keep a record if it \
regularly processes sensitive data about many people (for example health data of its customers \
or patients), or if it carries out high-risk profiling. In that case, the record must cover at \
least those processing activities.

**Tip:** even without a duty, a record helps you know which data you hold, where it is and who \
has access to it. Castrum DPO also uses it to answer access requests and to draft your privacy \
notice."""

FICHE_HELP_EN = """**One entry per activity.** An activity is a set of operations that serve one \
purpose, for example "Member management", "Staff payroll" or "Newsletter". For each entry, give \
at least: the purpose, the categories of people and of data, the recipients, the retention \
period, the security measures and, if data goes abroad, the country and the safeguard (FADP \
art. 12 para. 2). Update the entry when the activity changes, and review it at least once a year."""


HELP_FR = """**Faut-il tenir un registre ?** Les associations de moins de 250 collaborateurs au 1er janvier \
n'ont en principe pas l'obligation de tenir un registre. Comptez chaque personne qui travaille pour \
l'association, quel que soit son temps de travail : employés à plein temps ou à temps partiel, apprentis \
et bénévoles. Les membres qui paient seulement une cotisation ne comptent pas.

**Exception :** même avec moins de 250 collaborateurs, l'association doit tenir un registre si elle \
traite régulièrement des données sensibles sur beaucoup de personnes (par exemple des données de santé \
ou d'aide sociale de ses bénéficiaires), ou si elle fait du profilage à risque élevé. Dans ce cas, le \
registre doit couvrir au moins ces traitements-là.

**Conseil :** même sans obligation, un registre vous aide à savoir quelles données vous avez, où elles \
se trouvent et qui y a accès. Castrum DPO l'utilise aussi pour répondre aux demandes d'accès et rédiger \
votre déclaration de protection des données."""

HELP_FR_COMPANY = """**Faut-il tenir un registre ?** Les entreprises et autres organismes de droit privé de \
moins de 250 collaborateurs au 1er janvier n'ont en principe pas l'obligation de tenir un registre. \
Comptez chaque personne qui travaille pour l'entreprise, quel que soit son taux d'occupation : \
employés à plein temps ou à temps partiel et apprentis. Les clients et les fournisseurs ne comptent pas.

**Exception :** même avec moins de 250 collaborateurs, l'entreprise doit tenir un registre si elle \
traite régulièrement des données sensibles sur beaucoup de personnes (par exemple des données de santé \
de ses clients ou de ses patients), ou si elle fait du profilage à risque élevé. Dans ce cas, le \
registre doit couvrir au moins ces traitements-là.

**Conseil :** même sans obligation, un registre vous aide à savoir quelles données vous avez, où elles \
se trouvent et qui y a accès. Castrum DPO l'utilise aussi pour répondre aux demandes d'accès et rédiger \
votre déclaration de protection des données."""

FICHE_HELP_FR = """**Une fiche par activité.** Une activité est un ensemble d'opérations qui servent un même but, \
par exemple « Gestion des membres », « Paie du personnel » ou « Newsletter ». Pour chaque fiche, indiquez \
au minimum : le but, les catégories de personnes et de données, les destinataires, la durée de \
conservation, les mesures de sécurité et, si les données vont à l'étranger, le pays et la garantie \
(LPD art. 12 al. 2). Mettez la fiche à jour quand l'activité change, et relisez-la au moins une fois par an."""


@dataclass
class Result:
    status: str
    reasons: list = field(default_factory=list)  # (sentence, legal reference)
    scope: str = ""  # "all", "risky_only" or "" when no register is required


def total_collaborators(counts: dict, excluded: set = frozenset()) -> int:
    """Head count on 1 January: every person counts as one, whatever their activity rate.

    counts maps a HEADCOUNT_TYPES key to a number of people. Types counted by default are added
    unless the user excluded them (only the "depends" types should be excluded, with a reason).
    """
    unknown = set(counts) - {key for key, *_ in HEADCOUNT_TYPES}
    if unknown:
        raise ValueError(f"unknown person types: {sorted(unknown)}")
    total = 0
    for key, _label, counted, _basis in HEADCOUNT_TYPES:
        number = counts.get(key, 0)
        if number < 0:
            raise ValueError(f"negative number for {key}")
        if counted and key not in excluded:
            total += number
    return total


def large_scale_hint(sensitive_categories: set, regular: bool) -> str:
    """Guidance only, never a decision: is the processing of sensitive data likely large scale?

    There is no number in Swiss law, so the number of people is shown to the user but not used
    as a threshold here. Returns "no", "unlikely", "possible" or "likely".
    """
    unknown = set(sensitive_categories) - set(SENSITIVE_CATEGORIES)
    if unknown:
        raise ValueError(f"unknown sensitive categories: {sorted(unknown)}")
    if not sensitive_categories:
        return "no"
    if not regular:
        return "unlikely"  # isolated cases are excluded (explanatory report, p. 29)
    if sensitive_categories & {"health", "social_aid"}:
        return "likely"  # FDPIC: health and social action associations are likely concerned
    return "possible"


def check_nlpd(legal_form: str, collaborators: int, sensitive_large_scale: str,
               high_risk_profiling: str) -> Result:
    """Suggested answer under the FADP: is a record required (FADP art. 12, OPDo art. 24)?"""
    if legal_form not in LEGAL_FORMS:
        raise ValueError(f"unknown legal form: {legal_form}")
    for answer in (sensitive_large_scale, high_risk_profiling):
        if answer not in (YES, NO, UNSURE):
            raise ValueError(f"answer must be yes, no or unsure, not {answer!r}")
    if legal_form == "federal_body":
        return Result(OUT_OF_SCOPE, [("Federal bodies follow their own rules and declare their "
                                      "record to the FDPIC.", "FADP art. 12 para. 4")])

    small = legal_form == "natural_person" or collaborators < THRESHOLD
    if not small:
        return Result(REQUIRED, [(f"{collaborators} collaborators on 1 January: the exemption "
                                  f"only applies below {THRESHOLD}.", "FADP art. 12 para. 1, OPDo art. 24")],
                      scope="all")

    risks = []
    if sensitive_large_scale == YES:
        risks.append(("Sensitive data are processed on a large scale.", "OPDo art. 24 let. a"))
    if high_risk_profiling == YES:
        risks.append(("The processing includes high-risk profiling.", "OPDo art. 24 let. b"))
    if risks:
        return Result(REQUIRED, risks + [("Only the activities concerned must be in the record.",
                                          "OPDo explanatory report, art. 24")], scope="risky_only")

    if UNSURE in (sensitive_large_scale, high_risk_profiling):
        return Result(TO_REVIEW, [("At least one risk question is answered 'unsure': a person must "
                                   "decide before the organisation is treated as exempt.",
                                   "OPDo art. 24 let. a and b")])

    who = ("A natural person" if legal_form == "natural_person"
           else f"{collaborators} collaborators on 1 January (below {THRESHOLD})")
    return Result(EXEMPT, [(f"{who}, no large-scale sensitive data and no high-risk profiling.",
                            "OPDo art. 24"),
                           ("Keeping a record voluntarily is still recommended.",
                            "OPDo explanatory report, art. 24")])


def check_gdpr(applies: str, employees: int, art9_art10_data: str, occasional_only: str,
               likely_risk: str) -> Result:
    """Suggested answer under the GDPR, only when it applies (GDPR art. 30 para. 5)."""
    if applies == NO:
        return Result(NOT_APPLICABLE, [("The GDPR does not apply to this organisation.", "GDPR art. 3")])
    if applies == UNSURE:
        return Result(TO_REVIEW, [("It is not yet clear whether the GDPR applies.", "GDPR art. 3")])
    if applies != YES:
        raise ValueError(f"answer must be yes, no or unsure, not {applies!r}")
    for answer in (art9_art10_data, occasional_only, likely_risk):
        if answer not in (YES, NO, UNSURE):
            raise ValueError(f"answer must be yes, no or unsure, not {answer!r}")

    if employees >= THRESHOLD:
        return Result(REQUIRED, [(f"{employees} employees: the exemption only applies below "
                                  f"{THRESHOLD}.", "GDPR art. 30 para. 1, 2 and 5")], scope="all")
    reasons = []
    if art9_art10_data == YES:
        reasons.append(("Special categories (art. 9) or criminal data (art. 10) are processed.",
                        "GDPR art. 30 para. 5"))
    if occasional_only == NO:
        reasons.append(("The processing is not occasional (for example a member list kept all "
                        "year).", "GDPR art. 30 para. 5"))
    if likely_risk == YES:
        reasons.append(("The processing is likely to result in a risk to people's rights.",
                        "GDPR art. 30 para. 5"))
    if reasons:
        return Result(REQUIRED, reasons, scope="all")
    if UNSURE in (art9_art10_data, occasional_only, likely_risk):
        return Result(TO_REVIEW, [("At least one question is answered 'unsure'.",
                                   "GDPR art. 30 para. 5")])
    return Result(EXEMPT, [("Fewer than 250 employees, only occasional processing, no special "
                            "categories and no likely risk.", "GDPR art. 30 para. 5")])


# Choice lists for the register fiche, adapted from the CNIL basic register template (tab 5) to
# Swiss associations. Free text is always allowed next to them.
ROLES = {"controller": "Data controller", "processor": "Data processor",
         "both": "Both data controller and data processor"}
ROLE_QUESTION = "For personal data, our organisation is a…"
ROLE_HELP = ("Data controller: you decide why and how the data is used, for example your members, "
             "staff or donors (FADP art. 5 let. j). Data processor: you handle data for another "
             "organisation, on its instructions, as a service, for example IT support, "
             "bookkeeping or hosting for clients (art. 5 let. k). Most service providers are both: "
             "controller for their own staff and clients' contact details, processor for the data "
             "they handle for clients.")
ACTIVITY_STATUSES = {"draft": "Draft", "active": "Active", "retired": "Retired"}
DATA_SUBJECTS = {
    "members": "Members", "committee": "Committee or board members", "volunteers": "Volunteers",
    "donors": "Donors", "beneficiaries": "Beneficiaries", "staff": "Staff",
    "applicants": "Job applicants", "customers": "Customers", "prospects": "Prospects",
    "suppliers": "Suppliers and their contacts", "patients": "Patients",
    "users": "Users of a website or app", "subscribers": "Newsletter subscribers",
    "minors": "Minors", "other": "Other (specify)",
}
# Non-profit legal forms see the association wording and examples first; companies see theirs.
NONPROFIT_FORMS = ("association", "foundation", "cooperative")
NONPROFIT_SUBJECTS = ("members", "committee", "volunteers", "donors", "beneficiaries", "staff",
                      "applicants", "subscribers", "minors", "patients", "customers", "prospects",
                      "suppliers", "users", "other")
COMPANY_SUBJECTS = ("staff", "applicants", "customers", "prospects", "suppliers", "users",
                    "subscribers", "patients", "minors", "committee", "members", "volunteers",
                    "donors", "beneficiaries", "other")


def is_nonprofit(legal_form: str) -> bool:
    return legal_form in NONPROFIT_FORMS


def subject_order(legal_form: str) -> list:
    """Categories of people, the usual ones for this kind of organisation first."""
    return list(NONPROFIT_SUBJECTS if is_nonprofit(legal_form) else COMPANY_SUBJECTS)
DATA_CATEGORIES = {
    "identity": "Identity, contact details, images",
    "personal_life": "Personal life (family situation, habits)",
    "financial": "Economic and financial information (fees, donations, bank details)",
    "connection": "Connection data (IP address, logs)",
    "location": "Location data",
    "avs": "Social security number (AVS/AHV)",
    "other": "Other (specify)",
}
RECIPIENTS = {
    "internal": "Internal team that processes the data",
    "processors": "Data processors (service providers)",
    "abroad": "Recipients abroad or international organisations",
    "partners": "Institutional or commercial partners",
    "other": "Other (specify)",
}
# Consent: the tool keeps where the consents are recorded, not the list of people.
# GDPR art. 7 para. 1 (the controller must be able to show consent) and para. 3 (withdrawal at
# any time, as easy as giving it); FADP art. 6 para. 6 and 7 (valid, and express for sensitive
# data or high-risk profiling).
CONSENT_CHOICES = {"": "Not answered", "no": "No", "yes": "Yes, at least in part"}
CONSENT_FIELDS = {"consent_where": "where the consents are kept",
                  "consent_withdraw": "how people withdraw their consent",
                  "consent_proof": "how you show that a person consented"}
CONSENT_REFERENCE = "GDPR art. 7 para. 1 and 3; FADP art. 6 para. 6 and 7"


def consent_gaps(activity: dict, based_on_consent: bool = False) -> list:
    """Consent fields still empty for an activity based on consent (ticked in the RoPA, or
    consent chosen as the legal basis in the privacy notice)."""
    if not (activity.get("consent") == "yes" or based_on_consent):
        return []
    return [key for key in CONSENT_FIELDS if not (activity.get(key) or "").strip()]


SECURITY_MEASURES = {
    "traceability": "Traceability (logs)", "software": "Software protection (updates, antivirus)",
    "backup": "Backups", "encryption": "Encryption", "access_control": "User access control",
    "processor_control": "Control of data processors", "other": "Other measures (specify)",
}
# Safeguards for disclosure abroad: FADP art. 16 para. 1 and 2, art. 17 (CNIL list replaced:
# Privacy Shield is invalid since 2020).
SAFEGUARDS = {
    "adequacy": "Adequate country (OPDo annex 1)",
    "treaty": "International treaty (art. 16 para. 2 let. a)",
    "contract_clauses": "Contract clauses notified to the FDPIC (art. 16 para. 2 let. b)",
    "standard_clauses": "Standard clauses approved or recognised by the FDPIC (art. 16 para. 2 let. d)",
    "bcr": "Binding corporate rules (art. 16 para. 2 let. e)",
    "derogation": "Derogation (art. 17), e.g. explicit consent",
}
# OPDo annex 1, state 1 December 2025 (read on Fedlex on 10 December 2026).
ADEQUATE_COUNTRIES = [
    "Allemagne", "Andorre", "Argentine", "Autriche", "Belgique", "Bulgarie", "Canada", "Chypre",
    "Croatie", "Danemark", "Espagne", "Estonie", "Finlande", "France", "Gibraltar", "Grèce",
    "Guernesey", "Hongrie", "Île de Man", "Îles Féroé", "Irlande", "Islande", "Israël", "Italie",
    "Jersey", "Lettonie", "Liechtenstein", "Lituanie", "Luxembourg", "Malte", "Monaco", "Norvège",
    "Nouvelle-Zélande", "Pays-Bas", "Pologne", "Portugal", "Tchéquie", "Roumanie",
    "Royaume-Uni", "Slovaquie", "Slovénie", "Suède", "Uruguay", "États-Unis",
]
# English names of the annex 1 countries, for display and input.
COUNTRY_NAMES_EN = {
    "Allemagne": "Germany", "Andorre": "Andorra", "Argentine": "Argentina", "Autriche": "Austria",
    "Belgique": "Belgium", "Bulgarie": "Bulgaria", "Canada": "Canada", "Chypre": "Cyprus",
    "Croatie": "Croatia", "Danemark": "Denmark", "Espagne": "Spain", "Estonie": "Estonia",
    "Finlande": "Finland", "France": "France", "Gibraltar": "Gibraltar", "Grèce": "Greece",
    "Guernesey": "Guernsey", "Hongrie": "Hungary", "Île de Man": "Isle of Man",
    "Îles Féroé": "Faroe Islands", "Irlande": "Ireland", "Islande": "Iceland", "Israël": "Israel",
    "Italie": "Italy", "Jersey": "Jersey", "Lettonie": "Latvia", "Liechtenstein": "Liechtenstein",
    "Lituanie": "Lithuania", "Luxembourg": "Luxembourg", "Malte": "Malta", "Monaco": "Monaco",
    "Norvège": "Norway", "Nouvelle-Zélande": "New Zealand", "Pays-Bas": "Netherlands",
    "Pologne": "Poland", "Portugal": "Portugal", "Tchéquie": "Czechia", "Roumanie": "Romania",
    "Royaume-Uni": "United Kingdom", "Slovaquie": "Slovakia", "Slovénie": "Slovenia",
    "Suède": "Sweden", "Uruguay": "Uruguay", "États-Unis": "United States",
}
ADEQUATE_COUNTRIES_EN = sorted(COUNTRY_NAMES_EN[name] for name in ADEQUATE_COUNTRIES)
ADEQUACY_NOTES = {
    "États-Unis": "Only for organisations certified under the Swiss-US Data Privacy Framework.",
    "Canada": "Only where the federal PIPEDA or an essentially similar provincial law applies.",
}

COUNTRY_ALIASES = {
    "switzerland": "Suisse", "schweiz": "Suisse", "svizzera": "Suisse", "ch": "Suisse",
    "germany": "Allemagne", "deutschland": "Allemagne", "austria": "Autriche",
    "belgium": "Belgique", "spain": "Espagne", "italy": "Italie", "netherlands": "Pays-Bas",
    "ireland": "Irlande", "united kingdom": "Royaume-Uni", "uk": "Royaume-Uni",
    "usa": "États-Unis", "us": "États-Unis", "united states": "États-Unis",
    "etats-unis": "États-Unis", "norway": "Norvège", "sweden": "Suède", "denmark": "Danemark",
    "finland": "Finlande", "poland": "Pologne", "portugal": "Portugal", "luxembourg": "Luxembourg",
    "liechtenstein": "Liechtenstein", "israel": "Israël", "new zealand": "Nouvelle-Zélande",
}


COUNTRY_ALIASES.update({english.casefold(): french for french, english in COUNTRY_NAMES_EN.items()})
COUNTRY_ALIASES.update({"czech republic": "Tchéquie", "great britain": "Royaume-Uni"})


def adequacy(country: str) -> tuple:
    """(status, note) for a destination country under OPDo annex 1.

    status: "switzerland" (not abroad), "adequate", "conditional" (see note) or "not_listed"
    (a safeguard of FADP art. 16 para. 2 or a derogation of art. 17 is needed).
    """
    name = (country or "").strip()
    name = COUNTRY_ALIASES.get(name.casefold(), name)
    match = next((c for c in ADEQUATE_COUNTRIES if c.casefold() == name.casefold()), None)
    if name.casefold() == "suisse":
        return "switzerland", "Not a disclosure abroad."
    if match in ADEQUACY_NOTES:
        return "conditional", ADEQUACY_NOTES[match]
    if match:
        return "adequate", "Adequate protection (OPDo annex 1)."
    return "not_listed", "Not in OPDo annex 1: a safeguard (FADP art. 16 para. 2) or a derogation " \
                         "(art. 17) is needed."


ADEQUACY_LABELS = {"switzerland": "Switzerland", "adequate": "Adequate",
                   "conditional": "Adequate under conditions", "not_listed": "Not adequate"}


def example_activity(legal_form: str) -> dict:
    """A fictional example entry (CNIL tab 4), to adapt and not to copy as it is."""
    if is_nonprofit(legal_form):
        return {
            "name": "Member management (example)",
            "purpose": "Manage memberships, fees and communication with members",
            "sub_purposes": ["Collect membership fees", "Convene the general assembly",
                             "Send news about the association"],
            "data_subjects": ["members", "committee"],
            "data_categories": [
                {"category": "identity", "description": "Name, first name, address, e-mail, phone",
                 "retention": "Duration of membership, then 2 years"},
                {"category": "financial", "description": "Fees paid",
                 "retention": "10 years (accounting records)"}],
            "recipients": [
                {"type": "internal", "detail": "Committee"},
                {"type": "processors", "detail": "Provider of the membership software (Switzerland)"}],
            "security": ["access_control", "backup"],
            "security_note": "Access limited to the committee, personal passwords, monthly backup",
            "status": "draft",
        }
    return {
        "name": "Customer management (example)",
        "purpose": "Manage orders, invoicing and after-sales service",
        "sub_purposes": ["Process orders", "Invoice", "Answer support requests"],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": "Name, address, e-mail, phone",
             "retention": "Duration of the business relationship, then 2 years"},
            {"category": "financial", "description": "Invoices and payments",
             "retention": "10 years (accounting records)"}],
        "recipients": [
            {"type": "internal", "detail": "Sales team"},
            {"type": "processors", "detail": "Fiduciary; host of the management software"}],
        "security": ["access_control", "backup", "encryption"],
        "security_note": "Role-based access, encrypted backups",
        "status": "draft",
    }
