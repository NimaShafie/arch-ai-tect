# server/core/templates.py
"""The one Jinja environment, with the branding and public URLs every page needs."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi.templating import Jinja2Templates

from server.core import config

templates = Jinja2Templates(directory=str(Path(__file__).parents[1] / "templates"))
templates.env.auto_reload = True

# Empty bases render as relative links.
templates.env.globals.update(
    BRAND_NAME=config.BRAND_NAME,
    BRAND_AUTHOR=config.BRAND_AUTHOR,
    BRAND_AUTHOR_URL=config.BRAND_AUTHOR_URL,
    # Dynamic so the copyright year never goes stale.
    CURRENT_YEAR=datetime.now(timezone.utc).year,
    WORKBENCH_BASE=config.WORKBENCH_BASE,
    # Effective base: explicit DOCS_BASE, else the app's own built site when
    # present, else blank so docs links are hidden instead of looping home.
    DOCS_BASE=config.DOCS_BASE_EFFECTIVE,
    OPENWEBUI_PUBLIC_URL=config.OPENWEBUI_PUBLIC_URL,
    # Diagram/render services, shown as nav pills when configured.
    PLANTUML_SERVER_BASE=config.PLANTUML_SERVER_BASE,
    KROKI_URL=config.KROKI_URL,
)
