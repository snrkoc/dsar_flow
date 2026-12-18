"""Who is signed in, and what they may open: the data the React shell needs on every page."""
import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

import access
import auth
import menu
import storage

from api import deps

router = APIRouter(prefix="/api", tags=["session"])


class Organisation(BaseModel):
    """An organisation the user may open, with their role there."""

    id: str
    name: str
    role: str
    via_support: bool


class Me(BaseModel):
    """The signed-in user (no password, 2FA secret or other secrets)."""

    id: str
    name: str
    email: str | None
    language: str
    platform_admin: bool
    castrum_dpo: bool
    has_2fa: bool
    must_set_up_2fa: bool
    recovery_codes_left: int
    organisations: list[Organisation]


class OrgAccess(BaseModel):
    """The user's role in one organisation and the pages they may open there."""

    org_id: str
    role: str
    pages: list[str]
    menu: dict[str, list[str]]
    may_ask_dpo: bool


@router.get("/health")
def health() -> dict:
    """The API is up (no database or version details)."""
    return {"status": "ok"}


@router.get("/me", response_model=Me)
def me(user=Depends(deps.signed_in_user), conn: sqlite3.Connection = Depends(deps.get_db)) -> Me:
    """The signed-in user and the organisations they may open, by name. Works before 2FA is
    set up, so the app can show the set-up screen (must_set_up_2fa)."""
    must_set_up = auth.must_set_up_2fa(conn, user)
    organisations = [
        Organisation(id=org["id"], name=org["name"],
                     role=access.role(conn, org["id"], user["id"]) or "",
                     via_support=access.via_support(conn, org["id"], user["id"]))
        for org in storage.list_organisations(conn, user["id"])]
    return Me(id=user["id"], name=user["name"], email=user["email"],
              language=user["language"] or "en", platform_admin=bool(user["platform_admin"]),
              castrum_dpo=bool(user["castrum_dpo"]), has_2fa=bool(user["totp_secret"]),
              must_set_up_2fa=must_set_up,
              recovery_codes_left=auth.recovery_codes_left(conn, user["id"]),
              organisations=[] if must_set_up else organisations)


class Language(BaseModel):
    """A language of the app: "en" or "fr"."""

    language: str


@router.put("/me/language", response_model=Language)
def set_language(body: Language, user=Depends(deps.signed_in_user),
                 conn: sqlite3.Connection = Depends(deps.get_db)) -> Language:
    """Saves the language of the screens and of the e-mails sent to the user."""
    auth.set_language(conn, user["id"], body.language)
    return Language(language=body.language)


@router.get("/orgs/{org_id}/access", response_model=OrgAccess)
def org_access(org_id: str, role: str = Depends(deps.org_access(None)),
               user=Depends(deps.current_user),
               conn: sqlite3.Connection = Depends(deps.get_db)) -> OrgAccess:
    """Role and allowed pages in the organisation; the menu sections hold only those pages.
    may_ask_dpo: the "Ask your DPO" button (not for Viewers, Reporters or the DPO team)."""
    allowed = access.PAGES[role]
    pages = sorted(allowed)
    sections = {section.key: list(section.pages) for section in menu.sections_for(allowed)}
    may_ask = role not in ("reporter", "viewer") and not storage.is_dpo_staff(conn, user["id"])
    return OrgAccess(org_id=org_id, role=role, pages=pages, menu=sections, may_ask_dpo=may_ask)
