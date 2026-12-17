"""The FastAPI application: routes, error format and security headers.

`app` is the instance uvicorn serves (`uvicorn api.main:app`); tests call create_app() with
their own database. The interactive API pages (/docs, /redoc) are off: they load scripts from
a foreign CDN. The schema stays at /api/openapi.json for generating the TypeScript types.
"""
import secrets
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import i18n
from i18n import N_

from api import cookies, deps, errors, settings as api_settings
from api.routes import auth as auth_routes, session

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def csrf_problem(request: Request):
    """None when the request may go on; else the reason to refuse it. Every change (POST, PUT,
    PATCH, DELETE) must come from our own page: same origin, and the CSRF header equal to
    the CSRF cookie (a foreign site can send the cookie but cannot read it)."""
    if request.method not in UNSAFE_METHODS or not request.url.path.startswith("/api/"):
        return None
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return N_("Request refused: it does not come from this site")
    cookie = request.cookies.get(deps.CSRF_COOKIE, "")
    header = request.headers.get(deps.CSRF_HEADER, "")
    if not cookie or not secrets.compare_digest(cookie.encode(), header.encode()):
        return N_("Request refused: please reload the page and try again")
    return None


def create_app(settings: api_settings.Settings = None) -> FastAPI:
    """A new API application using `settings` (default: from the environment)."""
    app = FastAPI(title="Castrum DPO API", version="0.1.0", docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.state.settings = settings or api_settings.from_env()
    deps.init_db(app.state.settings.db_path)
    errors.install(app)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        refused = csrf_problem(request)
        if refused:
            lang = deps.request_language(request)
            return JSONResponse(errors.error_body(403, i18n.gettext(refused, lang), "csrf"),
                                status_code=403, headers=SECURITY_HEADERS)
        response = await call_next(request)
        if deps.CSRF_COOKIE not in request.cookies and deps.CSRF_COOKIE not in str(
                response.headers.get("set-cookie", "")):
            cookies.set_csrf(response, app.state.settings)  # first visit: hand out a token
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"  # personal data: never cached
        return response

    app.include_router(session.router)
    app.include_router(auth_routes.router)
    return app


app = create_app()
