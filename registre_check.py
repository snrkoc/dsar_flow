"""Castrum DPO, module Registre: is a register of processing activities required?

Pure functions, no Streamlit and no database, so the legal logic can be tested on its own.
The tool only suggests a result with its reasons; a person confirms it.

Legal basis, read on Fedlex and EUR-Lex on 10 December 2026:
- LPD (RS 235.1) art. 12 al. 1 and al. 4; OPDo (RS 235.11) art. 24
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
    ("volunteers", "Volunteers (bénévoles)", True, "FDPIC: volunteers included"),
    ("apprentices", "Apprentices", True, "assumption"),
    ("temporary", "Temporary staff (intérimaires)", True,
     "assumption: depends on the working relationship"),
    ("interns", "Interns (stagiaires)", True, "assumption: depends on the working relationship"),
    ("board_working", "Board members who work for the association", True,
     "assumption: depends on role and working relationship"),
    ("consultants", "Independent consultants", False, "assumption: usually not"),
]
DEPENDS = {"temporary", "interns", "board_working"}

# Legal forms (key -> label); federal bodies follow their own rules (LPD art. 12 al. 4).
LEGAL_FORMS = {
    "association": "Association (CC art. 60 ff.)",
    "foundation": "Foundation",
    "cooperative": "Cooperative",
    "sarl": "Sàrl / GmbH",
    "sa": "SA / AG",
    "sole_trader": "Sole trader",
    "natural_person": "Natural person",
    "federal_body": "Federal body",
}

# The 6 sensitive data categories of LPD art. 5 let. c.
SENSITIVE_CATEGORIES = {
    "beliefs": "Religious, philosophical, political or trade union views or activities",
    "health": "Health, intimate sphere, racial or ethnic origin",
    "genetic": "Genetic data",
    "biometric": "Biometric data that uniquely identify a person",
    "prosecution": "Criminal or administrative prosecution or sanctions",
    "social_aid": "Social assistance measures",
}

def help_text(legal_form: str) -> str:
    """Plain-language help: the approved association text, or its company version."""
    return HELP_FR if is_nonprofit(legal_form) else HELP_FR_COMPANY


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
    """Suggested answer under the nLPD: is a register required (LPD art. 12, OPDo art. 24)?"""
    if legal_form not in LEGAL_FORMS:
        raise ValueError(f"unknown legal form: {legal_form}")
    for answer in (sensitive_large_scale, high_risk_profiling):
        if answer not in (YES, NO, UNSURE):
            raise ValueError(f"answer must be yes, no or unsure, not {answer!r}")
    if legal_form == "federal_body":
        return Result(OUT_OF_SCOPE, [("Federal bodies follow their own rules and declare their "
                                      "register to the FDPIC.", "LPD art. 12 al. 4")])

    small = legal_form == "natural_person" or collaborators < THRESHOLD
    if not small:
        return Result(REQUIRED, [(f"{collaborators} collaborators on 1 January: the exemption "
                                  f"only applies below {THRESHOLD}.", "LPD art. 12 al. 1, OPDo art. 24")],
                      scope="all")

    risks = []
    if sensitive_large_scale == YES:
        risks.append(("Sensitive data are processed on a large scale.", "OPDo art. 24 let. a"))
    if high_risk_profiling == YES:
        risks.append(("The processing includes high-risk profiling.", "OPDo art. 24 let. b"))
    if risks:
        return Result(REQUIRED, risks + [("Only the activities concerned must be in the register.",
                                          "OPDo explanatory report, art. 24")], scope="risky_only")

    if UNSURE in (sensitive_large_scale, high_risk_profiling):
        return Result(TO_REVIEW, [("At least one risk question is answered 'unsure': a person must "
                                   "decide before the organisation is treated as exempt.",
                                   "OPDo art. 24 let. a and b")])

    who = ("A natural person" if legal_form == "natural_person"
           else f"{collaborators} collaborators on 1 January (below {THRESHOLD})")
    return Result(EXEMPT, [(f"{who}, no large-scale sensitive data and no high-risk profiling.",
                            "OPDo art. 24"),
                           ("Keeping a register voluntarily is still recommended.",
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
ROLES = {"controller": "Controller (responsable du traitement)",
         "processor": "Processor (sous-traitant)", "both": "Both"}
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
    "avs": "AVS number",
    "other": "Other (specify)",
}
RECIPIENTS = {
    "internal": "Internal team that processes the data",
    "processors": "Processors (service providers)",
    "abroad": "Recipients abroad or international organisations",
    "partners": "Institutional or commercial partners",
    "other": "Other (specify)",
}
SECURITY_MEASURES = {
    "traceability": "Traceability (logs)", "software": "Software protection (updates, antivirus)",
    "backup": "Backups", "encryption": "Encryption", "access_control": "User access control",
    "processor_control": "Control of processors", "other": "Other measures (specify)",
}
# Safeguards for disclosure abroad: LPD art. 16 al. 1 and 2, art. 17 (CNIL list replaced:
# Privacy Shield is invalid since 2020).
SAFEGUARDS = {
    "adequacy": "Adequate country (OPDo annex 1)",
    "treaty": "International treaty (art. 16 al. 2 let. a)",
    "contract_clauses": "Contract clauses notified to the FDPIC (art. 16 al. 2 let. b)",
    "standard_clauses": "Standard clauses approved or recognised by the FDPIC (art. 16 al. 2 let. d)",
    "bcr": "Binding corporate rules (art. 16 al. 2 let. e)",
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


def adequacy(country: str) -> tuple:
    """(status, note) for a destination country under OPDo annex 1.

    status: "switzerland" (not abroad), "adequate", "conditional" (see note) or "not_listed"
    (a safeguard of LPD art. 16 al. 2 or a derogation of art. 17 is needed).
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
    return "not_listed", "Not in OPDo annex 1: a safeguard (LPD art. 16 al. 2) or a derogation " \
                         "(art. 17) is needed."


ADEQUACY_LABELS = {"switzerland": "Switzerland", "adequate": "Adequate",
                   "conditional": "Adequate under conditions", "not_listed": "Not adequate"}


def example_activity(legal_form: str) -> dict:
    """A fictional example fiche (CNIL tab 4), to adapt and not to copy as it is."""
    if is_nonprofit(legal_form):
        return {
            "name": "Gestion des membres (exemple)",
            "purpose": "Gérer les adhésions, les cotisations et la communication avec les membres",
            "sub_purposes": ["Encaisser les cotisations", "Convoquer l'assemblée générale",
                             "Envoyer les informations de l'association"],
            "data_subjects": ["members", "committee"],
            "data_categories": [
                {"category": "identity", "description": "Nom, prénom, adresse, e-mail, téléphone",
                 "retention": "Durée de l'adhésion, puis 2 ans"},
                {"category": "financial", "description": "Cotisations payées",
                 "retention": "10 ans (pièces comptables)"}],
            "recipients": [
                {"type": "internal", "detail": "Comité"},
                {"type": "processors", "detail": "Fournisseur du logiciel de gestion des membres (Suisse)"}],
            "security": ["access_control", "backup"],
            "security_note": "Accès limité au comité, mots de passe individuels, sauvegarde mensuelle",
            "status": "draft",
        }
    return {
        "name": "Gestion des clients (exemple)",
        "purpose": "Gérer les commandes, la facturation et le service après-vente",
        "sub_purposes": ["Traiter les commandes", "Facturer", "Répondre aux demandes du support"],
        "data_subjects": ["customers"],
        "data_categories": [
            {"category": "identity", "description": "Nom, adresse, e-mail, téléphone",
             "retention": "Durée de la relation commerciale, puis 2 ans"},
            {"category": "financial", "description": "Factures et paiements",
             "retention": "10 ans (pièces comptables)"}],
        "recipients": [
            {"type": "internal", "detail": "Service commercial"},
            {"type": "processors", "detail": "Fiduciaire; hébergeur du logiciel de gestion"}],
        "security": ["access_control", "backup", "encryption"],
        "security_note": "Accès par rôle, chiffrement des sauvegardes",
        "status": "draft",
    }
