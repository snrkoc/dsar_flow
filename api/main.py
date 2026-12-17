"""The FastAPI application: routes, error format and security headers.

`app` is the instance uvicorn serves (`uvicorn api.main:app`); tests call create_app() with
their own database. The interactive API pages (/docs, /redoc) are off: they load scripts from
a foreign CDN. The schema stays at /api/openapi.json for generating the TypeScript types.
"""
from fastapi import FastAPI, Request

from api import deps, errors, settings as api_settings
from api.routes import session

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def create_app(settings: api_settings.Settings = None) -> FastAPI:
    """A new API application using `settings` (default: from the environment)."""
    app = FastAPI(title="Castrum DPO API", version="0.1.0", docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.state.settings = settings or api_settings.from_env()
    deps.init_db(app.state.settings.db_path)
    errors.install(app)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"  # personal data: never cached
        return response

    app.include_router(session.router)
    return app


app = create_app()
