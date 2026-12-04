"""Case register for data access requests, stored in SQLite (synthetic data only)."""
import sqlite3
from datetime import date, datetime

from deadlines import due_date, latest_extension

STATUSES = ("new", "in_review", "approved", "sent")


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


def add_case(conn, requester: str, received: date, law: str,
             request_type: str = "access", suggested: str = None,
             needs_review: bool = False, message: str = None) -> int:
    if not requester.strip():
        raise ValueError("Requester name is empty")
    due = due_date(received, law)
    with conn:  # commits on success
        cursor = conn.execute(
            "INSERT INTO cases (requester, received, law, due, request_type, needs_review,"
            " message) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (requester.strip(), received.isoformat(), law, due.isoformat(), request_type,
             int(needs_review), message),
        )
        note = f"case registered as {request_type}"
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
        "SELECT status, needs_review, identity FROM cases WHERE id = ?", (case_id,)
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
    with conn:  # status change and log entry are saved together
        cursor = conn.execute(
            "UPDATE cases SET status = ? WHERE id = ? AND status = ?", (status, case_id, old)
        )
        if cursor.rowcount == 0:
            raise ValueError("Case was changed by someone else, reload the page")
        _log(conn, case_id, actor, f"{old} -> {status}")


METHODS = ("reply from the registered email address", "customer portal login",
           "identity document seen (no copy kept)", "other check")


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
    if case["status"] == "sent":
        raise ValueError("This case is closed")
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
