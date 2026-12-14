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
`OPENWEBUI_API_URL` to enable AI-assisted drafting and `PLANTUML_SERVER_BASE`
to get rendered diagram images.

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
- [ ] **Authentication** — the app has built-in username/password auth with
      bcrypt hashing and login rate-limiting. For SSO, front it with your
      identity-aware proxy (the trusted-header pattern used by OpenWebUI works
      the same way here) or an OIDC gateway.
- [ ] **Database** — switch `DATABASE_URL` to a managed DB; back it up.
- [ ] **Egress** — the only outbound calls are to your configured LLM backend,
      PlantUML/Kroki, and `api.github.com` for repo pushes. Allow-list as needed.
- [ ] **LLM data residency** — point `OPENWEBUI_API_URL` at an in-house model
      host so no prompt data leaves your network.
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
| LLM backend | `OPENWEBUI_API_URL`, `DEFAULT_LLM_MODEL` |
| Git/GitHub export | Per-project repo + token in the UI, or `PIPELINE_EXPORT_REPO` / `PIPELINE_REPO_DIR` for a local clone |
| Diagram rendering | `PLANTUML_SERVER_BASE`, `PIPELINE_PLANTUML_BASE`, `KROKI_URL` |
| Docs publishing | MkDocs config reads the same env vars via `!ENV` |
| Branding | `BRAND_NAME`, `BRAND_AUTHOR`, `SITE_NAME` |

## 7. Known limitations when adopting

- GitHub is currently the only first-class push target (GitLab/Bitbucket would
  need a new service alongside `services/github_push.py`).
- The export pipeline assumes a git-based target repo.
- SQLite is the default; concurrent multi-instance deployments need a real DB.
- Built-in auth is simple by design — use an SSO proxy for enterprise identity.
