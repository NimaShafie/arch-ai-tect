# Integration & Deployment Guide

This guide covers taking ArchAItect Workbench and standing it up in **your own**
environment — a laptop, a VM, or a corporate platform. The application carries
no hardcoded hostnames, accounts, or repositories; everything that used to be
tied to a specific deployment is now environment-driven.

## 1. What you get

ArchAItect Workbench is a self-contained FastAPI application plus an optional
companion stack:

| Component | Required? | Role |
| --- | --- | --- |
| **Workbench API/UI** (`server/`) | ✅ | FastAPI app: projects, briefs, generation, GitHub push, auth |
| **SQLite/SQL database** | ✅ | Project + settings storage (SQLite by default) |
| **OpenWebUI + Ollama** | For AI features | Local/agentic LLM backend that drafts briefs & specs |
| **PlantUML / Kroki** | For diagram images | Render C4/sequence/deployment diagrams |
| **MkDocs (Material)** | For the docs site | Publishes generated architecture docs |
| **Cloudflare Tunnel** | Optional | One way to expose the stack publicly |

Only the Workbench API + a database are mandatory. Everything else degrades
gracefully when not configured (links are omitted, AI features return a clear
"not configured" error, etc.).

## 2. Minimum viable deployment

```bash
cp .env.example .env
# set AW_SECRET and APP_ENV=prod for anything internet-facing
pip install -r server/requirements.txt
uvicorn server.app:app --host 0.0.0.0 --port 8000
```

That gives you the full project/brief/diagram workflow. Add
`LLM_API_BASE` (any OpenAI-compatible endpoint) to enable AI-assisted drafting
and `PLANTUML_SERVER_BASE` to get rendered diagram images.

## 3. Configuration (all via environment)

See [`.env.example`](../.env.example) for the authoritative list. The ones that
matter for a real deployment:

- **`APP_ENV=prod`** — turns on production security defaults and makes the app
  refuse to boot with the built-in dev secret.
- **`AW_SECRET`** — a strong, unique value. It signs session cookies and derives
  the key used to **encrypt stored GitHub tokens at rest**. Rotating it
  invalidates existing encrypted tokens (users just re-enter them).
- **`WORKBENCH_BASE` / `DOCS_BASE`** — leave blank for same-origin relative
  links (works behind any hostname), or set absolute URLs when the API and docs
  live on different hosts.
- **`CORS_ORIGINS`** — empty by default (no cross-origin access). Add your docs
  or front-end origin only if it is served from a different origin.
- **`DATABASE_URL`** — SQLite out of the box; point at managed Postgres/MySQL
  for multi-instance or durable deployments.

## 4. Corporate-environment checklist

- [ ] **Secrets management** — inject `AW_SECRET` (and any tokens) from your
      vault / secret store, not from a committed file. `.env` is for local use.
- [ ] **TLS / ingress** — terminate HTTPS at your load balancer or reverse
      proxy. Keep `SESSION_COOKIE_SECURE=true` (the prod default).
- [ ] **Authentication** — built-in username/password auth with bcrypt hashing
      and login rate-limiting. For enterprise SSO, set `TRUSTED_AUTH_ENABLED=true`
      and front the app with an identity-aware proxy (oauth2-proxy, Cloudflare
      Access, Azure AD App Proxy). The proxy injects a verified email header
      (`TRUSTED_EMAIL_HEADER`) and the Workbench authenticates / auto-provisions
      that user. **Only enable this when the proxy is the sole ingress** —
      otherwise the header can be spoofed.
- [ ] **Database** — set `DATABASE_URL` to a managed Postgres/MySQL instance for
      multi-instance or durable deployments (e.g.
      `postgresql+psycopg://user:pass@host/archaitect`); back it up. SQLite is the
      zero-config default.
- [ ] **Egress** — the only outbound calls are to your configured LLM backend,
      PlantUML/Kroki, and your VCS host (`api.github.com`, `gitlab.com`, or
      `api.bitbucket.org`, or your self-hosted `GIT_HOST`). Allow-list as needed.
- [ ] **Health/readiness** — `GET /api/health` is a liveness probe;
      `GET /api/capabilities` reports which integrations are configured.
- [ ] **LLM data residency** — point `LLM_API_BASE` at an in-house model host
      so no prompt data leaves your network.
- [ ] **Container base** — images build from a patched `python:3.13-slim`;
      rebuild on your schedule. CI runs `pip-audit` on every change.

## 5. Networking topologies

- **Single host, same origin (simplest):** serve Workbench and docs from one
  reverse proxy, leave `WORKBENCH_BASE`/`DOCS_BASE` blank, no CORS needed.
- **Split hosts:** set absolute `WORKBENCH_BASE`/`DOCS_BASE` and add the docs
  origin to `CORS_ORIGINS`.
- **Public exposure:** use your existing ingress, or the optional
  `tunnel` compose profile (`compose/cloudflared/config.yml` is a template —
  fill in your tunnel id and hostnames).

## 6. What is intentionally pluggable

| Integration point | How to retarget |
| --- | --- |
| LLM backend | any OpenAI-compatible API via `LLM_API_BASE`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_CHAT_PATH` |
| VCS export | GitHub / GitLab / Bitbucket via `GIT_PROVIDER` + `GIT_HOST`, or per-project in the UI |
| Diagram rendering | `PLANTUML_SERVER_BASE`, `PIPELINE_PLANTUML_BASE`, `KROKI_URL` |
| Docs publishing | MkDocs config reads the same env vars via `!ENV` |
| Authentication | Built-in local accounts, or trusted-header SSO (`TRUSTED_AUTH_ENABLED`) |
| Database | `DATABASE_URL` (SQLite / Postgres / MySQL) |
| Branding | `BRAND_NAME`, `BRAND_AUTHOR`, `SITE_NAME` |

## 7. Known limitations when adopting

- The export pipeline targets hosted git providers (GitHub, GitLab, Bitbucket
  Cloud) over their REST APIs. Other providers (Gerrit, Azure DevOps) would need
  a new backend in `services/vcs_push.py`.
- The in-memory login rate-limiter is per-process; put a WAF / shared limiter in
  front for multi-worker hardened deployments.
- Non-SQLite databases are supported via `DATABASE_URL`, but schema changes on
  an established non-SQLite DB should be managed with a migration tool (Alembic);
  the built-in auto-migration is SQLite-only.
