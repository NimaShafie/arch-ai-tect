# server/core/templates.py
"""The one Jinja environment, with the branding and public URLs every page needs."""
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
    WORKBENCH_BASE=config.WORKBENCH_BASE,
    DOCS_BASE=config.DOCS_BASE,
    OPENWEBUI_PUBLIC_URL=config.OPENWEBUI_PUBLIC_URL,
)
