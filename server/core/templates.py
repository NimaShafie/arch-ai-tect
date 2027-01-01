# server/core/templates.py
"""The one Jinja environment, with the branding and public URLs every page needs."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi.templating import Jinja2Templates

from server.core import config

templates = Jinja2Templates(directory=str(Path(__file__).parents[1] / "templates"))
templates.env.auto_reload = True

# Year the project's copyright begins (matches the LICENSE).
_START_YEAR = 2026
_current_year = datetime.now(timezone.utc).year
# Dynamic so the copyright never goes stale: a range once we're past the start
# year ("2026–2027"), otherwise just the single year.
_copyright_years = (
    str(_START_YEAR) if _current_year <= _START_YEAR
    else f"{_START_YEAR}–{_current_year}"
)

# Empty bases render as relative links.
templates.env.globals.update(
    BRAND_NAME=config.BRAND_NAME,
    BRAND_AUTHOR=config.BRAND_AUTHOR,
    BRAND_AUTHOR_URL=config.BRAND_AUTHOR_URL,
    COPYRIGHT_YEARS=_copyright_years,
    WORKBENCH_BASE=config.WORKBENCH_BASE,
    # Effective base: explicit DOCS_BASE, else the app's own built site when
    # present, else blank so docs links are hidden instead of looping home.
    DOCS_BASE=config.DOCS_BASE_EFFECTIVE,
    OPENWEBUI_PUBLIC_URL=config.OPENWEBUI_PUBLIC_URL,
    # Diagram/render services, shown as nav pills when configured.
    PLANTUML_SERVER_BASE=config.PLANTUML_SERVER_BASE,
    KROKI_URL=config.KROKI_URL,
)
