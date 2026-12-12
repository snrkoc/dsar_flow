"""Castrum DPO, data protection impact assessment (DPIA): fixed catalogue (no AI, no Streamlit).

Questions, risks, scales and texts used by the DPIA rules in dpia.py.

Sources (checked 12 December 2026):
- FADP art. 22 and 23 (Fedlex, RS 235.1, state 7 July 2025); OPDo art. 14 (Fedlex, RS 235.11,
  state 1 December 2025).
- GDPR art. 35 and 36 (OJ L 119 of 4.5.2016).
- FDPIC fact sheet "Analyse d'impact relative à la protection des données personnelles"
  (August 2023): annex 1 (three-step check, the ten notable risk factors) and annex 2 (possible
  structure in eight sections).
The plain-language wording, the risk list and the risk scale are our own drafting.
"""
from dataclasses import dataclass

VERSION = "dpia-2026-12-12"

YES, NO, UNSURE = "yes", "no", "unsure"
ANSWERS = {YES: "Yes", NO: "No", UNSURE: "Don't know"}

FACT_SHEET = "FDPIC fact sheet on the DPIA (August 2023), annex 1"


@dataclass(frozen=True)
class Question:
    key: str
    text: str
    help: str
    ref: str
    gdpr_only: bool = False


# Step 1: absolute factors. Any yes: a DPIA is required.
ABSOLUTE = [
    Question("sens_large", "Do you process sensitive data about many people?",
             "Sensitive data: health, religious, political or union views, social assistance, "
             "criminal matters, biometric or genetic data, ethnic origin, intimate life. \"Many\" "
             "depends on the case: think of hundreds of people or a whole group such as all "
             "beneficiaries of a service.",
             "FADP art. 22 para. 2 let. a"),
    Question("public_monitoring", "Do you systematically watch large parts of a public place?",
             "For example cameras filming a street, a square or a public entrance, or tracking "
             "people's movements in a public area.",
             "FADP art. 22 para. 2 let. b"),
    Question("gdpr_evaluation", "Do you evaluate people automatically in a way that leads to "
             "decisions with legal or similarly important effects for them?",
             "For example automatic scoring that decides who gets a service, a loan or a job "
             "interview.",
             "GDPR art. 35 para. 3 let. a", gdpr_only=True),
]

# Step 2: notable factors (FDPIC fact sheet, annex 1, step 2). Any yes: do a DPIA in case of doubt.
NOTABLE = [
    Question("profiling", "Do you do high-risk profiling?",
             "Combining data from several sources to assess essential aspects of a person "
             "(work, money, health, behaviour, movements).", "FADP art. 5 let. g"),
    Question("automated_decision", "Does a computer take decisions about people on its own?",
             "A decision taken only by software, with legal or important effects for the "
             "person, without a human checking it.", "FADP art. 21"),
    Question("new_technology", "Do you use a new technology, including artificial "
             "intelligence?",
             "Something new for your organisation or new on the market: AI tools, facial "
             "recognition, connected objects, new tracking tools.", "FADP art. 22 para. 2"),
    Question("secret_collection", "Do you collect data without the people knowing?",
             "For example hidden cameras, reading data from devices without telling people, "
             "collecting data from third parties without informing.", FACT_SHEET),
    Question("large_volume", "Does it concern many people or a large amount of data?",
             "For example all members of a large association, or many records per person.",
             FACT_SHEET),
    Question("long_or_wide", "Does it last a long time or cover a wide area?",
             "For example data kept for many years, or a processing across several cantons or "
             "countries.", FACT_SHEET),
    Question("matching", "Do you combine or compare different databases?",
             "For example matching your member list with a donor list or with data bought from "
             "another organisation.", FACT_SHEET),
    Question("third_parties", "Do you give the data to third parties?",
             "Other organisations that use the data for their own purposes, such as partners, "
             "authorities or sponsors (not your service providers working on your behalf).",
             FACT_SHEET),
    Question("monitoring", "Do you watch or monitor the people concerned?",
             "For example checking staff e-mail, recording working times, tracking the use of "
             "devices or the location of vehicles.", FACT_SHEET),
    Question("exclusion", "Could the processing stop people from using a right, a service or a "
             "contract?",
             "For example a blacklist, a decision on who gets aid, or a check before admission.",
             FACT_SHEET),
]

# Step 3: overall view.
OVERALL = Question(
    "overall", "Considering everything, could this processing seriously harm the people "
    "concerned?",
    "Think of their privacy, reputation, money, job, health or freedom. Take into account who "
    "they are (children, people in need, staff who depend on you) and what could go wrong.",
    "FADP art. 22 para. 1")

# Exemptions for private controllers, asked only when a DPIA is required.
EXEMPTIONS = [
    Question("legal_obligation", "Does a law oblige you to carry out this processing?",
             "Only a legal duty to do this processing, not a simple permission.",
             "FADP art. 22 para. 4"),
    Question("certified", "Do you use a certified system or follow a code of conduct that is "
             "based on a DPIA and was submitted to the FDPIC?",
             "Rare for associations and small companies.",
             "FADP art. 22 para. 5 let. a to c"),
]

ALL_QUESTIONS = {q.key: q for q in ABSOLUTE + NOTABLE + [OVERALL] + EXEMPTIONS}

# --- Risks -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Risk:
    key: str
    title: str
    example: str
    measures: tuple  # Security measure keys that usually reduce it


RISKS = [
    Risk("unauthorised_access", "Someone without permission sees the data",
         "A volunteer opens files they do not need; an account is hacked.",
         ("A1", "A2", "A4", "A6", "B3")),
    Risk("misuse", "The data is used for another purpose",
         "Attendance data used to check on staff; member data used for marketing.",
         ("A2", "G1", "G3", "G6")),
    Risk("loss", "The data is lost or deleted by mistake",
         "A laptop is stolen; a file is overwritten; a provider closes.",
         ("D1", "D2", "D3", "B3")),
    Risk("wrong_data", "Wrong or old data leads to a wrong decision",
         "Aid refused because of an outdated file.", ("F1", "G3")),
    Risk("disclosure", "Data is shared more than needed",
         "A whole list is sent to a partner; an e-mail goes to the wrong person.",
         ("E1", "E2", "E3", "G1")),
    Risk("foreign_access", "A foreign authority or provider accesses data stored abroad",
         "Cloud provider in a country without adequate protection.", ("G5",)),
    Risk("rights_blocked", "People cannot use their rights",
         "They do not know the data exists or cannot get a copy or a correction.", ("G3",)),
    Risk("discrimination", "Profiling or automatic decisions treat people unfairly",
         "A score excludes people from a service without a human check.", ("G6",)),
    Risk("surveillance", "People feel watched or lose their freedom",
         "Cameras or tracking change how staff or visitors behave.", ("G6", "G3")),
    Risk("reidentification", "Anonymous data can be linked back to people",
         "Statistics on a small group reveal who is who.", ("G6",)),
    Risk("over_retention", "Data is kept longer than needed",
         "Old beneficiary files are never deleted.", ("B5", "G3")),
    Risk("provider_failure", "A service provider does not protect the data",
         "The provider has a breach or uses sub-providers without telling you.", ("G5",)),
]
RISK_BY_KEY = {r.key: r for r in RISKS}

# 4 x 4 scale (decision D2, 12 December 2026)
LIKELIHOOD = {1: "Unlikely", 2: "Possible", 3: "Likely", 4: "Almost certain"}
SEVERITY = {1: "Minor", 2: "Limited", 3: "Serious", 4: "Very serious"}
SEVERITY_HELP = ("Minor: small inconvenience. Limited: annoyance the person can overcome. "
                 "Serious: real harm that is hard to overcome (money, job, health, reputation). "
                 "Very serious: lasting or irreversible harm.")
LOW, MEDIUM, HIGH, VERY_HIGH = "low", "medium", "high", "very_high"
LEVEL_LABELS = {LOW: "Low", MEDIUM: "Medium", HIGH: "High", VERY_HIGH: "Very high"}
LEVEL_ORDER = (LOW, MEDIUM, HIGH, VERY_HIGH)
# MATRIX[severity][likelihood]
MATRIX = {
    1: {1: LOW, 2: LOW, 3: LOW, 4: MEDIUM},
    2: {1: LOW, 2: MEDIUM, 3: MEDIUM, 4: HIGH},
    3: {1: MEDIUM, 2: MEDIUM, 3: HIGH, 4: VERY_HIGH},
    4: {1: MEDIUM, 2: HIGH, 3: VERY_HIGH, 4: VERY_HIGH},
}

# --- Principles checklist (section 3) ---------------------------------------------------------------
PARTLY = "partly"
PRINCIPLE_ANSWERS = {YES: "Yes", PARTLY: "Partly", NO: "No"}
PRINCIPLES = [
    ("lawful", "Is the processing lawful (a legal basis or justification exists)?",
     "FADP art. 6 para. 1 and art. 31"),
    ("good_faith", "Is it done in good faith (no hidden purpose)?", "FADP art. 6 para. 2"),
    ("purpose", "Is the purpose clear and known to the people concerned?",
     "FADP art. 6 para. 3"),
    ("proportional", "Do you use only the data you need? Could you do it with less?",
     "FADP art. 6 para. 2; GDPR art. 35 para. 7 let. b"),
    ("retention", "Is the data deleted or anonymised when no longer needed?",
     "FADP art. 6 para. 4"),
    ("accuracy", "Is the data kept accurate and up to date?", "FADP art. 6 para. 5"),
    ("transparency", "Are people informed (privacy notice)?", "FADP art. 19"),
    ("security", "Is the data protected by appropriate security measures?", "FADP art. 8"),
    ("by_design", "Are privacy-friendly settings the default?", "FADP art. 7"),
]

# --- The eight sections (FDPIC fact sheet, annex 2) -------------------------------------------------
SECTIONS = [
    ("responsible", "1. Who is responsible"),
    ("context", "2. Context"),
    ("processing", "3. The processing"),
    ("risks", "4. Risks before measures"),
    ("measures", "5. Measures"),
    ("residual", "6. Residual risks"),
    ("result", "7. Result"),
    ("consultation", "8. Consultation of the authority"),
]

# Text fields per section: (key, label, required for approval)
FIELDS = {
    "responsible": [("controller", "Data controller", True),
                    ("adviser", "Data protection adviser (DPO)", False),
                    ("internal", "Other internal services involved", False),
                    ("processors", "Data processors", False),
                    ("joint", "Joint controllers", False)],
    "context": [("current", "Current situation", True),
                ("planned", "What is planned (target situation)", True),
                ("why_change", "Why the change", False),
                ("earlier", "Earlier DPIAs of this processing", False)],
    "processing": [("purpose", "Purpose", True),
                   ("basis", "Legal basis or justification", True),
                   ("subjects", "People concerned (and how many)", True),
                   ("data", "Data used (and sensitive data)", True),
                   ("sources", "Where the data comes from", False),
                   ("recipients", "Who receives the data", False),
                   ("countries", "Countries where data is stored or accessed", False),
                   ("retention", "How long the data is kept", True),
                   ("systems", "Systems and tools used, who has access", True)],
    "residual": [("balance", "Balance of interests: why the remaining risk is justified",
                  True)],
}

RESULT_ACCEPTABLE = {"acceptable": "Acceptable", "not_acceptable": "Not acceptable"}

REVIEW_MONTHS = 12
KEEP_YEARS = 2  # OPDo art. 14

FAQ = [
    ("What is a DPIA?",
     "A data protection impact assessment is a written analysis made before a new or changed "
     "processing: what you plan to do, what could go wrong for the people concerned, and what "
     "you do about it. It is required when the processing is likely to lead to a high risk.",
     "FADP art. 22 para. 1 and 3"),
    ("When is a DPIA required?",
     "Always for sensitive data on a large scale and for systematic monitoring of large public "
     "areas. Otherwise it depends on the case: the more notable factors (profiling, new "
     "technology, many people, secret collection...), the more likely. In case of doubt the "
     "FDPIC recommends doing one.",
     "FADP art. 22 para. 2; FDPIC fact sheet (August 2023), annex 1"),
    ("Can one DPIA cover several activities?",
     "Yes, if they are similar and carry similar risks, one common DPIA is enough.",
     "FADP art. 22 para. 1, second sentence; GDPR art. 35 para. 1"),
    ("What if the risk stays high after the measures?",
     "You must consult the FDPIC before you start. The FDPIC answers within two months (three "
     "for complex cases) and charges a fee. A private organisation can instead consult its own "
     "data protection adviser, if it has appointed one under FADP art. 10.",
     "FADP art. 23 para. 1, 2 and 4"),
    ("How long do we keep the DPIA?",
     "At least two years after the processing ends.", "OPDo art. 14"),
    ("Does the GDPR change anything?",
     "If the GDPR applies to you, the EU authority's own list of processing that needs a DPIA "
     "also counts, the necessity and proportionality must be assessed, and a high residual "
     "risk means consulting the EU authority (answer within 8 weeks, +6 weeks).",
     "GDPR art. 35 para. 4 and 7, art. 36 para. 1 and 2"),
]
