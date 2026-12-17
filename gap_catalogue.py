"""Castrum DPO, gap analysis: the fixed catalogue of themes and items (no Streamlit, no rules).

A gap analysis asks "do you really do what the law asks?" once a year. Each item is either an
automatic check (its result is read from another module, so the person is never asked again)
or a question that only the person can answer. gap.py applies the rules to this catalogue.

Priorities (rule G-PR, design v1 approved 17 December 2026):
- Critical: a legal duty whose wilful breach is a criminal offence on complaint under FADP
  art. 60 (duty to inform) or art. 61 (disclosure abroad, processors, minimum data security),
  fine up to CHF 250,000; items marked `upgrade` also become Critical when the organisation
  processes sensitive data.
- Important: any other legal duty (FADP, OPDo, GDPR where it applies).
- Good practice: no direct legal duty.

Legal references read on Fedlex (FADP SR 235.1, state 7 July 2025) and EUR-Lex (GDPR) on
17 December 2026: FADP art. 6 para. 4 and 5, art. 7 para. 1 and 3, art. 8 para. 1 and 3,
art. 9 para. 1 and 2, art. 12 para. 1, 2 and 5, art. 16 para. 1 and 2, art. 19 para. 1 to 3,
art. 22 para. 1, art. 24 para. 1, art. 25 para. 1, art. 32 para. 1 and 2, art. 60 para. 1,
art. 61; OPDo art. 3, art. 15 para. 4, art. 18 para. 1, art. 24; GDPR art. 5 para. 1 let. d
and e, art. 12 para. 3, art. 13 para. 1, art. 14 para. 1, art. 16, art. 17 para. 1,
art. 24 para. 1, art. 25 para. 1 and 2, art. 28 para. 3, art. 32 para. 1 let. d and para. 4,
art. 33 para. 1, art. 46 para. 1. Question wording and examples are our own drafting.
"""
from dataclasses import dataclass

from i18n import N_

VERSION = "2026-12-17"

CRITICAL, IMPORTANT, GOOD = "critical", "important", "good"
PRIORITY_LABELS = {CRITICAL: N_("Critical"), IMPORTANT: N_("Important"),
                   GOOD: N_("Good practice")}
PRIORITY_ORDER = {CRITICAL: 0, IMPORTANT: 1, GOOD: 2}
WEIGHTS = {CRITICAL: 3, IMPORTANT: 2, GOOD: 1}

AUTO, QUESTION = "auto", "question"

# Where the action button of a row leads (page files, as in dashboard.PAGES)
PAGES = {"ropa": "modules/ropa.py", "processors": "modules/processors.py",
         "notices": "modules/privacy_notices.py", "requests": "modules/requests.py",
         "incidents": "modules/incidents.py", "security": "modules/security.py",
         "dpia": "modules/dpia.py", "library": "modules/documents.py"}
SOURCES = {"ropa": N_("RoPA"), "processors": N_("Processors and transfers"),
           "notices": N_("Privacy notices"), "requests": N_("Requests"),
           "incidents": N_("Incidents"), "security": N_("Security measures"),
           "dpia": N_("DPIA"), "library": N_("Document library")}


@dataclass(frozen=True)
class Theme:
    key: str
    title: str


THEMES = (
    Theme("governance", N_("Governance and staff")),
    Theme("records", N_("Records and retention")),
    Theme("transparency", N_("Transparency")),
    Theme("rights", N_("People's rights")),
    Theme("processors", N_("Processors and abroad")),
    Theme("security", N_("Security")),
    Theme("breaches", N_("Data breaches")),
    Theme("projects", N_("New projects and DPIA")),
)
THEME_KEYS = tuple(t.key for t in THEMES)
THEME_BY_KEY = {t.key: t for t in THEMES}


@dataclass(frozen=True)
class Item:
    """One line of the gap analysis.

    title: what should be true, as a short statement (shown in the action plan).
    question / hint: for questions only. why: one or two plain sentences for the "Why?" box.
    fadp / gdpr: full legal references (GDPR ones are left out when the GDPR does not apply).
    module: where the action button leads (and, for an automatic check, where the result
    comes from). action: the button label.
    """
    key: str
    theme: str
    kind: str
    priority: str
    title: str
    why: str
    fadp: tuple
    gdpr: tuple = ()
    module: str = ""
    action: str = ""
    question: str = ""
    hint: str = ""
    upgrade: bool = False  # Critical when the organisation processes sensitive data


ITEMS = (
    # 1 Governance and staff
    Item("gov_responsible", "governance", QUESTION, IMPORTANT,
         N_("One named person is responsible for data protection"),
         N_("Someone must make sure the rules are applied, from the planning of a project "
            "onwards. Without a named person, nobody does it."),
         (N_("FADP art. 7 para. 1"),), (N_("GDPR art. 24 para. 1"),),
         "library", N_("Open Document library"),
         question=N_("Is one named person responsible for data protection in your "
                     "organisation?"),
         hint=N_("For example the secretary general, a board member or an external DPO.")),
    Item("gov_review", "governance", QUESTION, GOOD,
         N_("The board or management looks at data protection once a year"),
         N_("A short yearly look keeps the measures up to date. This gap analysis can be "
            "that yearly look."),
         (N_("Good practice under the FADP"),), (N_("GDPR art. 24 para. 1"),),
         question=N_("Does the board or management look at data protection at least once a "
                     "year?"),
         hint=N_("For example one item on the agenda of a board meeting.")),
    Item("gov_training", "governance", AUTO, GOOD,
         N_("Staff and volunteers had a short data protection session in the last 12 months"),
         N_("People who know the rules make fewer mistakes (wrong recipient, weak password, "
            "phishing)."),
         (N_("Good practice under the FADP"),), (N_("GDPR art. 32 para. 4"),),
         "library", N_("Log a session")),
    Item("gov_confidentiality", "governance", AUTO, GOOD,
         N_("Staff and volunteers have signed a confidentiality undertaking"),
         N_("People who see personal data should only use it for their task and keep it "
            "confidential."),
         (N_("Good practice under the FADP"),), (N_("GDPR art. 32 para. 4"),),
         "security", N_("Open Security")),
    # 2 Records and retention
    Item("rec_ropa", "records", AUTO, IMPORTANT,
         N_("Your record of processing activities is complete and up to date"),
         N_("The record lists what you do with personal data. Small organisations with low "
            "risk may be exempt, but the record is still the basis of every other page."),
         (N_("FADP art. 12 para. 1 and 2"), N_("OPDo art. 24")),
         (N_("GDPR art. 30 para. 1"),), "ropa", N_("Open RoPA")),
    Item("rec_retention", "records", AUTO, IMPORTANT,
         N_("Every activity has a retention period"),
         N_("Data must be deleted or anonymised as soon as it is no longer needed. You can "
            "only do that if you know how long you keep it."),
         (N_("FADP art. 6 para. 4"), N_("FADP art. 12 para. 2 let. e")),
         (N_("GDPR art. 5 para. 1 let. e"),), "ropa", N_("Open RoPA"), upgrade=True),
    Item("rec_delete", "records", QUESTION, IMPORTANT,
         N_("Data is really deleted or anonymised when the retention period ends"),
         N_("A retention period on paper is not enough: old member, donor or applicant data "
            "must actually go."),
         (N_("FADP art. 6 para. 4"),), (N_("GDPR art. 5 para. 1 let. e"),),
         "ropa", N_("Open RoPA"),
         question=N_("When the retention period ends, do you really delete or anonymise the "
                     "data?"),
         hint=N_("Think of old member lists, applications, e-mails and paper files."),
         upgrade=True),
    Item("rec_accuracy", "records", QUESTION, IMPORTANT,
         N_("Data is kept correct and up to date"),
         N_("Wrong data can harm people (a letter to an old address, a wrong amount)."),
         (N_("FADP art. 6 para. 5"),), (N_("GDPR art. 5 para. 1 let. d"),),
         "ropa", N_("Open RoPA"),
         question=N_("Do you keep data correct and up to date?"),
         hint=N_("For example, member addresses are corrected when someone moves.")),
    # 3 Transparency
    Item("tr_notice", "transparency", AUTO, CRITICAL,
         N_("Your privacy notice is approved and up to date"),
         N_("People must be told who you are, why you collect their data and who receives it. "
            "Wilfully failing to inform is a criminal offence (fine up to CHF 250,000)."),
         (N_("FADP art. 19 para. 1 and 2"), N_("FADP art. 60 para. 1 let. b")),
         (N_("GDPR art. 13 para. 1"),), "notices", N_("Open Privacy notices")),
    Item("tr_published", "transparency", QUESTION, CRITICAL,
         N_("The privacy notice is published where people see it"),
         N_("An approved notice only helps if people can find it when you collect their data."),
         (N_("FADP art. 19 para. 1"), N_("FADP art. 60 para. 1 let. b")),
         (N_("GDPR art. 13 para. 1"),), "notices", N_("Open Privacy notices"),
         question=N_("Is your privacy notice published where people see it?"),
         hint=N_("On your website, on the membership and donation forms, at events.")),
    Item("tr_indirect", "transparency", QUESTION, CRITICAL,
         N_("People are told when you get their data from someone else"),
         N_("The duty to inform also applies when the data does not come from the person "
            "(for example a list of participants from a partner)."),
         (N_("FADP art. 19 para. 1 and 3"), N_("FADP art. 60 para. 1 let. b")),
         (N_("GDPR art. 14 para. 1"),), "notices", N_("Open Privacy notices"),
         question=N_("When you get personal data from someone else, do you tell the people "
                     "concerned?"),
         hint=N_("For example a list of donors, participants or volunteers from a partner "
                 "organisation.")),
    # 4 People's rights
    Item("rt_on_time", "rights", AUTO, IMPORTANT,
         N_("Requests from people are answered within 30 days"),
         N_("Anyone may ask whether you process their data. The answer is due within 30 days."),
         (N_("FADP art. 25 para. 1"), N_("OPDo art. 18 para. 1")),
         (N_("GDPR art. 12 para. 3"),), "requests", N_("Open Requests")),
    Item("rt_who", "rights", QUESTION, IMPORTANT,
         N_("Staff know who handles a request for a copy of data"),
         N_("A request can reach anyone (front desk, a volunteer, social media). It must "
            "quickly reach the person who answers it."),
         (N_("FADP art. 25 para. 1"),), (N_("GDPR art. 12 para. 3"),),
         "requests", N_("Open Requests"),
         question=N_("If someone asks for a copy of their data, does your staff know who "
                     "handles it?"),
         hint=N_("For example: the secretary forwards it to the president the same day.")),
    Item("rt_find", "rights", QUESTION, IMPORTANT,
         N_("You can find all data about one person within 30 days"),
         N_("To answer a request you must search every place where data is kept."),
         (N_("FADP art. 25 para. 1"), N_("OPDo art. 18 para. 1")),
         (N_("GDPR art. 12 para. 3"),), "requests", N_("Open Requests"),
         question=N_("Could you find all data about one person within 30 days?"),
         hint=N_("Think of the member list, e-mails, Excel files, the accounting tool and "
                 "paper files.")),
    Item("rt_correct", "rights", QUESTION, IMPORTANT,
         N_("Data is corrected or deleted when someone asks"),
         N_("People may ask that wrong data be corrected and, in many cases, that data be "
            "deleted."),
         (N_("FADP art. 32 para. 1 and 2"),),
         (N_("GDPR art. 16"), N_("GDPR art. 17 para. 1")), "requests", N_("Open Requests"),
         question=N_("When someone asks you to correct or delete their data, do you do it?"),
         hint=N_("Unless you must keep it, for example accounting records.")),
    Item("rt_procedure", "rights", AUTO, GOOD,
         N_("A short procedure for access requests is approved"),
         N_("A written procedure helps when the usual person is away."),
         (N_("FADP art. 25 para. 1"),), (), "library", N_("Open Document library")),
    # 5 Processors and abroad
    Item("pr_dpa", "processors", AUTO, CRITICAL,
         N_("Every data processor has a processing agreement"),
         N_("A service provider may only handle data for you under a contract (or a law). "
            "Wilfully using a processor without one is a criminal offence."),
         (N_("FADP art. 9 para. 1"), N_("FADP art. 61 let. b")),
         (N_("GDPR art. 28 para. 3"),), "processors", N_("Open Processors")),
    Item("pr_security", "processors", AUTO, CRITICAL,
         N_("You checked that every data processor keeps the data secure"),
         N_("You must make sure the provider can guarantee data security, for example with "
            "its security page or a certification."),
         (N_("FADP art. 9 para. 2"), N_("FADP art. 61 let. b")),
         (N_("GDPR art. 28 para. 1"),), "processors", N_("Open Processors")),
    Item("pr_abroad", "processors", AUTO, CRITICAL,
         N_("Every disclosure abroad has a safeguard"),
         N_("Data may go to a country without adequate protection only with a safeguard such "
            "as the standard contractual clauses. Wilfully disclosing without one is a "
            "criminal offence."),
         (N_("FADP art. 16 para. 1 and 2"), N_("FADP art. 61 let. a")),
         (N_("GDPR art. 46 para. 1"),), "processors", N_("Check transfers")),
    Item("pr_shadow", "processors", QUESTION, IMPORTANT,
         N_("You know every online tool used with personal data"),
         N_("Free tools set up by a volunteer (surveys, file sharing, chat) are processors "
            "too, and often store data abroad."),
         (N_("FADP art. 9 para. 1"), N_("FADP art. 16 para. 1")),
         (N_("GDPR art. 28 para. 3"),), "processors", N_("Open Processors"),
         question=N_("Do you know every online tool that staff and volunteers use with "
                     "personal data?"),
         hint=N_("For example a free survey tool, a shared drive or a chat group.")),
    # 6 Security (answered in Security measures)
    Item("sec_essential", "security", AUTO, CRITICAL,
         N_("The essential security measures are in place"),
         N_("Data security must fit the risk. Wilfully ignoring the minimum requirements of "
            "the ordinance is a criminal offence."),
         (N_("FADP art. 8 para. 1 and 3"), N_("OPDo art. 3"), N_("FADP art. 61 let. c")),
         (N_("GDPR art. 32 para. 1"),), "security", N_("Open Security")),
    Item("sec_backup", "security", AUTO, IMPORTANT,
         N_("Restoring a backup was tested in the last 12 months"),
         N_("A backup that cannot be restored does not protect you against loss or a "
            "ransomware attack."),
         (N_("FADP art. 8 para. 1"), N_("OPDo art. 3")),
         (N_("GDPR art. 32 para. 1 let. d"),), "security", N_("Open Security")),
    # 7 Data breaches
    Item("br_staff", "breaches", AUTO, IMPORTANT,
         N_("Staff and volunteers know how to report a suspected breach"),
         N_("A breach with a high risk must be reported to the FDPIC as soon as possible. "
            "That only works if people report it inside at once."),
         (N_("FADP art. 24 para. 1"),), (N_("GDPR art. 33 para. 1"),),
         "security", N_("Open Security")),
    Item("br_procedure", "breaches", AUTO, IMPORTANT,
         N_("A breach procedure with named people is approved"),
         N_("Who decides, who informs the FDPIC and the people concerned, and where the "
            "breach is documented."),
         (N_("FADP art. 24 para. 1"), N_("OPDo art. 15 para. 4")),
         (N_("GDPR art. 33 para. 5"),), "library", N_("Open Document library"), upgrade=True),
    Item("br_notices", "breaches", AUTO, IMPORTANT,
         N_("No breach notice is overdue"),
         N_("Notices to the FDPIC (and where needed to the people concerned) have deadlines."),
         (N_("FADP art. 24 para. 1"),), (N_("GDPR art. 33 para. 1"),),
         "incidents", N_("Open Incidents")),
    # 8 New projects and DPIA
    Item("pj_by_design", "projects", QUESTION, IMPORTANT,
         N_("Data protection is checked before a new project or tool starts"),
         N_("The rules must be taken into account from the planning stage, when changes are "
            "still cheap."),
         (N_("FADP art. 7 para. 1"),), (N_("GDPR art. 25 para. 1"),),
         "dpia", N_("Open DPIA"),
         question=N_("Before you start a new project or tool, do you check data protection "
                     "first?"),
         hint=N_("For example before a new member app, a photo campaign or a new cloud "
                 "service.")),
    Item("pj_default", "projects", AUTO, IMPORTANT,
         N_("You collect only the data you need, with privacy-friendly default settings"),
         N_("Forms and tools should ask only for what is needed, and nothing should be "
            "ticked in advance."),
         (N_("FADP art. 7 para. 3"),), (N_("GDPR art. 25 para. 2"),),
         "security", N_("Open Security")),
    Item("pj_dpia", "projects", AUTO, IMPORTANT,
         N_("Every high-risk activity has an impact assessment"),
         N_("Processing that may bring a high risk for people needs an impact assessment "
            "first."),
         (N_("FADP art. 22 para. 1"),), (N_("GDPR art. 35 para. 1"),),
         "dpia", N_("Open DPIA"), upgrade=True),
)
BY_KEY = {item.key: item for item in ITEMS}
QUESTIONS = tuple(item for item in ITEMS if item.kind == QUESTION)

# Answers to a question
YES, PARTLY, NO, UNSURE, NOT_RELEVANT = "yes", "partly", "no", "unsure", "not_relevant"
ANSWERS = (YES, PARTLY, NO, UNSURE)
ANSWER_LABELS = {YES: N_("Yes"), PARTLY: N_("Partly"), NO: N_("No"), UNSURE: N_("Not sure"),
                 NOT_RELEVANT: N_("Not relevant")}
