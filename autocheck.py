"""Daily inbox check while the app is open."""
from datetime import datetime, time

import mailfetch
import storage

CHECK_TIME = time(10, 30)


def get_check_time(db) -> time:
    """The daily check time chosen in the app (HH:MM in meta), default 10:30."""
    try:
        return time.fromisoformat(storage.get_meta(db, "check_time") or "")
    except ValueError:
        return CHECK_TIME


def set_check_time(db, value: time) -> None:
    storage.set_meta(db, "check_time", value.strftime("%H:%M"))


def inbox_check_due(now: datetime, last_check_day, check_time: time = CHECK_TIME) -> bool:
    """True from the check time on, once per day. Opening the app later catches up."""
    return now.time() >= check_time and (last_check_day or "") != now.date().isoformat()


def run_inbox_check(db, now: datetime, process=mailfetch.collect_and_process) -> dict:
    """Process the inbox, remember the check, and report which cases are new."""
    before = {case["id"] for case in storage.list_cases(db)}
    error = None
    try:
        process(db)
    except Exception as problem:  # the day is still marked as checked: no retry every minute
        error = str(problem)
    storage.set_meta(db, "last_inbox_check", now.date().isoformat())
    storage.set_meta(db, "last_inbox_check_at", now.isoformat(timespec="minutes"))
    new = [dict(case) for case in storage.list_cases(db) if case["id"] not in before]
    return {"new_ids": [case["id"] for case in new],
            "lines": [f"Case {case['id']}: {case['requester']} ({case['request_type']}, "
                      f"due {case['due']})" for case in new],
            "error": error}
