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
import i18n
from i18n import N_

SWITZERLAND = N_("Switzerland")

SERVICE_TYPES = {
    "cloud_storage": N_("Cloud storage and file sharing"),
    "hosting": N_("Hosting of a website or an application"),
    "email": N_("E-mail and office software"),
    "newsletter": N_("Newsletter and mailing"),
    "accounting": N_("Accounting, payroll or fiduciary"),
    "members": N_("Member, donor or client management software"),
    "it_support": N_("IT support and maintenance"),
    "payment": N_("Online payment and donations"),
    "forms": N_("Online forms and surveys"),
    "archiving": N_("Archiving or destruction of documents"),
    "other": N_("Other (describe)"),
}

CONTRACT_STATUS = {
    "signed": N_("Signed data processing agreement"),
    "online_terms": N_("Provider's standard terms accepted online (DPA in the terms)"),
    "in_progress": N_("Being prepared"),
    "missing": N_("No contract yet"),
}

SUB_PROCESSORS = {
    "general": N_("General authorisation, the provider tells us of changes (OPDo art. 7 para. 2)"),
    "specific": N_("Each sub-processor authorised one by one (OPDo art. 7 para. 1)"),
    "none": N_("The provider uses no sub-processors"),
    "unknown": N_("Not known yet"),
}

ANSWERS = {rc.YES: N_("Yes"), rc.NO: N_("No"), rc.UNSURE: N_("Not sure")}

# Countries offered in the lists: Switzerland, the OPDo annex 1 countries and frequent hosting
# or support countries that are not in annex 1. Any other country can be typed in.
OTHER_COUNTRIES = [
    N_("Australia"), N_("Brazil"), N_("China"), N_("Hong Kong"), N_("India"), N_("Indonesia"), N_("Japan"), N_("Mexico"),
    N_("Morocco"), N_("Philippines"), N_("Russia"), N_("Serbia"), N_("Singapore"), N_("South Africa"), N_("South Korea"),
    N_("Taiwan"), N_("Tunisia"), N_("Turkey"), N_("Ukraine"), N_("United Arab Emirates"), N_("Vietnam"),
]
COUNTRIES = [SWITZERLAND] + sorted(set(rc.ADEQUATE_COUNTRIES_EN) | set(OTHER_COUNTRIES))

# Levels of a finding, most urgent first.
ACTION, CHECK, INFO = "action", "check", "info"
LEVEL_ORDER = {ACTION: 0, CHECK: 1, INFO: 2}

# Where the data goes, for one data processor.
NOT_ABROAD, ABROAD, POSSIBLY_ABROAD = "not_abroad", "abroad", "possibly_abroad"
UNKNOWN = "unknown"
ABROAD_LABELS = {NOT_ABROAD: N_("Switzerland only"), ABROAD: N_("Disclosed abroad"),
                 POSSIBLY_ABROAD: N_("Possibly abroad (foreign provider)"),
                 UNKNOWN: N_("Not known yet")}

INTRO = N_("""\
A **data processor** is an outside company or person that handles personal data **for you and \
on your instructions**, such as cloud storage, e-mail, accounting or IT support (FADP art. 9). \
:gray[More in the tab Questions and answers: who is or is not a data processor, the cloud and \
disclosure abroad.]
""")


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
        return INFO, i18n.fmt(N_('{country}: adequate protection (OPDo annex 1), no safeguard needed.'), country=country)
    if status == "conditional":
        return CHECK, i18n.fmt(N_('{country}: adequate only under a condition. {note} Otherwise a safeguard is needed (FADP art. 16 para. 2).'), country=country, note=note)
    if safeguard and safeguard != "adequacy":
        return INFO, i18n.fmt(N_('{country}: not in OPDo annex 1, covered by: {value}.'), country=country, value=rc.SAFEGUARDS[safeguard])
    return ACTION, i18n.fmt(N_('{country}: not in OPDo annex 1. Record the safeguard, for example the standard contractual clauses recognised by the FDPIC (FADP art. 16 para. 2 let. d), or a derogation (art. 17).'), country=country)


def assess(processor: dict, gdpr_applies: str = rc.UNSURE) -> list:
    """What still needs doing for one data processor: list of (level, sentence, reference),
    most urgent first. Suggestions only: a person decides."""
    findings = []
    contract = processor.get("contract_status") or "missing"
    if contract in ("missing", "in_progress"):
        findings.append((ACTION, N_("No data processing agreement yet: the law asks for a contract "
                                 "(or a law) before the data processor handles the data."),
                         N_("FADP art. 9 para. 1, GDPR art. 28 para. 3")
                         if gdpr_applies == rc.YES else N_("FADP art. 9 para. 1")))
    elif contract == "online_terms":
        findings.append((INFO, N_("Keep a copy (PDF) of the provider's data processing terms as "
                               "accepted, with the date."), N_("FADP art. 9 para. 1")))
    if processor.get("security_checked") != rc.YES:
        findings.append((CHECK, N_("Check that the data processor can keep the data secure (security "
                                "page, certification such as ISO 27001, location of backups)."),
                         N_("FADP art. 9 para. 2")))
    if (processor.get("sub_processors") or "unknown") == "unknown":
        findings.append((CHECK, N_("Find out whether the provider uses other data processors "
                                "(sub-processors) and how you authorise them."),
                         N_("FADP art. 9 para. 3, OPDo art. 7")))
    if processor.get("secrecy") == rc.YES:
        level = ACTION if abroad_status(processor) in (ABROAD, POSSIBLY_ABROAD) else CHECK
        findings.append((level, N_("The data is under a professional secrecy duty (for example "
                                "health or social work): make sure the secrecy allows this "
                                "service; a provider abroad is risky. Encryption with keys kept "
                                "only in Switzerland can help."), N_("FADP art. 9 para. 1 let. b")))
    status = abroad_status(processor)
    safeguard = processor.get("safeguard") or ""
    if status == ABROAD:
        for country in foreign_countries(processor):
            level, sentence = country_status(country, safeguard)
            findings.append((level, sentence, N_("FADP art. 16 and 17, OPDo art. 8 and annex 1")))
        findings.append((INFO, N_("Name these countries in your privacy notice."),
                         N_("FADP art. 19 para. 4")))
    elif status == UNKNOWN:
        findings.append((CHECK, N_("Enter the country where the data is stored, and any country "
                                "from which it can be accessed."), N_("FADP art. 16 and 19 para. 4")))
    elif status == POSSIBLY_ABROAD:
        findings.append((CHECK, N_("Servers in Switzerland but a foreign provider: ask who can "
                                "access the data from abroad (support, parent company, "
                                "authorities). The FDPIC may see this as a disclosure abroad."),
                         N_("FADP art. 16, FDPIC 2022")))
    if not processor.get("activity_ids"):
        findings.append((INFO, N_("Link the RoPA activities that use this data processor."),
                         N_("FADP art. 12 para. 2 let. d")))
    return sorted(findings, key=lambda finding: LEVEL_ORDER[finding[0]])


def summary(findings: list) -> str:
    """Short status for the list: the most urgent level found."""
    levels = {level for level, _, _ in findings}
    if ACTION in levels:
        return ACTION
    if CHECK in levels:
        return CHECK
    return "ok"


SUMMARY_LABELS = {ACTION: N_("Action needed"), CHECK: N_("To check"), "ok": N_("In order")}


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
            rows.append({"source": i18n.fmt(N_('Data processor {ref}'), ref=processor['ref']),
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


# Questions and answers for association staff. Examples come from the course material
# (UNIL Master DCS, Compliance module 5.3 and the CNIL guide for processors; module 9-10 notes)
# and from the texts checked on 11 December 2026: FADP art. 5 let. j and k, 9, 16, 17, 19,
# 24 para. 3, 61; OPDo art. 7; Federal Council message FF 2017 6652; FDPIC guide 2022 p. 5.
FAQ = [
    (N_("Who is a data processor?"),
     N_("Someone outside your organisation who handles personal data **for you and on your "
     "instructions**, as a service. You decide why the data is used and how: you are the data "
     "controller. Typical examples: an IT company that hosts or analyses your data, a cloud "
     "storage service, a newsletter tool, a company that anonymises or destroys your files."),
     N_("FADP art. 5 let. j and k")),
    (N_("Who is not a data processor?"),
     N_("- **Providers that decide for themselves** how they use the data are data controllers of "
     "their own: a bank making a payment for you, a lawyer, an insurer, a social network.\n"
     "- **Providers whose service is not data processing** are neither: a translator who sees "
     "names in a document, a cleaning company that could see papers on a desk.\n"
     "- **Your own staff, volunteers and branches** are not data processors: they belong to the "
     "same organisation."),
     N_("Course notes module 9; FF 2017 6652")),
    (N_("Can the same provider be both?"),
     N_("Yes, it depends on the task. A fiduciary that keeps your accounts and does secretarial "
     "work is your data processor; an auditor that checks your accounts as the law requires is a "
     "data controller. A call centre that answers for your brand on your instructions is a data "
     "processor; one that answers under its own name for several brands is a data controller. "
     "A provider that also uses your data for its own purposes (its own client management or "
     "accounting) is a data controller for that part."),
     N_("Course notes module 9; module 5.3")),
    (N_("We only bought software. Is the seller a data processor?"),
     N_("Only if it actually handles your data, for example because it hosts the software or has "
     "access for support. A publisher that only sells a programme you run on your own computers "
     "is not. Short access for maintenance is enough to make it a data processor. The roles "
     "follow the facts: you cannot simply agree to call a provider something else."),
     N_("Module 5.3 (CNIL guide for processors)")),
    (N_("Is storing data in the cloud a disclosure abroad?"),
     N_("- **Servers in Switzerland, Swiss provider, no access from abroad:** no. It is the use of "
     "a data processor (FADP art. 9).\n"
     "- **Servers abroad, or staff abroad who can see the data** (support, maintenance): yes. "
     "The country must offer adequate protection (OPDo annex 1) or you need a safeguard (FADP "
     "art. 16 para. 2), and you name the country in your privacy notice (art. 19 para. 4). "
     "The FDPIC counts storage on foreign systems (cloud) as a disclosure abroad.\n"
     "- **Servers in Switzerland, but a foreign provider or parent company** (for example a US "
     "group): to check. The FDPIC took the view in 2022 that the risk of access by foreign "
     "authorities is enough to apply these rules; some lawyers disagree."),
     N_("FF 2017 6652; FDPIC guide 2022, p. 5; FADP art. 16, 19")),
    (N_("Is the United States a safe country?"),
     N_("Only for US companies certified under the Swiss-US Data Privacy Framework: they count as "
     "adequate (OPDo annex 1). Check the provider on the official DPF list. For other US "
     "companies you need a safeguard, usually the EU standard contractual clauses recognised by "
     "the FDPIC with the Swiss amendments."),
     N_("OPDo annex 1; FADP art. 16 para. 2 let. d")),
    (N_("Do we need a written contract?"),
     N_("Swiss law asks for a contract (or a law) but does not fix its form or content. In practice "
     "accept or sign the provider's data processing agreement (DPA) and keep a dated copy. "
     "If the GDPR applies to you, the contract must contain the points of GDPR art. 28 para. 3 "
     "(instructions, confidentiality, security, help with requests, deletion at the end, "
     "audits)."),
     N_("FADP art. 9 para. 1; course notes module 9; GDPR art. 28")),
    (N_("What must we check before choosing a provider?"),
     N_("That it can keep the data secure: ask for its security information (certification such as "
     "ISO 27001, location of data and backups, who has access). Give it clear instructions and "
     "keep an eye on it. You stay responsible for the data."),
     N_("FADP art. 9 para. 2; course notes module 9")),
    (N_("Can our provider use other providers?"),
     N_("Only with your prior authorisation, given case by case or in general. With a general "
     "authorisation, the provider must tell you before it adds or replaces one, and you can "
     "object. Most cloud providers publish a list of their sub-processors."),
     N_("FADP art. 9 para. 3; OPDo art. 7")),
    (N_("What if our provider has a data breach?"),
     N_("It must tell you as soon as possible. You then decide whether to report it to the FDPIC "
     "and inform the people concerned. Write this duty into the contract."),
     N_("FADP art. 24 para. 1 and 3")),
    (N_("We handle data under professional secrecy. Can we use the cloud?"),
     N_("Be careful. The secrecy (for example of a doctor, psychologist or social worker) must not "
     "forbid it, and helpers abroad are hard to hold to Swiss secrecy rules. A Swiss provider, "
     "or encryption with keys kept only by you in Switzerland, reduces the risk."),
     N_("FADP art. 9 para. 1 let. b; course notes module 9")),
    (N_("What happens if we ignore these rules?"),
     N_("Handing data to a data processor without meeting FADP art. 9 para. 1 and 2, or sending "
     "data abroad without a safeguard or exception, can be punished with a fine of up to "
     "CHF 250,000 for the responsible person, on complaint, if done intentionally."),
     N_("FADP art. 61 let. a and b")),
]


ACTS_AS_PROCESSOR = ("processor", "both")

PROCESSOR_DUTIES = N_("""\
**When your organisation is the data processor**
- Handle the data only as the data controller instructs, as agreed in the contract \
(FADP art. 9 para. 1).
- Use other data processors (your cloud, your IT support) for its data only with the data \
controller's prior authorisation; with a general authorisation, tell it before adding or \
replacing one (art. 9 para. 3, OPDo art. 7).
- Keep the data secure (art. 8) and tell the data controller of any data breach as soon as \
possible (art. 24 para. 3).
- Keep your own record: who you are, each data controller, what you do for it, your security \
measures and any disclosure abroad (art. 12 para. 3). Record each service in the RoPA as an \
activity with the role "Data processor" and the data controller's name.
""")


def controllers_served(activities: list, processors: list) -> list:
    """For an organisation acting as data processor: one row per RoPA activity it carries out
    for a data controller (role "processor"), with the countries and the sub-processors used."""
    rows = []
    for activity in activities:
        if activity.get("role") != "processor":
            continue
        subs = [p["name"] for p in processors if activity["id"] in (p.get("activity_ids") or [])]
        countries = sorted({(t.get("country") or "").strip() for t in activity.get("transfers", [])
                            if (t.get("country") or "").strip()})
        rows.append({"controller": activity.get("controller_name") or "", "ref": activity["ref"],
                     "activity": activity["name"], "sub_processors": subs,
                     "countries": countries})
    return sorted(rows, key=lambda row: (row["controller"].casefold(), row["ref"]))
