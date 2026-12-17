"""Castrum DPO, consent forms: written consent forms built from the RoPA.

Which activities need a form, what the form says, what is still missing (rules C1 to C8), and
where each activity stands. Pure functions: no database, no Streamlit. The texts come from
consent_texts.py (fixed templates); the data come from the RoPA, the organisation profile and
Processors and transfers. The tool keeps the form, not the list of people who signed it: the
RoPA records where the signed forms are kept, how people withdraw and how consent is shown.

Legal basis (read on Fedlex and EUR-Lex on 12 December 2026):
- FADP art. 6 para. 6: consent is valid only if given voluntarily, for one or more specific
  processings, based on appropriate information. Hence one box per purpose, boxes left empty.
- FADP art. 6 para. 7 let. a: consent must be explicit for sensitive personal data
  (art. 5 let. c no. 1 to 6). Hence a separate box that names the sensitive data.
- FADP art. 19 para. 2 let. a to c and para. 4: who collects, why, recipients, countries.
- FADP art. 31 para. 1: consent is one ground of justification among others.
- Swiss Civil Code art. 16 and art. 19c para. 1: no fixed age; a minor capable of judgement
  exercises strictly personal rights alone. Hence a block for the parent and for the child.
- GDPR art. 7 para. 1 to 4 (show consent, distinguishable request, withdrawal as easy as
  giving it, not a condition of a service), art. 8 para. 1 (16 years, or lower age set by a
  member state, not below 13, only for information society services offered directly to a
  child), art. 9 para. 2 let. a (explicit consent for special categories).
"""
import i18n
import processors as pr
import registre_check as rc
import consent_texts as ct
from i18n import N_

RULE_VERSION = "2026-12-12"
ACTION, CHECK, INFO = "action", "check", "info"
LEVEL_ORDER = {ACTION: 0, CHECK: 1, INFO: 2}

# Stored status of a form; DRAFT also covers a new version being prepared after an approval.
DRAFT, APPROVED, RETIRED = "draft", "approved", "retired"
STATUSES = {DRAFT: N_("Draft"), APPROVED: N_("Approved"), RETIRED: N_("No longer used")}
VOLUNTARY = {"": N_("Not answered"), "yes": N_("Yes, people can say no and still take part"),
             "no": N_("No, people must agree to take part")}

# Where an activity stands (overview).
NO_FORM, IN_DRAFT, UPDATE, READY = "no_form", "in_draft", "update", "ready"
STATE_LABELS = {NO_FORM: N_("No form yet"), IN_DRAFT: N_("Form in draft"), UPDATE: N_("Needs update"),
                READY: N_("Ready to use")}
STEP_ORDER = {UPDATE: 0, NO_FORM: 1, IN_DRAFT: 2}
TILES = (("no_form", N_("No form yet"), (NO_FORM,), "open"),
         ("in_draft", N_("Form in draft"), (IN_DRAFT,), "partly"),
         ("update", N_("Needs update"), (UPDATE,), "open"),
         ("ready", N_("Ready to use"), (READY,), "done"))

MAX_TITLE = 120
MAX_TEXT = 1000
SETTING_KEYS = ("voluntary", "notice_where", "intro")


# --- Which activities ---------------------------------------------------------------------------

def notice_basis(notice_settings: dict, activity_id) -> str:
    """Legal basis chosen for an activity in the privacy notice (GDPR only), or ""."""
    bases = (notice_settings or {}).get("legal_bases") or {}
    return ((bases.get(str(activity_id)) or {}).get("basis") or "")


def is_consent_based(activity: dict, notice_settings: dict = None) -> bool:
    return activity.get("consent") == "yes" or \
        notice_basis(notice_settings, activity["id"]) == "consent"


def consent_activities(activities: list, notice_settings: dict = None) -> list:
    """RoPA activities of the organisation as data controller that rely on consent (ticked in
    the RoPA, or consent chosen as legal basis in the privacy notice), retired ones left out."""
    return [a for a in activities if a.get("status") != "retired"
            and a.get("role", "controller") != "processor"
            and is_consent_based(a, notice_settings)]


def linked_processors(processors: list, activity_ids) -> list:
    """Data processors used for these activities (a processor linked to no activity is taken
    as used for all, as in the privacy notice)."""
    ids = set(activity_ids)
    return [p for p in processors if not p.get("activity_ids") or set(p["activity_ids"]) & ids]


# --- Checks -------------------------------------------------------------------------------------

def check_form_fields(title: str, activity_ids, settings: dict) -> tuple:
    """Clean and check what a person typed; raises ValueError. Returns (title, ids, settings)."""
    title = (title or "").strip()
    if not title:
        raise ValueError(N_("Give the form a title, for example \"Membership form\""))
    if len(title) > MAX_TITLE:
        raise ValueError(i18n.fmt(N_('The title is too long (at most {max_title} characters)'), max_title=MAX_TITLE))
    ids = sorted({int(i) for i in activity_ids or []})
    if not ids:
        raise ValueError(N_("Choose at least one RoPA activity based on consent"))
    settings = dict(settings or {})
    unknown = set(settings) - set(SETTING_KEYS)
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown form settings: {sorted}'), sorted=sorted(unknown)))
    clean = {}
    for key in SETTING_KEYS:
        value = settings.get(key) or ""
        if not isinstance(value, str):
            raise ValueError(i18n.fmt(N_('{key} must be text'), key=key))
        value = value.strip()
        if len(value) > MAX_TEXT:
            raise ValueError(i18n.fmt(N_('{key} is too long (at most {max_text} characters)'), key=key, max_text=MAX_TEXT))
        clean[key] = value
    if clean["voluntary"] not in VOLUNTARY:
        raise ValueError(N_("Unknown answer to the question on voluntary consent"))
    return title, ids, clean


def _finding(level: str, rule: str, text: str, ref: str, fix: tuple = ()) -> dict:
    return {"level": level, "rule": rule, "text": text, "ref": ref, "fix": fix}


def findings(form: dict, org: dict, activities: list, processors: list,
             notice_settings: dict = None) -> list:
    """What is missing or worth knowing before the form is approved (rules C1 to C8).
    activities: every RoPA activity of the organisation. ACTION blocks the approval.
    fix: ("form",) form settings, ("org",) organisation details, ("activity", id) the
    activity's consent fields in the RoPA, ("processors",) the
    Processors and transfers page."""
    gdpr = (org.get("gdpr_applies") or "") == rc.YES
    by_id = {a["id"]: a for a in activities}
    result = []
    ids = form.get("activity_ids") or []
    if not ids:
        result.append(_finding(ACTION, "C1", N_("Choose at least one activity for this form."),
                               N_("FADP art. 6 para. 6"), ("form",)))
    chosen = []
    for activity_id in ids:
        activity = by_id.get(activity_id)
        if activity is None or activity.get("status") == "retired":
            result.append(_finding(ACTION, "C1", N_("An activity of this form was removed or "
                                   "retired in the RoPA: take it out of the form."),
                                   N_("FADP art. 6 para. 6"), ("form",)))
            continue
        chosen.append(activity)
        name = f"{activity['ref']} “{activity['name']}”"
        if not is_consent_based(activity, notice_settings):
            result.append(_finding(ACTION, "C1", i18n.fmt(N_('{name} is no longer based on consent in the RoPA: take it out of the form, or set consent to Yes.'), name=name),
                                   N_("FADP art. 31 para. 1"), ("form",)))
        if not activity.get("data_categories"):
            result.append(_finding(ACTION, "C1", i18n.fmt(N_('{name}: say which data you use (RoPA, data categories). People can only agree if they know.'), name=name),
                                   N_("FADP art. 6 para. 6"), ("activity", activity["id"])))
        if not (activity.get("consent_withdraw") or "").strip():
            result.append(_finding(
                ACTION, "C3", i18n.fmt(N_('{name}: say how people can withdraw their consent, for example by e-mail to an address of yours.'), name=name),
                N_("GDPR art. 7 para. 3") if gdpr else N_("FADP art. 6 para. 6"),
                ("activity", activity["id"])))
        missing = [rc.CONSENT_FIELDS[key] for key in ("consent_where", "consent_proof")
                   if not (activity.get(key) or "").strip()]
        if missing:
            result.append(_finding(CHECK, "C4", i18n.fmt(
                N_("{name}: record {missing} (for example: signed forms in the office binder)."),
                name=name, missing=i18n.Joined(N_(" and "), missing, lower=False)),
                                   rc.CONSENT_REFERENCE, ("activity", activity["id"])))
        if activity.get("sensitive"):
            result.append(_finding(
                INFO, "C5", i18n.fmt(N_('{name} uses sensitive data: the form has a separate box that asks for express consent and names these data.'), name=name),
                N_("FADP art. 5 let. c and art. 6 para. 7 let. a; GDPR art. 9 para. 2 let. a")
                if gdpr else N_("FADP art. 5 let. c and art. 6 para. 7 let. a")))
        if "minors" in (activity.get("data_subjects") or []):
            result.append(_finding(
                INFO, "C6", i18n.fmt(N_('{name} concerns minors: the form has a signature block for a parent or legal representative, and for the young person if able to understand the form (Swiss law sets no fixed age).'), name=name),
                N_("Swiss Civil Code art. 16 and art. 19c para. 1")))
            if gdpr:
                result.append(_finding(
                    CHECK, "C6", i18n.fmt(N_('{name}: if you offer an online service directly to children in the EU, a parent must consent for a child under 16 (some EU countries set a lower age, never below 13).'), name=name), N_("GDPR art. 8 para. 1 and 2")))
    if not (org.get("contact_email") or org.get("address") or "").strip():
        result.append(_finding(ACTION, "C2", N_("Add a postal address or a contact e-mail of the "
                               "organisation: people must know who asks for their consent."),
                               N_("FADP art. 19 para. 2 let. a"), ("org",)))
    used = linked_processors(processors, [a["id"] for a in chosen])
    for row in pr.disclosures_abroad(used, chosen):
        if row["level"] in (pr.ACTION, pr.CHECK):  # no safeguard, or adequacy on a condition
            result.append(_finding(
                ACTION if row["level"] == pr.ACTION else CHECK, "C7",
                i18n.fmt(N_("{who}: {note}"), who=row["recipient"] or row["source"],
                         note=row["note"]),
                N_("FADP art. 16 para. 2 and art. 19 para. 4"), ("processors",)))
    for processor in used:
        if pr.abroad_status(processor) == pr.UNKNOWN:
            result.append(_finding(CHECK, "C7", i18n.fmt(N_('{name}: record where it stores the data, so the form can name the countries.'), name=processor['name']),
                                   N_("FADP art. 19 para. 4"), ("processors",)))
    voluntary = (form.get("settings") or {}).get("voluntary") or ""
    if not voluntary:
        result.append(_finding(ACTION, "C8", N_("Answer the question: can people say no and still "
                               "take part or use your service?"),
                               N_("FADP art. 6 para. 6; GDPR art. 7 para. 4") if gdpr
                               else N_("FADP art. 6 para. 6"), ("form",)))
    elif voluntary == "no":
        result.append(_finding(
            ACTION, "C8", N_("Consent is not voluntary if people must agree to take part. Use "
            "consent only for what people can refuse; for what is needed for the membership "
            "or the service, use another legal basis (for example the contract) and inform "
            "people in the privacy notice. Ask your DPO if unsure."),
            N_("FADP art. 6 para. 6, art. 31 para. 2 let. a; GDPR art. 7 para. 4") if gdpr
            else N_("FADP art. 6 para. 6, art. 31 para. 2 let. a"), ("form",)))
    return sorted(result, key=lambda f: (LEVEL_ORDER[f["level"]], f["rule"]))


def can_approve(found: list) -> bool:
    return not any(f["level"] == ACTION for f in found)


# --- The form itself ----------------------------------------------------------------------------

def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text[:1].isupper() and not text[1:2].isupper() \
        else text


def org_contact(org: dict) -> str:
    """Postal address on one line: street, postcode and town."""
    town = " ".join(_clean(org.get(k)) for k in ("postcode", "town") if _clean(org.get(k)))
    return ", ".join(p for p in (_clean(org.get("address")), town) if p)


def build(form: dict, org: dict, activities: list, processors: list, lang: str = None,
          version: int = None) -> dict:
    """The form as a structure (title, blocks, boxes, signatures), the same for the preview,
    the PDF and the approved snapshot. activities: every RoPA activity of the organisation.
    lang: the language of the form; by default the organisation's document language."""
    lang = lang or org.get("document_language") or i18n.document_default(org.get("canton"))
    lang = lang if lang in ct.TEXTS else i18n.DEFAULT
    T, words = ct.TEXTS[lang], ct.SENSITIVE_WORDS[lang]
    t = lambda text: i18n.gettext(text, lang)  # noqa: E731
    settings = form.get("settings") or {}
    org_name = _clean(org.get("name"))
    by_id = {a["id"]: a for a in activities}
    chosen = [by_id[i] for i in form.get("activity_ids") or [] if i in by_id]
    who = [org_name]
    contact = org_contact(org)
    if contact:
        who.append(contact)
    reach = ", ".join(x for x in (_clean(org.get("contact_email")),
                                  _clean(org.get("contact_phone"))) if x)
    if reach:
        who.append(T["contact"].format(contact=reach))
    adviser = ", ".join(x for x in (_clean(org.get("adviser_name")),
                                    _clean(org.get("adviser_company")),
                                    _clean(org.get("adviser_email"))) if x)
    if adviser:
        who.append(T["adviser"].format(adviser=adviser))
    sections, withdraw, keep = [], [], []
    for activity in chosen:
        used = linked_processors(processors, [activity["id"]])
        data = [_clean(c.get("description")) or t(rc.DATA_CATEGORIES.get(c.get("category"), ""))
                for c in activity.get("data_categories") or []]
        sensitive = [words[s] for s in activity.get("sensitive") or [] if s in words]
        recipients = []
        for row in activity.get("recipients") or []:
            if row.get("type") in ("processors", "abroad"):
                continue  # named from the processor list and the transfers below
            label = _clean(row.get("detail")) or t(rc.RECIPIENTS.get(row.get("type"), ""))
            if label and label not in recipients:
                recipients.append(label)
        if used:
            recipients.append(T["processors"].format(names=", ".join(
                _clean(p["name"]) for p in used)))
        countries = {}
        for row in pr.disclosures_abroad(used, [activity]):
            status, _ = rc.adequacy(row["country"])
            protection = T["adequate"] if status == "adequate" else T["safeguarded"] if \
                row["safeguard"] and row["safeguard"] != "adequacy" else ""
            if protection or row["country"] not in countries:
                countries[row["country"]] = protection
        abroad = ""
        if countries:  # the country is always named; the protection only when it is known
            abroad = T["abroad"].format(countries=", ".join(
                T["abroad_safeguard"].format(country=country, protection=protection)
                if protection else country for country, protection in countries.items()))
        retention = []
        for c in activity.get("data_categories") or []:
            if _clean(c.get("retention")):
                label = _clean(c.get("description")) or t(rc.DATA_CATEGORIES.get(
                    c.get("category"), ""))
                retention.append(f"{label}: {_clean(c.get('retention'))}")
        subs = [_clean(s) for s in activity.get("sub_purposes") or [] if _clean(s)]
        boxes = [{"text": T["agree_box"].format(item=_lower_first(s).rstrip(".")),
                  "explicit": False} for s in subs] or [
            {"text": T["agree_purpose"].format(org=org_name, purpose=_lower_first(
                _clean(activity.get("purpose"))).rstrip(".")), "explicit": False}]
        if sensitive:
            template = "explicit_box_minor" if "minors" in (activity.get("data_subjects")
                                                            or []) else "explicit_box"
            boxes.append({"text": T[template].format(org=org_name, items="; ".join(sensitive)),
                          "explicit": True})
        sections.append({
            "activity_id": activity["id"], "title": _clean(activity["name"]),
            "rows": [(T["what_for"], [_clean(activity.get("purpose"))]),
                     (T["what_data"], data + ([T["sensitive_line"].format(
                         items="; ".join(sensitive))] if sensitive else [])),
                     (T["who_receives"], (recipients or [T["only_us"]])
                      + ([abroad] if abroad else [])),
                     *([(T["how_long"], retention)] if retention else [])],
            "boxes": boxes})
        how = _clean(activity.get("consent_withdraw"))
        if how and how not in withdraw:
            withdraw.append(how)
        where = _clean(activity.get("consent_where"))
        if where and where not in keep:
            keep.append(where)
    choice = [T["voluntary"]]
    if withdraw:
        choice.append(T["withdraw"].format(how="; ".join(withdraw)))
    choice.append(T["rights"])
    if settings.get("notice_where"):
        choice.append(T["notice"].format(where=_clean(settings["notice_where"])))
    minors = any("minors" in (a.get("data_subjects") or []) for a in chosen)
    return {"title": _clean(form.get("title")), "lang": lang, "version": version,
            "rule_version": RULE_VERSION, "org": org_name,
            "intro": _clean(settings.get("intro")) or T["intro"].format(org=org_name),
            "who_title": T["who"], "who": who, "sections": sections,
            "choice_title": T["your_choice"], "choice": choice, "minors": minors,
            "keep_where": "; ".join(keep)}


# --- Where things stand -------------------------------------------------------------------------

def changed_since(form: dict, org: dict, activities: list, processors: list) -> list:
    """What changed after the form's last approval: its activities, the organisation's
    details, its data processors."""
    approved_at = form.get("approved_at") or ""
    if not approved_at:
        return []
    ids = set(form.get("activity_ids") or [])
    changed = [f"{a['ref']} {a['name']}" for a in activities
               if a["id"] in ids and (a.get("updated_at") or "") > approved_at]
    changed += [f"{p['ref']} {p['name']}" for p in linked_processors(processors, ids)
                if (p.get("updated_at") or "") > approved_at]
    if (org.get("updated_at") or "") > approved_at:
        changed.append(N_("Organisation details"))
    return changed


def form_state(form: dict, org: dict, activities: list, processors: list,
               notice_settings: dict = None) -> str:
    """IN_DRAFT, UPDATE, READY (or RETIRED) for one form."""
    if form["status"] == RETIRED:
        return RETIRED
    if form["status"] == DRAFT:
        return IN_DRAFT
    if changed_since(form, org, activities, processors) or not can_approve(
            findings(form, org, activities, processors, notice_settings)):
        return UPDATE
    return READY


def overview(org: dict, activities: list, processors: list, forms: list,
             notice_settings: dict = None) -> list:
    """One row per activity based on consent: its forms and where it stands. The best form
    counts (an activity with one ready form is in order)."""
    states = {f["id"]: form_state(f, org, activities, processors, notice_settings)
              for f in forms}
    rows = []
    for activity in consent_activities(activities, notice_settings):
        own = [f for f in forms if activity["id"] in (f.get("activity_ids") or [])
               and states[f["id"]] != RETIRED]
        own_states = [states[f["id"]] for f in own]
        state = next((s for s in (READY, UPDATE, IN_DRAFT) if s in own_states), NO_FORM)
        form = next((f for f in own if states[f["id"]] == state), None)
        rows.append({"activity": activity, "state": state, "form": form, "forms": own})
    return rows


def explain(row: dict) -> tuple:
    """(sentence, button label) in plain words for one overview row."""
    state, form = row["state"], row["form"]
    if state == NO_FORM:
        text = (N_("This activity relies on consent but has no written form yet. It uses "
                   "sensitive data, so the form must ask for express consent.")
                if row["activity"].get("sensitive")
                else N_("This activity relies on consent but has no written form yet."))
        return (text,
                N_("Create form"))
    if state == IN_DRAFT:
        return (i18n.fmt(N_('The form “{title}” is being prepared: read it and approve it.'), title=form['title']),
                N_("Open form"))
    if state == UPDATE:
        return (i18n.fmt(N_('Something changed since “{title}” was approved: check it and approve a new version.'), title=form['title']), N_("Open form"))
    return (i18n.fmt(N_('“{title}” version {version} is approved and ready to print.'), title=form['title'], version=form['version']),
            N_("Open form"))


def score(states: list) -> int:
    if not states:
        return 100
    return round(100 * states.count(READY) / len(states))


def tiles(states: list) -> list:
    return [{"key": key, "title": title, "count": sum(s in members for s in states),
             "state": colour if any(s in members for s in states) else "done",
             "members": members} for key, title, members, colour in TILES]


def next_steps(rows: list, count: int = 3) -> list:
    open_rows = [r for r in rows if r["state"] in STEP_ORDER]
    return sorted(open_rows, key=lambda r: (STEP_ORDER[r["state"]],
                                            not r["activity"].get("sensitive"),
                                            r["activity"].get("ref", "")))[:count]


def serious_gap(rows: list) -> str:
    """Red strip: sensitive data used on consent without an approved form."""
    names = [r["activity"]["name"] for r in rows
             if r["activity"].get("sensitive") and r["state"] in (NO_FORM, IN_DRAFT)]
    if not names:
        return ""
    shown = ", ".join(f"“{n}”" for n in names[:3])
    if len(names) > 3:
        shown = i18n.fmt(N_("{names} and {more} more"), names=shown, more=len(names) - 3)
    template = (N_("{shown} uses sensitive data on the basis of consent, without an approved "
                   "form. This consent must be express (FADP art. 6 para. 7 let. a): prepare and "
                   "approve the form before you collect the data.") if len(names) == 1 else
                N_("{shown} use sensitive data on the basis of consent, without an approved "
                   "form. This consent must be express (FADP art. 6 para. 7 let. a): prepare and "
                   "approve the form before you collect the data."))
    return i18n.fmt(template, shown=shown)


def dashboard_status(rows: list) -> tuple:
    """(status, detail) for the dashboard: "todo", "check" or "done"."""
    if not rows:
        return "done", N_("No activity based on consent.")
    missing = [r for r in rows if r["state"] in (NO_FORM, UPDATE)]
    drafts = [r for r in rows if r["state"] == IN_DRAFT]
    if missing:
        first = missing[0]["activity"]["name"]
        return "todo", i18n.fmt(
            N_("{missing} activity needs a new or updated consent form, first “{first}”.")
            if len(missing) == 1 else
            N_("{missing} activities need a new or updated consent form, first “{first}”."),
            missing=len(missing), first=first)
    if drafts:
        return "check", i18n.fmt(N_('{drafts} form(s) in draft: read and approve.'), drafts=len(drafts))
    return "done", i18n.fmt(N_("{rows} activity with a ready form.") if len(rows) == 1
                            else N_("{rows} activities with a ready form."), rows=len(rows))
