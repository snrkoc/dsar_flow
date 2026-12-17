"""One error format for every API answer: {"error": {"code": ..., "message": ...}}.

Messages raised by the core are marked N_() or built with i18n.fmt, so they are translated
here into the language of the request, as the screens do with ui_lang.err.
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

import access
import auth
import i18n
from i18n import N_

from api import deps

CODES = {400: "bad_request", 401: "not_signed_in", 403: "forbidden", 404: "not_found",
         405: "method_not_allowed", 409: "conflict", 422: "invalid_input", 500: "server_error"}


def message_of(error, lang: str) -> str:
    """The message of an error raised by a core module, in the language `lang`."""
    message = error.args[0] if getattr(error, "args", None) and isinstance(
        error.args[0], str) else str(error)
    return i18n.gettext(message, lang)


def error_body(status: int, message: str, code: str = None) -> dict:
    """The JSON body of an error answer."""
    return {"error": {"code": code or CODES.get(status, "error"), "message": message}}


def install(app: FastAPI) -> None:
    """Register the handlers that turn errors into the common format."""

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        lang = deps.request_language(request)
        detail = exc.detail if isinstance(exc.detail, str) else CODES.get(exc.status_code, "")
        return JSONResponse(error_body(exc.status_code, i18n.gettext(detail, lang)),
                            status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(deps.ApiError)
    async def api_error(request: Request, exc: deps.ApiError):
        lang = deps.request_language(request)
        return JSONResponse(error_body(exc.status, i18n.gettext(exc.message, lang), exc.code),
                            status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        lang = deps.request_language(request)
        body = error_body(422, i18n.gettext(N_("Some fields are missing or not valid"), lang))
        body["error"]["fields"] = [".".join(str(part) for part in item.get("loc", ()))
                                   for item in exc.errors()]
        return JSONResponse(body, status_code=422)

    @app.exception_handler(access.AccessDenied)
    async def denied(request: Request, exc: access.AccessDenied):
        return JSONResponse(error_body(403, message_of(exc, deps.request_language(request))),
                            status_code=403)

    @app.exception_handler(auth.AuthError)
    async def auth_failed(request: Request, exc: auth.AuthError):
        return JSONResponse(error_body(400, message_of(exc, deps.request_language(request)),
                                       "auth_error"), status_code=400)

    @app.exception_handler(ValueError)
    async def rejected(request: Request, exc: ValueError):
        # The core raises ValueError for input it refuses (as the screens show "Not saved: ...").
        return JSONResponse(error_body(400, message_of(exc, deps.request_language(request))),
                            status_code=400)
