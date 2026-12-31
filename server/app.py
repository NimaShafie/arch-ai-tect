# server/app.py

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from server.core.templates import templates
from server.db import init_db
from server.core import config
from server.routers import (
    api,
    auth,
    brief,
    brief_ai,
    generate,
    ui,
    pipeline,
)


def create_app() -> FastAPI:
    """
    Main FastAPI application factory for ArchAiTect Workbench.
    """
    app = FastAPI(title=config.BRAND_NAME)

    # Allow a configured docs/front-end origin to call Workbench APIs
    # (e.g. /api/projects) via fetch(). Driven by the CORS_ORIGINS env var so
    # the app is portable; defaults to no cross-origin access (most secure).
    if config.CORS_ORIGINS:
        allow_all = config.CORS_ORIGINS == ["*"]
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.CORS_ORIGINS,
            # Credentials cannot be combined with a wildcard origin per the CORS
            # spec, so only enable them for an explicit allow-list.
            allow_credentials=not allow_all,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type"],
        )

    # Initialize DB (safe to call once at startup)
    init_db()

    # Optional: seed a sample project on first boot so a fresh instance isn't
    # empty. Opt-in via AW_SEED_DEMO=1; never fails startup if seeding can't run.
    if os.getenv("AW_SEED_DEMO", "").strip().lower() in ("1", "true", "yes", "on"):
        try:
            from server.services.seed import seed_demo_project

            if seed_demo_project():
                print("[app] Seeded demo project (AW_SEED_DEMO).")
        except Exception as exc:  # pragma: no cover - best-effort convenience
            print(f"[app] Demo seed skipped: {exc}")

    app.templates = templates

    # Static files (CSS, JS, images)
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # NEW: serve /assets/* from server/static so /assets/favicon.svg works
    app.mount("/assets", StaticFiles(directory="server/static"), name="assets")

    # Serve the Workbench's own built MkDocs site (mkdocs build => ./site) so a
    # single-process local run has somewhere real for the "View docs site" and
    # per-project doc links to go, instead of looping back to the UI. Only when
    # the site has actually been built and no external DOCS_BASE overrides it.
    # Can't use "/docs" — that's FastAPI's Swagger UI.
    if config.BUILT_DOCS_AVAILABLE and not config.DOCS_BASE:
        site_dir = Path(__file__).resolve().parents[1] / "site"
        app.mount(
            config.LOCAL_DOCS_MOUNT,
            StaticFiles(directory=str(site_dir), html=True),
            name="docs-site",
        )

    # Routers (keep existing behavior)
    app.include_router(api.router)
    app.include_router(auth.router)
    app.include_router(brief.router)
    app.include_router(brief_ai.router)
    app.include_router(generate.router)
    app.include_router(ui.router)
    app.include_router(pipeline.router)

    # Root redirect to UI
    @app.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse(url="/ui")

    return app


# Uvicorn entrypoint
app = create_app()

@app.get("/favicon.ico", include_in_schema=False)
async def favicon_ico():
    # Serve the SVG as the favicon; most browsers are fine with this
    return FileResponse("server/static/favicon.svg", media_type="image/svg+xml")
