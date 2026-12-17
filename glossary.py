"""Fixed English-French glossary of Castrum DPO.

Approved by Koc on 17 December 2026 (French UI design, with his changes). Every French text in
the tool (screen catalogue and legal templates) uses these terms; test_i18n.py checks that a
text using an English term has its French term in the translation. Change a term here first,
then in the translations.
"""
import re

# (English term as written in screen texts, French term, note). The check matches whole words;
# a term starting with a capital (an abbreviation or a tab name) must match its case.
TERMS = [
    ("FADP", "LPD", "Federal Act on Data Protection, SR 235.1. Never \"nLPD\"."),
    ("GDPR", "RGPD", "EU General Data Protection Regulation"),
    ("FDPIC", "PFPDT", "Federal Data Protection and Information Commissioner"),
    ("data controller", "responsable du traitement", ""),
    ("data processor", "sous-traitant", ""),
    ("data subject", "personne concernée", ""),
    ("sensitive personal data", "données personnelles sensibles", "FADP art. 5 let. c"),
    ("personal data", "données personnelles", ""),
    ("RoPA", "registre", "Tab name: Registre"),
    ("Processors and transfers", "Sous-traitants et communication à l'étranger",
     "Tab name only; the FADP speaks of disclosure abroad (art. 16)"),
    ("disclosure abroad", "communication à l'étranger", "FADP art. 16 and 17"),
    ("privacy notice", "politique de confidentialité", "Koc's choice"),
    ("cookie notice", "politique en matière de cookies", ""),
    ("Requests", "Droit d'accès", "Tab name only, Koc's choice; not checked in sentences"),
    ("Document library", "Bibliothèque de documents", "Page name"),
    ("data breach", "violation de la sécurité des données", "FADP art. 24"),
    ("DPIA", "AIPD", "analyse d'impact relative à la protection des données"),
    ("consent form", "formulaire de consentement", ""),
    ("data protection adviser", "conseiller à la protection des données", "FADP art. 10"),
    ("Ask your DPO", "Demander à votre DPO", ""),
    ("compliance report", "rapport de conformité", ""),
    ("technical and organisational measures", "mesures techniques et organisationnelles", ""),
]

# Words never written anywhere in the tool.
FORBIDDEN = ["nLPD"]


NOT_CHECKED = {"Requests", "Processors and transfers"}  # tab names: checked on the menu


def _pattern(term: str):
    flags = 0 if term[:1].isupper() else re.IGNORECASE
    return re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", flags)


def missing_terms(english: str, french: str) -> list:
    """French terms of the glossary that a translation should use but does not."""
    french_low = (french or "").lower()
    missing = []
    for en, fr, _note in TERMS:
        if en in NOT_CHECKED or not _pattern(en).search(english or ""):
            continue
        if fr.lower() not in french_low:
            missing.append(fr)
    return missing
