"""The FastAPI application: routes, error format and security headers.

`app` is the instance uvicorn serves (`uvicorn api.main:app`); tests call create_app() with
their own database. The interactive API pages (/docs, /redoc) are off: they load scripts from
a foreign CDN. The schema stays at /api/openapi.json for generating the TypeScript types.
"""
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import FileResponse, JSONResponse

import i18n
from i18n import N_

from api import cookies, deps, errors, settings as api_settings
from api.routes import auth as auth_routes, dpia, overview, processors, ropa, session

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"  # `npm run build` output

# Only our own files: no foreign scripts, fonts, images or connections (data stays in CH).
# Inline styles are allowed because the component library sets style attributes.
CONTENT_SECURITY_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self' "
                           "'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                           "connect-src 'self'; object-src 'none'; base-uri 'self'; "
                           "form-action 'self'; frame-ancestors 'none'")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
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


def serve_web(app: FastAPI, dist: Path) -> None:
    """Serve the built React app from `dist`: its files as they are, and index.html for
    every other path that is not /api (the React router decides the page)."""
    dist = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web_file(path: str):
        if path == "api" or path.startswith("api/"):
            raise StarletteHTTPException(404)
        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist):
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") \
                else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache})
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})


def create_app(settings: api_settings.Settings = None, web_dist: Path = None) -> FastAPI:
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
    app.include_router(overview.router)
    app.include_router(ropa.router)
    app.include_router(processors.router)
    app.include_router(dpia.router)
    dist = web_dist or WEB_DIST
    if (dist / "index.html").is_file():  # after `npm run build`; tests pass their own folder
        serve_web(app, dist)
    return app


app = create_app()
