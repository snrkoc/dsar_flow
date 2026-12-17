"""Data security breaches: choice lists, the risk suggestion and the list of notices that are due.

Pure logic, no Streamlit and no database: the page (modules/incidents.py) and the storage layer
(storage.py) use it. The rules only suggest; a named person confirms the risk level and every
decision. The tool drafts texts from fixed templates and sends nothing itself.

Legal basis (checked on the course copies of the FADP SR 235.1 and the DPO SR 235.11, on the
GDPR text of the Official Journal L 119 of 4 May 2016, on the FDPIC guide on art. 24 FADP and on
EDPB Guidelines 9/2022, on 12 December 2026; recheck the Swiss texts on Fedlex before release):
- FADP art. 5 let. h: definition of a breach of data security.
- FADP art. 24 para. 1: notify the FDPIC as soon as possible when the breach likely leads to a
  high risk; para. 2: minimum content; para. 3: a data processor tells the data controller of
  every breach; para. 4: inform the people when necessary for their protection or when the FDPIC
  asks; para. 5 let. a to c: restrict, defer or not inform; para. 6: a notice is used in criminal
  proceedings against the person who reported only with their consent.
- OPDo art. 15 para. 1 let. a to g: content of the notice; para. 2: missing facts later;
  para. 3: plain language for the people; para. 4: document every breach, keep it at least two
  years from the notice.
- GDPR art. 3 para. 2: GDPR for organisations outside the EU that offer services to or monitor
  people in the EU; art. 33 para. 1: notify the competent authority within 72 hours unless the
  breach is unlikely to result in a risk, with reasons if late; para. 2: processor to
  controller; para. 3 to 5: content, in phases, documentation; art. 34: inform people when the
  risk is high, exceptions para. 3 let. a to c; art. 56 para. 1: lead authority only with a main
  establishment in the EU.
- EDPB Guidelines 9/2022 para. 73: without an EU establishment, a representative does not
  trigger the one-stop-shop; notify every authority of a member state where affected people
  live.
- FDPIC guide on art. 24 FADP: high-risk criteria (sensitive data, harm, vulnerable people,
  data on the darknet), effectively encrypted data, voluntary reports.
Not legal advice.
"""
from datetime import datetime, timedelta

import registre_check as rc
import i18n
from i18n import N_, pgettext

RULE_VERSION = "2026-12-12"

YES, NO, UNSURE = rc.YES, rc.NO, rc.UNSURE
ANSWERS = {YES: N_("Yes"), NO: N_("No"), UNSURE: N_("Not sure")}

# What happened, in plain words (confidentiality, integrity, availability).
EFFECTS = {
    "confidentiality": N_("Seen, copied or sent to people who should not have it"),
    "integrity": N_("Changed or corrupted without permission"),
    "availability": N_("Lost, deleted or unavailable"),
}
CAUSES = {
    "lost_device": N_("Lost or stolen device, file or paper"),
    "wrong_recipient": N_("Sent to the wrong person (e-mail, letter)"),
    "hacking": N_("Hacking, phishing or a stolen password"),
    "ransomware": N_("Ransomware or other malware"),
    "staff_error": N_("Mistake by staff or a volunteer (deleted, published by error)"),
    "processor": N_("Incident at one of our data processors"),
    "misuse": N_("Misuse by someone inside the organisation"),
    "other": N_("Other (describe)"),
}
ROLES = {"controller": N_("Our own data (we are the data controller)"),
         "processor": N_("Data we handle for another organisation (we are its data processor)")}
PERSONAL_DATA = {YES: N_("Yes"), NO: N_("No"), UNSURE: N_("Not known yet")}

NONE, RISK, HIGH = "none", "risk", "high"
RISK_LEVELS = {NONE: N_("No risk"), RISK: N_("Risk"), HIGH: N_("High risk")}

STATUSES = {"open": pgettext("status", "Open"), "closed": N_("Closed")}
FDPIC_TARGET_HOURS = 24  # internal target for "as soon as possible" (decided 12 December 2026)
GDPR_HOURS = 72
RETENTION_YEARS = 2  # OPDo art. 15 para. 4

# Questions for the risk assessment (FDPIC guide, section 1.6). Each is answered yes, no or
# not sure; "not sure" counts as yes for the suggestion.
RISK_QUESTIONS = {
    "identifiable": N_("Can the people be identified easily from the data (names, e-mail, "
                    "photos, numbers that point to a person)?"),
    "harm": N_("Could people suffer harm: fraud, identity theft, financial loss, discrimination, "
            "damage to reputation, pressure or distress?"),
    "vulnerable": N_("Are vulnerable people affected, for example children, patients or people "
                  "who receive social help?"),
    "malicious": N_("Was it done on purpose by someone (theft, hacking, ransomware)?"),
    "exposed": N_("Is the data now in unknown hands, published on the internet or offered on the "
               "darknet?"),
    "contained": N_("Has the data been recovered, or has a trusted recipient confirmed that it was "
                 "deleted without being used?"),
    "already_public": N_("Was all of this data already public anyway?"),
    "self_protect": N_("Can the people do something to protect themselves if they know (change a "
                    "password, block a card, watch out for fake e-mails)?"),
}

# Categories that the FDPIC guide names as usually leading to a high risk, besides sensitive
# data: financial data, identity numbers.
HIGH_RISK_CATEGORIES = {"financial", "avs"}

# Exceptions to informing the people.
EXCEPTIONS = {
    "encrypted": (N_("The data cannot be read by anyone else (for example strong encryption, key "
                  "not stolen)"), N_("GDPR art. 34 para. 3 let. a")),
    "risk_removed": (N_("Measures taken since then mean the high risk will not happen (for "
                     "example all stolen passwords reset before anyone used them)"),
                     N_("GDPR art. 34 para. 3 let. b")),
    "disproportionate": (N_("Telling each person is impossible or would take disproportionate "
                         "effort: a public announcement is made instead"),
                         N_("FADP art. 24 para. 5 let. b and c; GDPR art. 34 para. 3 let. c")),
    "third_party": (N_("Overriding interests of a third party or a legal duty of secrecy forbid "
                    "it"), N_("FADP art. 24 para. 5 let. a")),
}

# EU and EEA countries (the GDPR applies in the EEA too), with the authority to notify.
# Neighbours of Switzerland come with the authority's name; the others say "national authority"
# until the list is completed and checked.
EU_EEA = [
    N_("Austria"), N_("Belgium"), N_("Bulgaria"), N_("Croatia"), N_("Cyprus"), N_("Czechia"), N_("Denmark"), N_("Estonia"),
    N_("Finland"), N_("France"), N_("Germany"), N_("Greece"), N_("Hungary"), N_("Iceland"), N_("Ireland"), N_("Italy"), N_("Latvia"),
    N_("Liechtenstein"), N_("Lithuania"), N_("Luxembourg"), N_("Malta"), N_("Netherlands"), N_("Norway"), N_("Poland"),
    N_("Portugal"), N_("Romania"), N_("Slovakia"), N_("Slovenia"), N_("Spain"), N_("Sweden"),
]
AUTHORITIES = {
    "France": "CNIL (Commission nationale de l'informatique et des libertés)",
    "Germany": N_("Data protection authority of the federal state (Land) concerned: check which one"),
    "Italy": "Garante per la protezione dei dati personali",
    "Austria": "Österreichische Datenschutzbehörde",
    "Liechtenstein": "Datenschutzstelle Liechtenstein",
}
SWITZERLAND = N_("Switzerland")
COUNTRIES = [SWITZERLAND] + EU_EEA + [N_("United Kingdom"), N_("United States"), N_("Other country")]

# Duty kinds, in the order they are shown.
DOCUMENT, FDPIC, FDPIC_VOLUNTARY, EU, PEOPLE, CONTROLLER, FOREIGN, OTHER = (
    "document", "fdpic", "fdpic_voluntary", "eu", "people", "controller", "foreign", "other")
REQUIRED, OPTIONAL, CHECK, NOT_NEEDED = "required", "optional", "check", "not_needed"
REQUIREMENT_LABELS = {REQUIRED: N_("Required"), OPTIONAL: N_("Optional"), CHECK: N_("To check"),
                      NOT_NEEDED: N_("Not needed")}
CHANNELS = {"portal": N_("Authority's online portal"), "email": N_("E-mail"), "letter": N_("Letter"),
            "phone": N_("Phone"), "public": N_("Public announcement (website, media)"),
            "in_app": N_("Message in an app or member area"), "other": N_("Other")}

# Kinds of incident in the staff report form: (label, cause, effects) for the incident made
# from it.
REPORT_KINDS = {
    "lost_device": (N_("A device, file or paper was lost or stolen"), "lost_device",
                    ["confidentiality", "availability"]),
    "wrong_recipient": (N_("Something was sent to the wrong person"), "wrong_recipient",
                        ["confidentiality"]),
    "hacking": (N_("An account was hacked, or a suspicious e-mail or link was opened"), "hacking",
                ["confidentiality"]),
    "ransomware": (N_("Files are locked or a ransom message appeared"), "ransomware",
                   ["availability"]),
    "deleted": (N_("Data was deleted, changed or cannot be reached"), "staff_error",
                ["integrity", "availability"]),
    "other": (N_("Something else"), "other", []),
}
REPORT_STATUSES = {"new": N_("New"), "incident": N_("Incident created"), "merged": N_("Added to an incident"),
                   "not_breach": N_("Not a personal data breach")}
REPORT_WARNING = N_("Do not wait until you are sure: report now. Do not delete anything, and do "
                  "not try to investigate on your own. The data protection contact will "
                  "follow up.")

INTRO = N_("""\
A **data security breach** is any incident where personal data is lost, deleted, changed, \
seen by the wrong people or made unavailable, by accident or on purpose (FADP art. 5 let. h). \
Record every incident here, even small ones: the law asks you to document all of them \
(OPDo art. 15 para. 4). The tool shows who must be told and by when; a person decides and \
sends.
""")


def copy_from_ropa(incident: dict, activities: list) -> dict:
    """Data, sensitive data and people of the linked RoPA activities, added to what the
    incident already lists, with the descriptions of any "Other" item."""
    rows = [row for a in activities for row in a.get("data_categories") or []]
    categories = {row["category"] for row in rows if row.get("category") in rc.DATA_CATEGORIES}
    others = [row.get("description", "") for row in rows if row.get("category") == "other"]
    subjects = {s for a in activities for s in a.get("data_subjects") or []
                if s in rc.DATA_SUBJECTS}
    subject_notes = [a.get("data_subjects_note") or "" for a in activities
                     if "other" in (a.get("data_subjects") or [])]

    def join(current, extra):
        parts = [current or ""] + [e for e in extra if e and e not in (current or "")]
        return "; ".join(p for p in parts if p) or (N_("see the RoPA") if extra else "")

    return {
        "data_categories": sorted(categories | set(incident.get("data_categories") or [])),
        "data_other": join(incident.get("data_other"), others) if "other" in categories
        else incident.get("data_other") or "",
        "sensitive": sorted({s for a in activities for s in a.get("sensitive") or []
                             if s in rc.SENSITIVE_CATEGORIES} | set(incident.get("sensitive")
                                                                     or [])),
        "data_subjects": sorted(subjects | set(incident.get("data_subjects") or [])),
        "subjects_other": join(incident.get("subjects_other"), subject_notes)
        if "other" in subjects else incident.get("subjects_other") or "",
    }


def eu_countries(countries: list) -> list:
    return [row["country"] for row in countries if row.get("country") in EU_EEA]


def foreign_countries(countries: list) -> list:
    """Affected countries outside Switzerland and the EU/EEA."""
    return [row["country"] for row in countries
            if row.get("country") and row["country"] != SWITZERLAND
            and row["country"] not in EU_EEA]


def parse_time(text: str):
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None


def suggest_risk(incident: dict) -> tuple:
    """(level, reasons): the risk level the rules suggest, with the reasons in plain words.

    "Not sure" counts as yes, so the suggestion errs on the safe side. A person confirms.
    """
    if incident.get("personal_data") == NO:
        return NONE, [N_("No personal data is affected: this is a security incident, not a data "
                      "breach.")]
    answers = incident.get("risk_answers") or {}

    def yes(key):
        return answers.get(key, UNSURE) != NO

    def surely(key):
        return answers.get(key) == YES

    sensitive = list(incident.get("sensitive") or [])
    special = sorted(set(incident.get("data_categories") or []) & HIGH_RISK_CATEGORIES)
    minors = "minors" in (incident.get("data_subjects") or [])
    confidentiality_only = set(incident.get("effects") or []) <= {"confidentiality"}
    reasons = []

    if incident.get("encrypted") == YES and confidentiality_only and not surely("exposed"):
        return NONE, [N_("The data was encrypted and the key is safe: nobody else can read it "
                      "(FDPIC guide; GDPR art. 34 para. 3 let. a).")]
    if surely("already_public") and not sensitive and not yes("harm"):
        return NONE, [N_("The data was already public and no harm is expected.")]
    if not yes("identifiable") and not sensitive:
        return NONE, [N_("People cannot be identified from the data.")]

    high = False
    if sensitive:
        high = True
        reasons.append(i18n.fmt(N_("Sensitive data is affected: {categories}."),
                                categories=i18n.Joined(", ", [rc.SENSITIVE_CATEGORIES.get(s, s)
                                                              for s in sensitive], lower=True)))
    if special and yes("harm"):
        high = True
        reasons.append(N_("Financial data or identity numbers are affected and could be misused."))
    if surely("exposed"):
        high = True
        reasons.append(N_("The data is in unknown hands or published."))
    if (minors or yes("vulnerable")) and yes("harm"):
        high = True
        reasons.append(N_("Vulnerable people could be harmed."))
    if yes("malicious") and yes("harm") and not surely("contained"):
        high = True
        reasons.append(N_("Someone acted on purpose and harm is possible."))
    if surely("contained") and not surely("exposed") and high:
        reasons.append(N_("The data was recovered or deleted: check whether the high risk remains."))
    if high:
        return HIGH, reasons
    if surely("contained") and not yes("harm"):
        return NONE, [N_("The data was recovered or deleted and no harm is expected.")]
    if yes("harm"):
        reasons.append(N_("Harm to the people is possible."))
    if yes("malicious"):
        reasons.append(N_("Someone acted on purpose."))
    if not reasons:
        reasons.append(N_("Personal data is affected; no high-risk factor was found."))
    unsure = [k for k in RISK_QUESTIONS if k != "self_protect" and answers.get(k, UNSURE) == UNSURE]
    if unsure:
        reasons.append(i18n.fmt(N_('{unsure} question(s) answered “not sure”: counted as yes.'), unsure=len(unsure)))
    return RISK, reasons


def risk_level(incident: dict) -> str:
    """The confirmed level, or the suggested one until a person confirms."""
    return incident.get("risk_confirmed") or suggest_risk(incident)[0]


def _due(start, hours):
    return start + timedelta(hours=hours) if start and hours else None


def duties(incident: dict, org: dict, now: datetime = None) -> list:
    """Who must be told, by when, and why. One dict per duty:
    kind, title, requirement, due (datetime or None), deadline_text, basis, note, country."""
    found = parse_time(incident.get("discovered_at"))
    role = incident.get("role") or "controller"
    level = risk_level(incident)
    unknown = incident.get("personal_data") == UNSURE
    countries = incident.get("countries") or []
    rows = [{"kind": DOCUMENT, "title": N_("Document the incident in this register"),
             "requirement": REQUIRED, "due": None, "deadline_text": N_("Now, and keep it updated"),
             "basis": N_("OPDo art. 15 para. 4; GDPR art. 33 para. 5"),
             "note": i18n.fmt(N_('Keep for at least {retention_years} years from the notice.'), retention_years=RETENTION_YEARS), "country": ""}]
    if incident.get("personal_data") == NO:
        return rows

    if role == "processor":
        hours = incident.get("controller_hours")
        rows.append({
            "kind": CONTROLLER,
            "title": i18n.fmt(N_('Tell the data controller: {value}'), value=incident.get('controller_name') or 'name it'),
            "requirement": REQUIRED, "due": _due(found, hours),
            "deadline_text": i18n.fmt(N_('As soon as possible, at the latest {hours} h (contract)'), hours=hours) if hours
            else N_("As soon as possible"),
            "basis": N_("FADP art. 24 para. 3; GDPR art. 33 para. 2"),
            "note": N_("Every breach, whatever the risk. Notifying the authority and the people is "
                    "the data controller's decision; help it (GDPR art. 28 para. 3 let. f)."),
            "country": ""})
        return rows

    # FADP: the FDPIC, only for a likely high risk.
    if level == HIGH or (unknown and level != NONE):
        rows.append({
            "kind": FDPIC, "title": N_("Notify the FDPIC"),
            "requirement": REQUIRED if level == HIGH and not unknown else CHECK,
            "due": _due(found, FDPIC_TARGET_HOURS),
            "deadline_text": i18n.fmt(N_('As soon as possible (internal target {fdpic_target_hours} h)'), fdpic_target_hours=FDPIC_TARGET_HOURS),
            "basis": N_("FADP art. 24 para. 1 and 2; OPDo art. 15 para. 1"),
            "note": N_("Use the FDPIC reporting portal. Send missing facts later "
                    "(OPDo art. 15 para. 2)."), "country": SWITZERLAND})
    elif level == RISK:
        rows.append({
            "kind": FDPIC_VOLUNTARY, "title": N_("Voluntary report to the FDPIC"),
            "requirement": OPTIONAL, "due": None, "deadline_text": "Optional",
            "basis": N_("FDPIC guide on art. 24 FADP"),
            "note": N_("Not required below a high risk. Useful when many people are affected or "
                    "the media may ask."), "country": SWITZERLAND})

    # GDPR: an EU/EEA authority for any risk.
    gdpr = org.get("gdpr_applies") or UNSURE
    eu = eu_countries(countries)
    establishment = incident.get("eu_establishment") or ""
    if gdpr != NO and level != NONE and (eu or establishment or gdpr == YES):
        requirement = REQUIRED if gdpr == YES and not unknown else CHECK
        common = {"due": _due(found, GDPR_HOURS),
                  "deadline_text": i18n.fmt(N_('As soon as possible, at the latest {gdpr_hours} h; give the reasons if later'), gdpr_hours=GDPR_HOURS),
                  "basis": N_("GDPR art. 33 para. 1 and 3")}
        why = "" if gdpr == YES else N_("Check first whether the GDPR applies to your "
                                      "organisation (RoPA, tab Organisation). ")
        if establishment:
            rows.append({"kind": EU, "requirement": requirement, "country": establishment,
                         "title": i18n.fmt(N_('Notify the lead authority in {establishment}'), establishment=establishment),
                         "note": i18n.Joined("", [why, N_(
                             "With a main establishment in the EU, one notice to its authority "
                             "(GDPR art. 56 para. 1). "), AUTHORITIES.get(
                                 establishment, N_("National data protection authority."))]),
                         **common})
        elif eu:
            for country in eu:
                rows.append({"kind": EU, "requirement": requirement, "country": country,
                             "title": i18n.fmt(N_('Notify the authority in {country}'), country=country),
                             "note": i18n.Joined("", [why, AUTHORITIES.get(country, i18n.fmt(
                                 N_("National data protection authority of {country}: check its "
                                    "portal."), country=country)), N_(
                                 " One notice per country where affected people live, because "
                                 "the organisation has no EU establishment (EDPB Guidelines "
                                 "9/2022 para. 73).")]), **common})
        else:
            rows.append({"kind": EU, "requirement": CHECK, "country": "",
                         "title": N_("Find the competent EU authority"),
                         "note": i18n.Joined("", [why, N_(
                             "The GDPR applies but no EU/EEA country is recorded. Add the "
                             "countries of the people affected.")]), **common})

    # The people affected.
    answers = incident.get("risk_answers") or {}
    exceptions = incident.get("exceptions") or []
    fadp_needed = answers.get("self_protect") == YES or incident.get("fdpic_ordered") == YES
    gdpr_needed = gdpr != NO and bool(eu or establishment) and level == HIGH
    if fadp_needed or gdpr_needed or level == HIGH:
        bases = []
        if fadp_needed or level == HIGH:
            bases.append(N_("FADP art. 24 para. 4 and 5; OPDo art. 15 para. 3"))
        if gdpr_needed:
            bases.append(N_("GDPR art. 34"))
        requirement = REQUIRED if (fadp_needed or gdpr_needed) else CHECK
        note = N_("Tell them in plain language what happened, the possible consequences, what "
                "you did and what they can do, and give a contact.")
        if requirement == CHECK:
            note = i18n.Joined("", [N_("High risk: check whether telling the people is "
                                       "necessary to protect them (FADP art. 24 para. 4). "), note])
        if "disproportionate" in exceptions:
            note = i18n.Joined("", [N_("Make a public announcement instead of individual "
                                       "messages. "), note])
        elif exceptions:
            requirement = NOT_NEEDED
            note = i18n.fmt(N_("Exception used: {exceptions}."), exceptions=i18n.Joined(
                "; ", [EXCEPTIONS[e][0] for e in exceptions if e in EXCEPTIONS]))
        rows.append({"kind": PEOPLE, "title": N_("Inform the people affected"),
                     "requirement": requirement, "due": None,
                     "deadline_text": N_("As soon as possible"), "basis": "; ".join(bases),
                     "note": note, "country": ""})

    for country in foreign_countries(countries):
        rows.append({"kind": FOREIGN, "title": i18n.fmt(N_('People in {country}: check local rules'), country=country),
                     "requirement": CHECK, "due": None, "deadline_text": "-",
                     "basis": N_("Law of that country"),
                     "note": N_("Outside Switzerland and the EU/EEA. This tool has no rules for "
                             "this country yet."), "country": country})

    rows.append({"kind": OTHER, "title": N_("Other steps to consider"), "requirement": OPTIONAL,
                 "due": None, "deadline_text": "-", "basis": "-",
                 "note": N_("Police complaint (theft, hacking), your insurer, the bank (payment "
                         "data), your IT provider. Operators of critical infrastructure must "
                         "also report cyberattacks to the NCSC within 24 h (Information "
                         "Security Act)."), "country": ""})
    return rows


def duty_key(duty: dict) -> str:
    return f"{duty['kind']}:{duty['country']}" if duty["country"] else duty["kind"]


def duty_state(duty: dict, notices: list, now: datetime) -> str:
    """done, overdue, open or none (nothing to send)."""
    if duty["kind"] in (DOCUMENT, OTHER) or duty["requirement"] == NOT_NEEDED:
        return "none"
    if any(n["duty"] == duty_key(duty) for n in notices):
        return "done"
    if duty["requirement"] == REQUIRED and duty["due"] and now > duty["due"]:
        return "overdue"
    return "open"


STATE_LABELS = {"done": N_("Sent"), "overdue": N_("Overdue"), "open": N_("To do"), "none": "-"}


def needs_late_reason(duty: dict, sent_at: datetime) -> bool:
    """GDPR art. 33 para. 1: a notice after 72 hours must give the reasons for the delay."""
    return duty["kind"] == EU and duty["due"] is not None and sent_at > duty["due"]


def open_duties(incident: dict, org: dict, notices: list, now: datetime) -> list:
    return [d for d in duties(incident, org, now)
            if d["requirement"] == REQUIRED and duty_state(d, notices, now) in ("open", "overdue")]


def next_deadline(incident: dict, org: dict, notices: list, now: datetime):
    dues = [d["due"] for d in open_duties(incident, org, notices, now) if d["due"]]
    return min(dues) if dues else None


def countdown(due, now: datetime) -> str:
    """Time left before (or past) a deadline, for showing: translate it with gettext."""
    if due is None:
        return "-"
    seconds = (due - now).total_seconds()
    hours = abs(seconds) / 3600
    if hours < 48:
        template = N_("{hours} h left") if seconds >= 0 else N_("{hours} h late")
        return i18n.fmt(template, hours=f"{hours:.0f}")
    template = N_("{days} days left") if seconds >= 0 else N_("{days} days late")
    return i18n.fmt(template, days=f"{hours / 24:.0f}")


# --- Texts drafted from fixed templates -------------------------------------------------------
# The drafts are written in the language of the organisation's documents (lang): the person
# edits them and sends them.

def _lines(*items) -> str:
    return "\n".join(item for item in items if item is not None)


def _people_text(incident: dict, lang: str = i18n.DEFAULT) -> str:
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    subjects = ", ".join(
        (incident.get("subjects_other") or t(pgettext("subject", "other"))) if s == "other"
        else t(rc.DATA_SUBJECTS.get(s, s)).lower()
        for s in incident.get("data_subjects") or []) or t(N_("not known yet"))
    count = incident.get("people_count")
    return t(N_("{subjects} (about {count})")).format(subjects=subjects, count=count) \
        if count else subjects


def _data_text(incident: dict, lang: str = i18n.DEFAULT) -> str:
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    categories = [(incident.get("data_other") or t(pgettext("subject", "other"))) if c == "other"
                  else t(rc.DATA_CATEGORIES.get(c, c)).lower()
                  for c in incident.get("data_categories") or []]
    categories += [t(N_("{category} (sensitive)")).format(
                       category=t(rc.SENSITIVE_CATEGORIES.get(s, s)).lower())
                   for s in incident.get("sensitive") or []]
    text = "; ".join(categories) or t(N_("not known yet"))
    count = incident.get("records_count")
    return t(N_("{data} (about {count} records)")).format(data=text, count=count) \
        if count else text


def _when(incident: dict, lang: str = i18n.DEFAULT) -> str:
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    started, ended = incident.get("started_at"), incident.get("ended_at")
    found = (incident.get("discovered_at") or "")[:16].replace("T", " ")
    parts = [t(N_("discovered on {time}")).format(time=found)]
    if started:
        parts.append(t(N_("started on {time}")).format(time=started[:16].replace("T", " ")))
    if ended:
        parts.append(t(N_("ended on {time}")).format(time=ended[:16].replace("T", " ")))
    return ", ".join(parts)


def draft(duty: dict, incident: dict, org: dict, lang: str = i18n.DEFAULT) -> str:
    """A draft text for one duty, filled from the incident, in the language lang (the
    organisation's document language). The person edits it and sends it."""
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    contact = org.get("adviser_name") or org.get("responsible_name") or t(N_("[contact person]"))
    contact_mail = org.get("adviser_email") or org.get("contact_email") or t(N_("[e-mail]"))
    nature = ", ".join(t(EFFECTS[e]).lower() for e in incident.get("effects") or []
                       if e in EFFECTS) or t(N_("[what happened]"))
    cause = t(CAUSES[incident["cause"]]) if incident.get("cause") in CAUSES else ""
    consequences = incident.get("consequences") or t(N_("[possible consequences for the people]"))
    measures = incident.get("measures") or t(N_("[measures taken or planned]"))
    description = incident.get("description") or ""
    when, data, people = _when(incident, lang), _data_text(incident, lang), \
        _people_text(incident, lang)
    what = t(N_("{nature}. Cause: {cause}. {description}")).format(
        nature=nature, cause=cause, description=description).strip()
    if duty["kind"] in (FDPIC, FDPIC_VOLUNTARY, EU):
        law = t(N_("OPDo art. 15 para. 1") if duty["kind"] != EU else N_("GDPR art. 33 para. 3"))
        follow = t(N_("Further information will follow as soon as it is available."))
        if duty["kind"] == EU:
            follow = t(N_("Further information will follow as soon as it is available. Reasons "
                          "for any delay beyond 72 hours: [reasons]."))
        return _lines(
            t(N_("Notification of a personal data breach ({law})")).format(law=law),
            t(N_("Organisation: {name}")).format(name=org["name"]),
            "",
            t(N_("a. Nature of the breach: {what}")).format(what=what),
            t(N_("b. Time and duration: {when}.")).format(when=when),
            t(N_("c. Personal data concerned: {data}.")).format(data=data),
            t(N_("d. People concerned: {people}.")).format(people=people),
            t(N_("e. Consequences and risks for the people: {consequences}")).format(
                consequences=consequences),
            t(N_("f. Measures taken or planned: {measures}")).format(measures=measures),
            t(N_("g. Contact person: {contact}, {contact_mail}")).format(
                contact=contact, contact_mail=contact_mail),
            "",
            follow)
    if duty["kind"] == PEOPLE:
        return _lines(
            t(N_("Subject: Important information about your personal data")),
            "",
            t(N_("Dear Sir or Madam,")),
            "",
            t(N_("We are writing to tell you about an incident at {name} that concerns your "
                 "personal data.")).format(name=org["name"]),
            "",
            t(N_("What happened: {description}")).format(
                description=description or t(N_("[short description]"))),
            t(N_("What this may mean for you: {consequences}")).format(consequences=consequences),
            t(N_("What we have done: {measures}")).format(measures=measures),
            t(N_("What you can do: [for example change your password, watch out for unexpected "
                 "e-mails or calls asking for personal or bank details]")),
            "",
            t(N_("If you have questions, contact {contact} at {contact_mail}.")).format(
                contact=contact, contact_mail=contact_mail),
            "",
            t(N_("We are sorry for this incident.")),
            "",
            org["name"])
    if duty["kind"] == CONTROLLER:
        return _lines(
            t(N_("To: {controller}")).format(
                controller=incident.get("controller_name") or t(N_("[data controller]"))),
            t(N_("Subject: Personal data breach at {name} (your data processor)")).format(
                name=org["name"]),
            "",
            t(N_("As your data processor we inform you of a data security breach "
                 "(FADP art. 24 para. 3; GDPR art. 33 para. 2).")),
            "",
            t(N_("What happened: {what}")).format(what=what),
            t(N_("When: {when}.")).format(when=when),
            t(N_("Your data concerned: {data}.")).format(data=data),
            t(N_("People concerned: {people}.")).format(people=people),
            t(N_("Possible consequences: {consequences}")).format(consequences=consequences),
            t(N_("Measures taken or planned: {measures}")).format(measures=measures),
            t(N_("Our contact: {contact}, {contact_mail}")).format(
                contact=contact, contact_mail=contact_mail),
            "",
            t(N_("We will send further information as soon as we have it and will help you "
                 "with your own notices.")))
    return ""


FAQ = [
    (N_("Is every security incident a data breach?"),
     N_("No. It is a data breach only when **personal data** is affected: lost, deleted, changed, "
     "seen by the wrong people or unavailable. A stolen laptop without personal data is a "
     "security incident, not a data breach. If you do not know yet, record it anyway and "
     "answer “Not known yet”."),
     N_("FADP art. 5 let. h; GDPR art. 4 para. 12")),
    (N_("When must we notify the FDPIC?"),
     N_("When the breach **likely leads to a high risk** for the people, as soon as possible. "
     "Below that, there is no duty, but you must still document the incident. This tool sets "
     "an internal target of 24 hours."),
     N_("FADP art. 24 para. 1; OPDo art. 15 para. 4")),
    (N_("We have members in France. Is a notice to the FDPIC enough?"),
     N_("Not if the GDPR applies to you. The GDPR asks for a notice for **any risk**, not only a "
     "high risk, within 72 hours. Without an establishment in the EU, you notify the authority "
     "of **each** EU/EEA country where affected people live; an EU representative does not "
     "change this."),
     N_("GDPR art. 3 para. 2, art. 33 para. 1, art. 56 para. 1; EDPB Guidelines 9/2022 para. 73")),
    (N_("Must we tell the people affected?"),
     N_("Under Swiss law, when it is **necessary to protect them** (for example so they can change "
     "a password) or when the FDPIC asks. Under the GDPR, when the risk is **high**. There are "
     "exceptions, for example strong encryption, or a public announcement when individual "
     "messages are impossible."),
     N_("FADP art. 24 para. 4 and 5; GDPR art. 34")),
    (N_("We are the data processor. What must we do?"),
     N_("Tell the data controller about **every** breach, as soon as possible, whatever the risk. "
     "The data controller decides on the notices to the authority and the people; you help "
     "it with the facts."),
     N_("FADP art. 24 para. 3; GDPR art. 33 para. 2, art. 28 para. 3 let. f")),
    (N_("Can a notice be used against us?"),
     N_("A notice to the FDPIC may be used in criminal proceedings against the person who "
     "reported only with that person's consent. Not reporting is not a criminal offence, but "
     "the FDPIC can order it, and ignoring the order can be fined."),
     N_("FADP art. 24 para. 6, art. 51 para. 3 let. f, art. 63")),
]


# --- Helpers for the page: steps, the risk matrix and the effect of each answer ---------------

STEPS = (N_("What happened"), N_("Personal data and people"), N_("Risk"), N_("Who must be told"),
         N_("Measures and closing"))


def step_states(incident: dict, org: dict, notices: list, now: datetime) -> list:
    """done, current or todo for the five steps; the first unfinished step is current."""
    no_data = incident.get("personal_data") == NO
    finished = [
        bool(incident.get("title") and incident.get("effects") and incident.get("cause")),
        incident.get("personal_data") in (YES, NO) and (
            no_data or bool(incident.get("data_categories") or incident.get("sensitive"))),
        no_data or bool(incident.get("risk_confirmed")),
        not open_duties(incident, org, notices, now) and (no_data
                                                         or bool(incident.get("risk_confirmed"))),
        incident.get("status") == "closed",
    ]
    states, current_given = [], False
    for done in finished:
        if done:
            states.append("done")
        elif not current_given:
            states.append("current")
            current_given = True
        else:
            states.append("todo")
    return states


def gdpr_in_play(incident: dict, org: dict) -> bool:
    return (org.get("gdpr_applies") or UNSURE) != NO and bool(
        eu_countries(incident.get("countries") or []) or incident.get("eu_establishment")
        or org.get("gdpr_applies") == YES)


def risk_matrix(gdpr: bool) -> list:
    """What each risk level means (course matrix, FADP and GDPR rows):
    (row label, legal basis, [no risk, risk, high risk])."""
    rows = [(N_("Document the incident"), N_("OPDo art. 15 para. 4"), ["Yes", "Yes", "Yes"]),
            (N_("Notify the FDPIC"), N_("FADP art. 24 para. 1"), ["No", "Voluntary", "Yes"]),
            (N_("Inform the people (Swiss law)"), N_("FADP art. 24 para. 4"),
             [N_("If needed to protect them")] * 3)]
    if gdpr:
        rows[2:2] = [(N_("Notify the EU authority, 72 h"), N_("GDPR art. 33 para. 1"), ["No", "Yes", "Yes"])]
        rows.append((N_("Inform the people (GDPR)"), N_("GDPR art. 34 para. 1"), ["No", "No", "Yes"]))
    return rows


# How an answer moves the suggestion: "up" raises it, "down" lowers it.
RAISING = {"identifiable", "harm", "vulnerable", "malicious", "exposed"}
LOWERING = {"contained", "already_public"}


def answer_effect(key: str, value: str) -> str:
    if key in RAISING:
        if key == "identifiable":
            return "down" if value == NO else ""
        return "up" if value in (YES, UNSURE) else ""
    if key in LOWERING:
        return "down" if value == YES else ""
    return ""


def prefilled_answers(incident: dict) -> dict:
    """Answers that step 2 already gives: vulnerable people when minors or patients are
    listed. Only fills questions not answered yet."""
    answers = dict(incident.get("risk_answers") or {})
    subjects = set(incident.get("data_subjects") or [])
    if "vulnerable" not in answers and subjects & {"minors", "patients", "beneficiaries"}:
        answers["vulnerable"] = YES
    if "identifiable" not in answers and set(incident.get("data_categories") or []) & {
            "identity", "avs"}:
        answers["identifiable"] = YES
    return answers
