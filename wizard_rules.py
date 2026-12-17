"""Castrum DPO, setup wizard: fixed rules that turn the answers into suggested results.

Rules decide legal yes/no checks; there is no AI here. Each result carries its reasons with
full legal references; a named person confirms it before anything is saved. A result that a
rule cannot settle is "to_review" and becomes a question for the human DPO.

Legal basis read on 12 December 2026: FADP (SR 235.1) on Fedlex; GDPR (Regulation (EU)
2016/679) on EUR-Lex. OPDo art. 24 and LTC art. 45c as in registre_check.py and notices.py.
Cantonal laws read on the official sites on 17 December 2026: Vaud LPrD (BLV 172.65, version
in force since 1 September 2023) art. 3 para. 2 let. e; Geneva LIPAD (rsGE A 2 08, last change
11 January 2025) art. 3 para. 2 let. a no. 2 and let. b, para. 4. FADP art. 5 let. i on Fedlex.
Not legal advice.
"""
from dataclasses import dataclass, field

import processors as pr
import registre_catalogue as cat
import registre_check as rc
import tools_catalogue as tc
import wizard_flow as wf
import i18n
from i18n import N_

RULE_VERSION = "2026-12-17"
YES, NO, UNSURE = rc.YES, rc.NO, rc.UNSURE

# Result statuses
REQUIRED, RECOMMENDED, NOT_REQUIRED = "required", "recommended", "not_required"
APPLIES, NOT_APPLICABLE, TO_REVIEW = "applies", "not_applicable", "to_review"
STATUS_LABELS = {REQUIRED: N_("Required"), RECOMMENDED: N_("Recommended"), NOT_REQUIRED: N_("Not required"),
                 APPLIES: N_("Applies"), NOT_APPLICABLE: N_("Does not apply"), TO_REVIEW: N_("To check"),
                 rc.EXEMPT: N_("Exempt"), rc.OUT_OF_SCOPE: N_("Out of scope")}


@dataclass
class Finding:
    key: str
    title: str
    status: str
    reasons: list = field(default_factory=list)  # (sentence, full legal reference)
    detail: dict = field(default_factory=dict)

    @property
    def needs_dpo(self) -> bool:
        return self.status == TO_REVIEW


# --- Helpers that turn answers into the inputs of the existing RoPA checks ---------------------

def sensitive_by_group(answers: dict) -> dict:
    """Catalogue key -> set of sensitive categories (FADP art. 5 let. c)."""
    chosen = wf.groups(answers)
    result = {key: set() for key in chosen}
    for question, category in (("sens_health", "health"), ("sens_social_aid", "social_aid"),
                               ("sens_prosecution", "prosecution")):
        if wf.is_yes(answers, question):
            for key in answers.get(f"{question}_groups") or []:
                if key in result:
                    result[key].add(category)
    if "criminal_records" in result:  # the extracts are data on criminal proceedings
        result["criminal_records"].add("prosecution")
    if wf.is_yes(answers, "sens_beliefs"):  # membership shows the person's views
        for key in ("members", "donors", "volunteers"):
            if key in result:
                result[key].add("beliefs")
    return result


def sensitive_categories(answers: dict) -> set:
    found = set().union(*sensitive_by_group(answers).values()) if wf.groups(answers) else set()
    if wf.is_yes(answers, "sens_biometric"):
        found |= {"biometric"}
    return found


def sensitive_large_scale(answers: dict) -> str:
    """Answer for OPDo art. 24 let. a: the person's own answer; no sensitive data means no."""
    if not wf.any_sensitive(answers):
        return UNSURE if any(answers.get(q) == UNSURE for q in (
            "sens_health", "sens_beliefs", "sens_social_aid", "sens_prosecution",
            "sens_biometric")) else NO
    return answers.get("sens_large_scale") or UNSURE


def collaborators(answers: dict) -> int:
    return rc.total_collaborators(answers.get("headcount") or {})


def gdpr_inputs(answers: dict) -> tuple:
    """(art. 9 or 10 data, occasional only, likely risk) for GDPR art. 30 para. 5."""
    art9 = YES if sensitive_categories(answers) else (
        UNSURE if sensitive_large_scale(answers) == UNSURE else NO)
    occasional = NO if wf.groups(answers) else UNSURE  # lists kept all year are not occasional
    large, profiling = sensitive_large_scale(answers), answers.get("profiling") or UNSURE
    risk = YES if YES in (large, profiling) else (UNSURE if UNSURE in (large, profiling) else NO)
    return art9, occasional, risk


# --- The rules ----------------------------------------------------------------------------------

def r1_fadp(answers: dict) -> Finding:
    return Finding("fadp", N_("Swiss data protection law (FADP)"), APPLIES, [
        (N_("The FADP applies to private persons and organisations that process personal data."),
         N_("FADP art. 2 para. 1 let. a")),
        (N_("It applies to what has an effect in Switzerland."), N_("FADP art. 3 para. 1"))])


def r3_gdpr(answers: dict) -> Finding:
    office, target, tracking = (answers.get(q) for q in ("eu_office", "eu_target",
                                                         "eu_tracking"))
    reasons = []
    if office == YES:
        reasons.append((N_("You have an establishment in the EU."), N_("GDPR art. 3 para. 1")))
    if target == YES:
        reasons.append((N_("You offer goods or services, paid or free, to people in the EU."),
                        N_("GDPR art. 3 para. 2 let. a")))
    if tracking == YES:
        reasons.append((N_("You monitor the behaviour of people in the EU."),
                        N_("GDPR art. 3 para. 2 let. b")))
    if reasons:
        return Finding("gdpr", N_("EU data protection law (GDPR)"), APPLIES, reasons,
                       {"via_art3_2": office != YES and YES in (target, tracking)})
    if UNSURE in (office, target, tracking) or None in (office, target, tracking):
        return Finding("gdpr", N_("EU data protection law (GDPR)"), TO_REVIEW, [
            (N_("At least one question about the EU is answered \"I don't know\"."),
             N_("GDPR art. 3 para. 1 and para. 2"))])
    return Finding("gdpr", N_("EU data protection law (GDPR)"), NOT_APPLICABLE, [
        (N_("No establishment in the EU, no offer aimed at people in the EU and no monitoring of "
         "their behaviour. A website that can be reached from the EU is not enough."),
         N_("GDPR art. 3 para. 1 and para. 2; GDPR recital 23"))])


def gdpr_answer(gdpr: Finding) -> str:
    return {APPLIES: YES, NOT_APPLICABLE: NO}.get(gdpr.status, UNSURE)


def r2_ropa_fadp(answers: dict) -> Finding:
    legal_form = answers.get("legal_form") or "association"
    result = rc.check_nlpd(legal_form, collaborators(answers), sensitive_large_scale(answers),
                           answers.get("profiling") or UNSURE)
    status = TO_REVIEW if result.status == rc.TO_REVIEW else result.status
    return Finding("ropa_fadp", N_("Record of processing activities (FADP)"), status,
                   list(result.reasons), {"scope": result.scope})


def r4_ropa_gdpr(answers: dict, gdpr: Finding) -> Finding:
    result = rc.check_gdpr(gdpr_answer(gdpr), collaborators(answers), *gdpr_inputs(answers))
    status = {rc.NOT_APPLICABLE: NOT_APPLICABLE, rc.TO_REVIEW: TO_REVIEW}.get(result.status,
                                                                             result.status)
    return Finding("ropa_gdpr", N_("Record of processing activities (GDPR)"), status,
                   list(result.reasons))


def r5_eu_representative(answers: dict, gdpr: Finding) -> Finding:
    title = N_("Representative in the EU")
    if gdpr.status == NOT_APPLICABLE or answers.get("eu_office") == YES:
        return Finding("eu_rep", title, NOT_APPLICABLE, [
            (N_("Only needed when the GDPR applies without an establishment in the EU."),
             N_("GDPR art. 27 para. 1"))])
    if gdpr.status == TO_REVIEW:
        return Finding("eu_rep", title, TO_REVIEW, [
            (N_("Depends on whether the GDPR applies."), N_("GDPR art. 27 para. 1"))])
    return Finding("eu_rep", title, TO_REVIEW, [
        (N_("The GDPR applies without an establishment in the EU: a representative in the EU is "
         "required, in writing."), N_("GDPR art. 27 para. 1")),
        (N_("Exception only if the processing is occasional, has no large-scale special "
         "categories or criminal data, and is unlikely to be a risk. Your DPO checks this."),
         N_("GDPR art. 27 para. 2 let. a"))])


def r6_dpo(answers: dict, gdpr: Finding) -> Finding:
    reasons = [(N_("A data protection officer is optional for private organisations under Swiss "
                "law, and recommended."), N_("FADP art. 10 para. 1"))]
    if wf.is_yes(answers, "castrum_adviser"):
        reasons.append((N_("To use the exception of FADP art. 23 para. 4, publish the officer's "
                        "contact details and notify the FDPIC."), N_("FADP art. 10 para. 3 let. d")))
    if gdpr.status == APPLIES and YES in (sensitive_large_scale(answers),
                                          answers.get("eu_tracking")):
        reasons.append((N_("Under the GDPR an officer is required if your core activity is "
                        "large-scale processing of special categories or large-scale regular "
                        "monitoring. Your DPO checks whether this is your core activity."),
                        N_("GDPR art. 37 para. 1 let. b and c")))
        return Finding("dpo", N_("Data protection officer"), TO_REVIEW, reasons)
    return Finding("dpo", N_("Data protection officer"), RECOMMENDED, reasons)


def r7_sensitive(answers: dict) -> Finding:
    by_group = {k: sorted(v) for k, v in sensitive_by_group(answers).items() if v}
    found = sensitive_categories(answers)
    if not found:
        unsure = sensitive_large_scale(answers) == UNSURE and not wf.any_sensitive(answers)
        return Finding("sensitive", N_("Sensitive personal data"), TO_REVIEW if unsure else
                       NOT_APPLICABLE, [(N_("No sensitive data reported.") if not unsure else
                                         N_("At least one question is answered \"I don't know\"."),
                                         N_("FADP art. 5 let. c"))], {"by_group": {}})
    labels = ", ".join(rc.SENSITIVE_CATEGORIES[c].lower() for c in sorted(found))
    reasons = [(i18n.fmt(N_('You process sensitive data: {labels}. Protect it with stricter access and security.'), labels=labels), N_("FADP art. 5 let. c; FADP art. 8 para. 1"))]
    if "biometric" in found:
        reasons.append((N_("Biometric or genetic data are rare in associations: your DPO checks "
                        "the use."), N_("FADP art. 5 let. c no. 3 and 4")))
    status = TO_REVIEW if "biometric" in found else APPLIES
    return Finding("sensitive", N_("Sensitive personal data"), status, reasons,
                   {"by_group": by_group})


def r8_dpia(answers: dict) -> Finding:
    large, profiling = sensitive_large_scale(answers), answers.get("profiling") or UNSURE
    title = N_("Data protection impact assessment")
    if large == YES:
        return Finding("dpia", title, REQUIRED, [
            (N_("Sensitive data on a large scale is a high risk: assess it before the processing."),
             N_("FADP art. 22 para. 1 and para. 2 let. a"))])
    if UNSURE in (large, profiling) or profiling == YES:
        return Finding("dpia", title, TO_REVIEW, [
            (N_("Large-scale sensitive data or profiling may be a high risk."),
             N_("FADP art. 22 para. 1 and para. 2"))])
    return Finding("dpia", title, NOT_REQUIRED, [
        (N_("No sign of a high-risk processing in your answers."), N_("FADP art. 22 para. 1"))])


def chosen_tools(answers: dict) -> list:
    """Data processors to create: dicts name, service_type, provider_country, activities."""
    chosen = wf.groups(answers)
    tools = []
    for group in tc.GROUPS:
        for key in answers.get(f"tools_{group}") or []:
            name, _, service_type, country = tc.TOOLS[key]
            tools.append({"name": name, "service_type": service_type,
                          "provider_country": country,
                          "activities": tc.activities_for(service_type, chosen)})
    for name in (answers.get("tools_other") or "").split(","):
        if name.strip():
            tools.append({"name": name.strip(), "service_type": "other", "provider_country": "",
                          "activities": tc.activities_for("other", chosen)})
    if (answers.get("web_host") or "").strip() and wf.is_yes(answers, "group_website"):
        tools.append({"name": answers["web_host"].strip(), "service_type": "hosting",
                      "provider_country": "", "activities": tc.activities_for("hosting", chosen)})
    if wf.is_yes(answers, "it_support"):
        tools.append({"name": (answers.get("it_support_name") or "").strip() or "IT support",
                      "service_type": "it_support", "provider_country": "",
                      "activities": tc.activities_for("it_support", chosen)})
    seen, unique = set(), []
    for tool in tools:  # one entry per name
        if tool["name"].casefold() not in seen:
            seen.add(tool["name"].casefold())
            unique.append(tool)
    return unique


def r9_r10_processors(answers: dict) -> Finding:
    tools = chosen_tools(answers)
    title = N_("Data processors and disclosure abroad")
    if not tools:
        return Finding("processors", title, NOT_APPLICABLE if answers.get("it_support") == NO
                       else TO_REVIEW, [(N_("No outside service named."), N_("FADP art. 9 para. 1"))],
                       {"tools": []})
    reasons = [(i18n.fmt(N_('{tools} outside service(s) handle data for you: each needs a data processing agreement.'), tools=len(tools)), N_("FADP art. 9 para. 1"))]
    foreign = [t["name"] for t in tools if t["provider_country"]
               and t["provider_country"] != pr.SWITZERLAND]
    unknown = [t["name"] for t in tools if not t["provider_country"]]
    if foreign:
        reasons.append((i18n.fmt(N_('Provider based abroad: {join}. Even with Swiss servers this is a possible disclosure abroad, to check.'), join=', '.join(foreign)),
                        N_("FADP art. 16 para. 1 and 2; FADP art. 19 para. 4")))
    if unknown:
        reasons.append((i18n.fmt(N_('Country not known yet: {join}.'), join=', '.join(unknown)),
                        N_("FADP art. 16; FADP art. 19 para. 4")))
    if wf.is_yes(answers, "partners_abroad"):
        reasons.append((N_("You send data to partners abroad: check each country and safeguard."),
                        N_("FADP art. 16 para. 1 and 2; FADP art. 17")))
    return Finding("processors", title, REQUIRED, reasons, {"tools": tools})


def r11_privacy_notice(answers: dict, gdpr: Finding) -> Finding:
    reasons = [(N_("Tell people who you are, why you use their data and to whom you give it, "
                "when you collect it."), N_("FADP art. 19 para. 1 and 2"))]
    if gdpr.status == APPLIES:
        reasons.append((N_("The GDPR asks for more information in the notice."),
                        N_("GDPR art. 13 and 14")))
    return Finding("privacy_notice", N_("Privacy notice"), REQUIRED, reasons)


def r12_cookie_notice(answers: dict) -> Finding:
    title = N_("Website cookie notice")
    if not wf.is_yes(answers, "group_website"):
        return Finding("cookie_notice", title, NOT_APPLICABLE, [
            (N_("No website."), N_("LTC art. 45c"))])
    features = set(answers.get("site_features") or [])
    if "unsure" in features or not features:
        return Finding("cookie_notice", title, TO_REVIEW, [
            (N_("Not known yet whether your website stores or reads data on visitors' devices."),
             N_("LTC art. 45c"))])
    if features <= {"none"}:
        return Finding("cookie_notice", title, RECOMMENDED, [
            (N_("No statistics, embedded content or tracking named: a short notice is still "
             "recommended."), N_("LTC art. 45c"))])
    return Finding("cookie_notice", title, REQUIRED, [
        (N_("Your website stores or reads data on visitors' devices: say so and explain how to "
         "refuse."), N_("LTC art. 45c"))])


def r13_children(answers: dict, gdpr: Finding) -> Finding:
    title = N_("Data about children")
    if "youth_activities" not in wf.groups(answers):
        return Finding("children", title, NOT_APPLICABLE, [(N_("No activity with children."), "")])
    reasons = [(N_("Explain in words that children and parents understand; ask the parents for "
                "consent where you rely on consent."), N_("FADP art. 6 para. 6; FADP art. 19"))]
    if gdpr.status == APPLIES:
        reasons.append((N_("For online services offered to children on the basis of consent, a "
                        "parent consents for children under 16 (13 to 16 depending on the "
                        "country)."), N_("GDPR art. 8 para. 1")))
    return Finding("children", title, APPLIES, reasons)


# Cantonal laws with a checked reference: canton -> (law name, reference for a public task)
CANTON_LAWS = {
    "VD": (N_("Vaud data protection law (LPrD)"), N_("LPrD (VD) art. 3 para. 2 let. e")),
    "GE": (N_("Geneva law on information and data protection (LIPAD)"),
           N_("LIPAD (GE) art. 3 para. 2 let. b and para. 4")),
}
GE_FUNDING_REF = N_("LIPAD (GE) art. 3 para. 2 let. a no. 2 and para. 4")


def r14_canton(answers: dict) -> Finding:
    """Cantonal (or federal public-body) rules reach a private organisation only for a public
    task given to it, and in Geneva also when the canton or communes fund most of it."""
    title = N_("Cantonal data protection law")
    canton = answers.get("canton") or ""
    law, ref = CANTON_LAWS.get(canton, ("", ""))
    task = answers.get("public_task")
    funding = answers.get("public_funding") if canton == "GE" else NO
    reasons = []
    if task in (YES, UNSURE):
        if law:
            reasons.append((i18n.fmt(N_("For the public task given by the canton or a commune, "
                                        "the {law} may apply as well. Your DPO checks which law "
                                        "covers which part."), law=law), ref))
        else:
            reasons.append((N_("For the public task given by the canton or a commune, the data "
                               "protection law of your canton may apply as well. Your DPO "
                               "checks which law covers which part."), ""))
        reasons.append((N_("For a task of the Confederation, you count as a federal body for "
                           "that task, with stricter rules."), N_("FADP art. 5 let. i")))
    if funding in (YES, UNSURE):
        reasons.append((N_("In Geneva, private bodies mostly funded by the canton or communes "
                           "fall under the LIPAD, mainly for access to documents; it leaves "
                           "the processing of personal data by private persons to the FADP. "
                           "Your DPO checks what applies."), GE_FUNDING_REF))
    if reasons:
        return Finding("canton", title, TO_REVIEW, reasons)
    return Finding("canton", title, NOT_APPLICABLE, [
        (N_("Cantonal data protection laws apply to private organisations only for public "
            "tasks given to them; the FADP applies to you."),
         ref or N_("FADP art. 2 para. 1 let. a"))])


def evaluate(answers: dict) -> list:
    """All results, in the order shown on the check-and-confirm step."""
    gdpr = r3_gdpr(answers)
    return [r1_fadp(answers), gdpr, r2_ropa_fadp(answers), r4_ropa_gdpr(answers, gdpr),
            r5_eu_representative(answers, gdpr), r6_dpo(answers, gdpr), r7_sensitive(answers),
            r8_dpia(answers), r9_r10_processors(answers), r11_privacy_notice(answers, gdpr),
            r12_cookie_notice(answers), r13_children(answers, gdpr), r14_canton(answers)]


def by_key(findings: list) -> dict:
    return {finding.key: finding for finding in findings}


def dpo_questions(answers: dict, findings: list) -> list:
    """Questions for the human DPO: every result to check, then every "I don't know"."""
    questions = []
    for finding in findings:
        if finding.needs_dpo:
            reason = finding.reasons[0][0] if finding.reasons else ""
            questions.append(f"{finding.title}: {reason}")
    for question in wf.visible(answers):
        if answers.get(question.id) == UNSURE or (
                question.kind == "multi" and "unsure" in (answers.get(question.id) or [])):
            questions.append(i18n.fmt(N_('I don\'t know how to answer: "{text}"'), text=question.text))
    return list(dict.fromkeys(questions))  # no duplicates, order kept


def activity_drafts(answers: dict) -> list:
    """One draft RoPA entry per group ticked, with its sensitive categories."""
    sensitive = sensitive_by_group(answers)
    drafts = []
    for key in wf.groups(answers):
        fiche = cat.draft_fiche(key)
        fiche["sensitive"] = sorted(sensitive.get(key, set()))
        fiche["catalogue_key"] = key
        drafts.append(fiche)
    return drafts
