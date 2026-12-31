# ArchAItect 🧱  
*Your AI co-architect for turning ideas into software blueprints.*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Build](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](compose/docker-compose.yml)
[![Models](https://img.shields.io/badge/Ollama-supported-success?logo=ollama&logoColor=white)](https://ollama.ai/library)
[![Docs](https://img.shields.io/badge/Docs-MkDocs%20Material-6C63FF?logo=readthedocs&logoColor=white)](mkdocs.yml)
[![Agentic AI](https://img.shields.io/badge/Mode-Agentic-brightgreen?logo=openai&logoColor=white)](#)

ArchAItect helps software architects and engineering teams move from **concept to structured design** faster than ever.  
Using a combination of local and agentic AI tools, ArchAItect generates key software architecture deliverables:
- System context and use-case diagrams  
- Component, sequence, and deployment charts  
- Architectural decision records (ADRs)  
- Traceable documentation for developers  

**Why ArchAItect?**
- Saves hours of manual diagramming and document prep  
- Integrates with Markdown, MkDocs, or other doc systems  
- Works locally via Docker with Ollama and Open-WebUI for privacy-safe AI workflows  
- **Portable by design:** no hardcoded hostnames — every URL, brand string, and
  integration target is environment-driven, so it drops into any host, domain,
  or corporate environment. See [`.env.example`](.env.example) and
  [`docs/INTEGRATION.md`](docs/INTEGRATION.md).

> “Think. Design. Generate. Deliver.” — ArchAItect

## Quick start

**Fastest — one container, no clone (≈60s):**

```bash
docker run -p 8000:8000 -v workbench_data:/app/data \
  ghcr.io/nimashafie/arch-ai-tect:latest          # http://localhost:8000
```

The image ships with `AW_SEED_DEMO=1`, so it boots with a sample project already
in place — you see the full brief → docs → diagrams → push flow immediately. No
AI key required (add one later to enable AI drafting; see below).

**From source:**

```bash
cp .env.example .env             # optional — sensible localhost defaults otherwise
pip install -r server/requirements.txt
make seed-demo                   # optional — create the sample project
uvicorn server.app:app --reload  # http://localhost:8000
```

**Full stack (Workbench + Ollama + OpenWebUI + docs + diagram servers):**

```bash
cd compose && docker compose up -d
```

### No LLM? It still works.

AI drafting is optional. Without an LLM configured you author the requirements
brief by hand (the UI loads a starter template) and everything downstream —
package docs, diagrams, and repo push — works the same. To turn on AI drafting,
point `LLM_API_BASE` at **any OpenAI-compatible endpoint** (OpenWebUI, Ollama,
OpenAI, OpenRouter, vLLM, LM Studio). See [`.env.example`](.env.example) for
copy-paste examples.

## Dropping it into your environment

Nothing is hardwired to a specific host. Point it at your infrastructure by
setting environment variables (full list in [`.env.example`](.env.example)):

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | `dev` or `prod`/`staging` (prod enforces a real secret) |
| `AW_SECRET` | signs sessions + encrypts stored tokens at rest |
| `WORKBENCH_BASE` / `DOCS_BASE` | public URLs (blank = relative/same-origin) |
| `CORS_ORIGINS` | origins allowed to call the API cross-origin |
| `LLM_API_BASE` / `LLM_MODEL` / `LLM_API_KEY` | any OpenAI-compatible LLM (OpenWebUI, Ollama, OpenAI, OpenRouter, …) |
| `PLANTUML_SERVER_BASE` | diagram rendering server |
| `DATABASE_URL` | defaults to local SQLite; point at Postgres etc. |
| `BRAND_NAME` / `BRAND_AUTHOR` | white-label the UI |

See **[docs/INTEGRATION.md](docs/INTEGRATION.md)** for a corporate-deployment
checklist (auth, secrets, networking, data).
