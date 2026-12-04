"""Open cases automatically from text files dropped into inbox/ (synthetic data only).

File format:
    From: Anna Example
    Date: 2026-12-03

    message text...
"""
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import ai
import storage

INBOX = Path(__file__).parent / "inbox"


def parse(content: str):
    header, _, body = content.replace("\r\n", "\n").partition("\n\n")
    fields = {}
    for line in header.splitlines():
        key, _, value = line.partition(":")
        fields[key.strip().lower()] = value.strip()
    if not fields.get("from") or not body.strip():
        raise ValueError("'From:' line or message text is missing")
    received = date.fromisoformat(fields.get("date", ""))
    if received > date.today():
        raise ValueError("Date is in the future")
    return fields["from"], received, body.strip()


def process_inbox(db, inbox: Path = INBOX, classify=ai.classify) -> list:
    """Create one case per file. Returns a line of text for each file."""
    done, failed = inbox / "processed", inbox / "failed"
    done.mkdir(parents=True, exist_ok=True)
    failed.mkdir(exist_ok=True)
    report = []
    for path in sorted(inbox.glob("*.txt")):
        try:
            requester, received, body = parse(path.read_text(encoding="utf-8"))
        except ValueError as error:
            path.replace(failed / f"{time.time_ns()}-{path.name}")
            report.append(f"{path.name}: NOT registered ({error})")
            continue
        try:
            label = classify(body)
        except Exception:  # model unavailable: the case must still be opened
            label = "unclear"
        # Every message gets a case, even 'other': the model can miss real requests.
        # 'both' gives the earlier due date until a person confirms the law.
        case_id = storage.add_case(db, requester, received, "both",
                                   request_type=label, suggested=label, needs_review=True,
                                   message=body)
        path.replace(done / f"case{case_id}-{time.time_ns()}-{path.name}")
        report.append(f"{path.name}: case {case_id} opened, suggested type {label}")
    return report


def find_processed_message(case_id: int, requester: str, received: str,
                           inbox: Path = INBOX):
    """Text for cases opened before messages were stored in the database.

    Sender and date must match too: case numbers restart if the database is deleted.
    """
    for path in sorted((inbox / "processed").glob(f"case{case_id}-*.txt"), reverse=True):
        try:
            sender, day, body = parse(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if sender == requester and day.isoformat() == received:
            return body
    return None


def create_demo_messages(inbox: Path = INBOX) -> None:
    inbox.mkdir(exist_ok=True)
    today = date.today()
    samples = [
        ("anna.txt", "Anna Example", today,
         "Please send me all the personal data you hold about me."),
        ("marc.txt", "Marc Exemple", today - timedelta(days=5),
         "Merci de supprimer toutes mes données personnelles."),
        ("lea.txt", "Lea Sample", today - timedelta(days=1),
         "What are your opening hours?"),
    ]
    for name, sender, day, text in samples:
        (inbox / name).write_text(f"From: {sender}\nDate: {day}\n\n{text}\n", encoding="utf-8")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        create_demo_messages()
        print("Demo messages written to inbox/")
    db = storage.connect()
    try:
        while True:
            for line in process_inbox(db):
                print(line)
            if "--watch" not in sys.argv:
                break
            time.sleep(10)
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        db.close()
