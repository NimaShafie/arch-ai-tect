# server/core/config.py

import os
from pathlib import Path

# Load a repo-root .env (if present) so a bare `uvicorn server.app:app` run picks
# up the same configuration as docker-compose/direnv without manual exports.
# override=False means real environment variables (e.g. those compose injects)
# always win over the file, and a missing .env is simply a no-op.
try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
except ModuleNotFoundError:  # python-dotenv is a convenience, not a hard dep
    pass

# Deployment environment. Anything other than a dev value is treated as
# production for the purpose of security defaults.
APP_ENV = os.getenv("APP_ENV", "dev").strip().lower()
_IS_PROD = APP_ENV in ("prod", "production", "staging")

# Shared secret used for Workbench session / signing.
# The built-in default is insecure (publicly known) and must never be used in
# production — with it, an attacker can forge a session cookie for any user.
_DEFAULT_AW_SECRET = "dev-aw-secret-change-me"
AW_SECRET = os.getenv("AW_SECRET", _DEFAULT_AW_SECRET)
if _IS_PROD and AW_SECRET == _DEFAULT_AW_SECRET:
    raise RuntimeError(
        "AW_SECRET must be set to a strong, unique value when APP_ENV is "
        f"'{APP_ENV}'. The built-in development default is publicly known and "
        "would allow session forgery and decryption of stored secrets."
    )

# Name of the session cookie used by Workbench
SESSION_COOKIE = "aw_session"

# Mark the session cookie Secure (HTTPS-only). Workbench is served over HTTPS
# via the Cloudflare tunnel in production, so default to Secure there; allow an
# explicit override so local HTTP development still works.
SESSION_COOKIE_SECURE = os.getenv(
    "SESSION_COOKIE_SECURE", "true" if _IS_PROD else "false"
).strip().lower() in ("1", "true", "yes", "on")

def _clean_base(value: str) -> str:
    """Normalise a base URL: trim whitespace and a single trailing slash.

    An empty value is returned as "" so callers can treat it as "same-origin /
    use a relative link", which is what makes the app host-agnostic.
    """
    return (value or "").strip().rstrip("/")


def _first_env(*names: str, default: str = "") -> str:
    """First non-empty value among `names`, letting canonical vars supersede
    legacy aliases without breaking existing deployments."""
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip()
    return default


# ---------------------------------------------------------------------------
# Public URLs & branding (portability layer)
#
# Every value below is environment-driven so the Workbench can be dropped into
# any target (localhost, a corporate host, a different domain) WITHOUT editing
# source. Defaults are intentionally generic/relative — an empty base URL means
# "same origin", which produces relative links that work behind any hostname.
# ---------------------------------------------------------------------------

# Public base URL of the generated MkDocs documentation site.
# Empty (default) => relative links (same origin as whatever serves the docs).
DOCS_BASE = _clean_base(os.getenv("DOCS_BASE", ""))

# Public base URL of THIS Workbench instance (used in generated "source" links
# and by the docs site to call the API). Empty => same origin / relative.
WORKBENCH_BASE = _clean_base(os.getenv("WORKBENCH_BASE", ""))

# Path under THIS app where the Workbench serves its own copy of the built
# MkDocs site when no external DOCS_BASE is configured. This lets a
# single-process local run ("just start the API") link to real docs instead of
# looping back to itself. Cannot be "/docs" — that's FastAPI's Swagger UI.
LOCAL_DOCS_MOUNT = "/docs-site"

# Root of the built MkDocs output (`mkdocs build` => ./site). Detected once at
# import so the app and templates can tell whether a same-origin docs link is
# actually live, rather than rendering a link that 404s or loops home.
_SITE_DIR = Path(__file__).resolve().parents[2] / "site"
BUILT_DOCS_AVAILABLE = (_SITE_DIR / "index.html").is_file()

# Effective base every docs link should use. An explicit DOCS_BASE always wins
# (split-host / tunnel deployments). Otherwise fall back to the locally-served
# build when present; failing that stay blank so links are hidden rather than
# looping back into the Workbench home page.
DOCS_BASE_EFFECTIVE = DOCS_BASE or (LOCAL_DOCS_MOUNT if BUILT_DOCS_AVAILABLE else "")

# ---------------------------------------------------------------------------
# LLM backend (OpenAI-compatible chat-completions API)
#
# The Workbench talks to ANY OpenAI-compatible endpoint — OpenWebUI, Ollama,
# OpenAI, OpenRouter, vLLM, LM Studio, etc. One canonical variable set drives
# every AI feature so there is a single place to point it. Legacy names
# (AI_* / OPENWEBUI_API_URL / DEFAULT_LLM_MODEL) are still honoured so existing
# deployments keep working untouched.
# ---------------------------------------------------------------------------
LLM_API_BASE = _clean_base(_first_env("LLM_API_BASE", "AI_API_BASE", "OPENWEBUI_API_URL"))
LLM_API_KEY = _first_env("LLM_API_KEY", "AI_API_KEY", "OPENAI_API_KEY")
LLM_MODEL = _first_env("LLM_MODEL", "AI_MODEL", "DEFAULT_LLM_MODEL", default="qwen2.5")
# Path appended to LLM_API_BASE for chat completions. OpenWebUI & Ollama use
# "/api/chat/completions"; OpenAI / OpenRouter / vLLM use "/v1/chat/completions".
LLM_CHAT_PATH = "/" + _first_env("LLM_CHAT_PATH", default="/api/chat/completions").lstrip("/")

# Back-compat aliases still referenced by older code and templates.
OPENWEBUI_API_URL = LLM_API_BASE
DEFAULT_LLM_MODEL = LLM_MODEL

# Public chat-UI URL shown as a nav link (display only). Falls back to the API
# base when the backend is itself browsable (e.g. OpenWebUI).
OPENWEBUI_PUBLIC_URL = _clean_base(os.getenv("OPENWEBUI_PUBLIC_URL", "")) or LLM_API_BASE

# Public PlantUML server used to render diagram links in the docs AND shown as a
# nav link. Empty => diagram image links are omitted and the nav pill is hidden,
# rather than pointing at a dead host.
PLANTUML_SERVER_BASE = _clean_base(os.getenv("PLANTUML_SERVER_BASE", ""))

# Public (browser-reachable) Kroki URL shown as a nav link. This is the host
# where you can open Kroki directly; empty => the nav pill is hidden. Note this
# is distinct from KROKI_SERVER_URL (consumed by mkdocs.yml), which is the URL
# baked into rendered diagram <img> tags — see mkdocs.yml and .env.example.
KROKI_URL = _clean_base(os.getenv("KROKI_URL", ""))

# Branding shown in the UI chrome. Fully optional.
BRAND_NAME = os.getenv("BRAND_NAME", "ArchAiTect Workbench").strip()
BRAND_AUTHOR = os.getenv("BRAND_AUTHOR", "Nima Shafie").strip()
BRAND_AUTHOR_URL = _clean_base(os.getenv("BRAND_AUTHOR_URL", "https://github.com/NimaShafie"))

# Comma-separated list of origins allowed to call the API cross-origin (CORS).
# Default is empty (no cross-origin access) — the most secure default. Set this
# to your docs host, e.g. "https://docs.example.com", when the docs site and the
# Workbench are served from different origins. "*" is accepted for open demos.
def _parse_origins(raw: str) -> list[str]:
    return [o.strip().rstrip("/") for o in (raw or "").split(",") if o.strip()]


CORS_ORIGINS = _parse_origins(os.getenv("CORS_ORIGINS", ""))

# Database URL
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./workbench.db")


# ---------------------------------------------------------------------------
# Version-control push target (portability)
#
# The Workbench can push generated docs to GitHub, GitLab, or Bitbucket. The
# provider and host used when a project has not been configured individually
# come from here. Per-project settings (chosen in the UI) always win.
# ---------------------------------------------------------------------------
_VALID_VCS_PROVIDERS = ("github", "gitlab", "bitbucket")


def _normalise_provider(raw: str) -> str:
    p = (raw or "").strip().lower()
    return p if p in _VALID_VCS_PROVIDERS else "github"


# Default provider for new projects. One of: github | gitlab | bitbucket.
GIT_PROVIDER = _normalise_provider(os.getenv("GIT_PROVIDER", "github"))

# Default API host for self-hosted instances (e.g. a corporate GitLab). Empty
# => each provider's public SaaS host (github.com / gitlab.com / bitbucket.org).
GIT_HOST = _clean_base(os.getenv("GIT_HOST", ""))


# ---------------------------------------------------------------------------
# Trusted-header SSO (identity-aware proxy integration)
#
# When enabled, the Workbench trusts an authenticated-user header injected by a
# reverse proxy / identity-aware gateway in front of it (oauth2-proxy, Cloudflare
# Access, Azure AD App Proxy, etc.). This is how you wire enterprise SSO without
# the app itself speaking OIDC/SAML. ONLY enable this when such a proxy is the
# sole ingress path — otherwise a client could spoof the header.
# ---------------------------------------------------------------------------
def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, "true" if default else "false").strip().lower() in (
        "1", "true", "yes", "on",
    )


TRUSTED_AUTH_ENABLED = _env_bool("TRUSTED_AUTH_ENABLED", False)

# Header carrying the authenticated user's email. oauth2-proxy default is
# "X-Auth-Request-Email"; Cloudflare Access uses
# "Cf-Access-Authenticated-User-Email".
TRUSTED_EMAIL_HEADER = os.getenv("TRUSTED_EMAIL_HEADER", "X-Auth-Request-Email").strip()

# Optional header carrying a display name.
TRUSTED_NAME_HEADER = os.getenv("TRUSTED_NAME_HEADER", "X-Auth-Request-User").strip()

# Auto-create a local user record the first time a trusted identity appears.
TRUSTED_AUTO_PROVISION = _env_bool("TRUSTED_AUTO_PROVISION", True)
