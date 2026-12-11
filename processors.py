"""Data processors and disclosures abroad: choice lists and the rules that suggest what to do.

Pure logic, no Streamlit and no database: the page (modules/processors.py) and the storage
layer (storage.py) use it. The rules only suggest; a person decides and confirms.

Legal basis (checked on the LPD text SR 235.1, the OPDo SR 235.11 and the Federal Council
message FF 2017 6565, 6652, on 11 December 2026):
- FADP art. 9: a data processor needs a contract or a law (para. 1), only does what the data
  controller could do itself (para. 1 let. a), no secrecy duty forbids it (para. 1 let. b),
  the data controller makes sure the processor can keep the data secure (para. 2), and the
  processor uses another processor only with prior authorisation (para. 3; OPDo art. 7:
  specific or general authorisation, the controller may object to changes).
- FADP art. 16 and 17: disclosure abroad (adequate country in OPDo annex 1, safeguards of
  art. 16 para. 2, derogations of art. 17). FADP art. 19 para. 4: tell people the country.
- Message FF 2017 6652: storing data "in the cloud" is in principle processing by a data
  processor; if the data goes abroad for this, the rules on disclosure abroad apply as well.
- FDPIC guide "La nouvelle loi fédérale sur la protection des données : le point de vue du
  PFPDT" (version 9.10.2022), p. 5: recording on foreign systems (cloud) is a disclosure abroad.
- FDPIC position on Microsoft 365 for SUVA (13 June 2022, reported by swissprivacy.law/165):
  the risk of access by foreign authorities (US CLOUD Act) is enough to apply the rules on
  disclosure abroad, even with data stored in Switzerland. Commentators disagree, so the tool
  flags this case as "to check" and decides nothing.
- GDPR art. 28 (processor contract) and art. 44 ff. (transfers), where the GDPR applies.
"""
import registre_check as rc

SWITZERLAND = "Switzerland"

SERVICE_TYPES = {
    "cloud_storage": "Cloud storage and file sharing",
    "hosting": "Hosting of a website or an application",
    "email": "E-mail and office software",
    "newsletter": "Newsletter and mailing",
    "accounting": "Accounting, payroll or fiduciary",
    "members": "Member, donor or client management software",
    "it_support": "IT support and maintenance",
    "payment": "Online payment and donations",
    "forms": "Online forms and surveys",
    "archiving": "Archiving or destruction of documents",
    "other": "Other (describe)",
}

CONTRACT_STATUS = {
    "signed": "Signed data processing agreement",
    "online_terms": "Provider's standard terms accepted online (DPA in the terms)",
    "in_progress": "Being prepared",
    "missing": "No contract yet",
}

SUB_PROCESSORS = {
    "general": "General authorisation, the provider tells us of changes (OPDo art. 7 para. 2)",
    "specific": "Each sub-processor authorised one by one (OPDo art. 7 para. 1)",
    "none": "The provider uses no sub-processors",
    "unknown": "Not known yet",
}

ANSWERS = {rc.YES: "Yes", rc.NO: "No", rc.UNSURE: "Not sure"}

# Countries offered in the lists: Switzerland, the OPDo annex 1 countries and frequent hosting
# or support countries that are not in annex 1. Any other country can be typed in.
OTHER_COUNTRIES = [
    "Australia", "Brazil", "China", "Hong Kong", "India", "Indonesia", "Japan", "Mexico",
    "Morocco", "Philippines", "Russia", "Serbia", "Singapore", "South Africa", "South Korea",
    "Taiwan", "Tunisia", "Turkey", "Ukraine", "United Arab Emirates", "Vietnam",
]
COUNTRIES = [SWITZERLAND] + sorted(set(rc.ADEQUATE_COUNTRIES_EN) | set(OTHER_COUNTRIES))

# Levels of a finding, most urgent first.
ACTION, CHECK, INFO = "action", "check", "info"
LEVEL_ORDER = {ACTION: 0, CHECK: 1, INFO: 2}

# Where the data goes, for one data processor.
NOT_ABROAD, ABROAD, POSSIBLY_ABROAD = "not_abroad", "abroad", "possibly_abroad"
UNKNOWN = "unknown"
ABROAD_LABELS = {NOT_ABROAD: "Switzerland only", ABROAD: "Disclosed abroad",
                 POSSIBLY_ABROAD: "Possibly abroad (foreign provider)",
                 UNKNOWN: "Not known yet"}

INTRO = """\
A **data processor** is an outside company or person that handles personal data **for you and on \
your instructions**: cloud storage, e-mail, accounting, a newsletter service, IT support. \
You stay the **data controller**: you decide why and how the data is used, and you remain \
responsible for it (FADP art. 9).

Not every supplier is a data processor. A bank, an insurer or an auditor decides for itself how \
it uses the data, so it is a data controller of its own. A cleaning company or a translator \
only sees data by chance, so it is neither.

For each data processor the law asks for:
- a **contract** (or a law) that lets it process the data (FADP art. 9 para. 1);
- that it does **only what you could do yourself**, and no **professional secrecy** forbids it \
(para. 1 let. a and b);
- that you **make sure it keeps the data secure** (para. 2);
- that it uses **other data processors** only with your **prior authorisation** (para. 3, OPDo art. 7).
"""

CLOUD_HELP = """\
**Is data stored in the cloud sent abroad?**
- **Servers in Switzerland, Swiss provider, no access from abroad:** not a disclosure abroad. \
Only the data processor rules apply (FADP art. 9).
- **Servers abroad**, or **support staff abroad who can see the data**: this is a disclosure \
abroad. The country must be adequate (OPDo annex 1) or a safeguard is needed (FADP art. 16 \
para. 2), and you must name the country to the people concerned (FADP art. 19 para. 4). \
The FDPIC counts storage on foreign systems (cloud) as a disclosure abroad.
- **Servers in Switzerland, but the provider or its parent company is foreign** (for example \
a US group): to check. In 2022 the FDPIC took the view that the risk of access by foreign \
authorities is enough to apply the rules on disclosure abroad. Some lawyers disagree. Ask the \
provider where the data is, who can access it, and which safeguard it offers.

The Federal Council message says it plainly: storing data in the cloud is in principle \
processing by a data processor; if the data goes abroad for this, the rules on disclosure \
abroad apply as well (FF 2017 6652).
"""


def is_switzerland(country: str) -> bool:
    return rc.adequacy(country)[0] == "switzerland"


def foreign_countries(processor: dict) -> list:
    """Countries outside Switzerland where the data is stored or can be accessed from."""
    countries = [processor.get("hosting_country") or ""] + list(processor.get("access_countries")
                                                               or [])
    seen, result = set(), []
    for country in countries:
        country = (country or "").strip()
        if country and not is_switzerland(country) and country.casefold() not in seen:
            seen.add(country.casefold())
            result.append(country)
    return result


def abroad_status(processor: dict) -> str:
    """Disclosed abroad, possibly abroad (Swiss servers, foreign provider), Switzerland only,
    or unknown (no storage country entered yet)."""
    if foreign_countries(processor):
        return ABROAD
    if not (processor.get("hosting_country") or "").strip():
        return UNKNOWN
    provider = (processor.get("provider_country") or "").strip()
    if provider and not is_switzerland(provider):
        return POSSIBLY_ABROAD
    return NOT_ABROAD


def country_status(country: str, safeguard: str) -> tuple:
    """(level, sentence) for one foreign country and the safeguard recorded for the processor."""
    status, note = rc.adequacy(country)
    if status == "adequate":
        return INFO, f"{country}: adequate protection (OPDo annex 1), no safeguard needed."
    if status == "conditional":
        return CHECK, (f"{country}: adequate only under a condition. {note} Otherwise a "
                       "safeguard is needed (FADP art. 16 para. 2).")
    if safeguard and safeguard != "adequacy":
        return INFO, f"{country}: not in OPDo annex 1, covered by: {rc.SAFEGUARDS[safeguard]}."
    return ACTION, (f"{country}: not in OPDo annex 1. Record the safeguard, for example the "
                    "standard contractual clauses recognised by the FDPIC (FADP art. 16 para. 2 "
                    "let. d), or a derogation (art. 17).")


def assess(processor: dict, gdpr_applies: str = rc.UNSURE) -> list:
    """What still needs doing for one data processor: list of (level, sentence, reference),
    most urgent first. Suggestions only: a person decides."""
    findings = []
    contract = processor.get("contract_status") or "missing"
    if contract in ("missing", "in_progress"):
        findings.append((ACTION, "No data processing agreement yet: the law asks for a contract "
                                 "(or a law) before the data processor handles the data.",
                         "FADP art. 9 para. 1" + (", GDPR art. 28 para. 3"
                                                 if gdpr_applies == rc.YES else "")))
    elif contract == "online_terms":
        findings.append((INFO, "Keep a copy (PDF) of the provider's data processing terms as "
                               "accepted, with the date.", "FADP art. 9 para. 1"))
    if processor.get("security_checked") != rc.YES:
        findings.append((CHECK, "Check that the data processor can keep the data secure (security "
                                "page, certification such as ISO 27001, location of backups).",
                         "FADP art. 9 para. 2"))
    if (processor.get("sub_processors") or "unknown") == "unknown":
        findings.append((CHECK, "Find out whether the provider uses other data processors "
                                "(sub-processors) and how you authorise them.",
                         "FADP art. 9 para. 3, OPDo art. 7"))
    if processor.get("secrecy") == rc.YES:
        level = ACTION if abroad_status(processor) in (ABROAD, POSSIBLY_ABROAD) else CHECK
        findings.append((level, "The data is under a professional secrecy duty (for example "
                                "health or social work): make sure the secrecy allows this "
                                "service; a provider abroad is risky. Encryption with keys kept "
                                "only in Switzerland can help.", "FADP art. 9 para. 1 let. b"))
    status = abroad_status(processor)
    safeguard = processor.get("safeguard") or ""
    if status == ABROAD:
        for country in foreign_countries(processor):
            level, sentence = country_status(country, safeguard)
            findings.append((level, sentence, "FADP art. 16 and 17, OPDo art. 8 and annex 1"))
        findings.append((INFO, "Name these countries in your privacy notice.",
                         "FADP art. 19 para. 4"))
    elif status == UNKNOWN:
        findings.append((CHECK, "Enter the country where the data is stored, and any country "
                                "from which it can be accessed.", "FADP art. 16 and 19 para. 4"))
    elif status == POSSIBLY_ABROAD:
        findings.append((CHECK, "Servers in Switzerland but a foreign provider: ask who can "
                                "access the data from abroad (support, parent company, "
                                "authorities). The FDPIC may see this as a disclosure abroad.",
                         "FADP art. 16, FDPIC 2022"))
    if not processor.get("activity_ids"):
        findings.append((INFO, "Link the RoPA activities that use this data processor.",
                         "FADP art. 12 para. 2 let. d"))
    return sorted(findings, key=lambda finding: LEVEL_ORDER[finding[0]])


def summary(findings: list) -> str:
    """Short status for the list: the most urgent level found."""
    levels = {level for level, _, _ in findings}
    if ACTION in levels:
        return ACTION
    if CHECK in levels:
        return CHECK
    return "ok"


SUMMARY_LABELS = {ACTION: "Action needed", CHECK: "To check", "ok": "In order"}


def ropa_suggestions(activities: list, processors: list) -> list:
    """Data processors named in the RoPA (recipients of type data processor, and transfers)
    that are not yet in the processor list. Each suggestion: name, country, safeguard,
    activity ids. Matching is by name, case ignored."""
    known = {(p.get("name") or "").strip().casefold() for p in processors}
    found = {}
    for activity in activities:
        candidates = [(row.get("detail", ""), "", "") for row in activity.get("recipients", [])
                      if row.get("type") == "processors"]
        candidates += [(row.get("recipient", ""), row.get("country", ""),
                        row.get("safeguard", "")) for row in activity.get("transfers", [])]
        for name, country, safeguard in candidates:
            name = (name or "").strip()
            if not name or name.casefold() in known:
                continue
            entry = found.setdefault(name.casefold(), {"name": name, "country": "",
                                                       "safeguard": "", "activity_ids": []})
            entry["country"] = entry["country"] or country
            entry["safeguard"] = entry["safeguard"] or safeguard
            if activity["id"] not in entry["activity_ids"]:
                entry["activity_ids"].append(activity["id"])
    return list(found.values())


def disclosures_abroad(processors: list, activities: list) -> list:
    """One row per foreign country, from the processor list and from the RoPA transfers."""
    rows = []
    for processor in processors:
        for country in foreign_countries(processor):
            level, sentence = country_status(country, processor.get("safeguard") or "")
            rows.append({"source": f"Data processor {processor['ref']}",
                         "recipient": processor["name"], "country": country,
                         "safeguard": processor.get("safeguard") or "", "level": level,
                         "note": sentence})
    for activity in activities:
        for transfer in activity.get("transfers", []):
            country = (transfer.get("country") or "").strip()
            if not country or is_switzerland(country):
                continue
            level, sentence = country_status(country, transfer.get("safeguard") or "")
            rows.append({"source": f"RoPA {activity['ref']}",
                         "recipient": transfer.get("recipient", ""), "country": country,
                         "safeguard": transfer.get("safeguard") or "", "level": level,
                         "note": sentence})
    return rows


def linked_to_activity(processors: list, activity: dict) -> tuple:
    """For one RoPA activity: (data processors linked to it, names given as data processor
    recipients in the activity that are not in the processor list yet)."""
    linked = [p for p in processors if activity["id"] in (p.get("activity_ids") or [])]
    known = {(p.get("name") or "").strip().casefold() for p in processors}
    missing = []
    for row in activity.get("recipients", []):
        name = (row.get("detail") or "").strip()
        if (row.get("type") == "processors" and name and name.casefold() not in known
                and name.casefold() not in {m.casefold() for m in missing}):
            missing.append(name)
    return linked, missing
