"""Privacy notices: the privacy notice and the website cookie notice, drafted from the record.

Pure logic, no Streamlit and no database: the page (modules/notices.py) and the storage layer
use it. The text comes from fixed templates filled with the organisation's details, its RoPA
activities and its data processors. Where something is missing, the draft shows
"[To complete: ...]" and a finding says where to fix it. A person reads, edits and approves
the notice; the tool publishes nothing.

Legal basis (checked on 11 December 2026 against the texts the project uses: LPD SR 235.1 and
OPDo SR 235.11, state 1 September 2023; GDPR, OJ L 119 of 4.5.2016; LTC SR 784.10, state
1 September 2023; FDPIC cookie guide version 1.1 of 6 October 2025):
- FADP art. 19 para. 1: inform people adequately when data is collected, from them or not.
  Para. 2 let. a-c: identity and contact details of the data controller, purpose, recipients
  or categories of recipients. Para. 3: data not collected from the person: also the
  categories of data. Para. 4: disclosure abroad: the country and the safeguard of art. 16
  para. 2 or the derogation of art. 17. Para. 5: data from others: inform within one month.
- FADP art. 20: exceptions (the person already knows, processing required by law, secrecy).
- FADP art. 21 para. 1: automated individual decisions.
- OPDo art. 13: concise, transparent, understandable and easily accessible.
- FADP art. 25 (access), art. 28 (data portability), art. 30 para. 2 let. b (processing
  against the person's express wish), art. 32 (rectification, deletion, prohibition),
  art. 49 para. 1 (the FDPIC opens an investigation, also on a report).
- FADP art. 10 para. 3 let. d: publish the data protection adviser's contact details (needed
  only for the exception of art. 23 para. 4). FADP art. 14 para. 3: publish the Swiss
  representative of a foreign controller.
- GDPR art. 13 and 14 (information to give), art. 6 para. 1 let. a-f (legal bases), art. 7
  para. 3 (withdraw consent), art. 15-18, 20, 21 (rights), art. 22 (automated decisions),
  art. 27 (EU representative), art. 77 (complaint to a supervisory authority).
- LTC art. 45c let. b: data on other people's devices (cookies) may be processed only if the
  user is told about the processing and its purpose and that they can refuse it.
- FDPIC cookie guide v1.1: "essential" cookies (ch. 3.5.2); a right to refuse non-essential
  cookies is always required (ch. 3.7.2, 3.9); express consent (FADP art. 6 para. 7) for
  cookies linked to sensitive data or high-risk profiling (ch. 3.10.1, 3.10.5); refusing must
  be visible on the first and later visits and take only a few clicks (ch. 3.9); visitor
  statistics are easier to justify when anonymised (ch. 3.8.2).
"""
import html
import re
from datetime import date, datetime

import processors as pr
import registre_check as rc

ACTION, CHECK, INFO = pr.ACTION, pr.CHECK, pr.INFO
PRIVACY, COOKIES = "privacy", "cookies"
KINDS = {PRIVACY: "Privacy notice", COOKIES: "Cookie notice"}
RULE_VERSION = "2026-12-11"

# Where a finding is fixed: the page or tab the person opens.
WHERE_ROPA_ORG = "RoPA, tab Organisation"
WHERE_ROPA = "RoPA, tab Activities"
WHERE_PROCESSORS = "Processors and transfers"
WHERE_HERE = "This page, Notice settings"
WHERE_ADD = "RoPA, or this page, Add a processing activity"

LEGAL_BASES = {
    "consent": "Consent (GDPR art. 6 para. 1 let. a)",
    "contract": "Contract or steps before a contract (GDPR art. 6 para. 1 let. b)",
    "legal_obligation": "Legal obligation (GDPR art. 6 para. 1 let. c)",
    "vital_interests": "Vital interests (GDPR art. 6 para. 1 let. d)",
    "public_task": "Task in the public interest (GDPR art. 6 para. 1 let. e)",
    "legitimate_interests": "Legitimate interests (GDPR art. 6 para. 1 let. f)",
}
# The wording used inside the notice, for the people who read it.
LEGAL_BASES_TEXT = {
    "consent": "your consent",
    "contract": "a contract with you, or steps you asked for before a contract",
    "legal_obligation": "a legal obligation we must meet",
    "vital_interests": "the protection of your vital interests or those of another person",
    "public_task": "a task in the public interest",
    "legitimate_interests": "our legitimate interests",
}
ANSWERS = {rc.YES: "Yes", rc.NO: "No", rc.UNSURE: "Not sure"}

COOKIE_CATEGORIES = {
    "essential": "Essential (needed for the website to work)",
    "preferences": "Preferences (remember your choices)",
    "statistics": "Statistics (count visits and measure use)",
    "marketing": "Marketing (advertising, tracking across websites, social media)",
}
NON_ESSENTIAL = ("preferences", "statistics", "marketing")
REFUSE_METHODS = {
    "banner": "the cookie banner shown on your first visit",
    "settings_link": "the link “Cookie settings” at the bottom of every page",
    "browser": "the settings of your browser (block or delete cookies)",
}
CONSENT_MODELS = {
    "opt_out": "Opt-out: non-essential cookies run until the visitor refuses them",
    "opt_in": "Opt-in: non-essential cookies run only after the visitor agrees",
}
EU_COOKIE_REFS = ("Directive 2002/58/EC (ePrivacy) art. 5 para. 3; GDPR art. 4 point 11; "
                  "CJEU C-673/17 Planet49")
CONSENT_HELP = """\
**Opt-out or opt-in?** In Switzerland, opt-out is the general rule: tell visitors which cookies \
you use and why, and let them refuse the non-essential ones (LTC art. 45c let. b). Opt-in, \
asking for **express consent before** setting them, is needed when the cookies are linked to \
sensitive data (health, religion, politics, trade unions, social aid) or build profiles across \
websites (FADP art. 6 para. 7; FDPIC cookie guide v1.1, ch. 3.10). **Where the GDPR applies** \
(visitors in the EU), opt-in is the rule for every cookie that is not strictly necessary for \
the service the visitor asked for (Directive 2002/58/EC art. 5 para. 3); consent is a clear \
positive act (GDPR art. 4 point 11), so a box ticked in advance is not consent (CJEU C-673/17 \
Planet49, 2019). The box that asks visitors is the **cookie banner** (French: \
bandeau cookies); the tool that runs it and records the choices is a **CMP** (consent \
management platform). Essential cookies need no choice."""

COOKIE_FAQ = [
    ("What is a cookie banner, and what is a CMP?",
     "The cookie banner is the box a website shows on the first visit to tell visitors about "
     "cookies and let them choose. A CMP (consent management platform) is the tool that shows "
     "the banner, records each visitor's choice and blocks cookies until the choice allows "
     "them. Many website builders include one.", "FDPIC cookie guide v1.1, ch. 3.5.2 (note 32) "
     "and 3.11.1"),
    ("What is the difference between opt-out and opt-in?",
     "Opt-out: non-essential cookies may run, and visitors can refuse them at any time. Opt-in: "
     "they run only after the visitor clicks to agree. Swiss law requires at least opt-out for "
     "non-essential cookies; opt-in is needed for cookies linked to sensitive data or "
     "high-risk profiling.", "LTC art. 45c let. b; FADP art. 6 para. 7; FDPIC cookie guide "
     "v1.1, ch. 3.7.2, 3.10"),
    ("And under EU law (GDPR)?",
     "For visitors in the EU, a website may store or read cookies only with the visitor's "
     "consent, given after clear and complete information on the purposes. The only exception "
     "is what is strictly necessary to send a communication or to provide the service the "
     "visitor asked for. Consent must be a clear positive act: a box ticked in advance, which "
     "the visitor must untick, is not consent, whether or not the cookie holds personal data. "
     "The information must also say how long cookies last and whether third parties can "
     "access them. So, if the GDPR applies, choose opt-in.",
     "Directive 2002/58/EC art. 5 para. 3; GDPR art. 4 point 11, art. 7; CJEU C-673/17 "
     "Planet49, 1 October 2019"),
    ("Which cookies are essential?",
     "Cookies without which the website does not work or is not secure, for example: the "
     "shopping cart, text typed in a form, the login, the language chosen, the cookie that "
     "stores the visitor's choice, load balancing, protection against login attacks and "
     "captcha. There is no binding list. They need no choice, but the cookie notice still "
     "lists them.", "FDPIC cookie guide v1.1, ch. 3.5.2"),
    ("How must refusing work?",
     "The way to refuse must be easy to see on the first visit and on later visits, and take "
     "only a few clicks, for example a button in the banner and a link “Cookie settings” at "
     "the bottom of every page.", "FDPIC cookie guide v1.1, ch. 3.9"),
    ("Do we need a banner for visitor statistics?",
     "Statistics are easier to justify when the data is anonymised at once, for example with a "
     "tool that keeps no full IP address. Visitors must still be told and be able to refuse.",
     "FDPIC cookie guide v1.1, ch. 3.8.2; LTC art. 45c let. b"),
]

PRIVACY_DEFAULTS = {"website": "", "contact": "", "other_sources": rc.UNSURE,
                    "sources_text": "", "automated": rc.UNSURE, "automated_text": "",
                    "legal_bases": {}, "effective_date": "", "scope_ids": [],
                    "audience": "", "law_forum": ""}
COOKIE_DEFAULTS = {"website": "", "cookies": [], "refuse": [], "consent_model": "opt_out",
                   "opt_out_reason": "",
                   "sensitive_site": rc.UNSURE, "profiling": rc.UNSURE, "effective_date": ""}


def settings_with_defaults(kind: str, settings: dict | None) -> dict:
    defaults = PRIVACY_DEFAULTS if kind == PRIVACY else COOKIE_DEFAULTS
    merged = {key: (value.copy() if isinstance(value, (dict, list)) else value)
              for key, value in defaults.items()}
    merged.update({k: v for k, v in (settings or {}).items() if k in defaults})
    return merged


def todo(what: str) -> str:
    """Placeholder that shows in the draft where information is missing."""
    return f"[To complete: {what}]"


def finding(level: str, text: str, reference: str, where: str = "") -> dict:
    return {"level": level, "text": text, "reference": reference, "where": where}


def _sorted(findings: list) -> list:
    return sorted(findings, key=lambda f: pr.LEVEL_ORDER[f["level"]])


def gdpr_applies(org: dict) -> bool:
    return (dict(org).get("gdpr_applies") or rc.UNSURE) == rc.YES


def included_activities(activities: list, scope_ids: list | None = None) -> list:
    """Activities the notice speaks about: the organisation is the data controller and the
    activity is not retired. For data handled as a data processor, the client informs.
    scope_ids limits the notice to some activities (empty: all of them)."""
    result = [a for a in activities if a.get("role", "controller") == "controller"
              and a.get("status") != "retired"]
    wanted = {int(i) for i in scope_ids or []}
    return [a for a in result if a["id"] in wanted] if wanted else result


def _address(org: dict) -> str:
    town = " ".join(p for p in (org.get("postcode"), org.get("town")) if p)
    return ", ".join(p for p in (org.get("address"), town) if p)


def contact_for_requests(org: dict, settings: dict) -> str:
    return (settings.get("contact") or "").strip() or (org.get("contact_email") or "").strip()


def _p(text: str) -> tuple:
    return ("p", text)


def _ul(items: list) -> tuple:
    return ("ul", [item for item in items if item])


def _h3(text: str) -> tuple:
    return ("h3", text)


def _date_text(value: str, today: date) -> str:
    try:
        return date.fromisoformat(value).strftime("%d.%m.%Y") if value else today.strftime(
            "%d.%m.%Y")
    except ValueError:
        return value


# --- Privacy notice ----------------------------------------------------------------------------

def privacy_notice(org: dict, activities: list, processors: list, settings: dict,
                   today: date | None = None) -> dict:
    """Draft privacy notice: {"title", "sections": [{"title", "blocks"}], "findings"}.

    Blocks are ("p", text), ("ul", [items]) or ("h3", text). Findings are dicts with level,
    text, reference and where (most urgent first). Rules only suggest; a person decides.
    """
    today = today or date.today()
    org = dict(org)
    settings = settings_with_defaults(PRIVACY, settings)
    gdpr = gdpr_applies(org)
    findings, sections = [], []
    included = included_activities(activities, settings.get("scope_ids"))
    name = org.get("name") or todo("name of the organisation")

    # Introduction: scope and applicable law (course checklist: "périmètre", "droit applicable")
    laws = ("the Swiss Federal Act on Data Protection (FADP) and, where it applies, the EU "
            "General Data Protection Regulation (GDPR)") if gdpr else \
        "the Swiss Federal Act on Data Protection (FADP)"
    website = (settings.get("website") or "").strip()
    intro = (f"This notice explains how {name} processes personal data"
             + (f", including on the website {website}" if website else "")
             + f", and what rights you have. It follows {laws}.")
    audience = (settings.get("audience") or "").strip()
    blocks = [_p(intro)]
    if audience:
        blocks.append(_p(f"It is meant for: {audience}."))
    if settings.get("scope_ids"):
        blocks.append(_p("It covers the activities listed in section 2. Other activities may "
                         "have their own notice."))
    sections.append({"title": "About this notice", "blocks": blocks})
    if (org.get("gdpr_applies") or rc.UNSURE) == rc.UNSURE:
        findings.append(finding(CHECK, "It is not recorded whether the GDPR applies. If it does, "
                                "the notice needs more items, such as the legal basis of each "
                                "activity.", "GDPR art. 3, 13 and 14", WHERE_ROPA_ORG))

    # 1. Data controller (FADP art. 19 para. 2 let. a)
    address = _address(org)
    contact = " · ".join(p for p in (org.get("contact_email"), org.get("contact_phone")) if p)
    lines = [f"{name}", address or todo("postal address"),
             f"Contact: {contact}" if contact else todo("e-mail or phone")]
    if not address:
        findings.append(finding(ACTION, "The postal address of the organisation is missing.",
                                "FADP art. 19 para. 2 let. a", WHERE_ROPA_ORG))
    elif not (org.get("address") or "").strip():
        findings.append(finding(CHECK, "The street address of the organisation is missing.",
                                "FADP art. 19 para. 2 let. a", WHERE_ROPA_ORG))
    if not contact:
        findings.append(finding(ACTION, "No e-mail or phone of the organisation is recorded.",
                                "FADP art. 19 para. 2 let. a", WHERE_ROPA_ORG))
    blocks = [_p("The data controller is:"), _ul(lines)]
    adviser = " · ".join(p for p in (org.get("adviser_name"), org.get("adviser_company"),
                                     org.get("adviser_email")) if p)
    if adviser:
        blocks.append(_p(f"Our data protection adviser: {adviser}."))
    if gdpr and (org.get("eu_representative") or "").strip():
        blocks.append(_p(f"Our representative in the European Union: "
                         f"{org['eu_representative'].strip()}."))
    sections.append({"title": "Who is responsible for your data", "blocks": blocks})

    # 2. Activities, purposes, data (FADP art. 19 para. 2 let. b, para. 3; GDPR 13/14 para. 1)
    blocks = []
    if not included:
        blocks.append(_p(todo("the purposes, from the RoPA activities")))
        findings.append(finding(ACTION, "No processing activity recorded yet, so the notice "
                                "cannot say why you process data.",
                                "FADP art. 19 para. 2 let. b", WHERE_ADD))
    else:
        blocks.append(_p("We process personal data for the following purposes."))
    consent_used = False
    for activity in included:
        blocks.append(_h3(activity["name"]))
        purpose = activity.get("purpose") or todo("purpose")
        subs = [sub for sub in activity.get("sub_purposes", []) if sub]
        items = [f"Purpose: {purpose}" + (f" (in particular: {'; '.join(subs)})" if subs else "")]
        subjects = [rc.DATA_SUBJECTS.get(s, s) for s in activity.get("data_subjects", [])
                    if s != "other"]
        if activity.get("data_subjects_note"):
            subjects.append(activity["data_subjects_note"])
        items.append("People concerned: " + (", ".join(subjects) if subjects
                                             else todo("categories of people")))
        data = [row.get("description") or rc.DATA_CATEGORIES.get(row.get("category"), "")
                for row in activity.get("data_categories", [])]
        data = [d for d in data if d]
        items.append("Data: " + ("; ".join(data) if data else todo("categories of data")))
        if not data:
            findings.append(finding(CHECK, f"{activity['ref']} “{activity['name']}”: no data "
                                    "categories recorded.", "FADP art. 19 para. 3", WHERE_ROPA))
        sensitive = [rc.SENSITIVE_CATEGORIES.get(s, s) for s in activity.get("sensitive", [])]
        if sensitive:
            items.append("This includes sensitive data: " + ", ".join(sensitive).lower() + ".")
        if gdpr:
            choice = settings["legal_bases"].get(str(activity["id"])) or {}
            basis = choice.get("basis") or ""
            if basis in LEGAL_BASES_TEXT:
                text = f"Legal basis (GDPR): {LEGAL_BASES_TEXT[basis]}"
                if basis == "legitimate_interests":
                    interest = (choice.get("interest") or "").strip()
                    text += f", namely: {interest}" if interest else \
                        f", namely: {todo('which interest')}"
                    if not interest:
                        findings.append(finding(
                            ACTION, f"{activity['ref']}: name the legitimate interest.",
                            "GDPR art. 13 para. 1 let. d, art. 14 para. 2 let. b", WHERE_HERE))
                consent_used = consent_used or basis == "consent"
                items.append(text + ".")
            else:
                items.append(f"Legal basis (GDPR): {todo('legal basis')}")
                findings.append(finding(ACTION, f"{activity['ref']} “{activity['name']}”: "
                                        "choose the legal basis.",
                                        "GDPR art. 13 para. 1 let. c, art. 14 para. 1 let. c",
                                        WHERE_HERE))
        blocks.append(_ul(items))
    left_out = [a for a in activities if a.get("role") == "processor"]
    if left_out:
        findings.append(finding(INFO, f"{len(left_out)} RoPA activit"
                                f"{'y is' if len(left_out) == 1 else 'ies are'} done as a data "
                                "processor for others and not in this notice: the data "
                                "controller informs those people.", "FADP art. 19 para. 1",
                                WHERE_ROPA))
    sections.append({"title": "What data we process and why", "blocks": blocks})

    # 3. Where the data comes from (FADP art. 19 para. 3 and 5; GDPR art. 14 para. 2 let. f)
    other = settings.get("other_sources")
    text = "We collect most personal data directly from you, for example when you contact us, " \
           "register or take part in our activities."
    blocks = [_p(text)]
    if other == rc.YES:
        source = (settings.get("sources_text") or "").strip()
        blocks.append(_p("We also receive data from other sources: "
                         + (source if source else todo("which sources")) + "."))
        if not source:
            findings.append(finding(ACTION, "Say from which sources you receive data about "
                                    "people.", "FADP art. 19 para. 3; GDPR art. 14 para. 2 "
                                    "let. f", WHERE_HERE))
        findings.append(finding(INFO, "Data received from others: people must be informed at "
                                "the latest one month after you get it, or when you pass it on "
                                "if that is earlier.", "FADP art. 19 para. 5", ""))
    elif other == rc.UNSURE:
        findings.append(finding(CHECK, "Do you receive data about people from others (for "
                                "example a partner, an authority, a public source)?",
                                "FADP art. 19 para. 3 and 5", WHERE_HERE))
    sections.append({"title": "Where the data comes from", "blocks": blocks})

    # 4. Recipients (FADP art. 19 para. 2 let. c)
    blocks, items = [], []
    for activity in included:
        for row in activity.get("recipients", []):
            if row.get("type") in ("processors", "abroad"):
                continue  # named below from the list of data processors and transfers
            label = row.get("detail") or rc.RECIPIENTS.get(row.get("type"), "")
            if label and label not in items:
                items.append(label)
    included_ids = {a["id"] for a in included}
    used = [p for p in processors if not p.get("activity_ids")
            or set(p["activity_ids"]) & included_ids]
    if items:
        blocks += [_p("Within the limits of the purposes above, personal data may be passed "
                      "to:"), _ul(items)]
    if used:
        blocks += [_p("We use service providers who process data on our behalf and on our "
                      "instructions (data processors):"),
                   _ul([f"{p['name']} ({p.get('service') or pr.SERVICE_TYPES.get(p.get('service_type'), '')})"
                        for p in used])]
    if not blocks:
        blocks.append(_p("We do not pass personal data to third parties, except where the law "
                         "requires it."))
        findings.append(finding(CHECK, "No recipient and no data processor recorded. Most "
                                "organisations use at least e-mail, cloud or accounting "
                                "services.", "FADP art. 19 para. 2 let. c", WHERE_PROCESSORS))
    for activity in included:
        named_processors = any(r.get("type") == "processors" for r in activity.get("recipients",
                                                                                   []))
        linked = [p for p in processors if activity["id"] in (p.get("activity_ids") or [])]
        if named_processors and not linked:
            findings.append(finding(CHECK, f"{activity['ref']} names data processors as "
                                    "recipients, but none is linked to it in Processors and "
                                    "transfers.", "FADP art. 19 para. 2 let. c",
                                    WHERE_PROCESSORS))
    sections.append({"title": "Who receives the data", "blocks": blocks})

    # 5. Disclosure abroad (FADP art. 19 para. 4; GDPR art. 13 para. 1 let. f)
    relevant_processors = used
    rows = pr.disclosures_abroad(relevant_processors, included)
    countries = {}
    for row in rows:
        countries.setdefault(row["country"], []).append(row)
    blocks = []
    if countries:
        blocks.append(_p("Some personal data is disclosed to, or can be accessed from, the "
                         "following countries:"))
        items = []
        for country, country_rows in countries.items():
            recipients = ", ".join(sorted({r["recipient"] for r in country_rows if r["recipient"]}))
            status, _note = rc.adequacy(country)
            safeguards = {r["safeguard"] for r in country_rows if r["safeguard"]
                          and r["safeguard"] != "adequacy"}
            if status == "adequate":
                protection = "a country with adequate data protection according to the Swiss " \
                             "Federal Council (OPDo annex 1)"
            elif safeguards:
                protection = "protected by: " + "; ".join(
                    _safeguard_text(s) for s in sorted(safeguards))
            else:
                protection = todo("safeguard (FADP art. 16 para. 2) or derogation (art. 17)")
            for row in country_rows:
                if row["level"] in (ACTION, CHECK):
                    findings.append(finding(row["level"], row["note"], "FADP art. 19 para. 4, "
                                            "art. 16 and 17", WHERE_PROCESSORS))
            items.append(f"{country}" + (f" ({recipients})" if recipients else "")
                         + f": {protection}.")
        blocks.append(_ul(items))
        if any(r["safeguard"] and r["safeguard"] != "adequacy" for r in rows):
            blocks.append(_p("You can ask us for a copy of the safeguards at the contact "
                             "given above."))
    else:
        blocks.append(_p("We do not disclose personal data outside Switzerland."))
    unknown = [p for p in relevant_processors if pr.abroad_status(p) == pr.UNKNOWN]
    if unknown:
        findings.append(finding(CHECK, "Country of storage not recorded for: "
                                + ", ".join(p["name"] for p in unknown)
                                + ". The notice cannot yet say whether data goes abroad.",
                                "FADP art. 19 para. 4", WHERE_PROCESSORS))
    possibly = [p for p in relevant_processors if pr.abroad_status(p) == pr.POSSIBLY_ABROAD]
    if possibly:
        findings.append(finding(CHECK, "Data stored in Switzerland by a foreign provider: "
                                + ", ".join(p["name"] for p in possibly) + ". The FDPIC "
                                "considers possible access from abroad as a disclosure abroad; "
                                "decide with the provider's contract whether to name the "
                                "country.", "FADP art. 19 para. 4", WHERE_PROCESSORS))
    sections.append({"title": "Data disclosed abroad", "blocks": blocks})

    # 6. Retention (FADP art. 6 para. 4; GDPR art. 13 para. 2 let. a)
    items, missing = [], []
    for activity in included:
        periods = [r.get("retention", "").strip() for r in activity.get("data_categories", [])
                   if (r.get("retention") or "").strip()]
        periods = list(dict.fromkeys(periods))
        if periods:
            items.append(f"{activity['name']}: " + "; ".join(periods))
        else:
            items.append(f"{activity['name']}: {todo('retention period')}")
            missing.append(activity["ref"])
    blocks = [_p("We keep personal data only as long as the purpose requires, or as long as "
                 "the law obliges us to. Then we delete or anonymise it.")]
    if items:
        blocks.append(_ul(items))
    if missing:
        findings.append(finding(ACTION if gdpr else CHECK, "Retention period missing for: "
                                + ", ".join(missing) + " (RoPA, section Data, column "
                                "Retention).", "GDPR art. 13 para. 2 let. a" if gdpr else
                                "FADP art. 6 para. 4, art. 25 para. 2 let. d", WHERE_ROPA))
    sections.append({"title": "How long we keep the data", "blocks": blocks})

    # Security (FADP art. 8; in the course checklist, not a minimum of art. 19)
    measures = []
    for activity in included:
        for key in activity.get("security", []):
            label = rc.SECURITY_MEASURES.get(key, "")
            if key != "other" and label and label not in measures:
                measures.append(label)
    blocks = [_p("We protect personal data with technical and organisational measures suited "
                 "to the risk" + (", in particular:" if measures else "."))]
    if measures:
        blocks.append(_ul(measures))
    elif included:
        findings.append(finding(CHECK, "No security measure recorded in the RoPA activities "
                                "(section Security measures).", "FADP art. 8", WHERE_ROPA))
    sections.append({"title": "How we protect the data", "blocks": blocks})

    # 7. Rights
    request_contact = contact_for_requests(org, settings)
    if not request_contact:
        findings.append(finding(ACTION, "No contact where people can send their requests.",
                                "FADP art. 19 para. 2", WHERE_HERE))
    items = [
        "ask whether we process data about you and receive a copy (FADP art. 25)",
        "have inaccurate data corrected (FADP art. 32 para. 1)",
        "ask that we delete data, or stop a processing or a disclosure to third parties "
        "(FADP art. 32 para. 2)",
        "object to a processing (FADP art. 30 para. 2 let. b)",
        "receive data you gave us in a common electronic format, or have it sent to another "
        "organisation, where the conditions are met (FADP art. 28)",
    ]
    blocks = [_p("You have the right to:"), _ul(items)]
    if gdpr:
        gdpr_items = ["access (art. 15), rectification (art. 16), erasure (art. 17), "
                      "restriction of processing (art. 18), data portability (art. 20) and "
                      "objection (art. 21)"]
        if consent_used:
            gdpr_items.append("withdraw your consent at any time, without affecting what was "
                              "done before (art. 7 para. 3)")
        gdpr_items.append("lodge a complaint with a data protection supervisory authority, in "
                          "particular in the EU or EEA country where you live or work "
                          "(art. 77)")
        blocks += [_p("Where the GDPR applies, you also have the rights to:"), _ul(gdpr_items)]
    blocks.append(_p("To use your rights, write to "
                     + (request_contact or todo("contact for requests"))
                     + ". We may ask you to prove your identity. You can also report a "
                     "processing to the Federal Data Protection and Information Commissioner "
                     "(FDPIC, www.edoeb.admin.ch) (FADP art. 49 para. 1)."))
    sections.append({"title": "Your rights", "blocks": blocks})

    # 8. Automated decisions (FADP art. 21; GDPR art. 13 para. 2 let. f)
    automated = settings.get("automated")
    if automated == rc.YES:
        text = (settings.get("automated_text") or "").strip()
        blocks = [_p("We make the following decisions based solely on automated processing: "
                     + (text or todo("which decisions and their logic")) + ". You can ask "
                     "to give your point of view and to have the decision reviewed by a "
                     "person (FADP art. 21 para. 2).")]
        if not text:
            findings.append(finding(ACTION, "Describe the automated decisions.",
                                    "FADP art. 21 para. 1; GDPR art. 13 para. 2 let. f",
                                    WHERE_HERE))
    elif automated == rc.NO:
        blocks = [_p("We do not make decisions about you based solely on automated "
                     "processing.")]
    else:
        blocks = [_p(todo("whether decisions are made solely by automated processing"))]
        findings.append(finding(CHECK, "Confirm that no decision is taken solely by a "
                                    "computer (for example automatic rejection of an "
                                    "application).", "FADP art. 21 para. 1", WHERE_HERE))
    sections.append({"title": "Automated decisions", "blocks": blocks})

    # Website and cookies, law and forum (optional), entry into force and changes
    if website:
        sections.append({"title": "Website and cookies", "blocks": [_p(
            f"Our website {website} uses cookies and similar technologies. Our cookie notice "
            "explains which ones and how you can refuse them.")]})
        findings.append(finding(INFO, "Link the cookie notice from the website and from this "
                                "section.", "LTC art. 45c let. b", "Tab Cookie notice"))
    law_forum = (settings.get("law_forum") or "").strip()
    if law_forum:
        sections.append({"title": "Applicable law and place of jurisdiction",
                         "blocks": [_p(law_forum)]})
    sections.append({"title": "Entry into force and changes", "blocks": [_p(
        f"This notice applies from {_date_text(settings.get('effective_date', ''), today)}. "
        "We may update it when our processing changes; the version published on our website "
        "or available from us applies.")]})

    for number, section in enumerate(sections[1:], start=1):  # numbered after the introduction
        section["title"] = f"{number}. {section['title']}"
    return {"title": f"Privacy notice of {name}", "sections": sections,
            "findings": _sorted(findings)}


def _safeguard_text(key: str) -> str:
    texts = {
        "treaty": "an international treaty (FADP art. 16 para. 2 let. a)",
        "contract_clauses": "contract clauses notified to the FDPIC (FADP art. 16 para. 2 let. b)",
        "standard_clauses": "standard contractual clauses approved or recognised by the FDPIC "
                            "(FADP art. 16 para. 2 let. d)",
        "bcr": "binding corporate rules (FADP art. 16 para. 2 let. e)",
        "derogation": "a derogation of FADP art. 17, for example your explicit consent",
    }
    return texts.get(key, rc.SAFEGUARDS.get(key, key))


# Questions to ask before writing a privacy notice (course checklist, Prof. S. Métille, UNIL,
# "Protection des données"): (question, where the tool takes the answer from).
GUIDED_QUESTIONS = [
    ("scope", "What is the scope and purpose of the notice?", WHERE_HERE),
    ("law", "Which law applies (FADP, GDPR)?", WHERE_ROPA_ORG),
    ("controller", "Who processes the data?", WHERE_ROPA_ORG),
    ("data", "Which data and which people?", WHERE_ROPA),
    ("purposes", "For which purposes?", WHERE_ROPA),
    ("basis", "On which legal basis (GDPR)?", WHERE_HERE),
    ("processors", "Which data processors and other recipients?", WHERE_PROCESSORS),
    ("retention", "How long is the data kept?", WHERE_ROPA),
    ("security", "How is the data protected?", WHERE_ROPA),
    ("abroad", "Is data sent abroad, and on which basis?", WHERE_PROCESSORS),
    ("rights", "Which rights do people have and where do they write?", WHERE_HERE),
    ("other", "Other: sources, automated decisions, cookies, law and forum, entry into force",
     WHERE_HERE),
]
QUESTION_TOPICS = {  # words in a finding's reference or text that belong to a question
    "law": ("GDPR art. 3",), "controller": ("let. a",), "data": ("para. 3", "data categ"),
    "purposes": ("let. b",), "basis": ("GDPR art. 13 para. 1 let. c", "let. d,"),
    "processors": ("let. c",), "retention": ("Retention",), "security": ("FADP art. 8",),
    "abroad": ("para. 4",), "rights": ("contact where people",),
    "other": ("para. 5", "art. 21", "45c", "sources"),
}


def guided_checklist(notice: dict, settings: dict) -> list:
    """The course questions with their status: "open" if a finding of level action or check
    belongs to it, else "answered". Scope is answered once the audience or scope is set."""
    settings = settings_with_defaults(PRIVACY, settings)
    open_findings = [f for f in notice["findings"] if f["level"] in (ACTION, CHECK)]
    rows = []
    for key, question, where in GUIDED_QUESTIONS:
        if key == "scope":
            done = bool((settings.get("audience") or "").strip() or settings.get("scope_ids"))
            rows.append({"key": key, "question": question, "where": where,
                         "status": "answered" if done else "open",
                         "detail": "" if done else "Say who the notice is for."})
            continue
        words = QUESTION_TOPICS.get(key, ())
        related = [f for f in open_findings
                   if any(w in f["reference"] or w in f["text"] for w in words)]
        rows.append({"key": key, "question": question, "where": where,
                     "status": "open" if related else "answered",
                     "detail": "; ".join(f["text"] for f in related)})
    return rows


# --- Cookie notice -----------------------------------------------------------------------------

def opt_out_error(org: dict, model: str, reason: str) -> str:
    """Opt-out stays possible when the GDPR applies (a person decides, e.g. the website does not
    address visitors in the EU), but only with a reason, which goes into the journal."""
    if gdpr_applies(org) and model == "opt_out" and not (reason or "").strip():
        return ("The GDPR applies, so opt-in is the rule for visitors in the EU. To keep "
                "opt-out, give the reason (for example: the website does not address visitors "
                "in the EU).")
    return ""


def cookie_settings_for(org: dict, stored: dict | None) -> dict:
    """Cookie settings with defaults; if the GDPR applies and no choice was saved yet, the
    model starts as opt-in (EU rule, see EU_COOKIE_REFS)."""
    settings = settings_with_defaults(COOKIES, stored)
    if "consent_model" not in (stored or {}) and gdpr_applies(org):
        settings["consent_model"] = "opt_in"
    return settings


def clean_cookie_rows(rows: list) -> list:
    """Rows from the table editor: empty cells become "", rows with no name are dropped."""
    result = []
    for row in rows or []:
        row = {k: ("" if v is None or (isinstance(v, float) and v != v) else str(v).strip())
               for k, v in dict(row).items()}
        if not row.get("name"):
            continue
        if row.get("category") not in COOKIE_CATEGORIES:
            row["category"] = ""
        result.append({key: row.get(key, "") for key in
                       ("name", "provider", "category", "purpose", "duration", "country")})
    return result


def cookie_notice(org: dict, settings: dict, today: date | None = None) -> dict:
    """Draft cookie notice, same shape as privacy_notice()."""
    today = today or date.today()
    org = dict(org)
    settings = settings_with_defaults(COOKIES, settings)
    cookies = clean_cookie_rows(settings.get("cookies"))
    findings, sections = [], []
    name = org.get("name") or todo("name of the organisation")
    website = (settings.get("website") or "").strip()
    if not website:
        findings.append(finding(ACTION, "Enter the address of the website.",
                                "LTC art. 45c let. b", WHERE_HERE))

    sections.append({"title": "What cookies are", "blocks": [_p(
        f"{name} uses cookies and similar technologies on the website "
        f"{website or todo('website address')}. A cookie is a small file that a website "
        "stores on your device. Similar technologies (pixels, local storage, scripts of other "
        "providers) work in the same way. Some are essential for the website to work; you can "
        "refuse the others.")]})

    non_essential = [c for c in cookies if c["category"] in NON_ESSENTIAL]
    blocks = []
    if not cookies:
        blocks.append(_p(todo("list of cookies and tools used on the website")))
        findings.append(finding(CHECK, "List the cookies and tools of the website (for "
                                "example with the developer tools of the browser or a cookie "
                                "scanner).", "LTC art. 45c let. b", WHERE_HERE))
    for category, label in COOKIE_CATEGORIES.items():
        rows = [c for c in cookies if c["category"] == category]
        if not rows:
            continue
        blocks.append(_h3(label))
        items = []
        for c in rows:
            provider = c["provider"] + (f", {c['country']}" if c["country"] else "")
            text = c["name"] + (f" ({provider})" if provider else "") + ": " + (
                c["purpose"] or todo("purpose"))
            if c["duration"]:
                text += f". Kept for: {c['duration']}"
            items.append(text)
            if not c["purpose"]:
                findings.append(finding(ACTION, f"Give the purpose of “{c['name']}”.",
                                        "LTC art. 45c let. b", WHERE_HERE))
        blocks.append(_ul(items))
    uncategorised = [c["name"] for c in cookies if not c["category"]]
    if uncategorised:
        findings.append(finding(ACTION, "Choose a category for: " + ", ".join(uncategorised)
                                + ".", "LTC art. 45c let. b", WHERE_HERE))
    sections.append({"title": "Cookies we use", "blocks": blocks})

    # Choice: refuse (LTC art. 45c let. b) or consent (FADP art. 6 para. 7)
    refuse = [REFUSE_METHODS[k] for k in settings.get("refuse", []) if k in REFUSE_METHODS]
    model = settings.get("consent_model") or "opt_out"
    blocks = [_p("Essential cookies are needed for the website to work. You can only avoid "
                 "them by not using the website.")]
    if non_essential:
        if model == "opt_in":
            blocks.append(_p("We set the other cookies only after you agree; no choice is "
                             "made for you in advance. You can withdraw "
                             "your consent at any time"
                             + (" through " + ", or ".join(refuse) if refuse else "") + "."))
        else:
            blocks.append(_p("You can refuse the other cookies at any time through "
                             + (", or ".join(refuse) if refuse else todo("how to refuse"))
                             + ". The website works without them."))
        if not refuse:
            findings.append(finding(ACTION, "Say how visitors can refuse the non-essential "
                                    "cookies (banner, settings link).", "LTC art. 45c let. b",
                                    WHERE_HERE))
        findings.append(finding(INFO, "Make refusing visible on the first and on later visits, "
                                "in a few clicks.", "FDPIC cookie guide v1.1, ch. 3.9", ""))
        risky = [k for k in ("sensitive_site", "profiling") if settings.get(k) == rc.YES]
        if risky and model != "opt_in":
            findings.append(finding(ACTION, "The website deals with sensitive subjects or its "
                                    "cookies build profiles across websites: ask for express "
                                    "consent (opt-in) before setting non-essential cookies.",
                                    "FADP art. 6 para. 7; FDPIC cookie guide v1.1, ch. 3.10",
                                    WHERE_HERE))
        for key, question in (("sensitive_site", "whether the website deals with health, "
                               "religion, politics, trade unions or social aid"),
                              ("profiling", "whether cookies of other providers follow "
                               "visitors across websites (advertising profiles)")):
            if settings.get(key) == rc.UNSURE:
                findings.append(finding(CHECK, f"Answer {question}.",
                                        "FADP art. 6 para. 7; FDPIC cookie guide v1.1, ch. 3.10",
                                        WHERE_HERE))
        reason = (settings.get("opt_out_reason") or "").strip()
        if gdpr_applies(org) and model != "opt_in" and reason:
            findings.append(finding(CHECK, f"Opt-out chosen although the GDPR applies. Reason "
                                    f"given: {reason}", EU_COOKIE_REFS, WHERE_HERE))
        elif gdpr_applies(org) and model != "opt_in":
            findings.append(finding(ACTION, "The GDPR applies: for visitors in the EU, "
                                    "non-essential cookies need prior consent (opt-in), with no "
                                    "box ticked in advance.", EU_COOKIE_REFS, WHERE_HERE))
        if gdpr_applies(org):
            no_duration = [c["name"] for c in non_essential if not c["duration"]]
            if no_duration:
                findings.append(finding(CHECK, "Say how long these cookies are kept: "
                                        + ", ".join(no_duration) + ".",
                                        "CJEU C-673/17 Planet49, point 3 of the ruling",
                                        WHERE_HERE))
        stats_abroad = [c["name"] for c in cookies if c["category"] == "statistics"
                        and c["country"] and not pr.is_switzerland(c["country"])]
        if stats_abroad:
            findings.append(finding(INFO, "Statistics tools abroad: " + ", ".join(stats_abroad)
                                    + ". Anonymised statistics, or a Swiss tool, reduce the "
                                    "risk.", "FDPIC cookie guide v1.1, ch. 3.8.2", ""))
    sections.append({"title": "Your choice", "blocks": blocks})

    # Providers abroad (FADP art. 19 para. 4)
    abroad = {}
    for c in cookies:
        if c["country"] and not pr.is_switzerland(c["country"]):
            abroad.setdefault(c["country"], set()).add(c["provider"] or c["name"])
    if abroad:
        items = [f"{country}: {', '.join(sorted(names))}" for country, names in abroad.items()]
        sections.append({"title": "Providers abroad", "blocks": [
            _p("Some cookies send data to providers in other countries:"), _ul(items),
            _p("Our privacy notice says how this data is protected.")]})
        not_listed = [country for country in abroad if rc.adequacy(country)[0] != "adequate"]
        if not_listed:
            findings.append(finding(CHECK, "Cookie providers in countries that need a "
                                    "safeguard: " + ", ".join(not_listed) + ". Add them to "
                                    "Processors and transfers so the privacy notice names them.",
                                    "FADP art. 19 para. 4, art. 16", WHERE_PROCESSORS))

    contact = (org.get("contact_email") or "").strip()
    sections.append({"title": "Contact and changes", "blocks": [_p(
        "Questions about cookies: " + (contact or todo("contact e-mail")) + ". Version of "
        f"{_date_text(settings.get('effective_date', ''), today)}.")]})
    return {"title": f"Cookie notice of {name}", "sections": sections,
            "findings": _sorted(findings)}


# --- Changes since the last approved version ---------------------------------------------------

def changed_since(approved_at: str, activities: list, processors: list) -> list:
    """RoPA entries and data processors updated after the last approved version."""
    if not approved_at:
        return []
    changed = [f"{a['ref']} {a['name']}" for a in activities
               if (a.get("updated_at") or "") > approved_at]
    changed += [f"{p['ref']} {p['name']}" for p in processors
                if (p.get("updated_at") or "") > approved_at]
    return changed


# --- Export ------------------------------------------------------------------------------------

def to_markdown(notice: dict) -> str:
    lines = [f"# {notice['title']}", ""]
    for section in notice["sections"]:
        lines += [f"## {section['title']}", ""]
        for kind, content in section["blocks"]:
            if kind == "ul":
                lines += [f"- {item}" for item in content] + [""]
            elif kind == "h3":
                lines += [f"### {content}", ""]
            else:
                lines += [content, ""]
    return "\n".join(lines).rstrip() + "\n"


def to_html(notice: dict) -> str:
    def esc(text):
        out = html.escape(str(text))
        return re.sub(r"\[To complete: ([^\]]*)\]", r'<mark>[To complete: \1]</mark>', out)

    parts = ["<!DOCTYPE html>", '<html lang="en"><head><meta charset="utf-8">',
             f"<title>{esc(notice['title'])}</title>",
             "<style>body{font-family:system-ui,sans-serif;max-width:46rem;margin:2rem auto;"
             "padding:0 1rem;line-height:1.55;color:#1f2937}h1{color:#1e3a8a}"
             "h2{color:#1e3a8a;margin-top:2rem}mark{background:#fef3c7}</style>",
             "</head><body>", f"<h1>{esc(notice['title'])}</h1>"]
    for section in notice["sections"]:
        parts.append(f"<h2>{esc(section['title'])}</h2>")
        for kind, content in section["blocks"]:
            if kind == "ul":
                parts.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in content) + "</ul>")
            elif kind == "h3":
                parts.append(f"<h3>{esc(content)}</h3>")
            else:
                parts.append(f"<p>{esc(content)}</p>")
    parts.append("</body></html>")
    return "\n".join(parts)


def to_pdf(notice: dict) -> bytes:
    from fpdf import FPDF  # imported here: only the export needs it

    from registre_export import _latin

    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, _latin(notice["title"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for section in notice["sections"]:
        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 7, _latin(section["title"]), new_x="LMARGIN", new_y="NEXT")
        for kind, content in section["blocks"]:
            if kind == "h3":
                pdf.set_font("Helvetica", "B", 10)
                pdf.multi_cell(0, 6, _latin(content), new_x="LMARGIN", new_y="NEXT")
            elif kind == "ul":
                pdf.set_font("Helvetica", "", 10)
                for item in content:
                    pdf.set_x(pdf.l_margin + 4)
                    pdf.multi_cell(0, 5, _latin(f"- {item}"), new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.set_font("Helvetica", "", 10)
                pdf.multi_cell(0, 5, _latin(content), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, _latin(f"Drafted with Castrum DPO on {datetime.now():%d.%m.%Y}. "
                                "Check and adapt before publishing."),
                   new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
