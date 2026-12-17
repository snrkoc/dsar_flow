"""Sign-in, two-step verification (2FA), sign-out, forgotten password and invitations.

The same steps as the Streamlit sign-in screens (auth_ui.py); every rule stays in auth.py and
storage.py. Between the password and the 2FA step the browser holds only a short-lived
pending token (auth.start_pending), never a session.
"""
import sqlite3

import segno
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

import access
import auth
import mailer
import storage
from i18n import N_

from api import cookies, deps

router = APIRouter(prefix="/api/auth", tags=["auth"])

Text = Field(default="", max_length=auth.MAX_PASSWORD)


class Credentials(BaseModel):
    """E-mail and password of the first step."""

    email: str = Field(max_length=320)
    password: str = Text


class Code(BaseModel):
    """A 6-digit authenticator code or a recovery code."""

    code: str = Field(max_length=40)


class Email(BaseModel):
    """The e-mail of an account."""

    email: str = Field(max_length=320)


class NewPassword(BaseModel):
    """A reset link's token and the new password."""

    token: str = Field(max_length=200)
    password: str = Text


class InvitationToken(BaseModel):
    """The token of an invitation link."""

    token: str = Field(max_length=200)


class Acceptance(BaseModel):
    """Accepting an invitation: name (new account) and password (new or existing)."""

    token: str = Field(max_length=200)
    name: str | None = Field(default=None, max_length=200)
    password: str = Text


class Step(BaseModel):
    """What the sign-in screen shows next: "code", "setup" or "done"."""

    next: str


class TotpSetup(BaseModel):
    """What the authenticator app needs: the secret, its URI and a QR picture (data URI)."""

    secret: str
    uri: str
    qr: str


class RecoveryCodes(BaseModel):
    """New recovery codes, shown once only."""

    recovery_codes: list[str]


class Status(BaseModel):
    """Whether any account exists (else: create the platform admin in a terminal) and
    whether this browser is signed in."""

    accounts_exist: bool
    signed_in: bool


class Invitation(BaseModel):
    """What the invitation screen shows before it is accepted."""

    email: str
    organisation: str | None
    inviter: str
    role: str | None
    existing_account: bool
    needs_password: bool


def _settings(request: Request):
    return request.app.state.settings


def _sign_in(request: Request, response: Response, conn, user_id: str) -> Step:
    cookies.set_session(response, _settings(request), auth.start_session(conn, user_id))
    cookies.clear_pending(response, _settings(request))
    return Step(next="done")


@router.get("/status", response_model=Status)
def status(request: Request, conn: sqlite3.Connection = Depends(deps.get_db)) -> Status:
    """For the first screen: no account yet, signed in, or the sign-in form."""
    user = auth.session_user(conn, request.cookies.get(deps.SESSION_COOKIE, ""))
    return Status(accounts_exist=auth.accounts_exist(conn), signed_in=user is not None)


@router.post("/sign-in", response_model=Step)
def sign_in(body: Credentials, request: Request, response: Response,
            conn: sqlite3.Connection = Depends(deps.get_db)) -> Step:
    """Password step. Wrong e-mail or password gives one message that does not tell which;
    five failures lock the account for 15 minutes (auth.py)."""
    user_id = auth.check_password_step(conn, body.email, body.password)
    user = auth.get_user(conn, user_id)
    if auth.needs_second_factor(conn, user):
        cookies.set_pending(response, _settings(request),
                            auth.start_pending(conn, user_id, "signin_code"))
        return Step(next="code")
    if auth.must_set_up_2fa(conn, user):
        cookies.set_pending(response, _settings(request),
                            auth.start_pending(conn, user_id, "signin_setup"))
        return Step(next="setup")
    return _sign_in(request, response, conn, user_id)


@router.post("/code", response_model=Step)
def second_factor(body: Code, request: Request, response: Response,
                  conn: sqlite3.Connection = Depends(deps.get_db)) -> Step:
    """2FA step: authenticator code or a recovery code. Wrong codes count towards the lock."""
    token = request.cookies.get(deps.PENDING_COOKIE, "")
    user = auth.pending_user(conn, token, "signin_code")
    if user is None:
        raise deps.ApiError(401, N_("Your sign-in has expired. Please sign in again."),
                            "sign_in_again")
    if not auth.check_second_factor(conn, user["id"], body.code):
        raise deps.ApiError(400, N_("The code is not correct."), "wrong_code")
    auth.end_pending(conn, token)
    return _sign_in(request, response, conn, user["id"])


def _setup_user(request: Request, conn):
    """Who is setting up 2FA: the person at the pending "setup" step, or a signed-in person
    who has no 2FA yet (turning it on again needs turning it off first, with the password)."""
    token = request.cookies.get(deps.PENDING_COOKIE, "")
    user = auth.pending_user(conn, token, "signin_setup")
    if user is not None:
        return user, token
    user = auth.session_user(conn, request.cookies.get(deps.SESSION_COOKIE, ""))
    if user is None:
        raise deps.ApiError(401, N_("Your sign-in has expired. Please sign in again."),
                            "sign_in_again")
    if user["totp_secret"]:
        raise deps.ApiError(409, N_("Two-step verification is already on."), "already_on")
    return user, None


@router.post("/2fa/begin", response_model=TotpSetup)
def begin_2fa(request: Request, conn: sqlite3.Connection = Depends(deps.get_db)) -> TotpSetup:
    """A new authenticator secret, kept aside until confirmed with a first code."""
    user, _token = _setup_user(request, conn)
    secret, uri = auth.begin_totp(conn, user["id"])
    return TotpSetup(secret=secret, uri=uri,
                     qr=segno.make(uri, error="m").svg_data_uri(scale=5))


@router.post("/2fa/confirm", response_model=RecoveryCodes)
def confirm_2fa(body: Code, request: Request, response: Response,
                conn: sqlite3.Connection = Depends(deps.get_db)) -> RecoveryCodes:
    """Turns 2FA on with the first code from the app; returns the recovery codes once. At
    the sign-in "setup" step this also signs the person in."""
    user, token = _setup_user(request, conn)
    codes = auth.confirm_totp(conn, user["id"], body.code)
    if token:
        auth.end_pending(conn, token)
        _sign_in(request, response, conn, user["id"])
    return RecoveryCodes(recovery_codes=codes)


@router.post("/sign-out", status_code=204)
def sign_out(request: Request, response: Response,
             conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Ends the session on the server and in the browser."""
    auth.end_session(conn, request.cookies.get(deps.SESSION_COOKIE, ""))
    auth.end_pending(conn, request.cookies.get(deps.PENDING_COOKIE, ""))
    cookies.clear_session(response, _settings(request))
    cookies.clear_pending(response, _settings(request))
    response.status_code = 204
    return response


@router.post("/forgot", status_code=202)
def forgot(body: Email, request: Request,
           conn: sqlite3.Connection = Depends(deps.get_db)) -> dict:
    """Sends a reset link if the account exists; the answer is the same either way."""
    token = auth.request_reset(conn, body.email)
    if token:
        mailer.reset_mail(body.email.strip().lower(), token, auth.RESET_MINUTES,
                          deps.request_language(request))
    return {"status": "sent_if_exists"}


@router.post("/reset", status_code=204)
def reset(body: NewPassword, conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Saves the new password of a valid reset link (password rules in auth.py)."""
    auth.reset_password(conn, body.token, body.password)
    return Response(status_code=204)


@router.post("/invitation", response_model=Invitation)
def invitation(body: InvitationToken,
               conn: sqlite3.Connection = Depends(deps.get_db)) -> Invitation:
    """What an invitation link offers (the token travels in the body, not in the URL)."""
    invite = auth.invitation(conn, body.token)
    if invite is None:
        raise deps.ApiError(404, N_("This invitation has expired or was already used. Ask the "
                                    "person who invited you for a new one."), "invitation_gone")
    org = storage.get_organisation(conn, invite["org_id"]) if invite["org_id"] else None
    existing = auth.find_by_email(conn, invite["email"])
    return Invitation(email=invite["email"], organisation=org["name"] if org else None,
                      inviter=auth.display_name(conn, invite["created_by"]),
                      role=invite["role"] if invite["role"] in access.ROLES else None,
                      existing_account=existing is not None,
                      needs_password=existing is None or existing["password_hash"] is None)


@router.post("/invitation/accept", status_code=204)
def accept_invitation(body: Acceptance,
                      conn: sqlite3.Connection = Depends(deps.get_db)) -> Response:
    """Joins the organisation; a new account sets its name and password. Then: sign in."""
    storage.accept_invitation(conn, body.token, body.name, body.password)
    return Response(status_code=204)
