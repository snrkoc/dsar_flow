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

import notice_texts as nx
import processors as pr
import registre_check as rc
import security_catalogue as sc
import i18n
from i18n import N_

ACTION, CHECK, INFO = pr.ACTION, pr.CHECK, pr.INFO
PRIVACY, COOKIES = "privacy", "cookies"
KINDS = {PRIVACY: N_("Privacy notice"), COOKIES: N_("Cookie notice")}
RULE_VERSION = "2026-12-11"

# Where a finding is fixed: the page or tab the person opens.
WHERE_ROPA_ORG = N_("RoPA, tab Organisation")
WHERE_ROPA = N_("RoPA, tab Activities")
WHERE_PROCESSORS = N_("Processors and transfers")
WHERE_HERE = N_("This page, Notice settings")
WHERE_ADD = N_("RoPA, or this page, Add a processing activity")
WHERE_TEXTS = N_("This page, Texts in the notice language")
WHERE_SECURITY = N_("Security")

LEGAL_BASES = {
    "consent": N_("Consent (GDPR art. 6 para. 1 let. a)"),
    "contract": N_("Contract or steps before a contract (GDPR art. 6 para. 1 let. b)"),
    "legal_obligation": N_("Legal obligation (GDPR art. 6 para. 1 let. c)"),
    "vital_interests": N_("Vital interests (GDPR art. 6 para. 1 let. d)"),
    "public_task": N_("Task in the public interest (GDPR art. 6 para. 1 let. e)"),
    "legitimate_interests": N_("Legitimate interests (GDPR art. 6 para. 1 let. f)"),
}
# The wording used inside the notice, for the people who read it.
LEGAL_BASES_TEXT = nx.LABELS["en"]["legal_bases"]  # other languages: notice_texts.LABELS
ANSWERS = {rc.YES: N_("Yes"), rc.NO: N_("No"), rc.UNSURE: N_("Not sure")}

COOKIE_CATEGORIES = {
    "essential": N_("Essential (needed for the website to work)"),
    "preferences": N_("Preferences (remember your choices)"),
    "statistics": N_("Statistics (count visits and measure use)"),
    "marketing": N_("Marketing (advertising, tracking across websites, social media)"),
}
NON_ESSENTIAL = ("preferences", "statistics", "marketing")
REFUSE_METHODS = {
    "banner": N_("the cookie banner shown on your first visit"),
    "settings_link": N_("the link “Cookie settings” at the bottom of every page"),
    "browser": N_("the settings of your browser (block or delete cookies)"),
}
CONSENT_MODELS = {
    "opt_out": N_("Opt-out: non-essential cookies run until the visitor refuses them"),
    "opt_in": N_("Opt-in: non-essential cookies run only after the visitor agrees"),
}
EU_COOKIE_REFS = N_("Directive 2002/58/EC (ePrivacy) art. 5 para. 3; GDPR art. 4 point 11; "
                  "CJEU C-673/17 Planet49")
CONSENT_HELP = N_("""\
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
management platform). Essential cookies need no choice.""")

COOKIE_FAQ = [
    (N_("What is a cookie banner, and what is a CMP?"),
     N_("The cookie banner is the box a website shows on the first visit to tell visitors about "
     "cookies and let them choose. A CMP (consent management platform) is the tool that shows "
     "the banner, records each visitor's choice and blocks cookies until the choice allows "
     "them. Many website builders include one."), N_("FDPIC cookie guide v1.1, ch. 3.5.2 (note 32) "
     "and 3.11.1")),
    (N_("What is the difference between opt-out and opt-in?"),
     N_("Opt-out: non-essential cookies may run, and visitors can refuse them at any time. Opt-in: "
     "they run only after the visitor clicks to agree. Swiss law requires at least opt-out for "
     "non-essential cookies; opt-in is needed for cookies linked to sensitive data or "
     "high-risk profiling."), N_("LTC art. 45c let. b; FADP art. 6 para. 7; FDPIC cookie guide "
     "v1.1, ch. 3.7.2, 3.10")),
    (N_("And under EU law (GDPR)?"),
     N_("For visitors in the EU, a website may store or read cookies only with the visitor's "
     "consent, given after clear and complete information on the purposes. The only exception "
     "is what is strictly necessary to send a communication or to provide the service the "
     "visitor asked for. Consent must be a clear positive act: a box ticked in advance, which "
     "the visitor must untick, is not consent, whether or not the cookie holds personal data. "
     "The information must also say how long cookies last and whether third parties can "
     "access them. So, if the GDPR applies, choose opt-in."),
     N_("Directive 2002/58/EC art. 5 para. 3; GDPR art. 4 point 11, art. 7; CJEU C-673/17 "
     "Planet49, 1 October 2019")),
    (N_("Which cookies are essential?"),
     N_("Cookies without which the website does not work or is not secure, for example: the "
     "shopping cart, text typed in a form, the login, the language chosen, the cookie that "
     "stores the visitor's choice, load balancing, protection against login attacks and "
     "captcha. There is no binding list. They need no choice, but the cookie notice still "
     "lists them."), N_("FDPIC cookie guide v1.1, ch. 3.5.2")),
    (N_("How must refusing work?"),
     N_("The way to refuse must be easy to see on the first visit and on later visits, and take "
     "only a few clicks, for example a button in the banner and a link “Cookie settings” at "
     "the bottom of every page."), N_("FDPIC cookie guide v1.1, ch. 3.9")),
    (N_("Do we need a banner for visitor statistics?"),
     N_("Statistics are easier to justify when the data is anonymised at once, for example with a "
     "tool that keeps no full IP address. Visitors must still be told and be able to refuse."),
     N_("FDPIC cookie guide v1.1, ch. 3.8.2; LTC art. 45c let. b")),
]

PRIVACY_DEFAULTS = {"website": "", "contact": "", "other_sources": rc.UNSURE,
                    "sources_text": "", "automated": rc.UNSURE, "automated_text": "",
                    "legal_bases": {}, "effective_date": "", "scope_ids": [],
                    "audience": "", "law_forum": "", "language": "", "text_overrides": {},
                    "edited": {}}
COOKIE_DEFAULTS = {"website": "", "cookies": [], "refuse": [], "consent_model": "opt_out",
                   "opt_out_reason": "",
                   "sensitive_site": rc.UNSURE, "profiling": rc.UNSURE, "effective_date": "",
                   "language": "", "text_overrides": {}, "edited": {}}


def settings_with_defaults(kind: str, settings: dict | None) -> dict:
    defaults = PRIVACY_DEFAULTS if kind == PRIVACY else COOKIE_DEFAULTS
    merged = {key: (value.copy() if isinstance(value, (dict, list)) else value)
              for key, value in defaults.items()}
    merged.update({k: v for k, v in (settings or {}).items() if k in defaults})
    return merged


def todo(what: str, lang: str = "en") -> str:
    """Placeholder that shows in the draft where information is missing."""
    return nx.TEXTS.get(lang, nx.TEXTS["en"])["todo"].format(what=what)


# The placeholder in every notice language ("[To complete: ...]", "[À compléter : ...]").
TODO_PATTERN = re.compile(r"\[(?:To complete|À compléter) ?: ([^\]]*)\]")


def finding(level: str, text: str, reference: str, where: str = "",
            fixes: list | None = None) -> dict:
    """fixes: what the person can fill in at once to solve it (the page opens a pop-up):
    {"type": "org" | "activity" | "activity_add" | "setting" | "processor" | "processor_add"
    | "processor_link", "fields": [...], "id": record id or None}."""
    return {"level": level, "text": text, "reference": reference, "where": where,
            "fixes": fixes or []}


def fix(kind: str, fields: tuple = (), record_id=None) -> dict:
    return {"type": kind, "fields": list(fields), "id": record_id}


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


# --- Notice language and texts entered in another language ------------------------------------

# Short words that show the language of a free text. A rough hint, not a translation: the
# person decides. Accented letters typical of French also count for French.
_WORDS = {
    "en": set("the and of to for with our we is are by from on at after until end year years "
              "month months members membership management donors volunteers staff events "
              "accounting their this that be or as in name names address phone birth date "
              "count visits then keep kept send".split()),
    "fr": set("le la les de des du et pour avec nous notre nos est sont par sur au aux après "
              "jusqu fin an ans mois membres gestion donateurs dons bénévoles personnel "
              "événements comptabilité leur leurs ce cette une un ou dans nom noms adresse "
              "téléphone naissance compter visites puis conserver envoyer".split()),
}
_FRENCH_LETTERS = re.compile(r"[éèêàâçùûôîœ]", re.IGNORECASE)


def text_language(text: str) -> str:
    """"en", "fr" or "" (cannot tell) for a free text, from its short words."""
    words = re.findall(r"[a-zà-ÿœ]+", (text or "").casefold())
    scores = {lang: sum(w in vocab for w in words) for lang, vocab in _WORDS.items()}
    scores["fr"] += len(_FRENCH_LETTERS.findall(text or ""))
    best = max(scores, key=scores.get)
    if scores[best] == 0 or list(scores.values()).count(scores[best]) > 1:
        return ""
    return best


def notice_language(settings: dict, org: dict | None = None) -> str:
    """The language chosen for the notice, else the organisation's document language
    (its own choice, else French for a French-speaking canton), else English."""
    org = dict(org or {})
    lang = ((settings or {}).get("language") or org.get("document_language")
            or i18n.document_default(org.get("canton")))
    return lang if lang in nx.LANGUAGES else "en"


def overrides_for(settings: dict, lang: str) -> dict:
    """{original: text in the notice language} for one language, from the notice settings."""
    rows = ((settings or {}).get("text_overrides") or {}).get(lang) or []
    return {(r.get("original") or "").strip(): (r.get("text") or "").strip()
            for r in rows if (r.get("original") or "").strip() and (r.get("text") or "").strip()}


class _FreeText:
    """Inserts a free text as entered, or the wording the person gave for the notice language,
    and remembers texts that look like another language."""

    def __init__(self, settings: dict, lang: str):
        self.lang, self.overrides = lang, overrides_for(settings, lang)
        self.foreign, self.seen = [], []

    def __call__(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            return text
        if text not in self.seen:
            self.seen.append(text)
        if text in self.overrides:
            return self.overrides[text]
        detected = text_language(text)
        if detected and detected != self.lang and text not in self.foreign:
            self.foreign.append(text)
        return text

    def finding(self) -> dict | None:
        if not self.foreign:
            return None
        shown = ", ".join(f"“{t[:40]}{'…' if len(t) > 40 else ''}”" for t in self.foreign[:4])
        more = f" and {len(self.foreign) - 4} more" if len(self.foreign) > 4 else ""
        return finding(CHECK, i18n.fmt(N_('{foreign} text(s) entered in the RoPA or on this page seem not to be in {value}: {shown}{more}. Give the wording for the notice under Texts in the notice language.'), foreign=len(self.foreign), value=nx.LANGUAGES[self.lang], shown=shown, more=more),
                       N_("OPDo art. 13"), WHERE_TEXTS)


# --- Privacy notice ----------------------------------------------------------------------------

def privacy_notice(org: dict, activities: list, processors: list, settings: dict,
                   today: date | None = None, security_areas: list | None = None) -> dict:
    """Draft privacy notice: {"title", "lang", "sections": [{"title", "blocks"}], "findings",
    "foreign_texts"}.

    Blocks are ("p", text), ("ul", [items]) or ("h3", text). Findings are dicts with level,
    text, reference and where (most urgent first). Rules only suggest; a person decides.
    The notice is written in the language of settings["language"]; findings stay in English.
    security_areas: area keys of the Security module answered Yes (security.notice_areas);
    None keeps the old RoPA tick boxes (before the Security module existed).
    """
    today = today or date.today()
    org = dict(org)
    settings = settings_with_defaults(PRIVACY, settings)
    lang = notice_language(settings, org)
    T, L = nx.TEXTS[lang], nx.LABELS[lang]
    free = _FreeText(settings, lang)

    def todo_(key: str) -> str:
        return todo(T[key], lang)

    gdpr = gdpr_applies(org)
    findings, sections = [], []
    included = included_activities(activities, settings.get("scope_ids"))
    name = org.get("name") or todo_("todo_name")

    # Introduction: scope and applicable law (course checklist: "périmètre", "droit applicable")
    website = (settings.get("website") or "").strip()
    intro = T["intro"].format(name=name, laws=T["laws_both"] if gdpr else T["laws_fadp"],
                              site=T["intro_site"].format(website=website) if website else "")
    audience = free(settings.get("audience"))
    blocks = [_p(intro)]
    if audience:
        blocks.append(_p(T["audience"].format(audience=audience)))
    if settings.get("scope_ids"):
        blocks.append(_p(T["scope"]))
    sections.append({"title": T["s_about"], "blocks": blocks})
    if (org.get("gdpr_applies") or rc.UNSURE) == rc.UNSURE:
        findings.append(finding(CHECK, N_("It is not recorded whether the GDPR applies. If it does, "
                                "the notice needs more items, such as the legal basis of each "
                                "activity."), N_("GDPR art. 3, 13 and 14"), WHERE_ROPA_ORG,
                                [fix("org", ("gdpr_applies",))]))

    # 1. Data controller (FADP art. 19 para. 2 let. a)
    address = _address(org)
    contact = " · ".join(p for p in (org.get("contact_email"), org.get("contact_phone")) if p)
    lines = [f"{name}", address or todo_("todo_address"),
             T["contact"].format(contact=contact) if contact else todo_("todo_contact")]
    if not address:
        findings.append(finding(ACTION, N_("The postal address of the organisation is missing."),
                                N_("FADP art. 19 para. 2 let. a"), WHERE_ROPA_ORG,
                                [fix("org", ("address", "postcode", "town"))]))
    elif not (org.get("address") or "").strip():
        findings.append(finding(CHECK, N_("The street address of the organisation is missing."),
                                N_("FADP art. 19 para. 2 let. a"), WHERE_ROPA_ORG,
                                [fix("org", ("address", "postcode", "town"))]))
    if not contact:
        findings.append(finding(ACTION, N_("No e-mail or phone of the organisation is recorded."),
                                N_("FADP art. 19 para. 2 let. a"), WHERE_ROPA_ORG,
                                [fix("org", ("contact_email", "contact_phone"))]))
    blocks = [_p(T["controller_is"]), _ul(lines)]
    adviser = " · ".join(p for p in (org.get("adviser_name"), org.get("adviser_company"),
                                     org.get("adviser_email")) if p)
    if adviser:
        blocks.append(_p(T["adviser"].format(adviser=adviser)))
    if gdpr and (org.get("eu_representative") or "").strip():
        blocks.append(_p(T["eu_rep"].format(rep=org["eu_representative"].strip())))
    sections.append({"title": T["s_controller"], "blocks": blocks})

    # 2. Activities, purposes, data (FADP art. 19 para. 2 let. b, para. 3; GDPR 13/14 para. 1)
    blocks = []
    if not included:
        blocks.append(_p(todo_("todo_purposes")))
        findings.append(finding(ACTION, N_("No processing activity recorded yet, so the notice "
                                "cannot say why you process data."),
                                N_("FADP art. 19 para. 2 let. b"), WHERE_ADD,
                                [fix("activity_add")]))
    else:
        blocks.append(_p(T["purposes_intro"]))
    consent_used = False
    consent_basis = set()  # consent chosen here as the legal basis, not ticked in the RoPA
    for activity in included:
        blocks.append(_h3(free(activity["name"])))
        purpose = free(activity.get("purpose")) or todo_("todo_purpose")
        subs = [free(sub) for sub in activity.get("sub_purposes", []) if sub]
        items = [T["purpose"].format(purpose=purpose)
                 + (T["purpose_subs"].format(subs="; ".join(subs)) if subs else "")]
        subjects = [L["subjects"].get(s, s) for s in activity.get("data_subjects", [])
                    if s != "other"]
        if activity.get("data_subjects_note"):
            subjects.append(free(activity["data_subjects_note"]))
        items.append(T["people"].format(people=", ".join(subjects) if subjects
                                        else todo_("todo_people")))
        data = [free(row.get("description")) or L["categories"].get(row.get("category"), "")
                for row in activity.get("data_categories", [])]
        data = [d for d in data if d]
        items.append(T["data"].format(data="; ".join(data) if data else todo_("todo_data")))
        if not data:
            findings.append(finding(CHECK, i18n.fmt(N_('{ref} “{name}”: no data categories recorded.'), ref=activity['ref'], name=activity['name']), N_("FADP art. 19 para. 3"), WHERE_ROPA,
                                    [fix("activity", ("data_categories",), activity["id"])]))
        sensitive = [L["sensitive"].get(s, s) for s in activity.get("sensitive", [])]
        if sensitive:
            items.append(T["sensitive"].format(items=", ".join(sensitive).lower()))
        if gdpr:
            choice = settings["legal_bases"].get(str(activity["id"])) or {}
            basis = choice.get("basis") or ""
            if basis in L["legal_bases"]:
                text = T["basis"].format(basis=L["legal_bases"][basis])
                if basis == "legitimate_interests":
                    interest = free(choice.get("interest"))
                    text += T["basis_interest"].format(interest=interest or todo_("todo_interest"))
                    if not interest:
                        findings.append(finding(
                            ACTION, i18n.fmt(N_('{ref}: name the legitimate interest.'), ref=activity['ref']),
                            N_("GDPR art. 13 para. 1 let. d, art. 14 para. 2 let. b"), WHERE_HERE,
                            [fix("setting", ("legal_basis",), activity["id"])]))
                consent_used = consent_used or basis == "consent"
                items.append(text + ".")
                if basis == "consent" and activity.get("consent") != "yes":
                    consent_basis.add(activity["id"])
            else:
                items.append(T["basis"].format(basis=todo_("todo_basis")))
                findings.append(finding(ACTION, i18n.fmt(N_('{ref} “{name}”: choose the legal basis.'), ref=activity['ref'], name=activity['name']),
                                        N_("GDPR art. 13 para. 1 let. c, art. 14 para. 1 let. c"),
                                        WHERE_HERE,
                                        [fix("setting", ("legal_basis",), activity["id"])]))
        blocks.append(_ul(items))
        gaps = rc.consent_gaps(activity, activity["id"] in consent_basis)
        if gaps:
            findings.append(finding(
                CHECK, i18n.fmt(N_("{ref} “{name}” is based on consent: record {fields}. Only "
                                   "where the records are, not the list of people."),
                                ref=activity["ref"], name=activity["name"],
                                fields=i18n.Joined(", ", [rc.CONSENT_FIELDS[g] for g in gaps])), rc.CONSENT_REFERENCE, WHERE_ROPA,
                [fix("activity", ("consent", *gaps), activity["id"])]))
    left_out = [a for a in activities if a.get("role") == "processor"]
    if left_out:
        findings.append(finding(INFO, i18n.fmt(
            N_("{count} RoPA activity is done as a data processor for others and not in this "
               "notice: the data controller informs those people.") if len(left_out) == 1 else
            N_("{count} RoPA activities are done as a data processor for others and not in this "
               "notice: the data controller informs those people."), count=len(left_out)), N_("FADP art. 19 para. 1"),
                                WHERE_ROPA))
    sections.append({"title": T["s_purposes"], "blocks": blocks})

    # 3. Where the data comes from (FADP art. 19 para. 3 and 5; GDPR art. 14 para. 2 let. f)
    other = settings.get("other_sources")
    blocks = [_p(T["sources_direct"])]
    if other == rc.YES:
        source = free(settings.get("sources_text"))
        blocks.append(_p(T["sources_other"].format(sources=source or todo_("todo_sources"))))
        if not source:
            findings.append(finding(ACTION, N_("Say from which sources you receive data about "
                                    "people."), "FADP art. 19 para. 3; GDPR art. 14 para. 2 "
                                    "let. f", WHERE_HERE,
                                    [fix("setting", ("other_sources", "sources_text"))]))
        findings.append(finding(INFO, N_("Data received from others: people must be informed at "
                                "the latest one month after you get it, or when you pass it on "
                                "if that is earlier."), N_("FADP art. 19 para. 5"), ""))
    elif other == rc.UNSURE:
        findings.append(finding(CHECK, N_("Do you receive data about people from others (for "
                                "example a partner, an authority, a public source)?"),
                                N_("FADP art. 19 para. 3 and 5"), WHERE_HERE,
                                [fix("setting", ("other_sources", "sources_text"))]))
    sections.append({"title": T["s_sources"], "blocks": blocks})

    # 4. Recipients (FADP art. 19 para. 2 let. c)
    blocks, items = [], []
    for activity in included:
        for row in activity.get("recipients", []):
            if row.get("type") in ("processors", "abroad"):
                continue  # named below from the list of data processors and transfers
            label = free(row.get("detail")) or L["recipients"].get(row.get("type"), "")
            if label and label not in items:
                items.append(label)
    included_ids = {a["id"] for a in included}
    used = [p for p in processors if not p.get("activity_ids")
            or set(p["activity_ids"]) & included_ids]
    if items:
        blocks += [_p(T["recipients_intro"]), _ul(items)]
    if used:
        blocks += [_p(T["processors_intro"]),
                   _ul([f"{p['name']} ({free(p.get('service')) or L['services'].get(p.get('service_type'), '')})"
                        for p in used])]
    if not blocks:
        blocks.append(_p(T["no_recipients"]))
        findings.append(finding(CHECK, N_("No recipient and no data processor recorded. Most "
                                "organisations use at least e-mail, cloud or accounting "
                                "services."), N_("FADP art. 19 para. 2 let. c"), WHERE_PROCESSORS,
                                [fix("processor_add")]))
    for activity in included:
        named_processors = any(r.get("type") == "processors" for r in activity.get("recipients",
                                                                                   []))
        linked = [p for p in processors if activity["id"] in (p.get("activity_ids") or [])]
        if named_processors and not linked:
            findings.append(finding(CHECK, i18n.fmt(N_('{ref} names data processors as recipients, but none is linked to it in Processors and transfers.'), ref=activity['ref']), N_("FADP art. 19 para. 2 let. c"),
                                    WHERE_PROCESSORS,
                                    [fix("processor_link", (), activity["id"])]))
    sections.append({"title": T["s_recipients"], "blocks": blocks})

    # 5. Disclosure abroad (FADP art. 19 para. 4; GDPR art. 13 para. 1 let. f)
    relevant_processors = used
    rows = pr.disclosures_abroad(relevant_processors, included)
    countries = {}
    for row in rows:
        countries.setdefault(row["country"], []).append(row)
    blocks = []
    if countries:
        blocks.append(_p(T["abroad_intro"]))
        items = []
        for country, country_rows in countries.items():
            recipients = ", ".join(sorted({r["recipient"] for r in country_rows if r["recipient"]}))
            status, _note = rc.adequacy(country)
            safeguards = {r["safeguard"] for r in country_rows if r["safeguard"]
                          and r["safeguard"] != "adequacy"}
            if status == "adequate":
                protection = T["adequate"]
            elif safeguards:
                protection = T["protected_by"].format(safeguards="; ".join(
                    _safeguard_text(s, lang) for s in sorted(safeguards)))
            else:
                protection = todo_("todo_safeguard")
            for row in country_rows:
                if row["level"] in (ACTION, CHECK):
                    source = next((p for p in relevant_processors
                                   if row["source"] == f"Data processor {p['ref']}"), None)
                    findings.append(finding(row["level"], row["note"], N_("FADP art. 19 para. 4, "
                                            "art. 16 and 17"), WHERE_PROCESSORS,
                                            [fix("processor", ("safeguard",), source["id"])]
                                            if source else []))
            items.append(nx.country_name(country, lang)
                         + (f" ({recipients})" if recipients else "") + T["colon"]
                         + f"{protection}.")
        blocks.append(_ul(items))
        if any(r["safeguard"] and r["safeguard"] != "adequacy" for r in rows):
            blocks.append(_p(T["safeguard_copy"]))
    else:
        blocks.append(_p(T["not_abroad"]))
    unknown = [p for p in relevant_processors if pr.abroad_status(p) == pr.UNKNOWN]
    if unknown:
        findings.append(finding(CHECK, i18n.fmt(N_(
                                    "Country of storage not recorded for: {names}. The notice "
                                    "cannot yet say whether data goes abroad."),
                                    names=", ".join(p["name"] for p in unknown)),
                                N_("FADP art. 19 para. 4"), WHERE_PROCESSORS,
                                [fix("processor", ("hosting_country",), p["id"])
                                 for p in unknown]))
    possibly = [p for p in relevant_processors if pr.abroad_status(p) == pr.POSSIBLY_ABROAD]
    if possibly:
        findings.append(finding(CHECK, i18n.fmt(N_(
                                    "Data stored in Switzerland by a foreign provider: {names}. "
                                    "The FDPIC considers possible access from abroad as a "
                                    "disclosure abroad; decide with the provider's contract "
                                    "whether to name the country."),
                                    names=", ".join(p["name"] for p in possibly)), N_("FADP art. 19 para. 4"), WHERE_PROCESSORS))
    sections.append({"title": T["s_abroad"], "blocks": blocks})

    # 6. Retention (FADP art. 6 para. 4; GDPR art. 13 para. 2 let. a)
    items, missing = [], []
    for activity in included:
        periods = [free(r.get("retention")) for r in activity.get("data_categories", [])
                   if (r.get("retention") or "").strip()]
        periods = list(dict.fromkeys(periods))
        activity_name = free(activity["name"])
        if periods:
            items.append(activity_name + T["colon"] + "; ".join(periods))
        else:
            items.append(activity_name + T["colon"] + todo_("todo_retention"))
            missing.append(activity)
    blocks = [_p(T["retention_intro"])]
    if items:
        blocks.append(_ul(items))
    if missing:
        findings.append(finding(ACTION if gdpr else CHECK, i18n.fmt(N_(
                                    "Retention period missing for: {refs} (RoPA, section Data, "
                                    "column Retention)."), refs=", ".join(a["ref"] for a in missing)),
                                N_("GDPR art. 13 para. 2 let. a") if gdpr else
                                N_("FADP art. 6 para. 4, art. 25 para. 2 let. d"), WHERE_ROPA,
                                [fix("activity", ("retention",), a["id"]) for a in missing]))
    sections.append({"title": T["s_retention"], "blocks": blocks})

    # Security (FADP art. 8; in the course checklist, not a minimum of art. 19). Only the kinds
    # of measures from the Security module, never details or gaps.
    measures = []
    if security_areas is not None:
        names = sc.AREA_NOTICE.get(lang, sc.AREA_NOTICE["en"])
        measures = [names[key] for key in security_areas if key in names]
    else:
        for activity in included:
            for key in activity.get("security", []):
                label = L["security"].get(key, "")
                if key != "other" and label and label not in measures:
                    measures.append(label)
    blocks = [_p(T["security_intro"] + (T["security_list"] if measures else "."))]
    if measures:
        blocks.append(_ul(measures))
    elif included and security_areas is not None:
        findings.append(finding(CHECK, N_("No security measure confirmed in Security (answer Yes "
                                "to at least the essential measures)."), N_("FADP art. 8"),
                                WHERE_SECURITY))
    elif included:
        findings.append(finding(CHECK, N_("No security measure recorded in the RoPA activities "
                                "(section Security measures)."), N_("FADP art. 8"), WHERE_ROPA,
                                [fix("activity", ("security",), a["id"]) for a in included]))
    sections.append({"title": T["s_security"], "blocks": blocks})

    # 7. Rights (FADP art. 25, 28, 30, 32, 49; GDPR art. 7, 15-18, 20, 21, 77)
    request_contact = contact_for_requests(org, settings)
    if not request_contact:
        findings.append(finding(ACTION, N_("No contact where people can send their requests."),
                                N_("FADP art. 19 para. 2"), WHERE_HERE,
                                [fix("setting", ("contact",))]))
    blocks = [_p(T["rights_intro"]), _ul(list(T["rights"]))]
    if gdpr:
        gdpr_items = [T["gdpr_rights"]]
        if consent_used:
            gdpr_items.append(T["gdpr_withdraw"])
        gdpr_items.append(T["gdpr_complaint"])
        blocks += [_p(T["gdpr_rights_intro"]), _ul(gdpr_items)]
    blocks.append(_p(T["rights_contact"].format(
        contact=request_contact or todo_("todo_request_contact"))))
    sections.append({"title": T["s_rights"], "blocks": blocks})

    # 8. Automated decisions (FADP art. 21; GDPR art. 13 para. 2 let. f)
    automated = settings.get("automated")
    if automated == rc.YES:
        text = free(settings.get("automated_text"))
        blocks = [_p(T["automated_yes"].format(text=text or todo_("todo_automated_text")))]
        if not text:
            findings.append(finding(ACTION, N_("Describe the automated decisions."),
                                    N_("FADP art. 21 para. 1; GDPR art. 13 para. 2 let. f"),
                                    WHERE_HERE, [fix("setting", ("automated", "automated_text"))]))
    elif automated == rc.NO:
        blocks = [_p(T["automated_no"])]
    else:
        blocks = [_p(todo_("todo_automated"))]
        findings.append(finding(CHECK, N_("Confirm that no decision is taken solely by a "
                                    "computer (for example automatic rejection of an "
                                    "application)."), N_("FADP art. 21 para. 1"), WHERE_HERE,
                                [fix("setting", ("automated", "automated_text"))]))
    sections.append({"title": T["s_automated"], "blocks": blocks})

    # Website and cookies, law and forum (optional), entry into force and changes
    if website:
        sections.append({"title": T["s_website"],
                         "blocks": [_p(T["website"].format(website=website))]})
        findings.append(finding(INFO, N_("Link the cookie notice from the website and from this "
                                "section."), N_("LTC art. 45c let. b"), N_("Tab Cookie notice")))
    law_forum = free(settings.get("law_forum"))
    if law_forum:
        sections.append({"title": T["s_law"], "blocks": [_p(law_forum)]})
    sections.append({"title": T["s_changes"], "blocks": [_p(T["changes"].format(
        date=_date_text(settings.get("effective_date", ""), today)))]})

    for number, section in enumerate(sections[1:], start=1):  # numbered after the introduction
        section["title"] = f"{number}. {section['title']}"
    language_finding = free.finding()
    if language_finding:
        findings.append(language_finding)
    return {"title": T["privacy_title"].format(of_name=nx.of_name(name, lang)), "lang": lang, "sections": sections,
            "findings": _sorted(findings), "foreign_texts": free.foreign,
            "free_texts": free.seen}


def _safeguard_text(key: str, lang: str = "en") -> str:
    return nx.LABELS[lang]["safeguards"].get(key, rc.SAFEGUARDS.get(key, key))

# Questions to ask before writing a privacy notice (course checklist, Prof. S. Métille, UNIL,
# "Protection des données"): (question, where the tool takes the answer from).
GUIDED_QUESTIONS = [
    ("scope", N_("What is the scope and purpose of the notice?"), WHERE_HERE),
    ("law", N_("Which law applies (FADP, GDPR)?"), WHERE_ROPA_ORG),
    ("controller", N_("Who processes the data?"), WHERE_ROPA_ORG),
    ("data", N_("Which data and which people?"), WHERE_ROPA),
    ("purposes", N_("For which purposes?"), WHERE_ROPA),
    ("basis", N_("On which legal basis (GDPR)?"), WHERE_HERE),
    ("processors", N_("Which data processors and other recipients?"), WHERE_PROCESSORS),
    ("retention", N_("How long is the data kept?"), WHERE_ROPA),
    ("security", N_("How is the data protected?"), WHERE_SECURITY),
    ("abroad", N_("Is data sent abroad, and on which basis?"), WHERE_PROCESSORS),
    ("rights", N_("Which rights do people have and where do they write?"), WHERE_HERE),
    ("other", N_("Other: sources, automated decisions, cookies, law and forum, entry into force"),
     WHERE_HERE),
]
QUESTION_TOPICS = {  # full references or words of a finding that belong to a question
    "law": ("GDPR art. 3",), "controller": ("FADP art. 19 para. 2 let. a",),
    "data": ("data categ", "No processing activity"),
    "purposes": ("FADP art. 19 para. 2 let. b",),
    "basis": ("GDPR art. 13 para. 1 let. c", "GDPR art. 13 para. 1 let. d", "GDPR art. 7"),
    "processors": ("FADP art. 19 para. 2 let. c",), "retention": ("Retention period",),
    "security": ("FADP art. 8",), "abroad": ("FADP art. 19 para. 4",),
    "rights": ("contact where people",),
    "other": ("para. 5", "para. 3 and 5", "art. 21", "45c", "sources"),
}


def _checklist(notice: dict, questions: list, topics: dict) -> list:
    """Questions with their status: "open" if a finding of level action or check belongs to
    it, else "answered". Each row keeps its findings (notes included) and what to fill in."""
    rows = []
    for key, question, where in questions:
        words = topics.get(key, ())
        related = [f for f in notice["findings"]
                   if any(w in f["reference"] or w in f["text"] for w in words)]
        open_ones = [f for f in related if f["level"] in (ACTION, CHECK)]
        fixes = []
        for item in open_ones:
            fixes += [f for f in item.get("fixes", []) if f not in fixes]
        rows.append({"key": key, "question": question, "where": where,
                     "status": "open" if open_ones else "answered",
                     "detail": i18n.Joined("; ", [f["text"] for f in open_ones]), "fixes": fixes,
                     "findings": related})
    return rows


def guided_checklist(notice: dict, settings: dict) -> list:
    """The course questions for the privacy notice. Scope is answered once the audience or
    the activities covered are set."""
    settings = settings_with_defaults(PRIVACY, settings)
    rows = _checklist(notice, GUIDED_QUESTIONS, QUESTION_TOPICS)
    done = bool((settings.get("audience") or "").strip() or settings.get("scope_ids"))
    rows[0].update({"status": "answered" if done else "open",
                    "detail": "" if done else N_("Say who the notice is for."),
                    "fixes": [] if done else [fix("setting", ("audience", "scope_ids"))]})
    return rows


# The same kind of questions for the cookie notice (LTC art. 45c let. b; FDPIC cookie guide).
COOKIE_QUESTIONS = [
    ("website", N_("Which website does the notice cover?"), WHERE_HERE),
    ("cookies", N_("Which cookies and tools does it use, why and for how long?"), WHERE_HERE),
    ("refuse", N_("How can visitors refuse non-essential cookies?"), WHERE_HERE),
    ("consent", N_("Opt-in or opt-out?"), WHERE_HERE),
    ("abroad", N_("Do cookies send data abroad?"), WHERE_PROCESSORS),
]
COOKIE_TOPICS = {
    "website": ("address of the website",),
    "cookies": ("List the cookies", "Give the purpose", "Choose a category",
                "how long these cookies"),
    "refuse": ("refuse the non-essential", "Make refusing"),
    "consent": ("sensitive subjects", "Answer whether", "Opt-out chosen",
                "The GDPR applies: for visitors"),
    "abroad": ("tools abroad", "countries that need a safeguard"),
}


def cookie_checklist(notice: dict) -> list:
    return _checklist(notice, COOKIE_QUESTIONS, COOKIE_TOPICS)


def unassigned(notice: dict, rows: list) -> list:
    """Findings that belong to no question (shown apart, e.g. texts in another language)."""
    assigned = {id(f) for row in rows for f in row["findings"]}
    return [f for f in notice["findings"] if id(f) not in assigned]


# --- Cookie notice -----------------------------------------------------------------------------

def opt_out_error(org: dict, model: str, reason: str) -> str:
    """Opt-out stays possible when the GDPR applies (a person decides, e.g. the website does not
    address visitors in the EU), but only with a reason, which goes into the journal."""
    if gdpr_applies(org) and model == "opt_out" and not (reason or "").strip():
        return N_("The GDPR applies, so opt-in is the rule for visitors in the EU. To keep "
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
    lang = notice_language(settings, org)
    T, L = nx.TEXTS[lang], nx.LABELS[lang]
    free = _FreeText(settings, lang)

    def todo_(key: str) -> str:
        return todo(T[key], lang)

    cookies = clean_cookie_rows(settings.get("cookies"))
    findings, sections = [], []
    name = org.get("name") or todo_("todo_name")
    website = (settings.get("website") or "").strip()
    if not website:
        findings.append(finding(ACTION, N_("Enter the address of the website."),
                                N_("LTC art. 45c let. b"), WHERE_HERE))

    sections.append({"title": T["c_s_what"], "blocks": [_p(T["c_what"].format(
        name=name, website=website or todo_("todo_website")))]})

    non_essential = [c for c in cookies if c["category"] in NON_ESSENTIAL]
    blocks = []
    if not cookies:
        blocks.append(_p(todo_("todo_cookies")))
        findings.append(finding(CHECK, N_("List the cookies and tools of the website (for "
                                "example with the developer tools of the browser or a cookie "
                                "scanner)."), N_("LTC art. 45c let. b"), WHERE_HERE))
    for category in COOKIE_CATEGORIES:
        rows = [c for c in cookies if c["category"] == category]
        if not rows:
            continue
        blocks.append(_h3(L["cookie_categories"][category]))
        items = []
        for c in rows:
            country = nx.country_name(c["country"], lang)
            provider = c["provider"] + (f", {country}" if country else "")
            text = c["name"] + (f" ({provider})" if provider else "") + T["colon"] + (
                free(c["purpose"]) or todo_("todo_purpose"))
            if c["duration"]:
                text += T["c_kept"].format(duration=free(c["duration"]))
            items.append(text)
            if not c["purpose"]:
                findings.append(finding(ACTION, i18n.fmt(N_('Give the purpose of “{name}”.'), name=c['name']),
                                        N_("LTC art. 45c let. b"), WHERE_HERE))
        blocks.append(_ul(items))
    uncategorised = [c["name"] for c in cookies if not c["category"]]
    if uncategorised:
        findings.append(finding(ACTION, i18n.fmt(N_("Choose a category for: {names}."), names=", ".join(uncategorised)),
                                N_("LTC art. 45c let. b"), WHERE_HERE))
    sections.append({"title": T["c_s_used"], "blocks": blocks})

    # Choice: refuse (LTC art. 45c let. b) or consent (FADP art. 6 para. 7)
    refuse = [L["refuse"][k] for k in settings.get("refuse", []) if k in REFUSE_METHODS]
    model = settings.get("consent_model") or "opt_out"
    blocks = [_p(T["c_essential"])]
    if non_essential:
        methods = T["or"].join(refuse)
        if model == "opt_in":
            blocks.append(_p(T["c_opt_in"].format(
                how=T["c_opt_in_how"].format(methods=methods) if refuse else "")))
        else:
            blocks.append(_p(T["c_opt_out"].format(methods=methods or todo_("todo_refuse"))))
        if not refuse:
            findings.append(finding(ACTION, N_("Say how visitors can refuse the non-essential "
                                    "cookies (banner, settings link)."), N_("LTC art. 45c let. b"),
                                    WHERE_HERE))
        findings.append(finding(INFO, N_("Make refusing visible on the first and on later visits, "
                                "in a few clicks."), N_("FDPIC cookie guide v1.1, ch. 3.9"), ""))
        risky = [k for k in ("sensitive_site", "profiling") if settings.get(k) == rc.YES]
        if risky and model != "opt_in":
            findings.append(finding(ACTION, N_("The website deals with sensitive subjects or its "
                                    "cookies build profiles across websites: ask for express "
                                    "consent (opt-in) before setting non-essential cookies."),
                                    N_("FADP art. 6 para. 7; FDPIC cookie guide v1.1, ch. 3.10"),
                                    WHERE_HERE))
        for key, question in (("sensitive_site", N_("whether the website deals with health, "
                               "religion, politics, trade unions or social aid")),
                              ("profiling", N_("whether cookies of other providers follow "
                               "visitors across websites (advertising profiles)"))):
            if settings.get(key) == rc.UNSURE:
                findings.append(finding(CHECK, f"Answer {question}.",
                                        N_("FADP art. 6 para. 7; FDPIC cookie guide v1.1, ch. 3.10"),
                                        WHERE_HERE))
        reason = (settings.get("opt_out_reason") or "").strip()
        if gdpr_applies(org) and model != "opt_in" and reason:
            findings.append(finding(CHECK, i18n.fmt(N_('Opt-out chosen although the GDPR applies. Reason given: {reason}'), reason=reason), EU_COOKIE_REFS, WHERE_HERE))
        elif gdpr_applies(org) and model != "opt_in":
            findings.append(finding(ACTION, N_("The GDPR applies: for visitors in the EU, "
                                    "non-essential cookies need prior consent (opt-in), with no "
                                    "box ticked in advance."), EU_COOKIE_REFS, WHERE_HERE))
        if gdpr_applies(org):
            no_duration = [c["name"] for c in non_essential if not c["duration"]]
            if no_duration:
                findings.append(finding(CHECK, i18n.fmt(N_("Say how long these cookies are kept: "
                                                               "{names}."),
                                                            names=", ".join(no_duration)),
                                        N_("CJEU C-673/17 Planet49, point 3 of the ruling"),
                                        WHERE_HERE))
        stats_abroad = [c["name"] for c in cookies if c["category"] == "statistics"
                        and c["country"] and not pr.is_switzerland(c["country"])]
        if stats_abroad:
            findings.append(finding(INFO, i18n.fmt(N_(
                                    "Statistics tools abroad: {names}. Anonymised statistics, "
                                    "or a Swiss tool, reduce the risk."),
                                    names=", ".join(stats_abroad)), N_("FDPIC cookie guide v1.1, ch. 3.8.2"), ""))
    sections.append({"title": T["c_s_choice"], "blocks": blocks})

    # Providers abroad (FADP art. 19 para. 4)
    abroad = {}
    for c in cookies:
        if c["country"] and not pr.is_switzerland(c["country"]):
            abroad.setdefault(c["country"], set()).add(c["provider"] or c["name"])
    if abroad:
        items = [nx.country_name(country, lang) + T["colon"] + ", ".join(sorted(names))
                 for country, names in abroad.items()]
        sections.append({"title": T["c_s_abroad"], "blocks": [
            _p(T["c_abroad"]), _ul(items), _p(T["c_abroad_more"])]})
        not_listed = [country for country in abroad if rc.adequacy(country)[0] != "adequate"]
        if not_listed:
            findings.append(finding(CHECK, i18n.fmt(N_(
                                    "Cookie providers in countries that need a safeguard: "
                                    "{countries}. Add them to Processors and transfers so the "
                                    "privacy notice names them."),
                                    countries=", ".join(not_listed)),
                                    N_("FADP art. 19 para. 4, art. 16"), WHERE_PROCESSORS))

    contact = (org.get("contact_email") or "").strip()
    sections.append({"title": T["c_s_contact"], "blocks": [_p(T["c_contact"].format(
        contact=contact or todo_("todo_email"),
        date=_date_text(settings.get("effective_date", ""), today)))]})
    language_finding = free.finding()
    if language_finding:
        findings.append(language_finding)
    return {"title": T["cookie_title"].format(of_name=nx.of_name(name, lang)), "lang": lang, "sections": sections,
            "findings": _sorted(findings), "foreign_texts": free.foreign,
            "free_texts": free.seen}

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
        if section["title"]:
            lines += [f"## {section['title']}", ""]
        for kind, content in section["blocks"]:
            if kind == "ul":
                lines += [f"- {item}" for item in content] + [""]
            elif kind == "h3":
                lines += [f"### {content}", ""]
            else:
                lines += [content, ""]
    return "\n".join(lines).rstrip() + "\n"


def from_markdown(text: str, generated: dict) -> dict:
    """A notice text edited by hand, read back into the notice structure, so the preview and
    the exports work the same. Headings: "#" title, "##" section, "###" subtitle; "- " lists;
    other lines are paragraphs (lines that follow each other are joined)."""
    notice = {**generated, "title": generated["title"], "sections": []}
    section, paragraph = None, []

    def current():
        nonlocal section
        if section is None:
            section = {"title": "", "blocks": []}
            notice["sections"].append(section)
        return section

    def flush():
        if paragraph:
            current()["blocks"].append(("p", " ".join(paragraph)))
            paragraph.clear()

    for raw in (text or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if line.startswith("### "):
            flush()
            current()["blocks"].append(("h3", line[4:].strip()))
        elif line.startswith("## "):
            flush()
            section = {"title": line[3:].strip(), "blocks": []}
            notice["sections"].append(section)
        elif line.startswith("# "):
            flush()
            notice["title"] = line[2:].strip()
        elif line.startswith(("- ", "* ")):
            flush()
            blocks = current()["blocks"]
            if blocks and blocks[-1][0] == "ul":
                blocks[-1][1].append(line[2:].strip())
            else:
                blocks.append(("ul", [line[2:].strip()]))
        elif line:
            paragraph.append(line)
        else:
            flush()
    flush()
    return notice


def with_edits(generated: dict, settings: dict) -> tuple[dict, str]:
    """The notice to show, approve and export, and its state: "generated" (from the data),
    "edited" (text changed by hand) or "outdated" (edited, and the data changed since, so the
    edited text does not show the change)."""
    edited = settings.get("edited") or {}
    if not edited.get("body"):
        return generated, "generated"
    state = "edited" if edited.get("base") == to_markdown(generated) else "outdated"
    return from_markdown(edited["body"], generated), state


def to_html(notice: dict) -> str:
    def esc(text):
        out = html.escape(str(text))
        return TODO_PATTERN.sub(lambda m: f"<mark>{m.group(0)}</mark>", out)

    parts = ["<!DOCTYPE html>",
             f'<html lang="{notice.get("lang", "en")}"><head><meta charset="utf-8">',
             f"<title>{esc(notice['title'])}</title>",
             "<style>body{font-family:system-ui,sans-serif;max-width:46rem;margin:2rem auto;"
             "padding:0 1rem;line-height:1.55;color:#1f2937}h1{color:#1e3a8a}"
             "h2{color:#1e3a8a;margin-top:2rem}mark{background:#fef3c7}</style>",
             "</head><body>", f"<h1>{esc(notice['title'])}</h1>"]
    for section in notice["sections"]:
        if section["title"]:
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

    from registre_export import _latin as _latin1

    def _latin(text) -> str:  # œ is not in latin-1 (French texts)
        return _latin1(str(text).replace("œ", "oe").replace("Œ", "OE"))

    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, _latin(notice["title"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for section in notice["sections"]:
        if section["title"]:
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
    footer = nx.TEXTS.get(notice.get("lang", "en"), nx.TEXTS["en"])["footer"]
    pdf.multi_cell(0, 4, _latin(footer.format(date=f"{datetime.now():%d.%m.%Y}")),
                   new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
