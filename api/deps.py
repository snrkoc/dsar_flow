"""Request dependencies: database connection, signed-in user, language and role checks.

Every route that touches an organisation's data asks for `org_access(need)`, so the role is
checked in the backend for reads as well as for writes (storage.py checks writes again).
"""
import sqlite3
from typing import Iterator

from fastapi import Depends, HTTPException, Request

import access
import auth
import i18n
import storage
from i18n import N_

SESSION_COOKIE = "castrum_session"  # httpOnly; the token is stored only as SHA-256
PENDING_COOKIE = "castrum_pending"  # httpOnly; between the password and the 2FA step
CSRF_COOKIE = "castrum_csrf"  # readable by the page, sent back in the CSRF_HEADER
CSRF_HEADER = "X-CSRF-Token"


class ApiError(Exception):
    """An answer with a status, a message (an English msgid, translated when sent) and a
    machine-readable code for the React app."""

    def __init__(self, status: int, message: str, code: str):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


def init_db(db_path: str) -> None:
    """Create or upgrade the tables once at start-up and switch both files to WAL mode
    (kept in the files), so readers do not wait for a writer."""
    conn = storage.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA audit.journal_mode=WAL")
    conn.close()


def connect(db_path: str) -> sqlite3.Connection:
    """A new connection for one request. FastAPI may run the route in another worker thread
    than the dependency, so the thread check is off; each connection serves one request only."""
    return storage.connect(db_path, check_same_thread=False)


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """The database connection of this request, closed when the answer is sent."""
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def request_language(request: Request) -> str:
    """Language of the answer: the signed-in user's saved language, else the browser's."""
    user = getattr(request.state, "user", None)
    if user is not None and user["language"]:
        return i18n.normalise(user["language"])
    header = request.headers.get("accept-language", "")
    return i18n.from_browser(header.split(",")[0].split(";")[0])


def signed_in_user(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    """The signed-in user (a users row), or 401. Refreshes the session's idle timer.
    Only for the few routes that must work before 2FA is set up (me, 2FA set-up, sign-out)."""
    user = auth.session_user(conn, request.cookies.get(SESSION_COOKIE, ""))
    if user is None:
        raise HTTPException(401, N_("Please sign in"))
    request.state.user = user
    return user


def current_user(user=Depends(signed_in_user), conn: sqlite3.Connection = Depends(get_db)):
    """The signed-in user, or 401; 403 "setup_2fa_required" while the account must still set
    up two-step verification (e.g. the organisation now requires it)."""
    if auth.must_set_up_2fa(conn, user):
        raise ApiError(403, N_("Set up two-step verification first"), "setup_2fa_required")
    return user


def org_access(need: str | None = "read"):
    """A dependency that allows the request only if the signed-in user's role in the
    organisation of the path (`org_id`) covers `need` (see access.NEEDS); 403 otherwise.
    need=None: any role (Reporters included). Organisations the user cannot open answer 404,
    so their ids are not confirmed. Returns the role."""
    if need is not None and need not in access.NEEDS:
        raise ValueError(f"unknown need {need!r}")

    def check(org_id: str, user=Depends(current_user),
              conn: sqlite3.Connection = Depends(get_db)) -> str:
        current = access.role(conn, org_id, user["id"])
        if current is None:
            raise HTTPException(404, N_("No such organisation"))
        if need is not None and current not in access.NEEDS[need]:
            access.check(conn, org_id, user["id"], need)  # raises with the usual message
            raise HTTPException(403, N_("Your role does not allow this"))
        return current

    return check
