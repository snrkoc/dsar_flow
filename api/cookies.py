"""The cookies of the web API: session, pending second step and CSRF token.

All are SameSite=Strict and, outside local development, Secure. The session cookie has no
expiry date of its own: the server ends the session after 30 minutes without use or 12 hours
(auth.py), and closing the browser forgets it.
"""
import secrets

from fastapi import Response

import auth

from api import deps
from api.settings import Settings


def _set(response: Response, settings: Settings, name: str, value: str, http_only: bool = True,
         max_age: int = None, path: str = "/") -> None:
    response.set_cookie(name, value, max_age=max_age, path=path, secure=settings.secure_cookies,
                        httponly=http_only, samesite="strict")


def set_session(response: Response, settings: Settings, token: str) -> None:
    """Signed in: the session cookie, and a fresh CSRF token (a new one per session)."""
    _set(response, settings, deps.SESSION_COOKIE, token)
    set_csrf(response, settings)


def clear_session(response: Response, settings: Settings) -> None:
    """Signed out: the browser forgets the session cookie."""
    response.delete_cookie(deps.SESSION_COOKIE, path="/", secure=settings.secure_cookies,
                           httponly=True, samesite="strict")


def set_pending(response: Response, settings: Settings, token: str) -> None:
    """Between the password and the 2FA step; only sent to the sign-in routes."""
    _set(response, settings, deps.PENDING_COOKIE, token, max_age=auth.PENDING_MINUTES * 60,
         path="/api/auth")


def clear_pending(response: Response, settings: Settings) -> None:
    """The second step is over."""
    response.delete_cookie(deps.PENDING_COOKIE, path="/api/auth",
                           secure=settings.secure_cookies, httponly=True, samesite="strict")


def set_csrf(response: Response, settings: Settings) -> str:
    """A new random CSRF token in a cookie the page can read and send back as a header."""
    token = secrets.token_urlsafe(32)
    _set(response, settings, deps.CSRF_COOKIE, token, http_only=False)
    return token
