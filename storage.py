"""Case register for data access requests, stored in SQLite (synthetic data only)."""
import hashlib
import json
import math
import re
import sqlite3
import uuid
from datetime import date, datetime, timedelta

import access
import accounts
import audit
import auth
import consent_forms as cf
import incidents as inc
import dpia
import dpia_catalogue
import i18n
import library
import localities
import processors as pr
import registre_check as rc
import sector_templates as stpl
import security
import security_catalogue
import support
import wizard_flow
import wizard_rules
from deadlines import due_date, latest_extension
from i18n import N_

STATUSES = ("new", "in_review", "approved", "sent", "closed")
STAGES = ("Enregistrer", "Identifier", "Traiter", "Répondre", "Clôturer")  # the 5-stage procedure
OPEN = ("new", "in_review", "approved")  # the answer has not gone out yet


def connect(path: str = "dsar.db", check_same_thread: bool = True) -> sqlite3.Connection:
    """Open the database (and its audit log), creating or upgrading the tables.
    check_same_thread=False: for the web API, where one request may span worker threads."""
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    audit.attach(conn, path)  # the audit log is a separate file (dsar_audit.db)
    auth.create_tables(conn)
    accounts.create_tables(conn)
    access.create_tables(conn)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS cases (
               id        INTEGER PRIMARY KEY AUTOINCREMENT,
               requester TEXT NOT NULL,
               received  TEXT NOT NULL,
               law       TEXT NOT NULL,
               due       TEXT NOT NULL,
               status    TEXT NOT NULL DEFAULT 'new'
           )"""
    )
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(cases)")]
    if "request_type" not in columns:  # upgrades a database made by an earlier version
        conn.execute("ALTER TABLE cases ADD COLUMN request_type TEXT")
    if "needs_review" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN needs_review INTEGER NOT NULL DEFAULT 0")
    if "message" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN message TEXT")
    if "identity" not in columns:  # NULL means not verified
        conn.execute("ALTER TABLE cases ADD COLUMN identity TEXT")
    if "customer_id" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN customer_id TEXT")
    if "submitted_by" not in columns:  # a Reporter who passed on the request
        conn.execute("ALTER TABLE cases ADD COLUMN submitted_by TEXT")
    for column in ("decision", "decision_ground", "decision_note", "delivery", "delivery_detail"):
        if column not in columns:
            conn.execute(f"ALTER TABLE cases ADD COLUMN {column} TEXT")
    if "channel" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN channel TEXT")
    if "include_internal" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN include_internal INTEGER NOT NULL DEFAULT 0")
    if "org_id" not in columns:  # each case belongs to one organisation
        conn.execute("ALTER TABLE cases ADD COLUMN org_id TEXT")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS events (
               id      INTEGER PRIMARY KEY AUTOINCREMENT,
               case_id INTEGER NOT NULL,
               at      TEXT NOT NULL,
               actor   TEXT NOT NULL,
               action  TEXT NOT NULL
           )"""
    )
    _create_registre_tables(conn)
    _create_processor_tables(conn)
    _create_notice_tables(conn)
    _create_incident_tables(conn)
    _create_support_tables(conn)
    _create_wizard_tables(conn)
    _create_security_tables(conn)
    _create_dpia_tables(conn)
    _create_consent_tables(conn)
    _create_audit_report_tables(conn)
    _create_library_tables(conn)
    _create_template_tables(conn)
    _create_gap_tables(conn)
    if conn.execute("SELECT 1 FROM cases WHERE org_id IS NULL LIMIT 1").fetchone():
        with conn:  # cases made before organisations existed belong to the demo organisation
            conn.execute("UPDATE cases SET org_id = ? WHERE org_id IS NULL", (demo_org_id(conn),))
    return conn


# The prototype's mailbox, customer file and data sources are those of a fictional company,
# owned by the user "demo" (sign-in with a password comes later).
DEMO_ORG = "Entreprise Fictive SA (demo)"
DEMO_USER = "demo"


def demo_org_id(conn) -> str:
    """Id of the demo organisation, created the first time it is needed."""
    row = conn.execute("SELECT id FROM organisations WHERE name = ? AND owner = ?",
                       (DEMO_ORG, DEMO_USER)).fetchone()
    if row:
        return row["id"]
    return add_organisation(conn, "system", DEMO_ORG, "sa", address="Rue de l'Exemple 10",
                            postcode="1003", town="Lausanne", canton="VD",
                            contact_email="privacy@example.com")


def controller_line(org) -> str:
    """Controller as written on letters and reports: name, address, town, e-mail."""
    org = dict(org)
    town = " ".join(part for part in (org.get("postcode"), org.get("town")) if part)
    return ", ".join(part for part in (org.get("name"), org.get("address"), town,
                                       org.get("contact_email")) if part)


def stage(case) -> int:
    """Stage of the 5-stage procedure (1-5), or 6 when the case is closed."""
    status = case["status"]
    if status == "closed":
        return 6
    if status == "sent":
        return 5
    if case["request_type"] != "access":  # no decision or data collection for these
        return {"new": 1, "in_review": 3, "approved": 4}[status]
    if case["decision"]:
        return 4
    if case["needs_review"] or not case["identity"]:
        return 1
    return 3 if case["customer_id"] else 2


def get_meta(conn, key: str):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn, key: str, value: str) -> None:
    with conn:
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def next_status(status: str):
    """The only status allowed after `status`, or None if the case is finished."""
    position = STATUSES.index(status)
    return STATUSES[position + 1] if position + 1 < len(STATUSES) else None


def _log(conn, case_id: int, actor: str, action: str, need: str = "edit") -> None:
    """Journal of one request. Also the permission check and the central audit log entry of
    every change to a request (it runs inside the change's transaction)."""
    row = conn.execute("SELECT org_id FROM cases WHERE id = ?", (case_id,)).fetchone()
    org_id = row["org_id"] if row else None
    _guard(conn, org_id, actor, need, action, f"request {case_id}")
    conn.execute(
        "INSERT INTO events (case_id, at, actor, action) VALUES (?, ?, ?, ?)",
        (case_id, datetime.now().astimezone().isoformat(timespec="seconds"), actor, action),
    )


def _guard(conn, org_id, actor, need, action, obj) -> None:
    """Check the actor's right (access.py) and write the central audit entry (audit.py).
    need=None: the caller has checked already (deleting an organisation)."""
    if need is not None:
        access.check(conn, org_id, actor, need)
    if access.enforced(conn):
        audit.record(conn, action, user_id=actor, org_id=org_id, obj=obj,
                     role=access.role(conn, org_id, actor) if org_id else None,
                     support=bool(org_id) and access.via_support(conn, org_id, actor))


def list_events(conn, case_id: int) -> list:
    return conn.execute(
        "SELECT at, actor, action FROM events WHERE case_id = ? ORDER BY id", (case_id,)
    ).fetchall()


# How the request reached us. Any form is valid for the right of access (art. 25 LPD).
CHANNELS = {"email": N_("E-mail"), "phone": N_("Phone call"), "post": N_("Letter (post)"),
            "in_person": N_("In person"), "web_form": N_("Web form"), "other": N_("Other")}


def add_case(conn, requester: str, received: date, law: str,
             request_type: str = "access", suggested: str = None,
             needs_review: bool = False, message: str = None, channel: str = None,
             org_id: str = None) -> int:
    """New case. Without org_id it goes to the demo organisation, which owns the inbox."""
    if not requester.strip():
        raise ValueError(N_("Requester name is empty"))
    if channel is not None and channel not in CHANNELS:
        raise ValueError(N_("Unknown channel"))
    due = due_date(received, law)
    org_id = org_id or demo_org_id(conn)
    with conn:  # commits on success
        cursor = conn.execute(
            "INSERT INTO cases (requester, received, law, due, request_type, needs_review,"
            " message, channel, org_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (requester.strip(), received.isoformat(), law, due.isoformat(), request_type,
             int(needs_review), message, channel, org_id),
        )
        note = f"case registered as {request_type}"
        if channel:
            note += f", received by {CHANNELS[channel].lower()}"
        if suggested:
            note += f" (model suggested {suggested})"
        _log(conn, cursor.lastrowid, "system", note)
    return cursor.lastrowid


def submit_request(conn, org_id: str, reporter: str, requester: str, contact: str,
                   received: date, channel: str, message: str) -> int:
    """A staff member (any role, Reporter included) passes on a request received from a
    person. It lands in Requests as "to confirm" (needs_review); the deadline counts from the
    date received, under both laws until the DPO confirms which applies."""
    reporter = _require_actor(reporter)
    get_organisation(conn, org_id)
    requester, contact = (requester or "").strip(), (contact or "").strip()
    message = (message or "").strip()
    if not requester:
        raise ValueError(N_("Enter the name of the person who asked"))
    if not message:
        raise ValueError(N_("Write what the person asks for"))
    if channel not in CHANNELS:
        raise ValueError(N_("Choose how the request came in"))
    if not isinstance(received, date) or received > date.today():
        raise ValueError(N_("Enter the date the request was received (not in the future)"))
    for value, limit in ((requester, 200), (contact, 200), (message, 4000)):
        if len(value) > limit or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", value):
            raise ValueError(N_("A field is too long or contains control characters"))
    text = message + (f"\n\nContact: {contact}" if contact else "")
    law = "both"
    with conn:
        cursor = conn.execute(
            "INSERT INTO cases (requester, received, law, due, request_type, needs_review,"
            " message, channel, org_id, submitted_by) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
            (requester, received.isoformat(), law, due_date(received, law).isoformat(),
             "access", text, channel, org_id, reporter))
        _log(conn, cursor.lastrowid, reporter,
             f"request passed on by {reporter}, received by {CHANNELS[channel].lower()}",
             need="report")
    return cursor.lastrowid


def list_submitted_requests(conn, org_id: str, reporter: str) -> list:
    """The requests one person passed on, newest first, with their status only."""
    return conn.execute("SELECT id, requester, received, status, due FROM cases WHERE "
                        "org_id = ? AND submitted_by = ? ORDER BY id DESC",
                        (org_id, reporter)).fetchall()


def list_cases(conn, org_id: str = None) -> list:
    """Cases of one organisation (all cases without org_id), most urgent first."""
    if org_id is None:
        return conn.execute("SELECT * FROM cases ORDER BY due, id").fetchall()
    return conn.execute("SELECT * FROM cases WHERE org_id = ? ORDER BY due, id",
                        (org_id,)).fetchall()


def set_status(conn, case_id: int, status: str, actor: str) -> None:
    """Move a case one step forward and record who did it."""
    actor = actor.strip()
    if not actor:
        raise ValueError(N_("Enter your name before changing a status"))
    case = conn.execute(
        "SELECT status, needs_review, identity, request_type, decision, delivery FROM cases WHERE id = ?", (case_id,)
    ).fetchone()
    if case is None:
        raise ValueError(i18n.fmt(N_('No case with id {case_id}'), case_id=case_id))
    old = case["status"]
    if status != next_status(old):
        raise ValueError(i18n.fmt(N_('Not allowed: {old} -> {status}'), old=old, status=status))
    if case["needs_review"]:
        raise ValueError(N_("Confirm the type and law of this case first"))
    if status in ("approved", "sent") and not case["identity"]:
        raise ValueError(N_("Verify the requester's identity first"))
    if status == "approved" and case["request_type"] == "access" and not case["decision"]:
        raise ValueError(N_("Record the DPO decision first"))
    if status == "sent" and case["request_type"] == "access" and not case["delivery"]:
        raise ValueError(N_("Record how the answer is delivered first"))
    with conn:  # status change and log entry are saved together
        cursor = conn.execute(
            "UPDATE cases SET status = ? WHERE id = ? AND status = ?", (status, case_id, old)
        )
        if cursor.rowcount == 0:
            raise ValueError(N_("Case was changed by someone else, reload the page"))
        _log(conn, case_id, actor, f"{old} -> {status}")
        if status == "closed":
            _log(conn, case_id, actor, "closing summary: " + _summary_text(answer_summary(conn, case_id)))


def answer_summary(conn, case_id: int):
    """When the answer was sent, how many days it took and whether the deadline was met."""
    case = conn.execute("SELECT received, due FROM cases WHERE id = ?", (case_id,)).fetchone()
    sent = [e for e in list_events(conn, case_id) if e["action"] == "approved -> sent"]
    if case is None or not sent:
        return None
    answered = date.fromisoformat(sent[-1]["at"][:10])
    return {"answered_on": answered,
            "days": (answered - date.fromisoformat(case["received"])).days,
            "on_time": answered <= date.fromisoformat(case["due"])}


def _summary_text(summary) -> str:
    return (f"answered on {summary['answered_on']}, {summary['days']} days after receipt, "
            + ("within the deadline" if summary["on_time"] else "after the deadline"))


def stats(conn, today: date = None, org_id: str = None) -> dict:
    """Numbers for the overview: open, overdue, due within 5 days, average days to answer."""
    today = today or date.today()
    open_cases = [c for c in list_cases(conn, org_id) if c["status"] in OPEN]
    left = [(date.fromisoformat(c["due"]) - today).days for c in open_cases]
    answered = [answer_summary(conn, c["id"]) for c in list_cases(conn, org_id)
                if c["status"] in ("sent", "closed")]
    answered = [a for a in answered if a]
    return {
        "open": len(open_cases),
        "overdue": sum(1 for d in left if d < 0),
        "soon": sum(1 for d in left if 0 <= d <= 5),
        "average_days": round(sum(a["days"] for a in answered) / len(answered), 1)
        if answered else None,
    }


DECISIONS = ("full", "partial", "refused", "deferred")
# Grounds for refusing, restricting or deferring (art. 26 LPD): (key, English, French)
GROUNDS = (
    ("formal_law", N_("A law provides it, e.g. professional secrecy (FADP art. 26 para. 1 let. a)"),
     "une loi au sens formel le prévoit (art. 26, al. 1, let. a, LPD)"),
    ("third_party", N_("Overriding interest of a third party (FADP art. 26 para. 1 let. b)"),
     "les intérêts prépondérants d'un tiers l'exigent (art. 26, al. 1, let. b, LPD)"),
    ("unfounded", N_("Request manifestly unfounded or abusive (FADP art. 26 para. 1 let. c)"),
     "la demande est manifestement infondée (art. 26, al. 1, let. c, LPD)"),
    ("own_interest", N_("Our overriding interest, and no data is passed to third parties (FADP art. 26 para. 2)"),
     "nos intérêts prépondérants l'exigent et les données ne sont pas communiquées à des tiers "
     "(art. 26, al. 2, LPD)"),
)


def record_decision(conn, case_id: int, decision: str, ground: str, note: str, actor: str,
                    include_internal: bool = False, checklist: bool = False) -> None:
    """The DPO decides how the access request is answered. A reason is mandatory unless full."""
    actor, note = actor.strip(), (note or "").strip()
    if not actor:
        raise ValueError(N_("Enter your name"))
    if decision not in DECISIONS:
        raise ValueError(N_("Choose a decision"))
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(i18n.fmt(N_('No case with id {case_id}'), case_id=case_id))
    if case["request_type"] != "access" or case["needs_review"]:
        raise ValueError(N_("Decisions exist only for confirmed access requests"))
    if not case["identity"]:
        raise ValueError(N_("Verify the requester's identity first"))
    if case["status"] != "in_review":
        raise ValueError(N_("A decision can be recorded only while the case is in review"))
    if decision != "full":
        include_internal = False  # a partial answer keeps the notes back by definition
    if decision == "full":
        ground, note = None, None
    else:
        if ground not in [g[0] for g in GROUNDS]:
            raise ValueError(N_("Choose the legal ground (art. 26)"))
        if not note:
            raise ValueError(N_("Explain the reason in a few words"))
    if decision in ("full", "partial") and not checklist:
        raise ValueError(N_("Confirm the pre-approval checks (complete and correct, own data only)"))
    with conn:
        conn.execute(
            "UPDATE cases SET decision = ?, decision_ground = ?, decision_note = ?,"
            " include_internal = ? WHERE id = ?",
            (decision, ground, note, int(bool(include_internal)), case_id),
        )
        text = f"decision recorded: {decision}"
        if decision in ("full", "partial"):
            text += " (checked: complete and correct, requester's own data only)"
        if include_internal:
            text += " (internal notes reviewed and included)"
        if ground:
            text += f" ({ground}): {note}"
        _log(conn, case_id, actor, text)


# How the answer reaches the person: key -> (label, advice)
DELIVERY = {
    "encrypted_email": (N_("Encrypted file by email"),
                        N_("Send the PDF encrypted. The password goes through another channel, "
                        "never in the same email.")),
    "registered_post": (N_("Registered post with acknowledgement of receipt"),
                        N_("Note the tracking reference of the letter.")),
    "usb_in_person": (N_("Encrypted USB key handed over in person"),
                      N_("Encrypt the key. Note who received it and when.")),
}
PASSWORD_CHANNELS = (N_("SMS to the registered phone number"), N_("phone call"), N_("separate letter"))


def record_delivery(conn, case_id: int, method: str, detail: str, actor: str) -> None:
    """Record how the approved answer is sent. The password itself is never stored."""
    actor, detail = actor.strip(), (detail or "").strip()
    if not actor:
        raise ValueError(N_("Enter your name"))
    if method not in DELIVERY:
        raise ValueError(N_("Choose a delivery method"))
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(i18n.fmt(N_('No case with id {case_id}'), case_id=case_id))
    if case["request_type"] != "access" or case["status"] != "approved":
        raise ValueError(N_("Delivery is recorded for an approved access request"))
    if method == "encrypted_email" and detail not in PASSWORD_CHANNELS:
        raise ValueError(N_("Choose the separate channel used for the password"))
    if not detail:
        raise ValueError(N_("Add the reference (tracking number, receipt)"))
    with conn:
        conn.execute("UPDATE cases SET delivery = ?, delivery_detail = ? WHERE id = ?",
                     (method, detail, case_id))
        _log(conn, case_id, actor, f"delivery recorded: {DELIVERY[method][0]} ({detail})")


METHODS = (N_("reply from the registered email address"), N_("customer portal login"),
           N_("code sent to the registered phone or email"), N_("other check"),
           N_("identity document seen (no copy kept, weakest option)"))


def verify_identity(conn, case_id: int, method: str, actor: str) -> None:
    """Record how identity was checked. No document or number is stored."""
    method, actor = (method or "").strip(), actor.strip()
    if not method or not actor:
        raise ValueError(N_("Method and name are required"))
    with conn:
        cursor = conn.execute(
            "UPDATE cases SET identity = ? WHERE id = ? AND identity IS NULL", (method, case_id)
        )
        if cursor.rowcount == 0:
            raise ValueError(N_("Case not found or already verified"))
        _log(conn, case_id, actor, f"identity verified: {method}")


def link_customer(conn, case_id: int, customer_id: str, actor: str) -> None:
    """Tie a verified case to one record in the customer database."""
    actor = actor.strip()
    if not customer_id or not actor:
        raise ValueError(N_("Customer record and name are required"))
    with conn:
        cursor = conn.execute(
            "UPDATE cases SET customer_id = ? WHERE id = ? AND identity IS NOT NULL"
            " AND customer_id IS NULL",
            (customer_id, case_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(N_("Identity not verified, or case already linked"))
        _log(conn, case_id, actor, f"linked to customer {customer_id}")


def log_event(conn, case_id: int, actor: str, action: str, need: str = "edit") -> None:
    """need=None for a read action (a download) by anyone who may open the request."""
    with conn:
        _log(conn, case_id, actor, action, need=need)


def confirm_case(conn, case_id: int, request_type: str, law: str, actor: str) -> None:
    """A person confirms what was filled in automatically."""
    actor = actor.strip()
    if not actor:
        raise ValueError(N_("Name is required"))
    if request_type not in ("access", "erasure", "rectification", "other"):
        raise ValueError(N_("Choose a request type"))
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None or not case["needs_review"]:
        raise ValueError(N_("Nothing to confirm for this case"))
    due = due_date(date.fromisoformat(case["received"]), law)
    with conn:
        conn.execute(
            "UPDATE cases SET request_type = ?, law = ?, due = ?, needs_review = 0 WHERE id = ?",
            (request_type, law, due.isoformat(), case_id),
        )
        _log(conn, case_id, actor, f"confirmed type {request_type}, law {law}, due {due}")


def extend_case(conn, case_id: int, new_due: date, reason: str, actor: str,
                today: date = None) -> None:
    """Record that the requester was told about a later date. Once per case."""
    today = today or date.today()
    reason, actor = reason.strip(), actor.strip()
    if not actor or not reason:
        raise ValueError(N_("Name and reason are required"))
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(i18n.fmt(N_('No case with id {case_id}'), case_id=case_id))
    if case["status"] in ("sent", "closed"):
        raise ValueError(N_("The answer was already sent"))
    if case["needs_review"]:
        raise ValueError(N_("Confirm the type and law of this case first"))
    if any(e["action"].startswith("deadline extended") for e in list_events(conn, case_id)):
        raise ValueError(N_("This case was already extended"))
    old_due = date.fromisoformat(case["due"])
    if today > old_due:
        raise ValueError(N_("Too late: notice must be given before the due date"))
    if new_due <= old_due:
        raise ValueError(N_("The new date must be after the current due date"))
    limit = latest_extension(date.fromisoformat(case["received"]), case["law"])
    if limit and new_due > limit:
        raise ValueError(i18n.fmt(N_('Latest possible date is {limit}'), limit=limit))
    with conn:
        conn.execute("UPDATE cases SET due = ? WHERE id = ?", (new_due.isoformat(), case_id))
        _log(conn, case_id, actor, f"deadline extended {old_due} -> {new_due}: {reason}")


# --- Registre module: organisations, register check, processing activities --------------------
# Every Registre record carries org_id, and every read and write checks it (multi-tenant).

MAX_TEXT = 200  # organisation fields are short; longer input is refused
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ORG_FIELDS = ("name", "legal_form", "uid_number", "address", "postcode", "town", "canton",
              "country", "contact_email", "contact_phone", "responsible_name", "adviser_name",
              "adviser_email", "adviser_company", "role", "gdpr_applies", "eu_representative",
              "document_language")
# Activity fields stored as JSON lists (or list of dicts for data_categories and transfers)
ACTIVITY_LIST_FIELDS = ("sub_purposes", "data_subjects", "data_categories", "sensitive",
                        "recipients", "security", "transfers", "joint_controllers",
                        "sensitive_dismissed")
ACTIVITY_TEXT_FIELDS = ("name", "role", "controller_name", "purpose", "data_subjects_note",
                        "recipients_note", "security_note", "status", "owner", "consent",
                        "consent_where", "consent_withdraw", "consent_proof")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _create_registre_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS organisations (
               id TEXT PRIMARY KEY, name TEXT NOT NULL, legal_form TEXT NOT NULL,
               uid_number TEXT, address TEXT, postcode TEXT, town TEXT, canton TEXT,
               country TEXT, contact_email TEXT, contact_phone TEXT, adviser_name TEXT,
               adviser_email TEXT, role TEXT NOT NULL DEFAULT 'controller',
               gdpr_applies TEXT NOT NULL DEFAULT 'unsure', eu_representative TEXT,
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"""
    )
    org_columns = [row["name"] for row in conn.execute("PRAGMA table_info(organisations)")]
    for column in ("responsible_name", "adviser_company", "owner",
                   "document_language"):  # added later
        if column not in org_columns:
            conn.execute(f"ALTER TABLE organisations ADD COLUMN {column} TEXT")
    # Each organisation belongs to one user; data made before users existed is the demo's.
    if conn.execute("SELECT 1 FROM organisations WHERE owner IS NULL LIMIT 1").fetchone():
        with conn:  # commit at once, so no write lock stays open
            conn.execute("UPDATE organisations SET owner = ? WHERE owner IS NULL", (DEMO_USER,))
    # Who may work on an organisation: several users per organisation, each with a role.
    # Roles are stored now; what each role may do is enforced once sign-in exists.
    conn.execute(
        """CREATE TABLE IF NOT EXISTS org_members (
               org_id TEXT NOT NULL, user TEXT NOT NULL, role TEXT NOT NULL,
               added_at TEXT NOT NULL, PRIMARY KEY (org_id, user))""")
    member_columns = [row["name"] for row in conn.execute("PRAGMA table_info(org_members)")]
    if "active" not in member_columns:
        conn.execute("ALTER TABLE org_members ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
    for column in ("ended_at", "ended_by", "end_reason"):  # when, by whom, why access closed
        if column not in member_columns:
            conn.execute(f"ALTER TABLE org_members ADD COLUMN {column} TEXT")
    # No back-fill of members from organisations.owner: a customer created in Platform has no
    # member until its invited Org Admin accepts, and its creator (the platform admin) must
    # never become one (see add_organisation).
    conn.execute(
        """CREATE TABLE IF NOT EXISTS register_checks (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               reference_year INTEGER NOT NULL, headcount TEXT NOT NULL, excluded TEXT NOT NULL,
               collaborators INTEGER NOT NULL, sensitive_large_scale TEXT NOT NULL,
               high_risk_profiling TEXT NOT NULL, gdpr_art9_art10 TEXT, gdpr_occasional_only TEXT,
               gdpr_likely_risk TEXT, result_nlpd TEXT NOT NULL, scope_nlpd TEXT,
               result_gdpr TEXT NOT NULL, reasons TEXT NOT NULL, decision TEXT NOT NULL,
               note TEXT, confirmed_by TEXT NOT NULL, confirmed_at TEXT NOT NULL,
               rule_version TEXT NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS processing_activities (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               name TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'controller', controller_name TEXT,
               purpose TEXT NOT NULL, sub_purposes TEXT NOT NULL DEFAULT '[]',
               data_subjects TEXT NOT NULL DEFAULT '[]', data_subjects_note TEXT,
               data_categories TEXT NOT NULL DEFAULT '[]', sensitive TEXT NOT NULL DEFAULT '[]',
               recipients TEXT NOT NULL DEFAULT '[]', recipients_note TEXT,
               security TEXT NOT NULL DEFAULT '[]', security_note TEXT,
               transfers TEXT NOT NULL DEFAULT '[]', joint_controllers TEXT NOT NULL DEFAULT '[]',
               status TEXT NOT NULL DEFAULT 'draft', owner TEXT,
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               UNIQUE (org_id, ref))"""
    )
    activity_columns = [row["name"] for row in
                        conn.execute("PRAGMA table_info(processing_activities)")]
    if "sensitive_dismissed" not in activity_columns:  # sensitive-data flags a person dismissed
        conn.execute("ALTER TABLE processing_activities "
                     "ADD COLUMN sensitive_dismissed TEXT NOT NULL DEFAULT '[]'")
    for column in ("consent", "consent_where", "consent_withdraw", "consent_proof"):
        if column not in activity_columns:  # consent tracking: where kept, withdrawal, proof
            conn.execute(f"ALTER TABLE processing_activities ADD COLUMN {column} "
                         "TEXT NOT NULL DEFAULT ''")
    _migrate_recipients(conn)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS registre_events (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL)"""
    )


def _migrate_recipients(conn) -> None:
    """Recipients were a list of types plus one shared note; now one row per type.

    Old rows become {"type": ..., "detail": ""}; with a single type the shared note becomes its
    description, otherwise the note stays as the general note. Nothing is lost.
    """
    rows = conn.execute("SELECT id, recipients, recipients_note FROM processing_activities "
                        "WHERE recipients LIKE '[\"%'").fetchall()
    for row in rows:
        types = json.loads(row["recipients"])
        note = row["recipients_note"] or ""
        single = len(types) == 1 and note
        recipients = [{"type": t, "detail": note if single else ""} for t in types]
        conn.execute("UPDATE processing_activities SET recipients = ?, recipients_note = ? "
                     "WHERE id = ?", (json.dumps(recipients, ensure_ascii=False),
                                      "" if single else note, row["id"]))
    if rows:
        conn.commit()


def _registre_log(conn, org_id: str, actor: str, action: str, need: str = "edit") -> None:
    """Journal of an organisation, with the permission check and the audit entry."""
    _guard(conn, org_id, actor, need, action, None)
    conn.execute("INSERT INTO registre_events (org_id, at, actor, action) VALUES (?, ?, ?, ?)",
                 (org_id, _now(), actor, action))


def _require_actor(actor: str) -> str:
    actor = (actor or "").strip()
    if not actor:
        raise ValueError(N_("Enter your name first"))
    return actor


def _check_org_fields(fields: dict) -> dict:
    unknown = set(fields) - set(ORG_FIELDS)
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown organisation fields: {sorted}'), sorted=sorted(unknown)))
    clean = {k: (v.strip() if isinstance(v, str) else v) for k, v in fields.items()}
    for key, value in clean.items():
        if isinstance(value, str):
            if len(value) > MAX_TEXT:
                raise ValueError(i18n.fmt(N_('{key} is too long (at most {max_text} characters)'), key=key, max_text=MAX_TEXT))
            if CONTROL_CHARS.search(value):
                raise ValueError(i18n.fmt(N_('{key} contains control characters'), key=key))
    if clean.get("contact_email") and not EMAIL.match(clean["contact_email"]):
        raise ValueError(N_("The contact e-mail address is not valid"))
    if clean.get("adviser_email") and not EMAIL.match(clean["adviser_email"]):
        raise ValueError(N_("The adviser e-mail address is not valid"))
    if clean.get("country", "CH") in ("CH", "", None):
        problems = localities.check(clean.get("postcode") or "", clean.get("town") or "",
                                    clean.get("canton") or "")
        if problems:
            raise ValueError("; ".join(problems))
    if "name" in clean and not clean["name"]:
        raise ValueError(N_("Organisation name is empty"))
    if "legal_form" in clean and clean["legal_form"] not in rc.LEGAL_FORMS:
        raise ValueError(N_("Unknown legal form"))
    if "role" in clean and clean["role"] not in rc.ROLES:
        raise ValueError(N_("Unknown role"))
    if "gdpr_applies" in clean and clean["gdpr_applies"] not in (rc.YES, rc.NO, rc.UNSURE):
        raise ValueError(N_("GDPR answer must be yes, no or unsure"))
    if clean.get("document_language") and clean["document_language"] not in i18n.LANGUAGES:
        raise ValueError(N_("Unknown language of documents"))
    return clean


def add_organisation(conn, actor: str, name: str, legal_form: str, owner: str = DEMO_USER,
                     **fields) -> str:
    """New organisation; the user `owner` becomes its first Org Admin. owner=None (platform
    admin): no member yet, the first Org Admin is invited (platform.py)."""
    actor = _require_actor(actor)
    owner = (owner or "").strip() or None
    if owner is None and not access.enforced(conn):
        raise ValueError(N_("No user given for the organisation"))
    if owner and access.enforced(conn) and access.is_platform_admin(conn, owner):
        # Design: the platform admin sees no customer content, so never becomes a member;
        # customers are created in Platform with an invitation (platform_admin.py).
        raise ValueError(N_("The platform administrator cannot be a member of a customer "
                         "organisation. Create customers in Platform, tab New customer."))
    clean = _check_org_fields({"name": name, "legal_form": legal_form, **fields})
    org_id, now = str(uuid.uuid4()), _now()
    columns = ["id", *clean, "owner", "created_at", "updated_at"]
    with conn:
        conn.execute(f"INSERT INTO organisations ({', '.join(columns)}) "
                     f"VALUES ({', '.join('?' * len(columns))})",
                     (org_id, *clean.values(), owner or actor, now, now))
        if owner:
            conn.execute("INSERT INTO org_members (org_id, user, role, added_at) VALUES "
                         "(?, ?, 'admin', ?)", (org_id, owner, now))
        _registre_log(conn, org_id, actor, f"organisation created: {clean['name']}",
                      need="create_org")
    return org_id


def update_organisation(conn, org_id: str, actor: str, **fields) -> None:
    actor = _require_actor(actor)
    clean = _check_org_fields(fields)
    current = dict(get_organisation(conn, org_id))  # raises if unknown
    clean = {k: v for k, v in clean.items()
             if (v or None) != (current.get(k) or None)}  # write and log real changes only
    if not clean:
        return
    with conn:
        conn.execute(f"UPDATE organisations SET {', '.join(f'{k} = ?' for k in clean)}, "
                     "updated_at = ? WHERE id = ?", (*clean.values(), _now(), org_id))
        _registre_log(conn, org_id, actor, "organisation updated: " + ", ".join(sorted(clean)),
                      need="admin")


def list_organisations(conn, owner: str = None) -> list:
    """Organisations a user may open (all of them without owner, for maintenance and tests).
    Once accounts exist this means active memberships plus open support access."""
    if owner is None:
        return conn.execute("SELECT * FROM organisations ORDER BY name").fetchall()
    if access.enforced(conn):
        ids = access.organisations_for(conn, owner)
        if not ids:
            return []
        return conn.execute(f"SELECT * FROM organisations WHERE id IN "
                            f"({', '.join('?' * len(ids))}) ORDER BY name", ids).fetchall()
    return conn.execute("SELECT o.* FROM organisations o JOIN org_members m "
                        "ON m.org_id = o.id WHERE m.user = ? AND m.active = 1 ORDER BY o.name",
                        (owner,)).fetchall()


MEMBER_ROLES = {"admin": access.ROLES["admin"], "editor": access.ROLES["editor"],
                "viewer": access.ROLES["viewer"], "reporter": access.ROLES["reporter"]}


def _admins_left(conn, org_id: str, without: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM org_members WHERE org_id = ? AND role = 'admin' "
                        "AND active = 1 AND user != ?", (org_id, without)).fetchone()[0]


def add_member(conn, org_id: str, user: str, role: str, actor: str) -> None:
    """Give one more user access to an organisation (Org Admin). The platform admin may add a
    Castrum DPO account as DPO / Editor. Once accounts exist, the user must have one; people
    without an account are invited instead (auth.create_invitation)."""
    actor, user = _require_actor(actor), (user or "").strip()
    if not user:
        raise ValueError(N_("Enter the user name"))
    if role not in MEMBER_ROLES:
        raise ValueError(N_("Unknown role"))
    get_organisation(conn, org_id)
    need = "admin"
    if access.enforced(conn):
        if auth.get_user(conn, user) is None:
            raise ValueError(N_("No account for this user: send an invitation instead"))
        if (access.is_platform_admin(conn, actor) and access.is_castrum_dpo(conn, user)
                and role == "editor" and member_role(conn, org_id, actor) != "admin"):
            need = None  # Castrum DPO linked to a client by the platform admin
    current = member_role(conn, org_id, user)
    if current == "admin" and role != "admin" and not _admins_left(conn, org_id, user):
        raise ValueError(N_("An organisation needs at least one Org Admin"))
    with conn:
        conn.execute("INSERT OR REPLACE INTO org_members (org_id, user, role, added_at, active) "
                     "VALUES (?, ?, ?, ?, 1)", (org_id, user, role, _now()))
        _registre_log(conn, org_id, actor, f"member {user} added as {role}", need=need)


def set_member_role(conn, org_id: str, user: str, role: str, actor: str) -> None:
    """Change the role of a member (Org Admin). The last Org Admin keeps the role."""
    actor = _require_actor(actor)
    current = member_role(conn, org_id, user)
    if current is None:
        raise ValueError(N_("This person is not an active member"))
    if role not in MEMBER_ROLES:
        raise ValueError(N_("Unknown role"))
    if role == current:
        return
    if current == "admin" and not _admins_left(conn, org_id, user):
        raise ValueError(N_("An organisation needs at least one Org Admin"))
    with conn:
        conn.execute("UPDATE org_members SET role = ? WHERE org_id = ? AND user = ?",
                     (role, org_id, user))
        _registre_log(conn, org_id, actor, f"role of {user} changed: {current} -> {role}",
                      need="admin")


def set_member_active(conn, org_id: str, user: str, active: bool, actor: str) -> None:
    """Close or reopen a person's access to the organisation (Org Admin). Their name stays in
    the journals. The last Org Admin cannot be closed."""
    actor = _require_actor(actor)
    row = conn.execute("SELECT role, active FROM org_members WHERE org_id = ? AND user = ?",
                       (org_id, user)).fetchone()
    if row is None:
        raise ValueError(N_("This person is not a member"))
    if bool(row["active"]) == bool(active):
        return
    if not active and row["role"] == "admin" and not _admins_left(conn, org_id, user):
        raise ValueError(N_("An organisation needs at least one Org Admin"))
    with conn:
        if active:
            conn.execute("UPDATE org_members SET active = 1, ended_at = NULL, ended_by = NULL, "
                         "end_reason = NULL WHERE org_id = ? AND user = ?", (org_id, user))
        else:
            conn.execute("UPDATE org_members SET active = 0, ended_at = ?, ended_by = ?, "
                         "end_reason = 'removed by Org Admin' WHERE org_id = ? AND user = ?",
                         (_now(), actor, org_id, user))
        _registre_log(conn, org_id, actor, f"access of {user} " +
                      ("reopened" if active else "closed"), need="admin")


def leave_organisation(conn, org_id: str, user: str) -> None:
    """A member ends their own access to an organisation. The last Org Admin of an
    organisation that still has other members must name another Org Admin first."""
    user = _require_actor(user)
    role = member_role(conn, org_id, user)
    if role is None:
        raise ValueError(N_("You are not a member of this organisation"))
    others = conn.execute("SELECT COUNT(*) FROM org_members WHERE org_id = ? AND active = 1 "
                          "AND user != ?", (org_id, user)).fetchone()[0]
    if role == "admin" and others and not _admins_left(conn, org_id, user):
        raise ValueError(N_("You are the last Org Admin: name another Org Admin first"))
    with conn:
        conn.execute("UPDATE org_members SET active = 0, ended_at = ?, ended_by = ?, "
                     "end_reason = 'left' WHERE org_id = ? AND user = ?",
                     (_now(), user, org_id, user))
        _registre_log(conn, org_id, user, f"{user} left the organisation", need=None)


def list_members(conn, org_id: str, include_closed: bool = False) -> list:
    """Members with their account name and e-mail when they have an account."""
    query = ("SELECT m.user, m.role, m.added_at, m.active, m.ended_at, m.end_reason, u.name, "
             "u.email, u.castrum_dpo, "
             "u.totp_secret IS NOT NULL AS has_2fa, u.last_login_at FROM org_members m "
             "LEFT JOIN users u ON u.id = m.user WHERE m.org_id = ?")
    if not include_closed:
        query += " AND m.active = 1"
    return conn.execute(query + " ORDER BY m.active DESC, m.user", (org_id,)).fetchall()


def member_role(conn, org_id: str, user: str):
    """Role of a user in an organisation, or None if the user is not an active member."""
    row = conn.execute("SELECT role FROM org_members WHERE org_id = ? AND user = ? AND "
                       "active = 1", (org_id, user)).fetchone()
    return row["role"] if row else None


def invite_member(conn, org_id: str, email: str, role: str, actor: str) -> str:
    """Invitation link token for a person to join the organisation with a role. Org Admin;
    the platform admin may invite the first Org Admin."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    if role not in MEMBER_ROLES:
        raise ValueError(N_("Unknown role"))
    platform_first_admin = (access.is_platform_admin(conn, actor) and role == "admin"
                            and member_role(conn, org_id, actor) is None)
    if not platform_first_admin:
        access.check(conn, org_id, actor, "admin")
    existing = auth.find_by_email(conn, email)
    if existing and member_role(conn, org_id, existing["id"]):
        raise ValueError(N_("This person is already a member"))
    return auth.create_invitation(conn, email, org_id, role, actor)


def accept_invitation(conn, token: str, name: str = None, password: str = None) -> dict:
    """The invited person sets a password (new account) or confirms theirs, and joins the
    organisation with the role chosen by the person who invited them."""
    joined = auth.accept_invitation(conn, token, name, password)
    if joined["org_id"]:
        with conn:
            conn.execute("INSERT OR REPLACE INTO org_members (org_id, user, role, added_at, "
                         "active) VALUES (?, ?, ?, ?, 1)",
                         (joined["org_id"], joined["user_id"], joined["role"], _now()))
            _registre_log(conn, joined["org_id"], joined["user_id"],
                          f"member {joined['user_id']} joined as {joined['role']} (invitation)",
                          need=None)
    return joined


def delete_organisation(conn, org_id: str, actor: str, typed_name: str) -> dict:
    """Delete an organisation and everything recorded for it. Only an administrator may do
    it, after typing the organisation's name. The journal keeps one line about the deletion
    (who, when, how much was removed); the organisation's journal lines stay too."""
    actor = _require_actor(actor)
    org = get_organisation(conn, org_id)
    if member_role(conn, org_id, actor) != "admin":
        raise ValueError(N_("Only an administrator of this organisation can delete it"))
    access.check(conn, org_id, actor, "admin")  # also refuses a suspended licence
    if (typed_name or "").strip() != org["name"]:
        raise ValueError(N_("Type the exact name of the organisation to confirm"))
    kept = incidents_to_keep(conn, org_id)
    if kept:
        until = max(i["retain_until"] or "open" for i in kept)
        raise ValueError(i18n.fmt(N_('{kept} incident(s) must be kept (OPDo art. 15 para. 4: at least two years). Download the incident register first; the organisation can be deleted once every incident is closed and its retention date ({until}) has passed'), kept=len(kept), until=until))
    kept_dpias = dpias_to_keep(conn, org_id)
    if kept_dpias:
        raise ValueError(i18n.fmt(N_('{kept_dpias} approved DPIA(s) must be kept (OPDo art. 14: at least two years after the processing ends). Record the end of the processing in the DPIA tab first'), kept_dpias=len(kept_dpias)))
    tables = [name for (name,) in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")
        if name not in ("organisations", "registre_events")
        and "org_id" in [col[1] for col in conn.execute(f"PRAGMA table_info({name})")]]
    removed = {}
    with conn:
        conn.execute("DELETE FROM events WHERE case_id IN (SELECT id FROM cases "
                     "WHERE org_id = ?)", (org_id,))
        for table in tables:
            count = conn.execute(f"DELETE FROM {table} WHERE org_id = ?", (org_id,)).rowcount
            if count:
                removed[table] = count
        conn.execute("DELETE FROM organisations WHERE id = ?", (org_id,))
        summary = ", ".join(f"{count} {table.replace('_', ' ')}"
                            for table, count in sorted(removed.items())) or "no records"
        _registre_log(conn, org_id, actor, f"organisation deleted: {org['name']} ({summary})",
                      need=None)
    return removed


def document_language(org) -> str:
    """Default language of the documents an organisation sends out (notices, consent forms,
    letters, reports): its own choice, else French for a French-speaking canton, else English.
    Each document can still have its own language."""
    org = dict(org or {})
    return org.get("document_language") or i18n.document_default(org.get("canton"))


def get_organisation(conn, org_id: str):
    row = conn.execute("SELECT * FROM organisations WHERE id = ?", (org_id,)).fetchone()
    if row is None:
        raise ValueError(N_("No such organisation"))
    return row


def save_register_check(conn, org_id: str, actor: str, reference_year: int, headcount: dict,
                        sensitive_large_scale: str, high_risk_profiling: str,
                        excluded: set = frozenset(), gdpr_art9_art10: str = "unsure",
                        gdpr_occasional_only: str = "unsure", gdpr_likely_risk: str = "unsure",
                        decision: str = None, note: str = "") -> int:
    """Compute the suggested result, store it with the person's confirmed decision.

    decision is what the person confirms (one of the result values); by default the suggestion.
    A decision that differs from the suggestion needs a note.
    """
    actor = _require_actor(actor)
    org = get_organisation(conn, org_id)
    collaborators = rc.total_collaborators(headcount, set(excluded))
    nlpd = rc.check_nlpd(org["legal_form"], collaborators, sensitive_large_scale,
                         high_risk_profiling)
    gdpr = rc.check_gdpr(org["gdpr_applies"], collaborators, gdpr_art9_art10,
                         gdpr_occasional_only, gdpr_likely_risk)
    decision = decision or nlpd.status
    if decision not in (rc.REQUIRED, rc.EXEMPT, rc.TO_REVIEW, rc.OUT_OF_SCOPE):
        raise ValueError(N_("Unknown decision"))
    note = (note or "").strip()
    if decision != nlpd.status and not note:
        raise ValueError(N_("Explain why your decision differs from the suggestion"))
    reasons = {"nlpd": nlpd.reasons, "gdpr": gdpr.reasons}
    with conn:
        cursor = conn.execute(
            "INSERT INTO register_checks (org_id, reference_year, headcount, excluded,"
            " collaborators, sensitive_large_scale, high_risk_profiling, gdpr_art9_art10,"
            " gdpr_occasional_only, gdpr_likely_risk, result_nlpd, scope_nlpd, result_gdpr,"
            " reasons, decision, note, confirmed_by, confirmed_at, rule_version)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, int(reference_year), json.dumps(headcount), json.dumps(sorted(excluded)),
             collaborators, sensitive_large_scale, high_risk_profiling, gdpr_art9_art10,
             gdpr_occasional_only, gdpr_likely_risk, nlpd.status, nlpd.scope, gdpr.status,
             json.dumps(reasons, ensure_ascii=False), decision, note,
             accounts.signature(conn, actor, org_id), _now(), rc.RULE_VERSION))
        _registre_log(conn, org_id, actor, f"register check {reference_year}: suggested "
                      f"{nlpd.status}, confirmed {decision} (GDPR: {gdpr.status})")
    return cursor.lastrowid


def latest_register_check(conn, org_id: str):
    row = conn.execute("SELECT * FROM register_checks WHERE org_id = ? ORDER BY id DESC LIMIT 1",
                       (org_id,)).fetchone()
    if row is None:
        return None
    check = dict(row)
    for key in ("headcount", "excluded", "reasons"):
        check[key] = json.loads(check[key])
    return check


def _clean_rows(rows: list) -> list:
    """Rows of data_categories, recipients and transfers: an empty table cell (None or NaN)
    becomes an empty string, so that no NaN reaches the database or the exports."""
    return [{k: ("" if v is None or (isinstance(v, float) and math.isnan(v)) else v)
             for k, v in row.items()} if isinstance(row, dict) else row for row in rows]


def _check_activity_fields(fields: dict) -> dict:
    unknown = set(fields) - set(ACTIVITY_LIST_FIELDS) - set(ACTIVITY_TEXT_FIELDS)
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown activity fields: {sorted}'), sorted=sorted(unknown)))
    clean = {}
    for key, value in fields.items():
        if key in ACTIVITY_TEXT_FIELDS:
            clean[key] = value.strip() if isinstance(value, str) else value
        else:
            clean[key] = _clean_rows(list(value or []))
    if "name" in clean and not clean["name"]:
        raise ValueError(N_("Activity name is empty"))
    if "purpose" in clean and not clean["purpose"]:
        raise ValueError(N_("Purpose is required (FADP art. 12 para. 2 let. b)"))
    if "role" in clean and clean["role"] not in ("controller", "processor"):
        raise ValueError(N_("Role must be controller or processor"))
    if "consent" in clean and (clean["consent"] or "") not in rc.CONSENT_CHOICES:
        raise ValueError(N_("Consent must be yes, no or not answered"))
    if "status" in clean and clean["status"] not in rc.ACTIVITY_STATUSES:
        raise ValueError(N_("Unknown status"))
    checks = {"data_subjects": rc.DATA_SUBJECTS, "sensitive": rc.SENSITIVE_CATEGORIES,
              "sensitive_dismissed": rc.SENSITIVE_CATEGORIES, "security": rc.SECURITY_MEASURES}
    for item in clean.get("recipients", []):  # one row per recipient: type and description
        if not isinstance(item, dict) or item.get("type") not in rc.RECIPIENTS:
            raise ValueError(N_("Each recipient needs a known type"))
    for key, options in checks.items():
        if key in clean and set(clean[key]) - set(options):
            raise ValueError(i18n.fmt(N_('Unknown value in {key}'), key=key))
    for item in clean.get("data_categories", []):
        if item.get("category") not in rc.DATA_CATEGORIES:
            raise ValueError(N_("Unknown data category"))
    for item in clean.get("transfers", []):
        if not (item.get("country") or "").strip():
            raise ValueError(N_("Each transfer needs a country (FADP art. 12 para. 2 let. g)"))
        if item.get("safeguard") not in rc.SAFEGUARDS:
            raise ValueError(N_("Each transfer needs a safeguard (FADP art. 16 and 17)"))
    return clean


def add_activity(conn, org_id: str, actor: str, name: str, purpose: str, **fields) -> int:
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    clean = _check_activity_fields({"name": name, "purpose": purpose, **fields})
    if clean.get("role") == "processor" and not clean.get("controller_name"):
        raise ValueError(N_("A data processor entry names the data controller (FADP art. 12 para. 3)"))
    count = conn.execute("SELECT COUNT(*) FROM processing_activities WHERE org_id = ?",
                         (org_id,)).fetchone()[0]
    ref, now = f"REF-{count + 1:03d}", _now()
    values = {k: json.dumps(v, ensure_ascii=False) if k in ACTIVITY_LIST_FIELDS else v
              for k, v in clean.items()}
    columns = ["org_id", "ref", *values, "created_at", "updated_at", "updated_by"]
    with conn:
        cursor = conn.execute(
            f"INSERT INTO processing_activities ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            (org_id, ref, *values.values(), now, now, actor))
        _registre_log(conn, org_id, actor, f"activity {ref} created: {clean['name']}")
    return cursor.lastrowid


def update_activity(conn, org_id: str, activity_id: int, actor: str, **fields) -> None:
    actor = _require_actor(actor)
    current = get_activity(conn, org_id, activity_id)  # also checks the organisation
    clean = _check_activity_fields(fields)
    clean = {k: v for k, v in clean.items()
             if (v or None) != (current[k] or None)}  # write and log real changes only
    if not clean:
        return
    role = clean.get("role", current["role"])
    controller = clean.get("controller_name", current["controller_name"])
    if role == "processor" and not controller:
        raise ValueError(N_("A data processor entry names the data controller (FADP art. 12 para. 3)"))
    values = {k: json.dumps(v, ensure_ascii=False) if k in ACTIVITY_LIST_FIELDS else v
              for k, v in clean.items()}
    with conn:
        conn.execute(
            f"UPDATE processing_activities SET {', '.join(f'{k} = ?' for k in values)}, "
            "updated_at = ?, updated_by = ? WHERE id = ? AND org_id = ?",
            (*values.values(), _now(), actor, activity_id, org_id))
        _registre_log(conn, org_id, actor,
                      f"activity {current['ref']} updated: " + ", ".join(sorted(clean)))


def _activity_dict(row) -> dict:
    activity = dict(row)
    for key in ACTIVITY_LIST_FIELDS:
        activity[key] = _clean_rows(json.loads(activity[key]))
    return activity


def list_activities(conn, org_id: str) -> list:
    rows = conn.execute("SELECT * FROM processing_activities WHERE org_id = ? ORDER BY ref",
                        (org_id,)).fetchall()
    return [_activity_dict(row) for row in rows]


def get_activity(conn, org_id: str, activity_id: int) -> dict:
    row = conn.execute("SELECT * FROM processing_activities WHERE id = ? AND org_id = ?",
                       (activity_id, org_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such activity in this organisation"))
    return _activity_dict(row)


def list_registre_events(conn, org_id: str) -> list:
    return conn.execute("SELECT at, actor, action FROM registre_events WHERE org_id = ? "
                        "ORDER BY id", (org_id,)).fetchall()



# --- Data processors and disclosures abroad (LPD art. 9, 16, 17) ------------------------------
# One row per data processor of an organisation; journal entries go to registre_events.

PROCESSOR_TEXT_FIELDS = ("name", "service_type", "service", "contact", "hosting_country",
                         "provider_country", "safeguard", "contract_status", "contract_date",
                         "review_date", "security_checked", "sub_processors", "secrecy", "note",
                         "data_other")
PROCESSOR_LIST_FIELDS = ("data_categories", "access_countries", "activity_ids")
MAX_NOTE = 2000


def _create_processor_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS processors (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               name TEXT NOT NULL, service_type TEXT NOT NULL DEFAULT 'other', service TEXT,
               contact TEXT, data_categories TEXT NOT NULL DEFAULT '[]',
               hosting_country TEXT, provider_country TEXT,
               access_countries TEXT NOT NULL DEFAULT '[]', safeguard TEXT,
               contract_status TEXT NOT NULL DEFAULT 'missing', contract_date TEXT,
               review_date TEXT, security_checked TEXT NOT NULL DEFAULT 'unsure',
               sub_processors TEXT NOT NULL DEFAULT 'unknown',
               secrecy TEXT NOT NULL DEFAULT 'no', activity_ids TEXT NOT NULL DEFAULT '[]',
               note TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
               updated_by TEXT NOT NULL, UNIQUE (org_id, ref))""")
    if "data_other" not in [row["name"] for row in conn.execute("PRAGMA table_info(processors)")]:
        conn.execute("ALTER TABLE processors ADD COLUMN data_other TEXT")  # "Other (specify)"


def _check_processor_fields(conn, org_id: str, fields: dict) -> dict:
    unknown = set(fields) - set(PROCESSOR_TEXT_FIELDS) - set(PROCESSOR_LIST_FIELDS)
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown data processor fields: {sorted}'), sorted=sorted(unknown)))
    clean = {}
    for key, value in fields.items():
        if key in PROCESSOR_LIST_FIELDS:
            clean[key] = [v.strip() if isinstance(v, str) else v for v in (value or [])
                          if v not in (None, "")]
        else:
            value = (value.isoformat() if isinstance(value, date) else value) or ""
            value = value.strip()
            limit = MAX_NOTE if key == "note" else MAX_TEXT
            if len(value) > limit:
                raise ValueError(i18n.fmt(N_('{key} is too long (at most {limit} characters)'), key=key, limit=limit))
            if CONTROL_CHARS.search(value):
                raise ValueError(i18n.fmt(N_('{key} contains control characters'), key=key))
            clean[key] = value
    if "name" in clean and not clean["name"]:
        raise ValueError(N_("Enter the name of the data processor"))
    choices = {"service_type": pr.SERVICE_TYPES, "contract_status": pr.CONTRACT_STATUS,
               "sub_processors": pr.SUB_PROCESSORS, "security_checked": pr.ANSWERS,
               "secrecy": pr.ANSWERS}
    for key, options in choices.items():
        if key in clean and clean[key] not in options:
            raise ValueError(i18n.fmt(N_('Unknown value for {key}'), key=key))
    if clean.get("safeguard") and clean["safeguard"] not in rc.SAFEGUARDS:
        raise ValueError(N_("Unknown safeguard"))
    for country in [clean.get("hosting_country"), clean.get("provider_country"),
                    *clean.get("access_countries", [])]:
        if country and (len(country) > 80 or CONTROL_CHARS.search(country)):
            raise ValueError(N_("Country name is not valid"))
    if set(clean.get("data_categories", [])) - set(rc.DATA_CATEGORIES):
        raise ValueError(N_("Unknown data category"))
    if "activity_ids" in clean:
        ids = [int(i) for i in clean["activity_ids"]]
        own = {row["id"] for row in conn.execute(
            "SELECT id FROM processing_activities WHERE org_id = ?", (org_id,))}
        if set(ids) - own:
            raise ValueError(N_("A linked activity does not belong to this organisation"))
        clean["activity_ids"] = sorted(set(ids))
    return clean


def add_processor(conn, org_id: str, actor: str, name: str, **fields) -> int:
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    clean = _check_processor_fields(conn, org_id, {"name": name, **fields})
    _check_other(clean)
    last = conn.execute("SELECT MAX(CAST(SUBSTR(ref, 4) AS INTEGER)) FROM processors "
                        "WHERE org_id = ?", (org_id,)).fetchone()[0] or 0
    ref, now = f"DP-{last + 1:03d}", _now()
    values = {k: json.dumps(v, ensure_ascii=False) if k in PROCESSOR_LIST_FIELDS else v
              for k, v in clean.items()}
    columns = ["org_id", "ref", *values, "created_at", "updated_at", "updated_by"]
    with conn:
        cursor = conn.execute(
            f"INSERT INTO processors ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            (org_id, ref, *values.values(), now, now, actor))
        _registre_log(conn, org_id, actor, f"data processor {ref} created: {clean['name']}")
    return cursor.lastrowid


def update_processor(conn, org_id: str, processor_id: int, actor: str, **fields) -> bool:
    """Save changes; returns False when nothing changed."""
    actor = _require_actor(actor)
    current = get_processor(conn, org_id, processor_id)  # also checks the organisation
    clean = _check_processor_fields(conn, org_id, fields)
    _check_other({**current, **clean})
    clean = {k: v for k, v in clean.items() if (v or None) != (current[k] or None)}
    if not clean:
        return False
    values = {k: json.dumps(v, ensure_ascii=False) if k in PROCESSOR_LIST_FIELDS else v
              for k, v in clean.items()}
    with conn:
        conn.execute(
            f"UPDATE processors SET {', '.join(f'{k} = ?' for k in values)}, updated_at = ?, "
            "updated_by = ? WHERE id = ? AND org_id = ?",
            (*values.values(), _now(), actor, processor_id, org_id))
        _registre_log(conn, org_id, actor,
                      f"data processor {current['ref']} updated: " + ", ".join(sorted(clean)))
    return True


def delete_processor(conn, org_id: str, processor_id: int, actor: str) -> None:
    actor = _require_actor(actor)
    current = get_processor(conn, org_id, processor_id)
    with conn:
        conn.execute("DELETE FROM processors WHERE id = ? AND org_id = ?",
                     (processor_id, org_id))
        _registre_log(conn, org_id, actor,
                      f"data processor {current['ref']} deleted: {current['name']}")


def _processor_dict(row) -> dict:
    processor = dict(row)
    for key in PROCESSOR_LIST_FIELDS:
        processor[key] = json.loads(processor[key])
    return processor


def list_processors(conn, org_id: str) -> list:
    rows = conn.execute("SELECT * FROM processors WHERE org_id = ? ORDER BY ref",
                        (org_id,)).fetchall()
    return [_processor_dict(row) for row in rows]


def get_processor(conn, org_id: str, processor_id: int) -> dict:
    row = conn.execute("SELECT * FROM processors WHERE id = ? AND org_id = ?",
                       (processor_id, org_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such data processor in this organisation"))
    return _processor_dict(row)


# --- Privacy notices: settings per notice and approved versions -------------------------------
NOTICE_KINDS = ("privacy", "cookies")
NOTICE_MAX_TEXT = 2000  # free texts of a notice (sources, interests, cookie purposes)
NOTICE_MAX_BODY = 60000  # a notice text edited by hand (settings.edited)


def _create_notice_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS notices (
               org_id TEXT NOT NULL, kind TEXT NOT NULL, settings TEXT NOT NULL DEFAULT '{}',
               updated_at TEXT NOT NULL, updated_by TEXT NOT NULL, PRIMARY KEY (org_id, kind))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS notice_versions (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, kind TEXT NOT NULL,
               version INTEGER NOT NULL, body TEXT NOT NULL, approved_by TEXT NOT NULL,
               approved_at TEXT NOT NULL, note TEXT, UNIQUE (org_id, kind, version))""")
    version_columns = [row["name"] for row in conn.execute("PRAGMA table_info(notice_versions)")]
    if "effective_date" not in version_columns:  # date from which the version applies
        conn.execute("ALTER TABLE notice_versions ADD COLUMN effective_date TEXT")


def _check_kind(kind: str) -> str:
    if kind not in NOTICE_KINDS:
        raise ValueError(N_("Unknown kind of notice"))
    return kind


def _check_settings_text(value, path: str = "settings") -> None:
    """Every text in the settings: not too long, no control characters (line breaks allowed)."""
    if isinstance(value, dict):
        for key, item in value.items():
            _check_settings_text(item, f"{path}.{key}")
    elif isinstance(value, list):
        for item in value:
            _check_settings_text(item, path)
    elif isinstance(value, str):
        limit = NOTICE_MAX_BODY if path.startswith("settings.edited.") else NOTICE_MAX_TEXT
        if len(value) > limit:
            raise ValueError(i18n.fmt(N_('{path} is too long (at most {limit} characters)'), path=path, limit=limit))
        if CONTROL_CHARS.search(value.replace("\r", "")):
            raise ValueError(i18n.fmt(N_('{path} contains control characters'), path=path))


def get_notice_settings(conn, org_id: str, kind: str) -> dict:
    get_organisation(conn, org_id)
    row = conn.execute("SELECT settings FROM notices WHERE org_id = ? AND kind = ?",
                       (org_id, _check_kind(kind))).fetchone()
    return json.loads(row["settings"]) if row else {}


def save_notice_settings(conn, org_id: str, kind: str, actor: str, settings: dict,
                         log_note: str = "") -> bool:
    """Save the settings of one notice; returns False when nothing changed."""
    actor = _require_actor(actor)
    if not isinstance(settings, dict):
        raise ValueError(N_("Settings must be a dictionary"))
    _check_settings_text(settings)
    if get_notice_settings(conn, org_id, kind) == settings:
        return False
    with conn:
        conn.execute(
            "INSERT INTO notices (org_id, kind, settings, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (org_id, kind) DO UPDATE SET "
            "settings = excluded.settings, updated_at = excluded.updated_at, "
            "updated_by = excluded.updated_by",
            (org_id, kind, json.dumps(settings, ensure_ascii=False), _now(), actor))
        _registre_log(conn, org_id, actor, f"{kind} notice settings saved"
                      + (f": {log_note}" if log_note else ""))
    return True


def approve_notice(conn, org_id: str, kind: str, actor: str, body: str, note: str = "",
                   effective_date: str = "") -> int:
    """A person approves the current text: it is kept as a new numbered version. Earlier
    versions are never changed or deleted, so the history shows what people were told."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    _check_kind(kind)
    if not (body or "").strip():
        raise ValueError(N_("The notice is empty"))
    _check_settings_text(note or "", "note")
    last = conn.execute("SELECT MAX(version) FROM notice_versions WHERE org_id = ? AND kind = ?",
                        (org_id, kind)).fetchone()[0] or 0
    with conn:
        conn.execute("INSERT INTO notice_versions (org_id, kind, version, body, approved_by, "
                     "approved_at, note, effective_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (org_id, kind, last + 1, body, accounts.signature(conn, actor, org_id),
                      _now(), (note or "").strip(),
                      effective_date or date.today().isoformat()))
        _registre_log(conn, org_id, actor, f"{kind} notice version {last + 1} approved")
    return last + 1


def list_notice_versions(conn, org_id: str, kind: str) -> list:
    """Approved versions, newest first."""
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT * FROM notice_versions WHERE org_id = ? AND kind = ? "
                        "ORDER BY version DESC", (org_id, _check_kind(kind))).fetchall()
    return [dict(row) for row in rows]



# --- Incidents: data security breaches (FADP art. 24, OPDo art. 15, GDPR art. 33 and 34) ------
# One row per incident; the notices sent and a journal per incident. Nothing is deleted before
# the end of the retention period (OPDo art. 15 para. 4).

INCIDENT_TEXT_FIELDS = ("title", "description", "discovered_at", "started_at", "ended_at",
                        "reported_by", "cause", "cause_note", "role", "controller_name",
                        "personal_data", "encrypted", "eu_establishment", "fdpic_ordered",
                        "exceptions_reason", "consequences", "measures", "root_cause",
                        "lessons", "data_other", "subjects_other")
INCIDENT_INT_FIELDS = ("processor_id", "people_count", "records_count", "controller_hours")
INCIDENT_LIST_FIELDS = ("effects", "activity_ids", "data_categories", "sensitive",
                        "data_subjects", "countries", "exceptions")
INCIDENT_DICT_FIELDS = ("risk_answers",)
INCIDENT_LONG = ("description", "consequences", "measures", "root_cause", "lessons",
                 "exceptions_reason", "cause_note")
INCIDENT_TIMES = ("discovered_at", "started_at", "ended_at")


def _create_incident_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS incidents (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               title TEXT NOT NULL, description TEXT, discovered_at TEXT NOT NULL,
               started_at TEXT, ended_at TEXT, reported_by TEXT, cause TEXT NOT NULL DEFAULT
               'other', cause_note TEXT, role TEXT NOT NULL DEFAULT 'controller',
               controller_name TEXT, controller_hours INTEGER, processor_id INTEGER,
               effects TEXT NOT NULL DEFAULT '[]', personal_data TEXT NOT NULL DEFAULT 'unsure',
               activity_ids TEXT NOT NULL DEFAULT '[]', data_categories TEXT NOT NULL DEFAULT
               '[]', sensitive TEXT NOT NULL DEFAULT '[]', data_subjects TEXT NOT NULL DEFAULT
               '[]', people_count INTEGER, records_count INTEGER,
               countries TEXT NOT NULL DEFAULT '[]', encrypted TEXT NOT NULL DEFAULT 'unsure',
               eu_establishment TEXT, risk_answers TEXT NOT NULL DEFAULT '{}',
               risk_suggested TEXT, risk_confirmed TEXT, risk_reason TEXT, confirmed_by TEXT,
               confirmed_at TEXT, rule_version TEXT, fdpic_ordered TEXT NOT NULL DEFAULT 'no',
               exceptions TEXT NOT NULL DEFAULT '[]', exceptions_reason TEXT,
               consequences TEXT, measures TEXT, root_cause TEXT, lessons TEXT,
               status TEXT NOT NULL DEFAULT 'open', closed_at TEXT, closed_by TEXT,
               retain_until TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
               updated_by TEXT NOT NULL, UNIQUE (org_id, ref))""")
    incident_columns = [row["name"] for row in conn.execute("PRAGMA table_info(incidents)")]
    for column in ("data_other", "subjects_other"):  # "Other (specify)" texts, added later
        if column not in incident_columns:
            conn.execute(f"ALTER TABLE incidents ADD COLUMN {column} TEXT")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS incident_notices (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               incident_id INTEGER NOT NULL, duty TEXT NOT NULL, title TEXT NOT NULL,
               sent_at TEXT NOT NULL, channel TEXT NOT NULL, reference TEXT, text TEXT,
               late_reason TEXT, follow_up INTEGER NOT NULL DEFAULT 0, actor TEXT NOT NULL,
               created_at TEXT NOT NULL)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS incident_reports (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               reporter TEXT NOT NULL, reported_at TEXT NOT NULL, noticed_at TEXT NOT NULL,
               started_at TEXT, kind TEXT NOT NULL, what TEXT NOT NULL, systems TEXT,
               personal_data TEXT NOT NULL, people_count INTEGER, actions_taken TEXT,
               external_ticket TEXT, status TEXT NOT NULL DEFAULT 'new', incident_id INTEGER,
               triage_reason TEXT, triaged_by TEXT, triaged_at TEXT, alert TEXT,
               UNIQUE (org_id, ref))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS incident_events (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               incident_id INTEGER NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
               action TEXT NOT NULL)""")


def _incident_log(conn, org_id: str, incident_id: int, actor: str, action: str,
                  need: str = "edit") -> None:
    _guard(conn, org_id, actor, need, action, f"incident {incident_id}")
    conn.execute("INSERT INTO incident_events (org_id, incident_id, at, actor, action) "
                 "VALUES (?, ?, ?, ?, ?)", (org_id, incident_id, _now(), actor, action))


def _clean_time(key: str, value) -> str:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None).isoformat(timespec="minutes")
    if isinstance(value, date):
        return value.isoformat()
    value = (value or "").strip()
    if value and inc.parse_time(value) is None:
        raise ValueError(i18n.fmt(N_('{key} is not a valid date and time'), key=key))
    return value


def _check_incident_fields(conn, org_id: str, fields: dict) -> dict:
    allowed = (set(INCIDENT_TEXT_FIELDS) | set(INCIDENT_INT_FIELDS) | set(INCIDENT_LIST_FIELDS)
               | set(INCIDENT_DICT_FIELDS))
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown incident fields: {sorted}'), sorted=sorted(unknown)))
    clean = {}
    for key, value in fields.items():
        if key in INCIDENT_TIMES:
            clean[key] = _clean_time(key, value)
        elif key in INCIDENT_TEXT_FIELDS:
            value = (value or "").strip()
            limit = MAX_NOTE if key in INCIDENT_LONG else MAX_TEXT
            if len(value) > limit:
                raise ValueError(i18n.fmt(N_('{key} is too long (at most {limit} characters)'), key=key, limit=limit))
            if CONTROL_CHARS.search(value):
                raise ValueError(i18n.fmt(N_('{key} contains control characters'), key=key))
            clean[key] = value
        elif key in INCIDENT_INT_FIELDS:
            if value in (None, ""):
                clean[key] = None
            else:
                number = int(value)
                if number < 0:
                    raise ValueError(i18n.fmt(N_('{key} cannot be negative'), key=key))
                clean[key] = number
        elif key in INCIDENT_DICT_FIELDS:
            answers = dict(value or {})
            if set(answers) - set(inc.RISK_QUESTIONS):
                raise ValueError(N_("Unknown risk question"))
            if set(answers.values()) - set(inc.ANSWERS):
                raise ValueError(N_("Unknown answer to a risk question"))
            clean[key] = answers
        else:
            clean[key] = [v for v in (value or []) if v not in (None, "")]
    if "title" in clean and not clean["title"]:
        raise ValueError(N_("Give the incident a short title"))
    if "discovered_at" in clean and not clean["discovered_at"]:
        raise ValueError(N_("Enter when the incident was discovered"))
    choices = {"cause": inc.CAUSES, "role": inc.ROLES, "personal_data": inc.PERSONAL_DATA,
               "encrypted": inc.ANSWERS, "fdpic_ordered": inc.ANSWERS}
    for key, options in choices.items():
        if key in clean and clean[key] not in options:
            raise ValueError(i18n.fmt(N_('Unknown value for {key}'), key=key))
    lists = {"effects": inc.EFFECTS, "data_categories": rc.DATA_CATEGORIES,
             "sensitive": rc.SENSITIVE_CATEGORIES, "data_subjects": rc.DATA_SUBJECTS,
             "exceptions": inc.EXCEPTIONS}
    for key, options in lists.items():
        if key in clean and set(clean[key]) - set(options):
            raise ValueError(i18n.fmt(N_('Unknown value in {key}'), key=key))
    if clean.get("eu_establishment") and clean["eu_establishment"] not in inc.EU_EEA:
        raise ValueError(N_("The main establishment must be in an EU/EEA country"))
    if "countries" in clean:
        rows, seen = [], set()
        for row in clean["countries"]:
            country = (row.get("country") or "").strip()
            if not country:
                continue
            if country not in inc.COUNTRIES:
                raise ValueError(i18n.fmt(N_('Unknown country: {country}'), country=country))
            if country in seen:
                raise ValueError(i18n.fmt(N_('{country} is listed twice'), country=country))
            seen.add(country)
            people = row.get("people")
            people = None if people in (None, "") or people != people else int(people)
            if people is not None and people < 0:
                raise ValueError(N_("The number of people cannot be negative"))
            rows.append({"country": country, "people": people})
        clean["countries"] = rows
    if "activity_ids" in clean:
        ids = {int(i) for i in clean["activity_ids"]}
        own = {row["id"] for row in conn.execute(
            "SELECT id FROM processing_activities WHERE org_id = ?", (org_id,))}
        if ids - own:
            raise ValueError(N_("A linked activity does not belong to this organisation"))
        clean["activity_ids"] = sorted(ids)
    if clean.get("processor_id") is not None:
        get_processor(conn, org_id, clean["processor_id"])
    return clean


def _check_other(record: dict) -> None:
    """A list with "Other (specify)" needs the description of that other item."""
    for key, text, what in (("data_categories", "data_other", "kind of data"),
                            ("data_subjects", "subjects_other", "people concerned")):
        if "other" in (record.get(key) or []) and not (record.get(text) or "").strip():
            raise ValueError(i18n.fmt(N_('You chose “Other”: describe the other {what}'), what=what))


def _incident_values(clean: dict) -> dict:
    return {k: json.dumps(v, ensure_ascii=False)
            if k in INCIDENT_LIST_FIELDS or k in INCIDENT_DICT_FIELDS else v
            for k, v in clean.items()}


def add_incident(conn, org_id: str, actor: str, title: str, discovered_at, **fields) -> int:
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    clean = _check_incident_fields(conn, org_id, {"title": title,
                                                  "discovered_at": discovered_at, **fields})
    _check_other(clean)
    last = conn.execute("SELECT MAX(CAST(SUBSTR(ref, 5) AS INTEGER)) FROM incidents "
                        "WHERE org_id = ?", (org_id,)).fetchone()[0] or 0
    ref, now = f"INC-{last + 1:03d}", _now()
    values = _incident_values(clean)
    columns = ["org_id", "ref", *values, "created_at", "updated_at", "updated_by"]
    with conn:
        cursor = conn.execute(
            f"INSERT INTO incidents ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            (org_id, ref, *values.values(), now, now, actor))
        _incident_log(conn, org_id, cursor.lastrowid, actor,
                      f"incident {ref} recorded: {clean['title']}")
    return cursor.lastrowid


def update_incident(conn, org_id: str, incident_id: int, actor: str, **fields) -> bool:
    """Save changes; returns False when nothing changed. A closed incident is read-only."""
    actor = _require_actor(actor)
    current = get_incident(conn, org_id, incident_id)
    if current["status"] == "closed":
        raise ValueError(N_("This incident is closed and can no longer be changed"))
    clean = _check_incident_fields(conn, org_id, fields)
    _check_other({**current, **clean})
    clean = {k: v for k, v in clean.items() if (v or None) != (current[k] or None)}
    if not clean:
        return False
    values = _incident_values(clean)
    with conn:
        conn.execute(
            f"UPDATE incidents SET {', '.join(f'{k} = ?' for k in values)}, updated_at = ?, "
            "updated_by = ? WHERE id = ? AND org_id = ?",
            (*values.values(), _now(), actor, incident_id, org_id))
        _incident_log(conn, org_id, incident_id, actor,
                      f"{current['ref']} updated: " + ", ".join(sorted(clean)))
    return True


def confirm_risk(conn, org_id: str, incident_id: int, actor: str, level: str,
                 reason: str) -> None:
    """A named person confirms the risk level; the rules' suggestion is stored beside it."""
    actor = _require_actor(actor)
    current = get_incident(conn, org_id, incident_id)
    if current["status"] == "closed":
        raise ValueError(N_("This incident is closed and can no longer be changed"))
    if level not in inc.RISK_LEVELS:
        raise ValueError(N_("Unknown risk level"))
    reason = (reason or "").strip()
    if not reason:
        raise ValueError(N_("Write why you chose this risk level"))
    if len(reason) > MAX_NOTE or CONTROL_CHARS.search(reason):
        raise ValueError(N_("The reason is too long or contains control characters"))
    suggested = inc.suggest_risk(current)[0]
    with conn:
        conn.execute("UPDATE incidents SET risk_suggested = ?, risk_confirmed = ?, "
                     "risk_reason = ?, confirmed_by = ?, confirmed_at = ?, rule_version = ?, "
                     "updated_at = ?, updated_by = ? WHERE id = ? AND org_id = ?",
                     (suggested, level, reason, accounts.signature(conn, actor, org_id), _now(),
                      inc.RULE_VERSION, _now(), actor, incident_id, org_id))
        _incident_log(conn, org_id, incident_id, actor,
                      f"{current['ref']} risk confirmed: {inc.RISK_LEVELS[level]} (rules "
                      f"suggested {inc.RISK_LEVELS[suggested]})")


def record_notice(conn, org_id: str, incident_id: int, actor: str, duty: dict, sent_at,
                  channel: str, reference: str = "", text: str = "", late_reason: str = "",
                  follow_up: bool = False) -> int:
    """Record that a person sent a notice (the tool sends nothing itself)."""
    actor = _require_actor(actor)
    current = get_incident(conn, org_id, incident_id)
    if channel not in inc.CHANNELS:
        raise ValueError(N_("Unknown channel"))
    sent = inc.parse_time(_clean_time("sent_at", sent_at))
    if sent is None:
        raise ValueError(N_("Enter when the notice was sent"))
    found = inc.parse_time(current["discovered_at"])
    if found and sent < found:
        raise ValueError(N_("The notice cannot be sent before the incident was discovered"))
    if sent > datetime.now() + timedelta(minutes=5):
        raise ValueError(N_("The sending time is in the future"))
    reference, text, late_reason = ((v or "").strip() for v in (reference, text, late_reason))
    for value, limit in ((reference, MAX_TEXT), (late_reason, MAX_NOTE), (text, 20000)):
        if len(value) > limit:
            raise ValueError(N_("A field is too long"))
    if not follow_up and inc.needs_late_reason(duty, sent) and not late_reason:
        raise ValueError(N_("Sent after 72 hours: give the reasons for the delay "
                         "(GDPR art. 33 para. 1)"))
    with conn:
        cursor = conn.execute(
            "INSERT INTO incident_notices (org_id, incident_id, duty, title, sent_at, channel, "
            "reference, text, late_reason, follow_up, actor, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, incident_id, inc.duty_key(duty), duty["title"],
             sent.isoformat(timespec="minutes"), channel, reference, text, late_reason,
             int(follow_up), actor, _now()))
        _incident_log(conn, org_id, incident_id, actor,
                      f"{current['ref']} {'follow-up' if follow_up else 'notice'} recorded: "
                      f"{duty['title']} ({inc.CHANNELS[channel]})")
    return cursor.lastrowid


def list_notices(conn, org_id: str, incident_id: int) -> list:
    rows = conn.execute("SELECT * FROM incident_notices WHERE org_id = ? AND incident_id = ? "
                        "ORDER BY sent_at, id", (org_id, incident_id)).fetchall()
    return [dict(row) for row in rows]


def close_incident(conn, org_id: str, incident_id: int, actor: str) -> None:
    """Close once the risk is confirmed, the measures are written and every required notice
    is recorded. The incident is then kept read-only for at least two years."""
    actor = _require_actor(actor)
    current = get_incident(conn, org_id, incident_id)
    if current["status"] == "closed":
        raise ValueError(N_("This incident is already closed"))
    if current["personal_data"] == inc.UNSURE:
        raise ValueError(N_("Answer first whether personal data is affected"))
    if current["personal_data"] == inc.YES and not current["risk_confirmed"]:
        raise ValueError(N_("Confirm the risk level first"))
    if not (current["measures"] or "").strip():
        raise ValueError(N_("Describe the measures taken before closing"))
    org = dict(get_organisation(conn, org_id))
    now = datetime.now()
    missing = inc.open_duties(current, org, list_notices(conn, org_id, incident_id), now)
    if missing:
        raise ValueError(i18n.fmt(N_("Still to send: {titles}"),
                                  titles=i18n.Joined("; ", [d["title"] for d in missing])))
    notices = list_notices(conn, org_id, incident_id)
    start = max([now] + [inc.parse_time(n["sent_at"]) for n in notices])
    retain = start.date().replace(year=start.year + inc.RETENTION_YEARS) \
        if not (start.month == 2 and start.day == 29) \
        else date(start.year + inc.RETENTION_YEARS, 3, 1)
    with conn:
        conn.execute("UPDATE incidents SET status = 'closed', closed_at = ?, closed_by = ?, "
                     "retain_until = ?, updated_at = ?, updated_by = ? "
                     "WHERE id = ? AND org_id = ?",
                     (_now(), actor, retain.isoformat(), _now(), actor, incident_id, org_id))
        _incident_log(conn, org_id, incident_id, actor,
                      f"{current['ref']} closed; kept until {retain.isoformat()}")


def _incident_dict(row) -> dict:
    incident = dict(row)
    for key in (*INCIDENT_LIST_FIELDS, *INCIDENT_DICT_FIELDS):
        incident[key] = json.loads(incident[key])
    return incident


def list_incidents(conn, org_id: str) -> list:
    rows = conn.execute("SELECT * FROM incidents WHERE org_id = ? ORDER BY discovered_at DESC, "
                        "id DESC", (org_id,)).fetchall()
    return [_incident_dict(row) for row in rows]


def get_incident(conn, org_id: str, incident_id: int) -> dict:
    row = conn.execute("SELECT * FROM incidents WHERE id = ? AND org_id = ?",
                       (incident_id, org_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such incident in this organisation"))
    return _incident_dict(row)


def list_incident_events(conn, org_id: str, incident_id: int) -> list:
    rows = conn.execute("SELECT * FROM incident_events WHERE org_id = ? AND incident_id = ? "
                        "ORDER BY id DESC", (org_id, incident_id)).fetchall()
    return [dict(row) for row in rows]



def incidents_to_keep(conn, org_id: str, today: date = None) -> list:
    """Incidents that may not be deleted yet: open ones, and closed ones whose retention date
    has not passed (OPDo art. 15 para. 4)."""
    today = (today or date.today()).isoformat()
    return [i for i in list_incidents(conn, org_id)
            if i["status"] != "closed" or (i["retain_until"] or "") >= today]


# --- Incident reports: staff tell the DPO about an incident ----------------------------------
# A report keeps the reporter's words unchanged; the DPO turns it into an incident, adds it to
# an existing one, or records why it is not a personal data breach.

REPORT_FIELDS = ("noticed_at", "started_at", "kind", "what", "systems", "personal_data",
                 "people_count", "actions_taken", "external_ticket")


def add_report(conn, org_id: str, reporter: str, noticed_at, what: str, kind: str = "other",
               **fields) -> int:
    reporter = _require_actor(reporter)
    get_organisation(conn, org_id)
    unknown = set(fields) - set(REPORT_FIELDS)
    if unknown:
        raise ValueError(i18n.fmt(N_('Unknown report fields: {sorted}'), sorted=sorted(unknown)))
    if member_role(conn, org_id, reporter) is None:
        raise ValueError(N_("Only members of the organisation can report an incident"))
    values = {"noticed_at": _clean_time("noticed_at", noticed_at),
              "started_at": _clean_time("started_at", fields.get("started_at")),
              "kind": kind, "what": (what or "").strip(),
              "personal_data": fields.get("personal_data") or inc.UNSURE}
    if not values["noticed_at"]:
        raise ValueError(N_("Enter when you noticed it"))
    if inc.parse_time(values["noticed_at"]) > datetime.now() + timedelta(minutes=5):
        raise ValueError(N_("The time you noticed it is in the future"))
    if not values["what"]:
        raise ValueError(N_("Describe what happened"))
    if kind not in inc.REPORT_KINDS:
        raise ValueError(N_("Unknown kind of incident"))
    if values["personal_data"] not in inc.PERSONAL_DATA:
        raise ValueError(N_("Unknown answer about personal data"))
    for key in ("systems", "actions_taken", "external_ticket"):
        values[key] = (fields.get(key) or "").strip()
    people = fields.get("people_count")
    values["people_count"] = None if people in (None, "") else int(people)
    if values["people_count"] is not None and values["people_count"] < 0:
        raise ValueError(N_("The number of people cannot be negative"))
    for key, value in values.items():
        if isinstance(value, str):
            limit = MAX_NOTE if key in ("what", "systems", "actions_taken") else MAX_TEXT
            if len(value) > limit or CONTROL_CHARS.search(value):
                raise ValueError(i18n.fmt(N_('{key} is too long or contains control characters'), key=key))
    last = conn.execute("SELECT MAX(CAST(SUBSTR(ref, 5) AS INTEGER)) FROM incident_reports "
                        "WHERE org_id = ?", (org_id,)).fetchone()[0] or 0
    ref = f"RPT-{last + 1:03d}"
    columns = ["org_id", "ref", "reporter", "reported_at", *values]
    with conn:
        cursor = conn.execute(
            f"INSERT INTO incident_reports ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})",
            (org_id, ref, reporter, _now(), *values.values()))
        _registre_log(conn, org_id, reporter, f"incident report {ref} received", need="report")
    return cursor.lastrowid


def list_reports(conn, org_id: str, reporter: str = None) -> list:
    """All reports of an organisation, newest first; only one person's with reporter."""
    query, args = "SELECT * FROM incident_reports WHERE org_id = ?", [org_id]
    if reporter is not None:
        query, args = query + " AND reporter = ?", args + [reporter]
    return [dict(r) for r in conn.execute(query + " ORDER BY id DESC", args).fetchall()]


def get_report(conn, org_id: str, report_id: int) -> dict:
    row = conn.execute("SELECT * FROM incident_reports WHERE id = ? AND org_id = ?",
                       (report_id, org_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such report in this organisation"))
    return dict(row)


def set_report_alert(conn, org_id: str, report_id: int, outcome: str) -> None:
    with conn:
        conn.execute("UPDATE incident_reports SET alert = ? WHERE id = ? AND org_id = ?",
                     (outcome[:MAX_TEXT], report_id, org_id))


def triage_report(conn, org_id: str, report_id: int, actor: str, action: str,
                  incident_id: int = None, reason: str = "") -> int:
    """The DPO's decision on a new report. action: "create" (new incident, returns its id),
    "merge" (add to incident_id) or "not_breach" (reason required)."""
    actor = _require_actor(actor)
    report = get_report(conn, org_id, report_id)
    if report["status"] != "new":
        raise ValueError(N_("This report has already been handled"))
    if member_role(conn, org_id, actor) == "reporter":
        raise ValueError(N_("Reporters cannot handle reports"))
    reason = (reason or "").strip()
    if len(reason) > MAX_NOTE or CONTROL_CHARS.search(reason):
        raise ValueError(N_("The reason is too long or contains control characters"))
    note = f"from report {report['ref']} by {report['reporter']}"
    if action == "create":
        cause, effects = inc.REPORT_KINDS[report["kind"]][1:]
        description = "\n".join(part for part in (
            report["what"],
            f"Data or systems: {report['systems']}" if report["systems"] else "",
            f"Done so far: {report['actions_taken']}" if report["actions_taken"] else "",
            f"Ticket: {report['external_ticket']}" if report["external_ticket"] else "",
            f"Reported by {report['reporter']} on {report['reported_at'][:16]} "
            f"({report['ref']}).") if part)
        title = report["what"].splitlines()[0][:80]
        incident_id = add_incident(conn, org_id, actor, title, report["noticed_at"],
                                   started_at=report["started_at"] or "",
                                   description=description[:MAX_NOTE], cause=cause,
                                   effects=effects, personal_data=report["personal_data"],
                                   people_count=report["people_count"],
                                   reported_by=report["reporter"])
        status = "incident"
    elif action == "merge":
        target = get_incident(conn, org_id, int(incident_id or 0))
        incident_id = target["id"]
        status = "merged"
    elif action == "not_breach":
        if not reason:
            raise ValueError(N_("Write why this is not a personal data breach"))
        incident_id, status = None, "not_breach"
    else:
        raise ValueError(N_("Unknown decision"))
    with conn:
        conn.execute("UPDATE incident_reports SET status = ?, incident_id = ?, "
                     "triage_reason = ?, triaged_by = ?, triaged_at = ? "
                     "WHERE id = ? AND org_id = ?",
                     (status, incident_id, reason, actor, _now(), report_id, org_id))
        if incident_id:
            ref = get_incident(conn, org_id, incident_id)["ref"]
            _incident_log(conn, org_id, incident_id, actor,
                          f"{ref} linked {note}" + (f": {reason}" if reason else ""))
        _registre_log(conn, org_id, actor, f"incident report {report['ref']} handled: "
                      f"{inc.REPORT_STATUSES[status]}" + (f": {reason}" if reason else ""))
    return incident_id


# --- Messages between an organisation and its human DPO ---------------------------------------
# Stored here, in our own database, never in an outside messenger. Each message belongs to one
# organisation (org_id) and names the user who wrote it. seen_at is set when the other side
# opens the conversation.

def _create_support_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS support_messages (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               author TEXT NOT NULL, from_dpo INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL,
               created_at TEXT NOT NULL, seen_at TEXT)""")
    conn.execute("CREATE INDEX IF NOT EXISTS support_messages_org "
                 "ON support_messages (org_id, id)")


def add_support_message(conn, org_id: str, author: str, body: str) -> int:
    """Store one message. A member of the organisation writes as the organisation; a user of
    the DPO team (support.DPO_STAFF) writes as the DPO."""
    author = _require_actor(author)
    body = support.clean_message(body)
    get_organisation(conn, org_id)  # raises if unknown
    from_dpo = is_dpo_staff(conn, author)
    if access.enforced(conn):
        if from_dpo:  # Castrum DPO: linked to the client, or through support access
            if access.role(conn, org_id, author) is None:
                raise ValueError(N_("You are not linked to this organisation"))
        else:
            access.check(conn, org_id, author, "edit")  # not reporters and viewers
    elif not from_dpo and member_role(conn, org_id, author) is None:
        raise ValueError(N_("Only members of this organisation can write here"))
    with conn:
        cursor = conn.execute(
            "INSERT INTO support_messages (org_id, author, from_dpo, body, created_at) "
            "VALUES (?, ?, ?, ?, ?)", (org_id, author, int(from_dpo), body, _now()))
    return cursor.lastrowid


def list_support_messages(conn, org_id: str) -> list:
    """The whole conversation of one organisation, oldest first."""
    return conn.execute("SELECT * FROM support_messages WHERE org_id = ? ORDER BY id",
                        (org_id,)).fetchall()


def mark_support_seen(conn, org_id: str, by_dpo: bool) -> int:
    """The reader has opened the conversation: the other side's messages count as seen."""
    with conn:
        return conn.execute("UPDATE support_messages SET seen_at = ? WHERE org_id = ? "
                            "AND from_dpo = ? AND seen_at IS NULL",
                            (_now(), org_id, 0 if by_dpo else 1)).rowcount


def unseen_support_count(conn, org_id: str, by_dpo: bool) -> int:
    """Messages from the other side that the reader has not opened yet."""
    return conn.execute("SELECT COUNT(*) FROM support_messages WHERE org_id = ? "
                        "AND from_dpo = ? AND seen_at IS NULL",
                        (org_id, 0 if by_dpo else 1)).fetchone()[0]


def is_dpo_staff(conn, user: str) -> bool:
    """A user who answers as the DPO team: a Castrum DPO account once accounts exist, the
    names in support.DPO_STAFF before."""
    if access.enforced(conn):
        return access.is_castrum_dpo(conn, user)
    return support.is_dpo_staff(user)


def support_inbox(conn, user: str = None) -> list:
    """For the DPO team: one line per organisation that has written, unanswered first, then
    the most recent. With user (once accounts exist): only the organisations that this
    Castrum DPO is linked to."""
    rows = conn.execute(
        """SELECT o.id AS org_id, o.name AS org_name, COUNT(m.id) AS messages,
                  SUM(m.from_dpo = 0 AND m.seen_at IS NULL) AS unseen,
                  MAX(m.id) AS last_id
           FROM support_messages m JOIN organisations o ON o.id = m.org_id
           GROUP BY o.id""").fetchall()
    if user is not None and access.enforced(conn):
        rows = [row for row in rows if access.role(conn, row["org_id"], user)]
    inbox = []
    for row in rows:
        last = conn.execute("SELECT * FROM support_messages WHERE id = ?",
                            (row["last_id"],)).fetchone()
        inbox.append({"org_id": row["org_id"], "org_name": row["org_name"],
                      "messages": row["messages"], "unseen": row["unseen"] or 0,
                      "waiting": not last["from_dpo"], "last_at": last["created_at"],
                      "last_author": last["author"], "last_body": last["body"]})
    inbox.sort(key=lambda line: line["last_at"], reverse=True)
    inbox.sort(key=lambda line: not line["waiting"])  # waiting for an answer first
    return inbox


# --- Setup wizard: saved answers, so a person can stop and come back ---------------------------

WIZARD_STATUSES = ("in_progress", "confirmed")


def _create_wizard_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS wizard_sessions (
               org_id TEXT PRIMARY KEY, answers TEXT NOT NULL DEFAULT '{}',
               step INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'in_progress',
               rule_version TEXT, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               confirmed_at TEXT, confirmed_by TEXT, results TEXT)""")


def get_wizard(conn, org_id: str):
    """Saved wizard of an organisation (answers and results as Python objects), or None."""
    row = conn.execute("SELECT * FROM wizard_sessions WHERE org_id = ?", (org_id,)).fetchone()
    if row is None:
        return None
    session = dict(row)
    session["answers"] = json.loads(session["answers"])
    session["results"] = json.loads(session["results"]) if session["results"] else None
    return session


def save_wizard(conn, org_id: str, actor: str, answers: dict, step: int) -> None:
    """Save the answers so far. Changing answers after a confirmation reopens the wizard."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    clean = wizard_flow.clean_answers(answers)
    step = max(1, min(int(step), wizard_flow.LAST_QUESTION_STEP + 1))
    current = get_wizard(conn, org_id)
    changed = current is None or current["answers"] != clean
    status = "in_progress" if changed or current is None else current["status"]
    with conn:
        conn.execute(
            "INSERT INTO wizard_sessions (org_id, answers, step, status, updated_at, updated_by)"
            " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (org_id) DO UPDATE SET"
            " answers = excluded.answers, step = excluded.step, status = excluded.status,"
            " updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (org_id, json.dumps(clean, ensure_ascii=False), step, status, _now(), actor))
        if changed:
            _registre_log(conn, org_id, actor, f"setup wizard answers saved (step {step})")


def confirm_wizard(conn, org_id: str, actor: str, results: list, rule_version: str) -> None:
    """A named person confirms the results shown; they are kept with the rule version."""
    actor = _require_actor(actor)
    if get_wizard(conn, org_id) is None:
        raise ValueError(N_("Answer the wizard first"))
    with conn:
        conn.execute("UPDATE wizard_sessions SET status = 'confirmed', confirmed_at = ?,"
                     " confirmed_by = ?, results = ?, rule_version = ? WHERE org_id = ?",
                     (_now(), accounts.signature(conn, actor, org_id),
                      json.dumps(results, ensure_ascii=False), rule_version, org_id))
        _registre_log(conn, org_id, actor, f"setup wizard results confirmed (rules "
                                           f"{rule_version})")


# --- Security measures (FADP art. 8, OPDo art. 1 to 5) -----------------------------------------
# The single source of truth for an organisation's technical and organisational measures. The
# old RoPA tick boxes (processing_activities.security) are imported once and kept, read-only,
# for one version. Journal entries go to registre_events.

def _create_security_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS security_answers (
               org_id TEXT NOT NULL, measure_key TEXT NOT NULL, answer TEXT NOT NULL,
               owner TEXT NOT NULL DEFAULT '', evidence TEXT NOT NULL DEFAULT '',
               evidence_link TEXT NOT NULL DEFAULT '', review_date TEXT NOT NULL DEFAULT '',
               note TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '',
               activity_ids TEXT NOT NULL DEFAULT '[]', imported INTEGER NOT NULL DEFAULT 0,
               updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               PRIMARY KEY (org_id, measure_key))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS security_custom (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               title TEXT NOT NULL, area TEXT NOT NULL, created_at TEXT NOT NULL,
               created_by TEXT NOT NULL)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS protection_needs (
               org_id TEXT NOT NULL, activity_id INTEGER NOT NULL, level TEXT NOT NULL,
               reason TEXT NOT NULL, set_at TEXT NOT NULL, set_by TEXT NOT NULL,
               PRIMARY KEY (org_id, activity_id))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS security_imports (
               org_id TEXT PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL,
               summary TEXT NOT NULL)""")


def security_context(conn, org_id: str) -> dict:
    """What the security rules need: organisation, activities, processors and whether
    sensitive data is processed on a large scale or high-risk profiling is done (register
    check first, else the setup wizard)."""
    org = dict(get_organisation(conn, org_id))
    large, profiling = UNSURE_ANSWER, NO_ANSWER
    check = latest_register_check(conn, org_id)
    wizard = get_wizard(conn, org_id)
    if check:
        large, profiling = check["sensitive_large_scale"], check["high_risk_profiling"]
    elif wizard:
        large = wizard_rules.sensitive_large_scale(wizard["answers"])
        profiling = wizard["answers"].get("profiling") or UNSURE_ANSWER
    else:
        activities = list_activities(conn, org_id)
        large = UNSURE_ANSWER if any(a.get("sensitive") for a in activities) else NO_ANSWER
    return {"org": org, "activities": list_activities(conn, org_id),
            "processors": list_processors(conn, org_id), "large_scale": large,
            "profiling": profiling}


UNSURE_ANSWER, NO_ANSWER = "unsure", "no"


def security_answers(conn, org_id: str) -> dict:
    rows = conn.execute("SELECT * FROM security_answers WHERE org_id = ?", (org_id,)).fetchall()
    answers = {}
    for row in rows:
        item = dict(row)
        item["activity_ids"] = json.loads(item["activity_ids"])
        answers[item.pop("measure_key")] = item
    return answers


def list_security_custom(conn, org_id: str) -> list:
    rows = conn.execute("SELECT * FROM security_custom WHERE org_id = ? ORDER BY id",
                        (org_id,)).fetchall()
    return [dict(r, key=f"{security.CUSTOM_PREFIX}{r['id']}") for r in rows]


def save_security_answer(conn, org_id: str, actor: str, key: str, today: date = None,
                         **fields) -> None:
    """Save one answer (a person confirms it: an imported answer stops being "to confirm").
    A Yes or Partly without review date gets one in 12 months (OPDo art. 1 para. 5)."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    if key.startswith(security.CUSTOM_PREFIX) and key[1:] not in {
            str(c["id"]) for c in list_security_custom(conn, org_id)}:
        raise ValueError(N_("Unknown measure"))
    sit = security.situation(security_context(conn, org_id))
    known = [a["id"] for a in list_activities(conn, org_id)]
    clean = security.clean_answer(key, fields, sit, known)
    if clean["answer"] in (security_catalogue.YES, security_catalogue.PARTLY) \
            and not clean["review_date"]:
        clean["review_date"] = security.default_review(today or date.today())
    before = security_answers(conn, org_id).get(key)
    with conn:
        conn.execute(
            "INSERT INTO security_answers (org_id, measure_key, answer, owner, evidence, "
            "evidence_link, review_date, note, reason, activity_ids, imported, updated_at, "
            "updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?) "
            "ON CONFLICT (org_id, measure_key) DO UPDATE SET answer = excluded.answer, "
            "owner = excluded.owner, evidence = excluded.evidence, "
            "evidence_link = excluded.evidence_link, review_date = excluded.review_date, "
            "note = excluded.note, reason = excluded.reason, "
            "activity_ids = excluded.activity_ids, imported = 0, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (org_id, key, clean["answer"], clean["owner"], clean["evidence"],
             clean["evidence_link"], clean["review_date"], clean["note"], clean["reason"],
             json.dumps(clean["activity_ids"]), _now(), actor))
        old = before["answer"] if before else "none"
        _registre_log(conn, org_id, actor, f"security measure {key}: {old} -> "
                                           f"{clean['answer']}"
                      + (" (imported answer confirmed)" if before and before["imported"]
                         else ""))


def mark_security_review(conn, org_id: str, actor: str, key: str, reason: str) -> None:
    """After an incident: set a measure's review date to today, so it shows as due."""
    actor = _require_actor(actor)
    today = date.today().isoformat()
    with conn:
        if conn.execute("UPDATE security_answers SET review_date = ?, updated_at = ?, "
                        "updated_by = ? WHERE org_id = ? AND measure_key = ?",
                        (today, _now(), actor, org_id, key)).rowcount == 0:
            raise ValueError(N_("This measure has no answer yet"))
        _registre_log(conn, org_id, actor, f"security measure {key} set for review: "
                                           f"{(reason or '').strip()[:200]}")


def add_security_custom(conn, org_id: str, actor: str, title: str, area: str) -> str:
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    title = (title or "").strip()
    if not title:
        raise ValueError(N_("Describe the measure"))
    if len(title) > security.MAX_TEXT:
        raise ValueError(N_("Measure text is too long"))
    if area not in security_catalogue.AREAS:
        raise ValueError(N_("Unknown area"))
    with conn:
        cursor = conn.execute("INSERT INTO security_custom (org_id, title, area, created_at, "
                              "created_by) VALUES (?, ?, ?, ?, ?)",
                              (org_id, title, area, _now(), actor))
        _registre_log(conn, org_id, actor, f"custom security measure added: {title}")
    return f"{security.CUSTOM_PREFIX}{cursor.lastrowid}"


def delete_security_custom(conn, org_id: str, actor: str, key: str) -> None:
    actor = _require_actor(actor)
    with conn:
        count = conn.execute("DELETE FROM security_custom WHERE org_id = ? AND id = ?",
                             (org_id, key[1:])).rowcount
        if not count:
            raise ValueError(N_("Unknown measure"))
        conn.execute("DELETE FROM security_answers WHERE org_id = ? AND measure_key = ?",
                     (org_id, key))
        _registre_log(conn, org_id, actor, f"custom security measure {key} deleted")


def protection_overrides(conn, org_id: str) -> dict:
    rows = conn.execute("SELECT * FROM protection_needs WHERE org_id = ?", (org_id,)).fetchall()
    return {row["activity_id"]: dict(row) for row in rows}


def set_protection_need(conn, org_id: str, actor: str, activity_id: int, level: str,
                        reason: str) -> None:
    """A named person changes the computed protection level, with a reason (logged).
    level None removes the change, so the computed level applies again."""
    actor = _require_actor(actor)
    activity = get_activity(conn, org_id, activity_id)
    with conn:
        if level is None:
            conn.execute("DELETE FROM protection_needs WHERE org_id = ? AND activity_id = ?",
                         (org_id, activity_id))
            _registre_log(conn, org_id, actor, f"protection need of {activity['ref']}: "
                                               "back to the computed level")
            return
        level, reason = security.clean_override(level, reason)
        conn.execute("INSERT INTO protection_needs (org_id, activity_id, level, reason, set_at,"
                     " set_by) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (org_id, activity_id) DO "
                     "UPDATE SET level = excluded.level, reason = excluded.reason, "
                     "set_at = excluded.set_at, set_by = excluded.set_by",
                     (org_id, activity_id, level, reason, _now(), actor))
        _registre_log(conn, org_id, actor, f"protection need of {activity['ref']} set to "
                                           f"{level}: {reason[:200]}")


def import_ropa_security(conn, org_id: str, actor: str) -> dict | None:
    """Once per organisation: the RoPA tick boxes become Security answers "Partly, to
    confirm" (never Yes). Existing answers are never overwritten. Returns what was imported,
    or None if the import already ran."""
    actor = _require_actor(actor)
    if conn.execute("SELECT 1 FROM security_imports WHERE org_id = ?", (org_id,)).fetchone():
        return None
    planned, custom = security.import_plan(list_activities(conn, org_id))
    existing = security_answers(conn, org_id)
    created = {"answers": [], "custom": []}
    with conn:
        for key, entry in sorted(planned.items()):
            if key in existing:
                continue
            conn.execute(
                "INSERT INTO security_answers (org_id, measure_key, answer, note, "
                "activity_ids, imported, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                (org_id, key, entry["answer"], entry["note"], json.dumps(entry["activity_ids"]),
                 _now(), actor))
            created["answers"].append(key)
        for item in custom:
            cursor = conn.execute(
                "INSERT INTO security_custom (org_id, title, area, created_at, created_by) "
                "VALUES (?, ?, ?, ?, ?)", (org_id, item["title"], item["area"], _now(), actor))
            key = f"{security.CUSTOM_PREFIX}{cursor.lastrowid}"
            conn.execute(
                "INSERT INTO security_answers (org_id, measure_key, answer, note, activity_ids, "
                "imported, updated_at, updated_by) VALUES (?, ?, 'partly', ?, ?, 1, ?, ?)",
                (org_id, key, "Taken over from the RoPA security note.",
                 json.dumps([item["activity_id"]]), _now(), actor))
            created["custom"].append(key)
        summary = (f"{len(created['answers'])} measure(s) and {len(created['custom'])} custom "
                   "measure(s) taken over from the RoPA, to confirm")
        conn.execute("INSERT INTO security_imports (org_id, at, actor, summary) VALUES "
                     "(?, ?, ?, ?)", (org_id, _now(), actor, summary))
        _registre_log(conn, org_id, actor, f"security: {summary}")
    return created


def security_rows(conn, org_id: str, today: date = None) -> list:
    """All measures of an organisation with their status (see security.rows)."""
    return security.rows(security_context(conn, org_id), security_answers(conn, org_id),
                         list_security_custom(conn, org_id), today)


# --- Data protection impact assessment (FADP art. 22 and 23, OPDo art. 14) ---------------------
# Checks (is a DPIA needed?) are kept as evidence, one row per confirmation. A DPIA covers one
# or more RoPA activities; approval locks a version (dpia_versions keeps a snapshot). Journal
# entries go to registre_events.

def _create_dpia_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS dpia_checks (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               activity_ids TEXT NOT NULL, answers TEXT NOT NULL, result TEXT NOT NULL,
               reasons TEXT NOT NULL, decision TEXT NOT NULL, decision_reason TEXT NOT NULL,
               confirmed_by TEXT NOT NULL, confirmed_at TEXT NOT NULL,
               rule_version TEXT NOT NULL)""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS dpias (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               title TEXT NOT NULL, activity_ids TEXT NOT NULL, check_id INTEGER,
               status TEXT NOT NULL DEFAULT 'draft', version INTEGER NOT NULL DEFAULT 1,
               sections TEXT NOT NULL DEFAULT '{}', consultation TEXT NOT NULL DEFAULT '{}',
               result TEXT NOT NULL DEFAULT '', acceptable TEXT NOT NULL DEFAULT '',
               decision_reason TEXT NOT NULL DEFAULT '', approved_by TEXT NOT NULL DEFAULT '',
               approved_at TEXT NOT NULL DEFAULT '', review_date TEXT NOT NULL DEFAULT '',
               ended_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL, updated_by TEXT NOT NULL, UNIQUE (org_id, ref))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS dpia_risks (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               dpia_id INTEGER NOT NULL, risk_key TEXT NOT NULL, title TEXT NOT NULL,
               likelihood INTEGER, severity INTEGER, measures TEXT NOT NULL DEFAULT '[]',
               other_measures TEXT NOT NULL DEFAULT '', res_likelihood INTEGER,
               res_severity INTEGER, cannot_influence INTEGER NOT NULL DEFAULT 0,
               note TEXT NOT NULL DEFAULT '')""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS dpia_versions (
               org_id TEXT NOT NULL, dpia_id INTEGER NOT NULL, version INTEGER NOT NULL,
               snapshot TEXT NOT NULL, approved_by TEXT NOT NULL, approved_at TEXT NOT NULL,
               PRIMARY KEY (org_id, dpia_id, version))""")


def _own_activity_ids(conn, org_id: str, ids) -> list:
    ids = sorted({int(i) for i in ids or []})
    own = {row["id"] for row in conn.execute(
        "SELECT id FROM processing_activities WHERE org_id = ?", (org_id,))}
    if not ids:
        raise ValueError(N_("Choose at least one RoPA activity"))
    if set(ids) - own:
        raise ValueError(N_("An activity does not belong to this organisation"))
    return ids


def dpia_context(conn, org_id: str) -> dict:
    """What the DPIA rules need, read once."""
    context = security_context(conn, org_id)
    context["needs"] = security.needs(context, protection_overrides(conn, org_id))
    context["gdpr"] = (context["org"].get("gdpr_applies") or "") == rc.YES
    return context


def save_dpia_check(conn, org_id: str, actor: str, activity_ids, answers: dict,
                    decision: str, reason: str = "") -> int:
    """A named person confirms the result of the check (rules D1 to D6) and decides."""
    actor = _require_actor(actor)
    ids = _own_activity_ids(conn, org_id, activity_ids)
    context = dpia_context(conn, org_id)
    known = set(dpia_catalogue.ALL_QUESTIONS)
    if set(answers) - known:
        raise ValueError(N_("Unknown question"))
    if any(v not in dpia_catalogue.ANSWERS for v in answers.values() if v):
        raise ValueError(N_("Answer yes, no or don't know"))
    check = dpia.evaluate(answers, context["gdpr"])
    decision, reason = dpia.clean_decision(check, decision, reason)
    names = ", ".join(a["ref"] for a in context["activities"] if a["id"] in ids)
    with conn:
        cursor = conn.execute(
            "INSERT INTO dpia_checks (org_id, activity_ids, answers, result, reasons, decision,"
            " decision_reason, confirmed_by, confirmed_at, rule_version) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, json.dumps(ids), json.dumps(answers), check.result,
             json.dumps(check.reasons + ([(check.gdpr_note, "GDPR art. 35 para. 4")]
                                         if check.gdpr_note else []), ensure_ascii=False),
             decision, reason, accounts.signature(conn, actor, org_id), _now(), dpia.VERSION))
        _registre_log(conn, org_id, actor, f"DPIA check for {names}: {check.result}, decision "
                                           f"{decision} (rules {dpia.VERSION})")
    return cursor.lastrowid


def _check_dict(row) -> dict:
    item = dict(row)
    for key in ("activity_ids", "answers", "reasons"):
        item[key] = json.loads(item[key])
    return item


def list_dpia_checks(conn, org_id: str) -> list:
    """Newest first."""
    rows = conn.execute("SELECT * FROM dpia_checks WHERE org_id = ? ORDER BY id DESC",
                        (org_id,)).fetchall()
    return [_check_dict(r) for r in rows]


def add_planned_activity(conn, org_id: str, actor: str, name: str, purpose: str) -> int:
    """A planned processing not yet in the RoPA becomes a draft activity, so the RoPA stays
    complete (decision D1)."""
    return add_activity(conn, org_id, actor, name, purpose, status="draft")


def start_dpia(conn, org_id: str, actor: str, title: str, activity_ids,
               check_id: int = None) -> int:
    """New DPIA, prefilled from the organisation, RoPA and Processors; risks preselected by
    rules from the check answers."""
    actor = _require_actor(actor)
    ids = _own_activity_ids(conn, org_id, activity_ids)
    title = (title or "").strip()
    if not title:
        raise ValueError(N_("Give the DPIA a title"))
    if len(title) > dpia.MAX_TEXT:
        raise ValueError(N_("Title is too long"))
    context = dpia_context(conn, org_id)
    chosen = [a for a in context["activities"] if a["id"] in ids]
    answers = {}
    if check_id:
        check = next((c for c in list_dpia_checks(conn, org_id) if c["id"] == check_id), None)
        if check is None:
            raise ValueError(N_("Unknown check"))
        answers = check["answers"]
    sections = dpia.merge_prefill({}, dpia.describe(context["org"], chosen,
                                                    context["processors"]))
    count = conn.execute("SELECT COUNT(*) FROM dpias WHERE org_id = ?", (org_id,)).fetchone()[0]
    ref, now = f"DPIA-{count + 1:03d}", _now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO dpias (org_id, ref, title, activity_ids, check_id, sections, "
            "created_at, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, ref, title, json.dumps(ids), check_id,
             json.dumps(sections, ensure_ascii=False), now, now, actor))
        dpia_id = cursor.lastrowid
        for key in dpia.suggest_risks(chosen, context["processors"], answers):
            risk = dpia_catalogue.RISK_BY_KEY[key]
            conn.execute("INSERT INTO dpia_risks (org_id, dpia_id, risk_key, title) VALUES "
                         "(?, ?, ?, ?)", (org_id, dpia_id, key, risk.title))
        _registre_log(conn, org_id, actor, f"{ref} started: {title}")
    return dpia_id


def _dpia_dict(row) -> dict:
    item = dict(row)
    for key in ("activity_ids", "sections", "consultation"):
        item[key] = json.loads(item[key])
    return item


def list_dpias(conn, org_id: str) -> list:
    rows = conn.execute("SELECT * FROM dpias WHERE org_id = ? ORDER BY ref", (org_id,)).fetchall()
    return [_dpia_dict(r) for r in rows]


def get_dpia(conn, org_id: str, dpia_id: int) -> dict:
    row = conn.execute("SELECT * FROM dpias WHERE id = ? AND org_id = ?",
                       (dpia_id, org_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such DPIA in this organisation"))
    return _dpia_dict(row)


def _editable(conn, org_id: str, dpia_id: int) -> dict:
    item = get_dpia(conn, org_id, dpia_id)
    if item["status"] == dpia.APPROVED:
        raise ValueError(N_("This version is approved and locked. Start a new version to change it"))
    return item


def save_dpia_sections(conn, org_id: str, dpia_id: int, actor: str, section: str,
                       values: dict) -> None:
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    clean = dpia.clean_sections({section: values})[section]
    sections = dict(item["sections"])
    sections[section] = {**sections.get(section, {}), **clean}
    with conn:
        conn.execute("UPDATE dpias SET sections = ?, updated_at = ?, updated_by = ? "
                     "WHERE id = ? AND org_id = ?",
                     (json.dumps(sections, ensure_ascii=False), _now(), actor, dpia_id, org_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: section {section} saved")


def refresh_dpia_prefill(conn, org_id: str, dpia_id: int, actor: str) -> None:
    """Fill empty fields again from the RoPA and Processors (never overwrites)."""
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    context = dpia_context(conn, org_id)
    chosen = [a for a in context["activities"] if a["id"] in item["activity_ids"]]
    sections = dpia.merge_prefill(item["sections"], dpia.describe(
        context["org"], chosen, context["processors"]))
    with conn:
        conn.execute("UPDATE dpias SET sections = ?, updated_at = ?, updated_by = ? "
                     "WHERE id = ? AND org_id = ?",
                     (json.dumps(sections, ensure_ascii=False), _now(), actor, dpia_id, org_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: empty fields filled from RoPA")


def list_dpia_risks(conn, org_id: str, dpia_id: int) -> list:
    rows = conn.execute("SELECT * FROM dpia_risks WHERE org_id = ? AND dpia_id = ? ORDER BY id",
                        (org_id, dpia_id)).fetchall()
    return [dict(r, measures=json.loads(r["measures"])) for r in rows]


def dpia_risk_rows(conn, org_id: str, dpia_id: int) -> list:
    return dpia.risk_rows(list_dpia_risks(conn, org_id, dpia_id), security_rows(conn, org_id))


def add_dpia_risk(conn, org_id: str, dpia_id: int, actor: str, risk_key: str = "",
                  title: str = "") -> int:
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    if risk_key:
        if risk_key not in dpia_catalogue.RISK_BY_KEY:
            raise ValueError(N_("Unknown risk"))
        title = title or dpia_catalogue.RISK_BY_KEY[risk_key].title
    clean = dpia.clean_risk({"title": title})
    with conn:
        cursor = conn.execute("INSERT INTO dpia_risks (org_id, dpia_id, risk_key, title) "
                              "VALUES (?, ?, ?, ?)",
                              (org_id, dpia_id, risk_key or "custom", clean["title"]))
        _registre_log(conn, org_id, actor, f"{item['ref']}: risk added: {clean['title']}")
    return cursor.lastrowid


def update_dpia_risk(conn, org_id: str, dpia_id: int, risk_id: int, actor: str,
                     **fields) -> None:
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    current = next((r for r in list_dpia_risks(conn, org_id, dpia_id) if r["id"] == risk_id),
                   None)
    if current is None:
        raise ValueError(N_("Unknown risk"))
    merged = {**current, **fields}
    clean = dpia.clean_risk(merged)
    known = {r["key"] for r in security_rows(conn, org_id)}
    if set(clean["measures"]) - known:
        raise ValueError(N_("Unknown security measure"))
    with conn:
        conn.execute(
            "UPDATE dpia_risks SET title = ?, likelihood = ?, severity = ?, measures = ?, "
            "other_measures = ?, res_likelihood = ?, res_severity = ?, cannot_influence = ?, "
            "note = ? WHERE id = ? AND org_id = ? AND dpia_id = ?",
            (clean["title"], clean["likelihood"], clean["severity"],
             json.dumps(clean["measures"]), clean["other_measures"], clean["res_likelihood"],
             clean["res_severity"], clean["cannot_influence"], clean["note"], risk_id, org_id,
             dpia_id))
        conn.execute("UPDATE dpias SET updated_at = ?, updated_by = ? WHERE id = ?",
                     (_now(), actor, dpia_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: risk \"{clean['title']}\" saved")


def delete_dpia_risk(conn, org_id: str, dpia_id: int, risk_id: int, actor: str) -> None:
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    with conn:
        if not conn.execute("DELETE FROM dpia_risks WHERE id = ? AND org_id = ? AND dpia_id = ?",
                            (risk_id, org_id, dpia_id)).rowcount:
            raise ValueError(N_("Unknown risk"))
        _registre_log(conn, org_id, actor, f"{item['ref']}: risk {risk_id} removed")


def plan_security_measure(conn, org_id: str, dpia_id: int, risk_id: int, actor: str,
                          title: str, area: str, owner: str, due: str) -> str:
    """A new measure from the DPIA goes to Security as a custom measure answered "No"
    (planned), with owner and due date, and is linked to the risk. Security stays the single
    source of measures."""
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    if not (owner or "").strip():
        raise ValueError(N_("Name who is responsible"))
    key = add_security_custom(conn, org_id, actor, title, area)
    save_security_answer(conn, org_id, actor, key, answer=security_catalogue.NO, owner=owner,
                         review_date=due or "", activity_ids=item["activity_ids"],
                         note=f"Planned in {item['ref']}.")
    risk = next(r for r in list_dpia_risks(conn, org_id, dpia_id) if r["id"] == risk_id)
    update_dpia_risk(conn, org_id, dpia_id, risk_id, actor,
                     measures=sorted(set(risk["measures"]) | {key}))
    return key


def save_dpia_consultation(conn, org_id: str, dpia_id: int, actor: str, **fields) -> None:
    """Dates the DPIA was sent, answers received, adviser consulted (FADP art. 23)."""
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    allowed = {"fdpic_sent", "fdpic_extended", "fdpic_answer", "eu_sent", "eu_extended",
               "eu_answer", "adviser_consulted", "adviser_date", "note"}
    if set(fields) - allowed:
        raise ValueError(N_("Unknown field"))
    data = dict(item["consultation"])
    for key, value in fields.items():
        if key.endswith(("_sent", "_date")) and value:
            value = value.isoformat() if isinstance(value, date) else str(value)
            date.fromisoformat(value)
        if isinstance(value, str):
            value = value.strip()
            if len(value) > dpia.MAX_NOTE:
                raise ValueError(i18n.fmt(N_('{key} is too long'), key=key))
        data[key] = value
    if data.get("adviser_consulted") and not (
            get_organisation(conn, org_id)["adviser_name"] or "").strip():
        raise ValueError(N_("Enter your data protection adviser in the organisation details first "
                         "(FADP art. 10)"))
    with conn:
        conn.execute("UPDATE dpias SET consultation = ?, updated_at = ?, updated_by = ? "
                     "WHERE id = ? AND org_id = ?",
                     (json.dumps(data, ensure_ascii=False), _now(), actor, dpia_id, org_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: consultation saved")


def approve_dpia(conn, org_id: str, dpia_id: int, actor: str, acceptable: str, reason: str,
                 review_date: str = "", today: date = None) -> None:
    """A named person approves: the version is locked and a snapshot kept."""
    actor = _require_actor(actor)
    item = _editable(conn, org_id, dpia_id)
    org = dict(get_organisation(conn, org_id))
    risks = dpia_risk_rows(conn, org_id, dpia_id)
    acceptable, reason = dpia.clean_approval(item, risks, org, acceptable, reason)
    result = dpia.residual(risks)
    review = review_date or dpia.default_review(today or date.today())
    date.fromisoformat(review)
    now = _now()
    signed = accounts.signature(conn, actor, org_id)
    snapshot = dict(item, risks=list_dpia_risks(conn, org_id, dpia_id), result=result,
                    acceptable=acceptable, decision_reason=reason, approved_by=signed,
                    approved_at=now, review_date=review)
    with conn:
        conn.execute("UPDATE dpias SET status = ?, result = ?, acceptable = ?, "
                     "decision_reason = ?, approved_by = ?, approved_at = ?, review_date = ?, "
                     "updated_at = ?, updated_by = ? WHERE id = ? AND org_id = ?",
                     (dpia.APPROVED, result, acceptable, reason, signed, now, review, now, actor,
                      dpia_id, org_id))
        conn.execute("INSERT INTO dpia_versions (org_id, dpia_id, version, snapshot, approved_by,"
                     " approved_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (org_id, dpia_id, item["version"],
                      json.dumps(snapshot, ensure_ascii=False, default=str), signed, now))
        _registre_log(conn, org_id, actor, f"{item['ref']} version {item['version']} approved: "
                                           f"residual risk {result}, {acceptable}")


def new_dpia_version(conn, org_id: str, dpia_id: int, actor: str) -> int:
    """Reopen an approved DPIA as a new draft version (the approved one stays in
    dpia_versions, read-only)."""
    actor = _require_actor(actor)
    item = get_dpia(conn, org_id, dpia_id)
    if item["status"] != dpia.APPROVED:
        raise ValueError(N_("Only an approved DPIA gets a new version"))
    version = item["version"] + 1
    with conn:
        conn.execute("UPDATE dpias SET status = ?, version = ?, result = '', acceptable = '', "
                     "decision_reason = '', updated_at = ?, updated_by = ? WHERE id = ?",
                     (dpia.DRAFT, version, _now(), actor, dpia_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: version {version} started")
    return version


def list_dpia_versions(conn, org_id: str, dpia_id: int) -> list:
    rows = conn.execute("SELECT * FROM dpia_versions WHERE org_id = ? AND dpia_id = ? "
                        "ORDER BY version DESC", (org_id, dpia_id)).fetchall()
    return [dict(r, snapshot=json.loads(r["snapshot"])) for r in rows]


def end_dpia_processing(conn, org_id: str, dpia_id: int, actor: str, ended: date) -> None:
    """Record that the processing has ended: the DPIA is kept two more years (OPDo art. 14)."""
    actor = _require_actor(actor)
    item = get_dpia(conn, org_id, dpia_id)
    ended = ended.isoformat() if isinstance(ended, date) else str(ended)
    date.fromisoformat(ended)
    with conn:
        conn.execute("UPDATE dpias SET ended_at = ?, updated_at = ?, updated_by = ? WHERE id = ?",
                     (ended, _now(), actor, dpia_id))
        _registre_log(conn, org_id, actor, f"{item['ref']}: processing ended on {ended}")


def delete_dpia(conn, org_id: str, dpia_id: int, actor: str, today: date = None) -> None:
    actor = _require_actor(actor)
    item = get_dpia(conn, org_id, dpia_id)
    allowed, why = dpia.can_delete(item, today or date.today())
    if not allowed:
        raise ValueError(why)
    with conn:
        conn.execute("DELETE FROM dpia_risks WHERE org_id = ? AND dpia_id = ?", (org_id, dpia_id))
        conn.execute("DELETE FROM dpia_versions WHERE org_id = ? AND dpia_id = ?",
                     (org_id, dpia_id))
        conn.execute("DELETE FROM dpias WHERE org_id = ? AND id = ?", (org_id, dpia_id))
        _registre_log(conn, org_id, actor, f"{item['ref']} deleted")


def dpias_to_keep(conn, org_id: str, today: date = None) -> list:
    today = today or date.today()
    return [d for d in list_dpias(conn, org_id) if not dpia.can_delete(d, today)[0]]


def dpia_overview(conn, org_id: str, today: date = None) -> list:
    return dpia.overview(list_activities(conn, org_id), list_dpia_checks(conn, org_id),
                         list_dpias(conn, org_id), today or date.today())


# --- Consent forms (FADP art. 6 para. 6 and 7; GDPR art. 7 to 9 where it applies) --------------
# One row per form; a form covers one or more RoPA activities based on consent. Approval keeps a
# numbered snapshot of the printed text (consent_form_versions), never changed afterwards, so
# the organisation can show what people signed. No list of people: the RoPA says where the
# signed forms are kept. Journal entries go to registre_events.

def _create_consent_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS consent_forms (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               title TEXT NOT NULL, activity_ids TEXT NOT NULL, settings TEXT NOT NULL,
               status TEXT NOT NULL DEFAULT 'draft', version INTEGER NOT NULL DEFAULT 0,
               approved_by TEXT NOT NULL DEFAULT '', approved_at TEXT NOT NULL DEFAULT '',
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               UNIQUE (org_id, ref))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS consent_form_versions (
               org_id TEXT NOT NULL, form_id INTEGER NOT NULL, version INTEGER NOT NULL,
               body TEXT NOT NULL, approved_by TEXT NOT NULL, approved_at TEXT NOT NULL,
               note TEXT NOT NULL DEFAULT '', PRIMARY KEY (org_id, form_id, version))""")


def consent_context(conn, org_id: str) -> dict:
    """What the consent form rules need, read once."""
    return {"org": dict(get_organisation(conn, org_id)),
            "activities": list_activities(conn, org_id),
            "processors": list_processors(conn, org_id),
            "notice_settings": get_notice_settings(conn, org_id, "privacy")}


def _consent_form_dict(row) -> dict:
    form = dict(row)
    form["activity_ids"] = json.loads(form["activity_ids"])
    form["settings"] = json.loads(form["settings"])
    return form


def list_consent_forms(conn, org_id: str) -> list:
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT * FROM consent_forms WHERE org_id = ? ORDER BY ref",
                        (org_id,)).fetchall()
    return [_consent_form_dict(row) for row in rows]


def get_consent_form(conn, org_id: str, form_id: int) -> dict:
    row = conn.execute("SELECT * FROM consent_forms WHERE org_id = ? AND id = ?",
                       (org_id, form_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such consent form"))
    return _consent_form_dict(row)


def _consent_ids(conn, org_id: str, activity_ids) -> list:
    """The chosen activities belong to the organisation and are based on consent."""
    ids = _own_activity_ids(conn, org_id, activity_ids)
    context = consent_context(conn, org_id)
    allowed = {a["id"] for a in cf.consent_activities(context["activities"],
                                                      context["notice_settings"])}
    if set(ids) - allowed:
        raise ValueError(N_("Only activities based on consent can be on a consent form (set "
                         "consent to Yes in the RoPA first)"))
    return ids


def add_consent_form(conn, org_id: str, actor: str, title: str, activity_ids,
                     settings: dict = None) -> int:
    actor = _require_actor(actor)
    title, ids, settings = cf.check_form_fields(title, activity_ids, settings)
    ids = _consent_ids(conn, org_id, ids)
    last = conn.execute("SELECT MAX(CAST(SUBSTR(ref, 4) AS INTEGER)) FROM consent_forms "
                        "WHERE org_id = ?", (org_id,)).fetchone()[0] or 0
    ref, now = f"CF-{last + 1:03d}", _now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO consent_forms (org_id, ref, title, activity_ids, settings, created_at, "
            "updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, ref, title, json.dumps(ids), json.dumps(settings, ensure_ascii=False),
             now, now, actor))
        _registre_log(conn, org_id, actor, f"consent form {ref} created: {title}")
    return cursor.lastrowid


def update_consent_form(conn, org_id: str, form_id: int, actor: str, title: str = None,
                        activity_ids=None, settings: dict = None) -> bool:
    """Change a form; returns False when nothing changed. A change to an approved form starts
    a new version in draft; the approved versions stay as they were."""
    actor = _require_actor(actor)
    form = get_consent_form(conn, org_id, form_id)
    if form["status"] == cf.RETIRED:
        raise ValueError(N_("This form is no longer used; create a new one"))
    merged = {**form["settings"], **(settings or {})}
    title, ids, merged = cf.check_form_fields(
        form["title"] if title is None else title,
        form["activity_ids"] if activity_ids is None else activity_ids, merged)
    if set(ids) - set(form["activity_ids"]):
        _consent_ids(conn, org_id, ids)  # newly added activities must be based on consent
    else:
        _own_activity_ids(conn, org_id, ids)
    if (title, ids, merged) == (form["title"], form["activity_ids"], form["settings"]):
        return False
    with conn:
        conn.execute("UPDATE consent_forms SET title = ?, activity_ids = ?, settings = ?, "
                     "status = ?, updated_at = ?, updated_by = ? WHERE org_id = ? AND id = ?",
                     (title, json.dumps(ids), json.dumps(merged, ensure_ascii=False), cf.DRAFT,
                      _now(), actor, org_id, form_id))
        _registre_log(conn, org_id, actor, f"consent form {form['ref']} changed"
                      + (" (new version in draft)" if form["status"] == cf.APPROVED else ""))
    return True


def consent_form_findings(conn, org_id: str, form_id: int) -> list:
    context = consent_context(conn, org_id)
    return cf.findings(get_consent_form(conn, org_id, form_id), context["org"],
                       context["activities"], context["processors"], context["notice_settings"])


def build_consent_form(conn, org_id: str, form_id: int) -> dict:
    """The current text of a form (draft or approved), for the preview and the PDF."""
    context = consent_context(conn, org_id)
    form = get_consent_form(conn, org_id, form_id)
    return cf.build(form, context["org"], context["activities"], context["processors"],
                    version=form["version"] if form["status"] == cf.APPROVED else None)


def approve_consent_form(conn, org_id: str, form_id: int, actor: str, note: str = "") -> int:
    """A named person approves the current text: kept as a new numbered version. Refused while
    a rule finds something that must be fixed first (level "action")."""
    actor = _require_actor(actor)
    context = consent_context(conn, org_id)
    form = get_consent_form(conn, org_id, form_id)
    if form["status"] == cf.RETIRED:
        raise ValueError(N_("This form is no longer used"))
    found = cf.findings(form, context["org"], context["activities"], context["processors"],
                        context["notice_settings"])
    if not cf.can_approve(found):
        raise ValueError(i18n.fmt(N_('Fix the points marked "to do" first: {point}'),
                                  point=next(f["text"] for f in found if f["level"] == cf.ACTION)))
    note = (note or "").strip()
    if len(note) > cf.MAX_TEXT or CONTROL_CHARS.search(note):
        raise ValueError(N_("The note is too long or contains control characters"))
    last = conn.execute("SELECT MAX(version) FROM consent_form_versions WHERE org_id = ? AND "
                        "form_id = ?", (org_id, form_id)).fetchone()[0] or 0
    version, now = last + 1, _now()
    signed = accounts.signature(conn, actor, org_id)
    body = cf.build(form, context["org"], context["activities"], context["processors"],
                    version=version)
    with conn:
        conn.execute("INSERT INTO consent_form_versions (org_id, form_id, version, body, "
                     "approved_by, approved_at, note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (org_id, form_id, version, json.dumps(body, ensure_ascii=False), signed,
                      now, note))
        conn.execute("UPDATE consent_forms SET status = ?, version = ?, approved_by = ?, "
                     "approved_at = ?, updated_at = ?, updated_by = ? WHERE org_id = ? AND "
                     "id = ?", (cf.APPROVED, version, signed, now, now, actor, org_id, form_id))
        _registre_log(conn, org_id, actor, f"consent form {form['ref']} version {version} "
                      "approved")
    return version


def list_consent_form_versions(conn, org_id: str, form_id: int) -> list:
    """Approved versions of a form, newest first, with the printed text (body)."""
    get_consent_form(conn, org_id, form_id)
    rows = conn.execute("SELECT * FROM consent_form_versions WHERE org_id = ? AND form_id = ? "
                        "ORDER BY version DESC", (org_id, form_id)).fetchall()
    return [{**dict(row), "body": json.loads(row["body"])} for row in rows]


def retire_consent_form(conn, org_id: str, form_id: int, actor: str) -> None:
    """The form is no longer handed out; its approved versions are kept as evidence."""
    actor = _require_actor(actor)
    form = get_consent_form(conn, org_id, form_id)
    with conn:
        conn.execute("UPDATE consent_forms SET status = ?, updated_at = ?, updated_by = ? "
                     "WHERE org_id = ? AND id = ?", (cf.RETIRED, _now(), actor, org_id, form_id))
        _registre_log(conn, org_id, actor, f"consent form {form['ref']} no longer used")


def delete_consent_form(conn, org_id: str, form_id: int, actor: str) -> None:
    """Only a form that was never approved can be deleted: an approved text may be needed to
    show what people agreed to."""
    actor = _require_actor(actor)
    form = get_consent_form(conn, org_id, form_id)
    if form["version"]:
        raise ValueError(N_("This form was approved and may have been signed: set it to \"no "
                         "longer used\" instead of deleting it"))
    with conn:
        conn.execute("DELETE FROM consent_forms WHERE org_id = ? AND id = ?", (org_id, form_id))
        _registre_log(conn, org_id, actor, f"consent form {form['ref']} deleted (draft)")


def consent_overview(conn, org_id: str) -> list:
    context = consent_context(conn, org_id)
    return cf.overview(context["org"], context["activities"], context["processors"],
                       list_consent_forms(conn, org_id), context["notice_settings"])


# --- Audit-ready report (GDPR art. 5 para. 2; FADP art. 49 para. 3, art. 50 para. 1 let. a) -----
# Approved reports only: the PDF as approved and its SHA-256 fingerprint, never changed
# afterwards, so the organisation can show what it knew on a given date. Drafts are not stored.
# The approval goes to registre_events and the central audit log (with the fingerprint).

def _create_audit_report_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS audit_reports (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, number TEXT NOT NULL,
               period_start TEXT NOT NULL, period_end TEXT NOT NULL,
               approved_by TEXT NOT NULL, approved_at TEXT NOT NULL, actor TEXT NOT NULL,
               sha256 TEXT NOT NULL, pdf BLOB NOT NULL, rule_version TEXT NOT NULL,
               with_fiches INTEGER NOT NULL DEFAULT 0, UNIQUE (org_id, number))""")


def next_audit_report_number(conn, org_id: str, year: int) -> str:
    """Next number for an approved report of this organisation: CR-2026-001, CR-2026-002..."""
    prefix = f"CR-{int(year)}-"
    last = conn.execute("SELECT MAX(CAST(SUBSTR(number, ?) AS INTEGER)) FROM audit_reports "
                        "WHERE org_id = ? AND number LIKE ?",
                        (len(prefix) + 1, org_id, prefix + "%")).fetchone()[0] or 0
    return f"{prefix}{last + 1:03d}"


def add_audit_report(conn, org_id: str, actor: str, number: str, period_start: str,
                     period_end: str, approved_by: str, approved_at: str, sha256: str,
                     pdf: bytes, rule_version: str, with_fiches: bool = False) -> int:
    """Store an approved report. Permission check and audit entry run in the same
    transaction (only Org Admin and DPO / Editor may approve)."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    if not pdf or not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
        raise ValueError(N_("Report file or fingerprint missing"))
    with conn:
        cursor = conn.execute(
            "INSERT INTO audit_reports (org_id, number, period_start, period_end, approved_by,"
            " approved_at, actor, sha256, pdf, rule_version, with_fiches) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, number, period_start, period_end, approved_by, approved_at, actor, sha256,
             pdf, rule_version, int(bool(with_fiches))))
        _registre_log(conn, org_id, actor, f"compliance report {number} approved "
                      f"({period_start} to {period_end}, SHA-256 {sha256})")
    return cursor.lastrowid


def list_audit_reports(conn, org_id: str) -> list:
    """Approved reports, newest first, without the PDF itself."""
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT id, org_id, number, period_start, period_end, approved_by, "
                        "approved_at, sha256, rule_version, with_fiches FROM audit_reports "
                        "WHERE org_id = ? ORDER BY id DESC", (org_id,)).fetchall()
    return [dict(row) for row in rows]


def get_audit_report(conn, org_id: str, report_id: int) -> dict:
    """One approved report with its PDF (bytes)."""
    row = conn.execute("SELECT * FROM audit_reports WHERE org_id = ? AND id = ?",
                       (org_id, report_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such report"))
    return {**dict(row), "pdf": bytes(row["pdf"])}


# --- Document library (OPDo art. 5; FADP art. 9 para. 1; GDPR art. 24 para. 2) ----------------
# Files are kept in the database itself (local now, Swiss hosting later), with their SHA-256
# fingerprint. An approved version is evidence: it is archived when replaced, never deleted;
# only a version waiting for approval can be deleted. Every change and every download of a
# stored file goes to registre_events and the central audit log, with the fingerprint.

def _create_library_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS library_documents (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               doc_type TEXT NOT NULL, title TEXT NOT NULL, processor_id INTEGER,
               review_months INTEGER NOT NULL DEFAULT 12, next_review TEXT,
               reviewed_at TEXT, reviewed_by TEXT, archived_at TEXT,
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               UNIQUE (org_id, ref))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS library_versions (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               document_id INTEGER NOT NULL, version_no INTEGER NOT NULL,
               filename TEXT NOT NULL, mime TEXT NOT NULL, size INTEGER NOT NULL,
               sha256 TEXT NOT NULL, content BLOB NOT NULL, note TEXT NOT NULL DEFAULT '',
               uploaded_at TEXT NOT NULL, uploaded_by TEXT NOT NULL,
               approved_by TEXT, approved_at TEXT, archived_at TEXT,
               UNIQUE (document_id, version_no))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS training_sessions (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, day TEXT NOT NULL,
               topic TEXT NOT NULL, audience TEXT NOT NULL, participants INTEGER NOT NULL,
               document_id INTEGER, note TEXT NOT NULL DEFAULT '',
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL)""")


_VERSION_META = ("id, org_id, document_id, version_no, filename, mime, size, sha256, note, "
                 "uploaded_at, uploaded_by, approved_by, approved_at, archived_at")


def _library_versions(conn, org_id: str, document_id: int) -> list:
    rows = conn.execute(f"SELECT {_VERSION_META} FROM library_versions WHERE org_id = ? AND "
                        "document_id = ? ORDER BY version_no DESC", (org_id, document_id))
    return [dict(row) for row in rows]


def _library_dict(conn, row) -> dict:
    """A document with its current approved version and its version waiting for approval."""
    document = dict(row)
    versions = _library_versions(conn, document["org_id"], document["id"])
    document["current"] = next((v for v in versions if v["approved_at"]
                                and not v["archived_at"]), None)
    document["draft"] = next((v for v in versions if not v["approved_at"]), None)
    document["versions"] = len(versions)
    return document


def list_library_documents(conn, org_id: str, archived: bool = False) -> list:
    """Documents in use (archived=False) or archived ones (True), by reference."""
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT * FROM library_documents WHERE org_id = ? AND archived_at IS "
                        + ("NOT NULL" if archived else "NULL") + " ORDER BY ref", (org_id,))
    return [_library_dict(conn, row) for row in rows.fetchall()]


def get_library_document(conn, org_id: str, document_id: int) -> dict:
    row = conn.execute("SELECT * FROM library_documents WHERE org_id = ? AND id = ?",
                       (org_id, document_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such document"))
    return _library_dict(conn, row)


def list_library_versions(conn, org_id: str, document_id: int) -> list:
    """All versions of a document, newest first, without the files themselves."""
    get_library_document(conn, org_id, document_id)
    return _library_versions(conn, org_id, document_id)


def archived_library_versions(conn, org_id: str) -> list:
    """Replaced approved versions and the versions of archived documents, newest first."""
    get_organisation(conn, org_id)
    rows = conn.execute(
        f"SELECT v.{_VERSION_META.replace(', ', ', v.')}, d.ref, d.title, d.doc_type "
        "FROM library_versions v JOIN library_documents d ON d.id = v.document_id "
        "WHERE v.org_id = ? AND v.approved_at IS NOT NULL AND (v.archived_at IS NOT NULL OR "
        "d.archived_at IS NOT NULL) ORDER BY COALESCE(v.archived_at, d.archived_at) DESC, "
        "v.id DESC", (org_id,))
    return [dict(row) for row in rows.fetchall()]


def _insert_library_version(conn, org_id: str, document_id: int, actor: str, filename: str,
                            data: bytes, note: str) -> tuple:
    name, mime = library.check_file(filename, data)
    note = library.check_note(note)
    last = conn.execute("SELECT MAX(version_no) FROM library_versions WHERE document_id = ?",
                        (document_id,)).fetchone()[0] or 0
    digest = hashlib.sha256(data).hexdigest()
    conn.execute("INSERT INTO library_versions (org_id, document_id, version_no, filename, "
                 "mime, size, sha256, content, note, uploaded_at, uploaded_by) VALUES "
                 "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (org_id, document_id, last + 1, name, mime, len(data), digest,
                  sqlite3.Binary(data), note, _now(), actor))
    return last + 1, digest


def add_library_document(conn, org_id: str, actor: str, doc_type: str, title: str,
                         filename: str, data: bytes, processor_id: int = None,
                         note: str = "", review_months: int = None) -> int:
    """A new document with its first file, waiting for approval. A data processing agreement
    names the processor it belongs to."""
    actor = _require_actor(actor)
    kind = library.check_type(doc_type)
    title = library.check_title(title)
    months = library.check_review_months(kind.review_months if review_months is None
                                         else review_months)
    if kind.per_processor:
        if processor_id is None:
            raise ValueError(N_("Choose the service provider of this agreement"))
        get_processor(conn, org_id, int(processor_id))
        processor_id = int(processor_id)
    else:
        processor_id = None
    last = conn.execute("SELECT MAX(CAST(SUBSTR(ref, 5) AS INTEGER)) FROM library_documents "
                        "WHERE org_id = ?", (org_id,)).fetchone()[0] or 0
    ref, now = f"DOC-{last + 1:03d}", _now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO library_documents (org_id, ref, doc_type, title, processor_id, "
            "review_months, created_at, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, ref, kind.key, title, processor_id, months, now, now, actor))
        version, digest = _insert_library_version(conn, org_id, cursor.lastrowid, actor,
                                                  filename, data, note)
        _registre_log(conn, org_id, actor, f"library {ref} created ({kind.key}), version "
                      f"{version} uploaded (SHA-256 {digest})")
    return cursor.lastrowid


def add_library_version(conn, org_id: str, document_id: int, actor: str, filename: str,
                        data: bytes, note: str = "") -> int:
    """A new file for a document, waiting for approval; the approved version stays valid
    until the new one is approved."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    if document["archived_at"]:
        raise ValueError(N_("This document is archived"))
    if document["draft"]:
        raise ValueError(N_("A version is already waiting for approval: approve or delete it "
                            "first"))
    with conn:
        version, digest = _insert_library_version(conn, org_id, document_id, actor, filename,
                                                  data, note)
        conn.execute("UPDATE library_documents SET updated_at = ?, updated_by = ? WHERE id = ?",
                     (_now(), actor, document_id))
        _registre_log(conn, org_id, actor, f"library {document['ref']} version {version} "
                      f"uploaded (SHA-256 {digest})")
    return version


def approve_library_version(conn, org_id: str, document_id: int, actor: str,
                            today: date = None) -> int:
    """A named person approves the version waiting for approval. The version it replaces is
    archived (kept); the next review date starts from today."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    draft = document["draft"]
    if document["archived_at"] or draft is None:
        raise ValueError(N_("No version is waiting for approval"))
    today, now = today or date.today(), _now()
    following = library.next_review(today, document["review_months"])
    with conn:
        if document["current"]:
            conn.execute("UPDATE library_versions SET archived_at = ? WHERE id = ?",
                         (now, document["current"]["id"]))
        conn.execute("UPDATE library_versions SET approved_by = ?, approved_at = ? WHERE id = ?",
                     (accounts.signature(conn, actor, org_id), now, draft["id"]))
        conn.execute("UPDATE library_documents SET next_review = ?, reviewed_at = NULL, "
                     "reviewed_by = NULL, updated_at = ?, updated_by = ? WHERE id = ?",
                     (following.isoformat() if following else None, now, actor, document_id))
        _registre_log(conn, org_id, actor, f"library {document['ref']} version "
                      f"{draft['version_no']} approved (SHA-256 {draft['sha256']})")
    return draft["version_no"]


def confirm_library_review(conn, org_id: str, document_id: int, actor: str,
                           today: date = None) -> None:
    """The approved version was reviewed and is still valid: the review date moves on."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    if document["archived_at"] or not document["current"]:
        raise ValueError(N_("Only an approved document can be confirmed"))
    today = today or date.today()
    following = library.next_review(today, document["review_months"])
    with conn:
        conn.execute("UPDATE library_documents SET next_review = ?, reviewed_at = ?, "
                     "reviewed_by = ?, updated_at = ?, updated_by = ? WHERE id = ?",
                     (following.isoformat() if following else None, _now(),
                      accounts.signature(conn, actor, org_id), _now(), actor, document_id))
        _registre_log(conn, org_id, actor, f"library {document['ref']} version "
                      f"{document['current']['version_no']} reviewed, still valid")


def set_library_document(conn, org_id: str, document_id: int, actor: str, title: str = None,
                         review_months: int = None) -> bool:
    """Change the title or the review cycle; the review date is computed again from the last
    approval or review. Returns False when nothing changed."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    title = document["title"] if title is None else library.check_title(title)
    months = (document["review_months"] if review_months is None
              else library.check_review_months(review_months))
    if (title, months) == (document["title"], document["review_months"]):
        return False
    following = document["next_review"]
    if document["current"] and months != document["review_months"]:
        start = (document["reviewed_at"] or document["current"]["approved_at"])[:10]
        found = library.next_review(date.fromisoformat(start), months)
        following = found.isoformat() if found else None
    with conn:
        conn.execute("UPDATE library_documents SET title = ?, review_months = ?, next_review = ?,"
                     " updated_at = ?, updated_by = ? WHERE id = ?",
                     (title, months, following, _now(), actor, document_id))
        _registre_log(conn, org_id, actor, f"library {document['ref']} changed (review every "
                      f"{months} months)")
    return True


def delete_library_draft(conn, org_id: str, document_id: int, actor: str) -> None:
    """Delete the version waiting for approval; a document left without any version goes too.
    Approved versions are never deleted."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    draft = document["draft"]
    if draft is None:
        raise ValueError(N_("Approved versions are kept as evidence: archive the document "
                            "instead"))
    with conn:
        conn.execute("DELETE FROM library_versions WHERE id = ?", (draft["id"],))
        gone = document["versions"] == 1
        if gone:
            conn.execute("UPDATE training_sessions SET document_id = NULL WHERE org_id = ? AND "
                         "document_id = ?", (org_id, document_id))
            conn.execute("DELETE FROM library_documents WHERE id = ?", (document_id,))
        _registre_log(conn, org_id, actor, f"library {document['ref']} version "
                      f"{draft['version_no']} deleted (not approved)"
                      + ("; document removed" if gone else ""))


def archive_library_document(conn, org_id: str, document_id: int, actor: str) -> None:
    """The document is no longer in use; its approved versions stay, readable, as evidence.
    A version still waiting for approval must be deleted first."""
    actor = _require_actor(actor)
    document = get_library_document(conn, org_id, document_id)
    if document["archived_at"]:
        return
    if document["draft"]:
        raise ValueError(N_("Delete or approve the version waiting for approval first"))
    with conn:
        conn.execute("UPDATE library_documents SET archived_at = ?, updated_at = ?, "
                     "updated_by = ? WHERE id = ?", (_now(), _now(), actor, document_id))
        _registre_log(conn, org_id, actor, f"library {document['ref']} archived")


def get_library_file(conn, org_id: str, version_id: int, actor: str) -> dict:
    """A stored file for download: {"filename", "mime", "content", "sha256", ...}. Readers
    (Org Admin, DPO / Editor, Viewer) only; each download is logged with the fingerprint."""
    actor = _require_actor(actor)
    row = conn.execute("SELECT v.*, d.ref FROM library_versions v JOIN library_documents d ON "
                       "d.id = v.document_id WHERE v.org_id = ? AND v.id = ?",
                       (org_id, version_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such file"))
    with conn:
        _registre_log(conn, org_id, actor, f"library {row['ref']} version {row['version_no']} "
                      f"downloaded (SHA-256 {row['sha256']})", need="read")
    return {**dict(row), "content": bytes(row["content"])}


def _check_attendance(conn, org_id: str, document_id) -> object:
    if document_id in (None, ""):
        return None
    document = get_library_document(conn, org_id, int(document_id))
    if document["doc_type"] != "training":
        raise ValueError(N_("The attendance sheet must be a training record"))
    return document["id"]


def add_training_session(conn, org_id: str, actor: str, day, topic: str, audience: str,
                         participants: int, note: str = "", document_id: int = None) -> int:
    """A training session: date, topic, group and number of people, no names. The attendance
    sheet, if any, is a library document of type "training"."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    day, topic, audience, participants, note = library.check_session(day, topic, audience,
                                                                      participants, note)
    document_id = _check_attendance(conn, org_id, document_id)
    now = _now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO training_sessions (org_id, day, topic, audience, participants, "
            "document_id, note, created_at, updated_at, updated_by) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (org_id, day.isoformat(), topic, audience, participants, document_id, note, now,
             now, actor))
        _registre_log(conn, org_id, actor, f"training session {day.isoformat()} added "
                      f"({participants} people)")
    return cursor.lastrowid


def update_training_session(conn, org_id: str, session_id: int, actor: str, day, topic: str,
                            audience: str, participants: int, note: str = "",
                            document_id: int = None) -> None:
    actor = _require_actor(actor)
    _training_session(conn, org_id, session_id)
    day, topic, audience, participants, note = library.check_session(day, topic, audience,
                                                                      participants, note)
    document_id = _check_attendance(conn, org_id, document_id)
    with conn:
        conn.execute("UPDATE training_sessions SET day = ?, topic = ?, audience = ?, "
                     "participants = ?, document_id = ?, note = ?, updated_at = ?, "
                     "updated_by = ? WHERE org_id = ? AND id = ?",
                     (day.isoformat(), topic, audience, participants, document_id, note, _now(),
                      actor, org_id, session_id))
        _registre_log(conn, org_id, actor, f"training session {session_id} changed")


def delete_training_session(conn, org_id: str, session_id: int, actor: str) -> None:
    """Remove a session entered by mistake (its attendance sheet stays in the library)."""
    actor = _require_actor(actor)
    session = _training_session(conn, org_id, session_id)
    with conn:
        conn.execute("DELETE FROM training_sessions WHERE org_id = ? AND id = ?",
                     (org_id, session_id))
        _registre_log(conn, org_id, actor, f"training session {session['day']} deleted")


def _training_session(conn, org_id: str, session_id: int) -> dict:
    row = conn.execute("SELECT * FROM training_sessions WHERE org_id = ? AND id = ?",
                       (org_id, session_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such training session"))
    return dict(row)


def list_training_sessions(conn, org_id: str) -> list:
    """Training sessions, newest first."""
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT * FROM training_sessions WHERE org_id = ? ORDER BY day DESC, "
                        "id DESC", (org_id,))
    return [dict(row) for row in rows.fetchall()]


def library_context(conn, org_id: str) -> dict:
    """What the library rules need: the security context (organisation, processors, large
    scale and profiling answers), the documents in use and the training sessions."""
    context = security_context(conn, org_id)
    context["documents"] = list_library_documents(conn, org_id)
    context["sessions"] = list_training_sessions(conn, org_id)
    return context


def library_rows(conn, org_id: str, today: date = None) -> list:
    """The "What you need" table of the organisation (library.Row objects)."""
    context = library_context(conn, org_id)
    return library.rows(context, context["documents"], context["sessions"],
                        today or date.today())


def library_module_outputs(conn, org_id: str) -> list:
    """Approved documents the other modules keep (compliance reports, privacy and cookie notice
    versions, DPIA and consent form versions), newest first, read-only: the library lists them
    with a link to their page and stores nothing twice."""
    get_organisation(conn, org_id)
    found = []
    for row in conn.execute("SELECT number, approved_by, approved_at FROM audit_reports WHERE "
                            "org_id = ?", (org_id,)):
        found.append({"label": i18n.fmt(N_("Compliance report {number}"), number=row["number"]),
                      "page": "modules/dashboard.py", "approved_by": row["approved_by"],
                      "approved_at": row["approved_at"]})
    kinds = {"privacy": N_("Privacy notice, version {version}"),
             "cookie": N_("Cookie notice, version {version}")}
    for row in conn.execute("SELECT kind, version, approved_by, approved_at FROM notice_versions "
                            "WHERE org_id = ?", (org_id,)):
        found.append({"label": i18n.fmt(kinds.get(row["kind"], kinds["privacy"]),
                                        version=row["version"]),
                      "page": "modules/privacy_notices.py", "approved_by": row["approved_by"],
                      "approved_at": row["approved_at"]})
    for row in conn.execute("SELECT d.ref, d.title, v.version, v.approved_by, v.approved_at FROM "
                            "dpia_versions v JOIN dpias d ON d.id = v.dpia_id AND d.org_id = "
                            "v.org_id WHERE v.org_id = ?", (org_id,)):
        found.append({"label": i18n.fmt(N_("DPIA {ref} {title}, version {version}"),
                                        ref=row["ref"], title=row["title"],
                                        version=row["version"]),
                      "page": "modules/dpia.py", "approved_by": row["approved_by"],
                      "approved_at": row["approved_at"]})
    for row in conn.execute("SELECT f.ref, f.title, v.version, v.approved_by, v.approved_at FROM "
                            "consent_form_versions v JOIN consent_forms f ON f.id = v.form_id "
                            "AND f.org_id = v.org_id WHERE v.org_id = ?", (org_id,)):
        found.append({"label": i18n.fmt(N_("Consent form {ref} {title}, version {version}"),
                                        ref=row["ref"], title=row["title"],
                                        version=row["version"]),
                      "page": "modules/consent_forms.py", "approved_by": row["approved_by"],
                      "approved_at": row["approved_at"]})
    return sorted(found, key=lambda item: item["approved_at"] or "", reverse=True)


def library_template_data(conn, org_id: str) -> dict:
    """What a template draft is filled with: organisation, RoPA activities, processors."""
    return {"org": dict(get_organisation(conn, org_id)),
            "activities": list_activities(conn, org_id),
            "processors": list_processors(conn, org_id)}

def library_dpa(conn, org_id: str, processor_id: int):
    """The data processing agreement of a processor in the library (the approved one first),
    or None."""
    found = [d for d in list_library_documents(conn, org_id)
             if d["doc_type"] == "dpa" and d["processor_id"] == processor_id]
    found.sort(key=lambda d: (d["current"] is None, d["id"]))
    return found[0] if found else None

def library_may_edit(conn, org_id: str, user_id: str) -> bool:
    """Org Admin and DPO / Editor upload, approve and archive (anyone while sign-in is off)."""
    return not access.enforced(conn) or access.can(conn, org_id, user_id, "edit")


def library_may_read(conn, org_id: str, user_id: str) -> bool:
    """Viewers also read and download; Reporters do not see the library."""
    return not access.enforced(conn) or access.can(conn, org_id, user_id, "read")


# --- Sector templates (sector_templates.py) -------------------------------------------------------
# Which drafts a template created, and the organisation's review of each one (keep / not for
# us). A draft marked "not for us" is never proposed again by the same template.

def _create_template_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS template_items (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL,
               template TEXT NOT NULL, kind TEXT NOT NULL, item_key TEXT NOT NULL,
               record_id INTEGER, status TEXT NOT NULL DEFAULT 'to_review',
               created_at TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               UNIQUE (org_id, template, kind, item_key))""")


def add_template_item(conn, org_id: str, actor: str, template: str, kind: str, item_key: str,
                      record_id: int) -> int:
    """Record a draft created by a template, waiting for review."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    stpl.get(template)
    stpl.check_kind(kind)
    now = _now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO template_items (org_id, template, kind, item_key, record_id, status, "
            "created_at, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (org_id, template, kind, item_key) DO UPDATE SET "
            "record_id = excluded.record_id, status = excluded.status, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (org_id, template, kind, item_key, int(record_id), stpl.TO_REVIEW, now, now, actor))
        _registre_log(conn, org_id, actor, f"template {template}: {kind} {item_key} drafted")
    return cursor.lastrowid or conn.execute(
        "SELECT id FROM template_items WHERE org_id = ? AND template = ? AND kind = ? AND "
        "item_key = ?", (org_id, template, kind, item_key)).fetchone()[0]


def _template_record(conn, org_id: str, kind: str, record_id: int):
    """The draft a template item points to, or None when it no longer exists."""
    table = {stpl.ACTIVITY: "processing_activities", stpl.CONSENT_FORM: "consent_forms",
             stpl.LIBRARY: "library_documents"}[kind]
    row = conn.execute(f"SELECT * FROM {table} WHERE org_id = ? AND id = ?",
                       (org_id, record_id)).fetchone()
    return dict(row) if row else None


def list_template_items(conn, org_id: str) -> list:
    """Template drafts of the organisation with the current name of each draft. A draft
    deleted elsewhere has exists False."""
    get_organisation(conn, org_id)
    items = []
    for row in conn.execute("SELECT * FROM template_items WHERE org_id = ? ORDER BY id",
                            (org_id,)):
        item = dict(row)
        record = _template_record(conn, org_id, item["kind"], item["record_id"])
        item["exists"] = record is not None
        item["name"] = (record.get("name") or record.get("title") or "") if record else ""
        items.append(item)
    return items


def dismissed_template_keys(conn, org_id: str, template: str, kind: str) -> set:
    """Item keys the organisation marked "not for us": the template never adds them again."""
    return {row[0] for row in conn.execute(
        "SELECT item_key FROM template_items WHERE org_id = ? AND template = ? AND kind = ? "
        "AND status = ?", (org_id, template, kind, stpl.DISMISSED))}


def review_template_item(conn, org_id: str, item_id: int, actor: str, status: str) -> None:
    """Keep a template draft, or mark it "not for us": an activity is set to retired (it may
    already be linked elsewhere), a consent form or library draft never approved is deleted."""
    actor = _require_actor(actor)
    status = stpl.check_review(status)
    row = conn.execute("SELECT * FROM template_items WHERE org_id = ? AND id = ?",
                       (org_id, int(item_id))).fetchone()
    if row is None:
        raise ValueError(N_("Template draft not found"))
    item = dict(row)
    record = _template_record(conn, org_id, item["kind"], item["record_id"])
    if status == stpl.DISMISSED and record is not None:
        if item["kind"] == stpl.ACTIVITY:
            update_activity(conn, org_id, record["id"], actor, status="retired")
        elif item["kind"] == stpl.CONSENT_FORM:
            if record["version"]:
                retire_consent_form(conn, org_id, record["id"], actor)
            else:
                delete_consent_form(conn, org_id, record["id"], actor)
        elif get_library_document(conn, org_id, record["id"])["current"] is None:
            delete_library_draft(conn, org_id, record["id"], actor)
        else:
            archive_library_document(conn, org_id, record["id"], actor)
    with conn:
        conn.execute("UPDATE template_items SET status = ?, updated_at = ?, updated_by = ? "
                     "WHERE id = ?", (status, _now(), actor, item["id"]))
        _registre_log(conn, org_id, actor, f"template {item['template']}: {item['kind']} "
                      f"{item['item_key']} reviewed ({status})")


# --- Gap analysis (gap.py, gap_catalogue.py) ---------------------------------------------------
# One draft check at a time per organisation; answers are saved as the person goes. A named Org
# Admin or Editor approves: the results are then computed once more from the live data and kept
# as a frozen snapshot with the score. Approved checks are never changed. Every change goes to
# registre_events and the central audit log.

def _create_gap_tables(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS gap_checks (
               id INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, ref TEXT NOT NULL,
               status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL,
               created_by TEXT NOT NULL, approved_by TEXT, approved_at TEXT,
               score INTEGER, counts TEXT, snapshot TEXT, rule_version TEXT NOT NULL,
               UNIQUE (org_id, ref))""")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS gap_answers (
               org_id TEXT NOT NULL, check_id INTEGER NOT NULL, item_key TEXT NOT NULL,
               answer TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
               updated_at TEXT NOT NULL, updated_by TEXT NOT NULL,
               PRIMARY KEY (check_id, item_key))""")


def _gap_dict(conn, row) -> dict:
    check = dict(row)
    check["counts"] = json.loads(check["counts"]) if check.get("counts") else {}
    check["snapshot"] = json.loads(check["snapshot"]) if check.get("snapshot") else []
    check["answers"] = {
        a["item_key"]: {"answer": a["answer"], "reason": a["reason"],
                        "updated_by": a["updated_by"], "updated_at": a["updated_at"]}
        for a in conn.execute("SELECT * FROM gap_answers WHERE check_id = ?", (check["id"],))}
    return check


def get_gap_check(conn, org_id: str, check_id: int) -> dict:
    row = conn.execute("SELECT * FROM gap_checks WHERE org_id = ? AND id = ?",
                       (org_id, check_id)).fetchone()
    if row is None:
        raise ValueError(N_("No such gap analysis"))
    return _gap_dict(conn, row)


def gap_draft(conn, org_id: str):
    """The check being answered, or None."""
    row = conn.execute("SELECT * FROM gap_checks WHERE org_id = ? AND status = 'draft' "
                       "ORDER BY id DESC LIMIT 1", (org_id,)).fetchone()
    return _gap_dict(conn, row) if row else None


def list_gap_checks(conn, org_id: str) -> list:
    """Approved checks, newest first."""
    get_organisation(conn, org_id)
    rows = conn.execute("SELECT * FROM gap_checks WHERE org_id = ? AND status = 'approved' "
                        "ORDER BY approved_at DESC, id DESC", (org_id,)).fetchall()
    return [_gap_dict(conn, row) for row in rows]


def latest_gap_check(conn, org_id: str):
    checks = list_gap_checks(conn, org_id)
    return checks[0] if checks else None


def start_gap_check(conn, org_id: str, actor: str, today: date = None) -> int:
    """A new draft check. Only one draft at a time."""
    actor = _require_actor(actor)
    get_organisation(conn, org_id)
    if gap_draft(conn, org_id):
        raise ValueError(N_("A gap analysis is already in progress: continue it first"))
    import gap  # gap imports dashboard, which imports this module
    year = (today or date.today()).year
    count = conn.execute("SELECT COUNT(*) FROM gap_checks WHERE org_id = ? AND ref LIKE ?",
                         (org_id, f"GA-{year}-%")).fetchone()[0]
    ref = f"GA-{year}-{count + 1:02d}"
    with conn:
        cursor = conn.execute(
            "INSERT INTO gap_checks (org_id, ref, created_at, created_by, rule_version) "
            "VALUES (?, ?, ?, ?, ?)", (org_id, ref, _now(), actor, gap.RULE_VERSION))
        _registre_log(conn, org_id, actor, f"gap analysis {ref} started")
    return cursor.lastrowid


def _gap_open_draft(conn, org_id: str, check_id: int) -> dict:
    check = get_gap_check(conn, org_id, check_id)
    if check["status"] != "draft":
        raise ValueError(N_("This gap analysis is approved and can no longer be changed"))
    return check


def save_gap_answer(conn, org_id: str, check_id: int, actor: str, key: str, answer: str,
                    reason: str = "") -> None:
    """Save (or change) the answer to one question of the draft check."""
    import gap
    actor = _require_actor(actor)
    check = _gap_open_draft(conn, org_id, check_id)
    key, answer, reason = gap.check_answer(key, answer, reason)
    with conn:
        conn.execute(
            "INSERT INTO gap_answers (org_id, check_id, item_key, answer, reason, updated_at, "
            "updated_by) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (check_id, item_key) DO "
            "UPDATE SET answer = excluded.answer, reason = excluded.reason, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (org_id, check_id, key, answer, reason, _now(), actor))
        _registre_log(conn, org_id, actor, f"gap analysis {check['ref']} answer {key}: {answer}")


def discard_gap_draft(conn, org_id: str, check_id: int, actor: str) -> None:
    """Delete a check that was never approved, with its answers."""
    actor = _require_actor(actor)
    check = _gap_open_draft(conn, org_id, check_id)
    with conn:
        conn.execute("DELETE FROM gap_answers WHERE check_id = ?", (check_id,))
        conn.execute("DELETE FROM gap_checks WHERE id = ?", (check_id,))
        _registre_log(conn, org_id, actor, f"gap analysis {check['ref']} discarded")


def gap_results(conn, org_id: str, check: dict = None, now: datetime = None) -> list:
    """Results of a check: the frozen snapshot of an approved one, else computed live from the
    modules and the draft's answers."""
    import dashboard
    import gap
    if check and check["status"] == "approved":
        return gap.from_snapshot(check["snapshot"])
    return gap.evaluate(dashboard.collect(conn, org_id), (check or {}).get("answers") or {},
                        now)


def approve_gap_check(conn, org_id: str, check_id: int, actor: str,
                      now: datetime = None) -> int:
    """A named Org Admin or Editor approves the draft: results computed once more from the live
    data, kept as a frozen snapshot with the score. Returns the score."""
    import gap
    actor = _require_actor(actor)
    access.check(conn, org_id, actor, "edit")  # before any work, also for a refused person
    check = _gap_open_draft(conn, org_id, check_id)
    results = gap_results(conn, org_id, check, now)
    if not gap.ready_to_approve(results):
        raise ValueError(N_("Answer every question first (Not sure is an answer too)"))
    score = gap.score(results)
    counts = gap.counts(results)
    with conn:
        conn.execute(
            "UPDATE gap_checks SET status = 'approved', approved_by = ?, approved_at = ?, "
            "score = ?, counts = ?, snapshot = ?, rule_version = ? WHERE id = ?",
            (accounts.signature(conn, actor, org_id), _now(), score,
             json.dumps(counts), json.dumps(gap.to_snapshot(results), ensure_ascii=False),
             gap.RULE_VERSION, check_id))
        _registre_log(conn, org_id, actor, f"gap analysis {check['ref']} approved (score "
                      f"{score}%, {counts['critical']} critical, {counts['important']} "
                      f"important gaps)")
    return score


def gap_may_edit(conn, org_id: str, user_id: str) -> bool:
    """Org Admin and DPO / Editor answer and approve (anyone while sign-in is off)."""
    return not access.enforced(conn) or access.can(conn, org_id, user_id, "edit")


if __name__ == "__main__":
    db = connect()
    add_case(db, "Test Person", date(2026, 11, 12), "nLPD")
    for case in list_cases(db):
        print(dict(case))
