# Contributing to ArchAItect Workbench

Thanks for your interest! This project is designed to be easy to run, hack on,
and drop into any environment. Small, focused pull requests are very welcome.

## Getting set up

You need Python 3.13+. The fastest path:

```bash
git clone https://github.com/NimaShafie/arch-ai-tect.git
cd arch-ai-tect
pip install -r server/requirements.txt
make seed-demo                    # optional sample project
uvicorn server.app:app --reload   # http://localhost:8000
```

Or open the repo in **GitHub Codespaces** / a VS Code Dev Container — the
`.devcontainer` config installs dependencies and forwards port 8000 for you.

No LLM is required to develop: author briefs by hand (the UI loads a starter
template). To exercise the AI path, point `LLM_API_BASE` at any OpenAI-compatible
endpoint (see [`.env.example`](.env.example)).

## Running the tests

```bash
pip install pytest
PYTHONPATH=. pytest -q
```

CI runs the same suite plus `pip-audit` on every pull request. Please make sure
tests pass locally before opening a PR, and add tests for new behavior — the
suite mocks all external calls (provider APIs, the LLM), so tests stay fast and
offline.

## Project layout

| Path | What lives there |
| --- | --- |
| `server/` | FastAPI app — `routers/` (HTTP), `services/` (logic), `core/` (config, templates, auth) |
| `server/core/config.py` | **All** environment configuration. New settings go here, env-driven, with a safe default |
| `prompts/` | LLM prompt templates |
| `docs/` | MkDocs site (the published documentation hub) |
| `compose/` | Docker Compose stack (docs, Ollama, OpenWebUI, diagram servers) |
| `tests/` | Pytest suite |

## Conventions

- **Everything configurable is environment-driven** with a sensible default, so
  the app stays portable. Don't hardcode hostnames, repos, brand strings, or
  model names — add a variable to `server/core/config.py` instead.
- Match the style of the surrounding code; keep functions small and readable.
- Keep commits focused and write a clear message explaining the *why*.
- Update `.env.example` and the docs when you add or rename a setting.

## Reporting issues

Use the issue templates under **New issue**. For security-sensitive reports,
please avoid filing a public issue with exploit details — note the concern
privately to the maintainer first.

## License

By contributing, you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
