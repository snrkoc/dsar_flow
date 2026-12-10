"""Case register for data access requests, stored in SQLite (synthetic data only)."""
import sqlite3
from datetime import date, datetime

from deadlines import due_date, latest_extension

STATUSES = ("new", "in_review", "approved", "sent", "closed")
STAGES = ("Enregistrer", "Identifier", "Traiter", "Répondre", "Clôturer")  # the 5-stage procedure
OPEN = ("new", "in_review", "approved")  # the answer has not gone out yet


def connect(path: str = "dsar.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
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
    for column in ("decision", "decision_ground", "decision_note", "delivery", "delivery_detail"):
        if column not in columns:
            conn.execute(f"ALTER TABLE cases ADD COLUMN {column} TEXT")
    if "channel" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN channel TEXT")
    if "include_internal" not in columns:
        conn.execute("ALTER TABLE cases ADD COLUMN include_internal INTEGER NOT NULL DEFAULT 0")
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
    return conn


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


def _log(conn, case_id: int, actor: str, action: str) -> None:
    conn.execute(
        "INSERT INTO events (case_id, at, actor, action) VALUES (?, ?, ?, ?)",
        (case_id, datetime.now().astimezone().isoformat(timespec="seconds"), actor, action),
    )


def list_events(conn, case_id: int) -> list:
    return conn.execute(
        "SELECT at, actor, action FROM events WHERE case_id = ? ORDER BY id", (case_id,)
    ).fetchall()


# How the request reached us. Any form is valid for the right of access (art. 25 nLPD).
CHANNELS = {"email": "E-mail", "phone": "Phone call", "post": "Letter (post)",
            "in_person": "In person", "web_form": "Web form", "other": "Other"}


def add_case(conn, requester: str, received: date, law: str,
             request_type: str = "access", suggested: str = None,
             needs_review: bool = False, message: str = None, channel: str = None) -> int:
    if not requester.strip():
        raise ValueError("Requester name is empty")
    if channel is not None and channel not in CHANNELS:
        raise ValueError("Unknown channel")
    due = due_date(received, law)
    with conn:  # commits on success
        cursor = conn.execute(
            "INSERT INTO cases (requester, received, law, due, request_type, needs_review,"
            " message, channel) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (requester.strip(), received.isoformat(), law, due.isoformat(), request_type,
             int(needs_review), message, channel),
        )
        note = f"case registered as {request_type}"
        if channel:
            note += f", received by {CHANNELS[channel].lower()}"
        if suggested:
            note += f" (model suggested {suggested})"
        _log(conn, cursor.lastrowid, "system", note)
    return cursor.lastrowid


def list_cases(conn) -> list:
    """All cases, most urgent first."""
    return conn.execute("SELECT * FROM cases ORDER BY due, id").fetchall()


def set_status(conn, case_id: int, status: str, actor: str) -> None:
    """Move a case one step forward and record who did it."""
    actor = actor.strip()
    if not actor:
        raise ValueError("Enter your name before changing a status")
    case = conn.execute(
        "SELECT status, needs_review, identity, request_type, decision, delivery FROM cases WHERE id = ?", (case_id,)
    ).fetchone()
    if case is None:
        raise ValueError(f"No case with id {case_id}")
    old = case["status"]
    if status != next_status(old):
        raise ValueError(f"Not allowed: {old} -> {status}")
    if case["needs_review"]:
        raise ValueError("Confirm the type and law of this case first")
    if status in ("approved", "sent") and not case["identity"]:
        raise ValueError("Verify the requester's identity first")
    if status == "approved" and case["request_type"] == "access" and not case["decision"]:
        raise ValueError("Record the DPO decision first")
    if status == "sent" and case["request_type"] == "access" and not case["delivery"]:
        raise ValueError("Record how the answer is delivered first")
    with conn:  # status change and log entry are saved together
        cursor = conn.execute(
            "UPDATE cases SET status = ? WHERE id = ? AND status = ?", (status, case_id, old)
        )
        if cursor.rowcount == 0:
            raise ValueError("Case was changed by someone else, reload the page")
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


def stats(conn, today: date = None) -> dict:
    """Numbers for the overview: open, overdue, due within 5 days, average days to answer."""
    today = today or date.today()
    open_cases = [c for c in list_cases(conn) if c["status"] in OPEN]
    left = [(date.fromisoformat(c["due"]) - today).days for c in open_cases]
    answered = [answer_summary(conn, c["id"]) for c in list_cases(conn)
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
# Grounds for refusing, restricting or deferring (art. 26 nLPD): (key, English, French)
GROUNDS = (
    ("formal_law", "A law provides it, e.g. professional secrecy (art. 26 al. 1 let. a)",
     "une loi au sens formel le prévoit (art. 26 al. 1 let. a nLPD)"),
    ("third_party", "Overriding interest of a third party (art. 26 al. 1 let. b)",
     "les intérêts prépondérants d'un tiers l'exigent (art. 26 al. 1 let. b nLPD)"),
    ("unfounded", "Request manifestly unfounded or abusive (art. 26 al. 1 let. c)",
     "la demande est manifestement infondée (art. 26 al. 1 let. c nLPD)"),
    ("own_interest", "Our overriding interest, and no data is passed to third parties (art. 26 al. 2)",
     "nos intérêts prépondérants l'exigent et les données ne sont pas communiquées à des tiers "
     "(art. 26 al. 2 nLPD)"),
)


def record_decision(conn, case_id: int, decision: str, ground: str, note: str, actor: str,
                    include_internal: bool = False, checklist: bool = False) -> None:
    """The DPO decides how the access request is answered. A reason is mandatory unless full."""
    actor, note = actor.strip(), (note or "").strip()
    if not actor:
        raise ValueError("Enter your name")
    if decision not in DECISIONS:
        raise ValueError("Choose a decision")
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(f"No case with id {case_id}")
    if case["request_type"] != "access" or case["needs_review"]:
        raise ValueError("Decisions exist only for confirmed access requests")
    if not case["identity"]:
        raise ValueError("Verify the requester's identity first")
    if case["status"] != "in_review":
        raise ValueError("A decision can be recorded only while the case is in review")
    if decision != "full":
        include_internal = False  # a partial answer keeps the notes back by definition
    if decision == "full":
        ground, note = None, None
    else:
        if ground not in [g[0] for g in GROUNDS]:
            raise ValueError("Choose the legal ground (art. 26)")
        if not note:
            raise ValueError("Explain the reason in a few words")
    if decision in ("full", "partial") and not checklist:
        raise ValueError("Confirm the pre-approval checks (complete and correct, own data only)")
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
    "encrypted_email": ("Encrypted file by email",
                        "Send the PDF encrypted. The password goes through another channel, "
                        "never in the same email."),
    "registered_post": ("Registered post with acknowledgement of receipt",
                        "Note the tracking reference of the letter."),
    "usb_in_person": ("Encrypted USB key handed over in person",
                      "Encrypt the key. Note who received it and when."),
}
PASSWORD_CHANNELS = ("SMS to the registered phone number", "phone call", "separate letter")


def record_delivery(conn, case_id: int, method: str, detail: str, actor: str) -> None:
    """Record how the approved answer is sent. The password itself is never stored."""
    actor, detail = actor.strip(), (detail or "").strip()
    if not actor:
        raise ValueError("Enter your name")
    if method not in DELIVERY:
        raise ValueError("Choose a delivery method")
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(f"No case with id {case_id}")
    if case["request_type"] != "access" or case["status"] != "approved":
        raise ValueError("Delivery is recorded for an approved access request")
    if method == "encrypted_email" and detail not in PASSWORD_CHANNELS:
        raise ValueError("Choose the separate channel used for the password")
    if not detail:
        raise ValueError("Add the reference (tracking number, receipt)")
    with conn:
        conn.execute("UPDATE cases SET delivery = ?, delivery_detail = ? WHERE id = ?",
                     (method, detail, case_id))
        _log(conn, case_id, actor, f"delivery recorded: {DELIVERY[method][0]} ({detail})")


METHODS = ("reply from the registered email address", "customer portal login",
           "code sent to the registered phone or email", "other check",
           "identity document seen (no copy kept, weakest option)")


def verify_identity(conn, case_id: int, method: str, actor: str) -> None:
    """Record how identity was checked. No document or number is stored."""
    method, actor = (method or "").strip(), actor.strip()
    if not method or not actor:
        raise ValueError("Method and name are required")
    with conn:
        cursor = conn.execute(
            "UPDATE cases SET identity = ? WHERE id = ? AND identity IS NULL", (method, case_id)
        )
        if cursor.rowcount == 0:
            raise ValueError("Case not found or already verified")
        _log(conn, case_id, actor, f"identity verified: {method}")


def link_customer(conn, case_id: int, customer_id: str, actor: str) -> None:
    """Tie a verified case to one record in the customer database."""
    actor = actor.strip()
    if not customer_id or not actor:
        raise ValueError("Customer record and name are required")
    with conn:
        cursor = conn.execute(
            "UPDATE cases SET customer_id = ? WHERE id = ? AND identity IS NOT NULL"
            " AND customer_id IS NULL",
            (customer_id, case_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("Identity not verified, or case already linked")
        _log(conn, case_id, actor, f"linked to customer {customer_id}")


def log_event(conn, case_id: int, actor: str, action: str) -> None:
    with conn:
        _log(conn, case_id, actor, action)


def confirm_case(conn, case_id: int, request_type: str, law: str, actor: str) -> None:
    """A person confirms what was filled in automatically."""
    actor = actor.strip()
    if not actor:
        raise ValueError("Name is required")
    if request_type not in ("access", "erasure", "rectification", "other"):
        raise ValueError("Choose a request type")
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None or not case["needs_review"]:
        raise ValueError("Nothing to confirm for this case")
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
        raise ValueError("Name and reason are required")
    case = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    if case is None:
        raise ValueError(f"No case with id {case_id}")
    if case["status"] in ("sent", "closed"):
        raise ValueError("The answer was already sent")
    if case["needs_review"]:
        raise ValueError("Confirm the type and law of this case first")
    if any(e["action"].startswith("deadline extended") for e in list_events(conn, case_id)):
        raise ValueError("This case was already extended")
    old_due = date.fromisoformat(case["due"])
    if today > old_due:
        raise ValueError("Too late: notice must be given before the due date")
    if new_due <= old_due:
        raise ValueError("The new date must be after the current due date")
    limit = latest_extension(date.fromisoformat(case["received"]), case["law"])
    if limit and new_due > limit:
        raise ValueError(f"Latest possible date is {limit}")
    with conn:
        conn.execute("UPDATE cases SET due = ? WHERE id = ?", (new_due.isoformat(), case_id))
        _log(conn, case_id, actor, f"deadline extended {old_due} -> {new_due}: {reason}")


if __name__ == "__main__":
    db = connect()
    add_case(db, "Test Person", date(2026, 11, 12), "nLPD")
    for case in list_cases(db):
        print(dict(case))
