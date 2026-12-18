"""Fill one existing organisation with synthetic demo data in every module.

Run in the project folder:

    python3 -m tools.demo_data --org "Demo Association"
    python3 -m tools.demo_data --org "Demo Association" --actor anna@example.ch

A copy of the database is written to demo_backup/<date-time>/ first; nothing is deleted.
All people, addresses and companies are fictional (synthetic data only). The data is entered
through the same storage functions as the screens, so every role check and the audit log apply,
and the actor (an Org Admin of the organisation) is recorded as the person who did it.

What it adds: organisation details, setup wizard with the Swiss association template (RoPA,
processors, privacy and cookie notice settings, consent form drafts, library drafts), processor
contracts and countries, security measures, a DPIA check and a DPIA, four access requests at
different stages, two incidents (one closed), a staff report, library documents and a training
session, an approved gap analysis and a question to the DPO. Some items stay open on purpose,
so the Dashboard shows work to do.
"""
import argparse
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import dpia as dp
import dpia_catalogue as dc
import gap_catalogue as gc
import incidents as inc
import library_export
import security_catalogue as sc
import storage
import wizard_apply
import wizard_flow as wf

MARKER = "demo_data:{org_id}"
PDF = b"%PDF-1.4\n% Castrum DPO synthetic demo file\n%%EOF\n"


def wizard_answers(notice_language: str = "fr") -> dict:
    """A small Vaud association (social help, events, newsletter) using the template."""
    answers = {
        "legal_form": "association", "use_template": "yes", "sector": "social_health",
        "canton": "VD", "public_task": "no",
        "headcount": {"full_time": 2, "part_time": 4, "volunteers": 35},
        "sens_health": "yes", "sens_health_groups": ["beneficiaries"], "sens_beliefs": "no",
        "sens_social_aid": "no", "sens_prosecution": "no", "sens_biometric": "no",
        "sens_large_scale": "no", "profiling": "no",
        "tools_office": ["infomaniak"], "tools_newsletter": ["mailchimp"], "tools_payment": [],
        "tools_admin": ["fiduciary"], "tools_online": [], "tools_other": "",
        "web_host": "Hostpoint", "it_support": "yes",
        "it_support_name": "Informatique Léman Sàrl",
        "eu_office": "no", "eu_target": "no", "eu_tracking": "no", "partners_abroad": "no",
        "website_url": "https://www.demo-association.ch", "site_features": ["statistics"],
        "privacy_contact": "protection@demo-association.ch", "notice_language": notice_language,
        "responsible_name": "Claire Dubois", "acts_as_processor": "no", "castrum_adviser": "yes",
    }
    for key in wf.GROUP_QUESTIONS:
        if wf.group_shown(answers, key):
            answers[f"group_{key}"] = "yes" if key in (
                "members", "board_assembly", "donors", "volunteers", "staff", "beneficiaries",
                "events", "newsletter", "website", "photos_media") else "no"
    return answers


def find_actor(conn, org_id: str, actor: str = None) -> str:
    """The account that enters the data: the given e-mail (or id), else the first Org Admin."""
    members = {m["user"]: m for m in storage.list_members(conn, org_id)}
    if actor:
        by_mail = {(m["email"] or "").casefold(): user for user, m in members.items()}
        user = by_mail.get(actor.casefold(), actor)
        if user not in members or members[user]["role"] not in ("admin", "editor"):
            raise ValueError(f"{actor} is not an Org Admin or Editor of this organisation")
        return user
    admins = [user for user, m in members.items() if m["role"] == "admin"]
    if not admins:
        raise ValueError("This organisation has no Org Admin yet: invite one first")
    return admins[0]


def find_org(conn, name: str) -> str:
    rows = [o for o in storage.list_organisations(conn) if o["name"].casefold() == name.casefold()]
    if len(rows) != 1:
        raise ValueError(f"Found {len(rows)} organisations named {name!r} (need exactly one)")
    return rows[0]["id"]


def _org_details(conn, org_id: str, actor: str) -> None:
    storage.update_organisation(
        conn, org_id, actor, address="Avenue de la Gare 12", postcode="1003", town="Lausanne",
        canton="VD", contact_email="info@demo-association.ch", contact_phone="021 000 00 00",
        uid_number="CHE-000.000.000")


def _processors(conn, org_id: str, actor: str) -> None:
    """Contracts and server countries. Mailchimp (United States, no contract yet) stays open on
    purpose, so the Dashboard and the transfer checks have something to show."""
    details = {
        "infomaniak": {"hosting_country": "Switzerland", "provider_country": "Switzerland",
                       "contract_status": "signed"},
        "hostpoint": {"hosting_country": "Switzerland", "provider_country": "Switzerland",
                      "contract_status": "signed"},
        "informatique": {"hosting_country": "Switzerland", "provider_country": "Switzerland",
                         "contract_status": "signed"},
        "mailchimp": {"hosting_country": "United States"},
        "fiduciary": {"name": "Fiduciaire Exemple SA", "hosting_country": "Switzerland",
                      "provider_country": "Switzerland", "contract_status": "in_progress"},
    }
    for row in storage.list_processors(conn, org_id):
        fields = next((v for k, v in details.items() if k in row["name"].casefold()), None)
        if fields:
            storage.update_processor(conn, org_id, row["id"], actor, **fields)


def _activities(conn, org_id: str, actor: str) -> None:
    """The first six activities are checked and in use; the others stay drafts to review."""
    for activity in storage.list_activities(conn, org_id)[:6]:
        storage.update_activity(conn, org_id, activity["id"], actor, status="active",
                                owner="Claire Dubois")


def _security(conn, org_id: str, actor: str, today: date) -> None:
    """Most essential measures in place, some partly, a few not yet."""
    plan = {"yes": ("A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "D1", "E1", "F1", "G1"),
            "partly": ("A4", "B4", "C3", "E2", "G2"),
            "no": ("A5", "B5", "F2")}
    owners = {"A": "Claire Dubois", "B": "Informatique Léman Sàrl"}
    for answer, keys in plan.items():
        for key in keys:
            if key not in sc.BY_KEY:
                continue
            storage.save_security_answer(
                conn, org_id, actor, key, today, answer=answer,
                owner=owners.get(key[0], "Marc Rochat"),
                evidence="Demo: see the IT folder" if answer == "yes" else "")


def _dpia(conn, org_id: str, actor: str) -> None:
    """A check on the health-data activity, and a DPIA in progress (not approved)."""
    activities = storage.list_activities(conn, org_id)
    target = next((a for a in activities if a["sensitive"]), activities[0])
    answers = {"sens_large": dc.YES, "public_monitoring": dc.NO, "overall": dc.NO,
               **{q.key: dc.NO for q in dc.NOTABLE}}
    check_id = storage.save_dpia_check(conn, org_id, actor, [target["id"]], answers, dp.DO)
    dpia_id = storage.start_dpia(conn, org_id, actor, f"DPIA: {target['name']}",
                                 [target["id"]], check_id)
    storage.save_dpia_sections(conn, org_id, dpia_id, actor, "context", {
        "current": "Social workers keep paper and digital files on the people they support.",
        "planned": "A shared online case file, hosted in Switzerland.",
        "why_change": "Paper files get lost and cannot be locked."})
    storage.save_dpia_sections(conn, org_id, dpia_id, actor, "principles",
                               {key: "yes" for key, _, _ in dc.PRINCIPLES[:5]})
    for risk in storage.list_dpia_risks(conn, org_id, dpia_id)[:2]:
        storage.update_dpia_risk(conn, org_id, dpia_id, risk["id"], actor, likelihood=3,
                                 severity=3, measures=["A1"], res_likelihood=1, res_severity=2)


def _requests(conn, org_id: str, actor: str, today: date) -> None:
    """Four access requests: new and almost due, in review, approved, answered and closed."""
    storage.add_case(conn, "Sophie Martin", today - timedelta(days=26), "both", channel="email",
                     message="Hello, which data do you hold about me? Sophie Martin",
                     org_id=org_id)
    review = storage.add_case(conn, "Luca Bernasconi", today - timedelta(days=12), "both",
                              channel="post", message="Request for access (FADP art. 25)",
                              org_id=org_id)
    storage.verify_identity(conn, review, storage.METHODS[0], actor)
    storage.set_status(conn, review, "in_review", actor)
    approved = storage.add_case(conn, "Fatima Haddad", today - timedelta(days=8), "both",
                                channel="web_form", message="Please send me a copy of my data.",
                                org_id=org_id)
    storage.verify_identity(conn, approved, storage.METHODS[2], actor)
    storage.set_status(conn, approved, "in_review", actor)
    storage.record_decision(conn, approved, "full", "", "", actor, checklist=True)
    storage.set_status(conn, approved, "approved", actor)
    closed = storage.add_case(conn, "Jean Favre", today - timedelta(days=20), "both",
                              channel="in_person", message="Access request made at the office.",
                              org_id=org_id)
    storage.verify_identity(conn, closed, storage.METHODS[4], actor)
    storage.set_status(conn, closed, "in_review", actor)
    storage.record_decision(conn, closed, "partial", "third_party",
                            "Notes about another beneficiary removed", actor, checklist=True)
    storage.set_status(conn, closed, "approved", actor)
    storage.record_delivery(conn, closed, "registered_post", "RR 98.765.432.1 CH", actor)
    storage.set_status(conn, closed, "sent", actor)
    storage.set_status(conn, closed, "closed", actor)


def _incidents(conn, org_id: str, actor: str, now: datetime) -> None:
    """A closed e-mail mistake (low risk) and an open lost laptop still to assess."""
    sent = storage.add_incident(
        conn, org_id, actor, "Newsletter sent with all addresses visible",
        now - timedelta(days=40), cause="wrong_recipient", effects=["confidentiality"],
        personal_data="yes", people_count=120, encrypted="no",
        description="The newsletter went out with all addresses in the To field.",
        measures="Apology e-mail sent; newsletters only through Mailchimp from now on.",
        reported_by="Marc Rochat")
    storage.confirm_risk(conn, org_id, sent, actor, inc.RISK,
                         "E-mail addresses only, members already know each other")
    current = storage.get_incident(conn, org_id, sent)
    org = dict(storage.get_organisation(conn, org_id))
    for duty in inc.open_duties(current, org, [], now):
        storage.record_notice(conn, org_id, sent, actor, duty, now - timedelta(days=39), "email")
    storage.close_incident(conn, org_id, sent, actor)
    storage.add_incident(
        conn, org_id, actor, "Laptop of a social worker stolen", now - timedelta(hours=20),
        cause="lost_device", effects=["confidentiality", "availability"], personal_data="unsure",
        description="Laptop stolen from a car. Disk encryption not confirmed yet.",
        reported_by="Claire Dubois")
    storage.add_report(conn, org_id, actor, now - timedelta(hours=3),
                       "A USB key with the volunteer list is missing after the summer fair.",
                       kind="lost_device")


def _library(conn, org_id: str, actor: str, today: date) -> None:
    """An approved data protection policy, a signed agreement, and a training session."""
    data = storage.library_template_data(conn, org_id)
    lang = storage.document_language(data["org"])
    draft = library_export.build("dp_policy", data["org"], data["activities"],
                                 data["processors"], lang)
    policy = storage.add_library_document(
        conn, org_id, actor, "dp_policy", "Data protection policy",
        library_export.filename(draft), library_export.to_docx(draft), note="Demo version")
    storage.approve_library_version(conn, org_id, policy, actor, today)
    infomaniak = next((p for p in storage.list_processors(conn, org_id)
                       if "infomaniak" in p["name"].casefold()), None)
    if infomaniak:
        storage.add_library_document(conn, org_id, actor, "dpa",
                                     "Data processing agreement Infomaniak",
                                     "dpa-infomaniak.pdf", PDF, processor_id=infomaniak["id"])
    storage.add_training_session(conn, org_id, actor, today - timedelta(days=60),
                                 "Data protection basics for volunteers", "volunteers", 18)


def _gap(conn, org_id: str, actor: str) -> None:
    """A gap analysis answered and approved: a few gaps remain."""
    check_id = storage.start_gap_check(conn, org_id, actor)
    gaps = {"rt_find": gc.PARTLY, "pr_shadow": gc.NO, "rec_delete": gc.PARTLY}
    for item in gc.ITEMS:
        if item.kind == gc.QUESTION:
            storage.save_gap_answer(conn, org_id, check_id, actor, item.key,
                                    gaps.get(item.key, gc.YES))
    storage.approve_gap_check(conn, org_id, check_id, actor)


def fill(conn, org_id: str, actor: str, now: datetime = None) -> dict:
    """Add the demo data to one organisation. Refuses a second run on the same organisation."""
    now = now or datetime.now()
    today = now.date()
    key = MARKER.format(org_id=org_id)
    if storage.get_meta(conn, key):
        raise ValueError("Demo data was already added to this organisation")
    _org_details(conn, org_id, actor)
    lang = storage.document_language(storage.get_organisation(conn, org_id))
    created = wizard_apply.apply(conn, org_id, actor, wizard_answers(lang), today)
    _activities(conn, org_id, actor)
    _processors(conn, org_id, actor)
    _security(conn, org_id, actor, today)
    _dpia(conn, org_id, actor)
    _requests(conn, org_id, actor, today)
    _incidents(conn, org_id, actor, now)
    _library(conn, org_id, actor, today)
    _gap(conn, org_id, actor)
    storage.add_support_message(
        conn, org_id, actor, "Hello, do we need consent to publish photos of our summer fair "
        "on our website?")
    storage.set_meta(conn, key, now.isoformat(timespec="seconds"))
    return created


def backup(path: Path, base: Path, now: datetime = None) -> Path:
    """Copy the database into demo_backup/<date-time>/ (SQLite backup, safe while open)."""
    now = now or datetime.now()
    folder = base / "demo_backup" / now.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    target = folder / path.name
    source, copy = sqlite3.connect(path), sqlite3.connect(target)
    with copy:
        source.backup(copy)
    source.close()
    copy.close()
    return target


def restore(copy: Path, path: Path) -> None:
    """Put the backup back in place (used when the demo data could not be added in full)."""
    source, target = sqlite3.connect(copy), sqlite3.connect(path)
    with target:
        source.backup(target)
    source.close()
    target.close()


def main(argv: list = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--org", default="Demo Association", help="organisation name")
    parser.add_argument("--actor", help="e-mail of the Org Admin who enters the data")
    parser.add_argument("--db", default="dsar.db", help="database file")
    args = parser.parse_args(argv)
    path = Path(args.db)
    if not path.exists():
        print(f"No database at {path}")
        return 1
    copy = backup(path, path.resolve().parent)
    conn = storage.connect(str(path))
    try:
        org_id = find_org(conn, args.org)
        actor = find_actor(conn, org_id, args.actor)
        created = fill(conn, org_id, actor)
        name = storage.get_organisation(conn, org_id)["name"]
    except Exception as error:  # noqa: BLE001 - any failure puts the backup back
        conn.close()
        restore(copy, path)
        print(f"Nothing added (database restored from the backup): {error}")
        return 1
    conn.close()
    print(f"Backup: {copy}")
    print(f"Demo data added to {name} as {actor}: {len(created['activities'])} activities, "
          f"{len(created['processors'])} processors, and data in every other module.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
