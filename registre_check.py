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
import i18n
from dataclasses import dataclass, field
from i18n import N_, pgettext

RULE_VERSION = "2026-12-10"
THRESHOLD = 250

YES, NO, UNSURE = "yes", "no", "unsure"
REQUIRED, EXEMPT, TO_REVIEW, OUT_OF_SCOPE, NOT_APPLICABLE = (
    "required", "exempt", "to_review", "out_of_scope", "not_applicable")
# The decision in words, for the register exports.
DECISION_WORDS = {REQUIRED: pgettext("decision", "required"),
                  EXEMPT: pgettext("decision", "exempt"),
                  TO_REVIEW: pgettext("decision", "to review"),
                  OUT_OF_SCOPE: pgettext("decision", "out of scope"),
                  NOT_APPLICABLE: pgettext("decision", "not applicable")}

# Person types for the head count on 1 January: (key, label, counted by default, basis)
HEADCOUNT_TYPES = [
    ("full_time", N_("Full-time staff"), True, N_("explanatory report: regardless of activity rate")),
    ("part_time", N_("Part-time staff (any rate, also 20 %)"), True,
     N_("explanatory report: regardless of activity rate")),
    ("volunteers", N_("Volunteers"), True, N_("FDPIC: volunteers included")),
    ("apprentices", N_("Apprentices"), True, "assumption"),
    ("temporary", N_("Temporary agency staff"), True,
     N_("assumption: depends on the working relationship")),
    ("interns", N_("Interns"), True, N_("assumption: depends on the working relationship")),
    ("board_working", N_("Board members who work for the association"), True,
     N_("assumption: depends on role and working relationship")),
    ("consultants", N_("Independent consultants"), False, N_("assumption: usually not")),
]
DEPENDS = {"temporary", "interns", "board_working"}

# Legal forms (key -> label); federal bodies follow their own rules (FADP art. 12 para. 4).
LEGAL_FORMS = {
    "association": N_("Association (CC art. 60 ff.)"),
    "foundation": N_("Foundation"),
    "cooperative": N_("Cooperative"),
    "sarl": "Limited liability company (Sàrl / GmbH)",
    "sa": N_("Company limited by shares (SA / AG)"),
    "sole_trader": N_("Sole trader"),
    "natural_person": N_("Natural person"),
    "federal_body": N_("Federal body"),
}

# The 6 sensitive data categories of FADP art. 5 let. c.
SENSITIVE_CATEGORIES = {
    "beliefs": N_("Religious, philosophical, political or trade union views or activities"),
    "health": N_("Health, intimate sphere, racial or ethnic origin"),
    "genetic": N_("Genetic data"),
    "biometric": N_("Biometric data that uniquely identify a person"),
    "prosecution": N_("Criminal or administrative prosecution or sanctions"),
    "social_aid": N_("Social assistance measures"),
}

# The laws behind the short references used in the page and in the exports.
# What to do when the country is not on the adequacy list (checked on the FADP text,
# SR 235.1, art. 16 para. 2, art. 17 and art. 19 para. 4).
NOT_ADEQUATE_HELP = N_("**Country not on this list?** Disclose the data only with one of these safeguards "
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

LEGAL_REFERENCES = N_("FADP: Federal Act on Data Protection (SR 235.1). "
                      "OPDo: Ordinance on Data Protection (SR 235.11; in English also \"DPO\"). "
                      "GDPR: EU General Data Protection Regulation.")


def help_text(legal_form: str) -> str:
    """Plain-language help: the association text, or its company version (English for now)."""
    return HELP_EN if is_nonprofit(legal_form) else HELP_EN_COMPANY


# English versions of the help texts Koc approved in French (10 December 2026). The French
# texts below are kept for the French version of the app.
HELP_EN = N_("""**Do we have to keep a record?** Associations with fewer than 250 collaborators on \
1 January are, as a rule, not required to keep a record of processing activities. Count every \
person who works for the association, whatever their working time: full-time or part-time \
employees, apprentices and volunteers. Members who only pay a membership fee do not count.

**Exception:** even with fewer than 250 collaborators, the association must keep a record if it \
regularly processes sensitive data about many people (for example health or social aid data of \
its beneficiaries), or if it carries out high-risk profiling. In that case, the record must cover \
at least those processing activities.

**Tip:** even without a duty, a record helps you know which data you hold, where it is and who \
has access to it. Castrum DPO also uses it to answer access requests and to draft your privacy \
notice.""")

HELP_EN_COMPANY = N_("""**Do we have to keep a record?** Companies and other private-law bodies with \
fewer than 250 collaborators on 1 January are, as a rule, not required to keep a record of \
processing activities. Count every person who works for the company, whatever their activity \
rate: full-time or part-time employees and apprentices. Customers and suppliers do not count.

**Exception:** even with fewer than 250 collaborators, the company must keep a record if it \
regularly processes sensitive data about many people (for example health data of its customers \
or patients), or if it carries out high-risk profiling. In that case, the record must cover at \
least those processing activities.

**Tip:** even without a duty, a record helps you know which data you hold, where it is and who \
has access to it. Castrum DPO also uses it to answer access requests and to draft your privacy \
notice.""")

FICHE_HELP_EN = N_("""**One entry per activity.** An activity is a set of operations that serve one \
purpose, for example "Member management", "Staff payroll" or "Newsletter". For each entry, give \
at least: the purpose, the categories of people and of data, the recipients, the retention \
period, the security measures and, if data goes abroad, the country and the safeguard (FADP \
art. 12 para. 2). Update the entry when the activity changes, and review it at least once a year.""")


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
votre politique de confidentialité."""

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
votre politique de confidentialité."""

FICHE_HELP_FR = """**Une fiche par activité.** Une activité est un ensemble d'opérations qui servent un même but, \
par exemple « Gestion des membres », « Paie du personnel » ou « Newsletter ». Pour chaque fiche, indiquez \
au minimum : le but, les catégories de personnes et de données, les destinataires, la durée de \
conservation, les mesures de sécurité et, si les données vont à l'étranger, le pays et la garantie \
(art. 12, al. 2, LPD). Mettez la fiche à jour quand l'activité change, et relisez-la au moins une fois par an."""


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
        raise ValueError(i18n.fmt(N_('unknown person types: {sorted}'), sorted=sorted(unknown)))
    total = 0
    for key, _label, counted, _basis in HEADCOUNT_TYPES:
        number = counts.get(key, 0)
        if number < 0:
            raise ValueError(i18n.fmt(N_('negative number for {key}'), key=key))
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
        raise ValueError(i18n.fmt(N_('unknown sensitive categories: {sorted}'), sorted=sorted(unknown)))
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
        raise ValueError(i18n.fmt(N_('unknown legal form: {legal_form}'), legal_form=legal_form))
    for answer in (sensitive_large_scale, high_risk_profiling):
        if answer not in (YES, NO, UNSURE):
            raise ValueError(f"answer must be yes, no or unsure, not {answer!r}")
    if legal_form == "federal_body":
        return Result(OUT_OF_SCOPE, [(N_("Federal bodies follow their own rules and declare their "
                                      "record to the FDPIC."), N_("FADP art. 12 para. 4"))])

    small = legal_form == "natural_person" or collaborators < THRESHOLD
    if not small:
        return Result(REQUIRED, [(i18n.fmt(N_('{collaborators} collaborators on 1 January: the exemption only applies below {threshold}.'), collaborators=collaborators, threshold=THRESHOLD), N_("FADP art. 12 para. 1, OPDo art. 24"))],
                      scope="all")

    risks = []
    if sensitive_large_scale == YES:
        risks.append((N_("Sensitive data are processed on a large scale."), N_("OPDo art. 24 let. a")))
    if high_risk_profiling == YES:
        risks.append((N_("The processing includes high-risk profiling."), N_("OPDo art. 24 let. b")))
    if risks:
        return Result(REQUIRED, risks + [(N_("Only the activities concerned must be in the record."),
                                          N_("OPDo explanatory report, art. 24"))], scope="risky_only")

    if UNSURE in (sensitive_large_scale, high_risk_profiling):
        return Result(TO_REVIEW, [(N_("At least one risk question is answered 'unsure': a person must "
                                   "decide before the organisation is treated as exempt."),
                                   N_("OPDo art. 24 let. a and b"))])

    who = (N_("A natural person") if legal_form == "natural_person"
           else i18n.fmt(N_('{collaborators} collaborators on 1 January (below {threshold})'), collaborators=collaborators, threshold=THRESHOLD))
    return Result(EXEMPT, [(i18n.fmt(N_('{who}, no large-scale sensitive data and no high-risk profiling.'), who=who),
                            N_("OPDo art. 24")),
                           (N_("Keeping a record voluntarily is still recommended."),
                            N_("OPDo explanatory report, art. 24"))])


def check_gdpr(applies: str, employees: int, art9_art10_data: str, occasional_only: str,
               likely_risk: str) -> Result:
    """Suggested answer under the GDPR, only when it applies (GDPR art. 30 para. 5)."""
    if applies == NO:
        return Result(NOT_APPLICABLE, [(N_("The GDPR does not apply to this organisation."), N_("GDPR art. 3"))])
    if applies == UNSURE:
        return Result(TO_REVIEW, [(N_("It is not yet clear whether the GDPR applies."), N_("GDPR art. 3"))])
    if applies != YES:
        raise ValueError(f"answer must be yes, no or unsure, not {applies!r}")
    for answer in (art9_art10_data, occasional_only, likely_risk):
        if answer not in (YES, NO, UNSURE):
            raise ValueError(f"answer must be yes, no or unsure, not {answer!r}")

    if employees >= THRESHOLD:
        return Result(REQUIRED, [(i18n.fmt(N_('{employees} employees: the exemption only applies below {threshold}.'), employees=employees, threshold=THRESHOLD), N_("GDPR art. 30 para. 1, 2 and 5"))], scope="all")
    reasons = []
    if art9_art10_data == YES:
        reasons.append((N_("Special categories (art. 9) or criminal data (art. 10) are processed."),
                        N_("GDPR art. 30 para. 5")))
    if occasional_only == NO:
        reasons.append((N_("The processing is not occasional (for example a member list kept all "
                        "year)."), N_("GDPR art. 30 para. 5")))
    if likely_risk == YES:
        reasons.append((N_("The processing is likely to result in a risk to people's rights."),
                        N_("GDPR art. 30 para. 5")))
    if reasons:
        return Result(REQUIRED, reasons, scope="all")
    if UNSURE in (art9_art10_data, occasional_only, likely_risk):
        return Result(TO_REVIEW, [(N_("At least one question is answered 'unsure'."),
                                   N_("GDPR art. 30 para. 5"))])
    return Result(EXEMPT, [(N_("Fewer than 250 employees, only occasional processing, no special "
                            "categories and no likely risk."), N_("GDPR art. 30 para. 5"))])


# Choice lists for the register fiche, adapted from the CNIL basic register template (tab 5) to
# Swiss associations. Free text is always allowed next to them.
ROLES = {"controller": N_("Data controller"), "processor": N_("Data processor"),
         "both": N_("Both data controller and data processor")}
ROLE_QUESTION = N_("For personal data, our organisation is a…")
ROLE_HELP = N_("Data controller: you decide why and how the data is used, for example your members, "
             "staff or donors (FADP art. 5 let. j). Data processor: you handle data for another "
             "organisation, on its instructions, as a service, for example IT support, "
             "bookkeeping or hosting for clients (art. 5 let. k). Most service providers are both: "
             "controller for their own staff and clients' contact details, processor for the data "
             "they handle for clients.")
ACTIVITY_STATUSES = {"draft": N_("Draft"), "active": N_("Active"), "retired": N_("Retired")}
DATA_SUBJECTS = {
    "members": N_("Members"), "committee": N_("Committee or board members"), "volunteers": N_("Volunteers"),
    "donors": N_("Donors"), "beneficiaries": N_("Beneficiaries"), "staff": N_("Staff"),
    "applicants": N_("Job applicants"), "customers": N_("Customers"), "prospects": N_("Prospects"),
    "suppliers": N_("Suppliers and their contacts"), "patients": N_("Patients"),
    "users": N_("Users of a website or app"), "subscribers": N_("Newsletter subscribers"),
    "minors": N_("Minors"), "other": N_("Other (specify)"),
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
    "identity": N_("Identity, contact details, images"),
    "personal_life": N_("Personal life (family situation, habits)"),
    "financial": N_("Economic and financial information (fees, donations, bank details)"),
    "connection": N_("Connection data (IP address, logs)"),
    "location": N_("Location data"),
    "avs": N_("Social security number (AVS/AHV)"),
    "other": N_("Other (specify)"),
}
RECIPIENTS = {
    "internal": N_("Internal team that processes the data"),
    "processors": N_("Data processors (service providers)"),
    "abroad": N_("Recipients abroad or international organisations"),
    "partners": N_("Institutional or commercial partners"),
    "other": N_("Other (specify)"),
}
# Consent: the tool keeps where the consents are recorded, not the list of people.
# GDPR art. 7 para. 1 (the controller must be able to show consent) and para. 3 (withdrawal at
# any time, as easy as giving it); FADP art. 6 para. 6 and 7 (valid, and express for sensitive
# data or high-risk profiling).
CONSENT_CHOICES = {"": N_("Not answered"), "no": N_("No"), "yes": N_("Yes, at least in part")}
CONSENT_FIELDS = {"consent_where": N_("where the consents are kept"),
                  "consent_withdraw": N_("how people withdraw their consent"),
                  "consent_proof": N_("how you show that a person consented")}
CONSENT_REFERENCE = N_("GDPR art. 7 para. 1 and 3; FADP art. 6 para. 6 and 7")


def consent_gaps(activity: dict, based_on_consent: bool = False) -> list:
    """Consent fields still empty for an activity based on consent (ticked in the RoPA, or
    consent chosen as the legal basis in the privacy notice)."""
    if not (activity.get("consent") == "yes" or based_on_consent):
        return []
    return [key for key in CONSENT_FIELDS if not (activity.get(key) or "").strip()]


SECURITY_MEASURES = {
    "traceability": N_("Traceability (logs)"), "software": N_("Software protection (updates, antivirus)"),
    "backup": N_("Backups"), "encryption": N_("Encryption"), "access_control": N_("User access control"),
    "processor_control": N_("Control of data processors"), "other": N_("Other measures (specify)"),
}
# Safeguards for disclosure abroad: FADP art. 16 para. 1 and 2, art. 17 (CNIL list replaced:
# Privacy Shield is invalid since 2020).
SAFEGUARDS = {
    "adequacy": N_("Adequate country (OPDo annex 1)"),
    "treaty": N_("International treaty (art. 16 para. 2 let. a)"),
    "contract_clauses": N_("Contract clauses notified to the FDPIC (art. 16 para. 2 let. b)"),
    "standard_clauses": N_("Standard clauses approved or recognised by the FDPIC (art. 16 para. 2 let. d)"),
    "bcr": N_("Binding corporate rules (art. 16 para. 2 let. e)"),
    "derogation": N_("Derogation (art. 17), e.g. explicit consent"),
}
# OPDo annex 1, state 1 December 2025 (read on Fedlex on 10 December 2026).
ADEQUATE_COUNTRIES = [
    N_("Allemagne"), N_("Andorre"), N_("Argentine"), N_("Autriche"), N_("Belgique"), N_("Bulgarie"), N_("Canada"), N_("Chypre"),
    N_("Croatie"), N_("Danemark"), N_("Espagne"), N_("Estonie"), N_("Finlande"), N_("France"), N_("Gibraltar"), "Grèce",
    N_("Guernesey"), N_("Hongrie"), "Île de Man", "Îles Féroé", N_("Irlande"), N_("Islande"), N_("Israël"), N_("Italie"),
    N_("Jersey"), N_("Lettonie"), N_("Liechtenstein"), N_("Lituanie"), N_("Luxembourg"), N_("Malte"), N_("Monaco"), "Norvège",
    "Nouvelle-Zélande", N_("Pays-Bas"), N_("Pologne"), N_("Portugal"), "Tchéquie", N_("Roumanie"),
    N_("Royaume-Uni"), N_("Slovaquie"), "Slovénie", "Suède", N_("Uruguay"), "États-Unis",
]
# English names of the annex 1 countries, for display and input.
COUNTRY_NAMES_EN = {
    "Allemagne": N_("Germany"), "Andorre": N_("Andorra"), "Argentine": N_("Argentina"), "Autriche": N_("Austria"),
    "Belgique": N_("Belgium"), "Bulgarie": N_("Bulgaria"), "Canada": N_("Canada"), "Chypre": N_("Cyprus"),
    "Croatie": N_("Croatia"), "Danemark": N_("Denmark"), "Espagne": N_("Spain"), "Estonie": N_("Estonia"),
    "Finlande": N_("Finland"), "France": N_("France"), "Gibraltar": N_("Gibraltar"), "Grèce": N_("Greece"),
    "Guernesey": N_("Guernsey"), "Hongrie": N_("Hungary"), "Île de Man": N_("Isle of Man"),
    "Îles Féroé": N_("Faroe Islands"), "Irlande": N_("Ireland"), "Islande": N_("Iceland"), "Israël": N_("Israel"),
    "Italie": N_("Italy"), "Jersey": N_("Jersey"), "Lettonie": N_("Latvia"), "Liechtenstein": N_("Liechtenstein"),
    "Lituanie": N_("Lithuania"), "Luxembourg": N_("Luxembourg"), "Malte": N_("Malta"), "Monaco": N_("Monaco"),
    "Norvège": N_("Norway"), "Nouvelle-Zélande": N_("New Zealand"), "Pays-Bas": N_("Netherlands"),
    "Pologne": N_("Poland"), "Portugal": N_("Portugal"), "Tchéquie": N_("Czechia"), "Roumanie": N_("Romania"),
    "Royaume-Uni": N_("United Kingdom"), "Slovaquie": N_("Slovakia"), "Slovénie": N_("Slovenia"),
    "Suède": N_("Sweden"), "Uruguay": N_("Uruguay"), "États-Unis": N_("United States"),
}
ADEQUATE_COUNTRIES_EN = sorted(COUNTRY_NAMES_EN[name] for name in ADEQUATE_COUNTRIES)
ADEQUACY_NOTES = {
    "États-Unis": N_("Only for organisations certified under the Swiss-US Data Privacy Framework."),
    "Canada": N_("Only where the federal PIPEDA or an essentially similar provincial law applies."),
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
        return "switzerland", N_("Not a disclosure abroad.")
    if match in ADEQUACY_NOTES:
        return "conditional", ADEQUACY_NOTES[match]
    if match:
        return "adequate", N_("Adequate protection (OPDo annex 1).")
    return "not_listed", N_("Not in OPDo annex 1: a safeguard (FADP art. 16 para. 2) or a derogation " \
                         "(art. 17) is needed.")


ADEQUACY_LABELS = {"switzerland": N_("Switzerland"), "adequate": N_("Adequate"),
                   "conditional": N_("Adequate under conditions"), "not_listed": N_("Not adequate")}


def example_activity(legal_form: str) -> dict:
    """A fictional example entry (CNIL tab 4), to adapt and not to copy as it is."""
    if is_nonprofit(legal_form):
        return {
            "name": N_("Member management (example)"),
            "purpose": N_("Manage memberships, fees and communication with members"),
            "sub_purposes": [N_("Collect membership fees"), N_("Convene the general assembly"),
                             N_("Send news about the association")],
            "data_subjects": ["members", "committee"],
            "data_categories": [
                {"category": "identity", "description": N_("Name, first name, address, e-mail, phone"),
                 "retention": N_("Duration of membership, then 2 years")},
                {"category": "financial", "description": N_("Fees paid"),
                 "retention": N_("10 years (accounting records)")}],
            "recipients": [
                {"type": "internal", "detail": "Committee"},
                {"type": "processors", "detail": N_("Provider of the membership software (Switzerland)")}],
            "security": ["access_control", "backup"],
            "security_note": N_("Access limited to the committee, personal passwords, monthly backup"),
            "status": "draft",
        }
    return {
        "name": N_("Customer management (example)"),
        "purpose": N_("Manage orders, invoicing and after-sales service"),
        "sub_purposes": [N_("Process orders"), N_("Invoice"), N_("Answer support requests")],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": "Name, address, e-mail, phone",
             "retention": N_("Duration of the business relationship, then 2 years")},
            {"category": "financial", "description": N_("Invoices and payments"),
             "retention": N_("10 years (accounting records)")}],
        "recipients": [
            {"type": "internal", "detail": N_("Sales team")},
            {"type": "processors", "detail": N_("Fiduciary; host of the management software")}],
        "security": ["access_control", "backup", "encryption"],
        "security_note": N_("Role-based access, encrypted backups"),
        "status": "draft",
    }
