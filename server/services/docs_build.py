# server/services/docs_build.py
"""Best-effort background refresh of the generated docs after project changes.

Keeps the app-served ``/docs-site`` (and, in the compose deployment, the docs
container) in sync with project create/delete without blocking the request.

Design notes:
- Runs on a daemon thread so the API responds immediately.
- Rebuilds are serialized and *coalesced*: rapid create/delete bursts collapse
  into at most one extra rebuild, and the final docs state is always built.
- Every failure is swallowed (missing mkdocs, no docker, etc.) — the docs just
  stay as they were; callers never break.
"""
from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

from server.core import config

_REPO_ROOT = Path(__file__).resolve().parents[2]
_lock = threading.Lock()
_pending = threading.Event()


def _run_once() -> None:
    # 1) Regenerate the Projects nav, per-project index pages and site-config.
    from server.services.run_build_nav import main as build_nav_main

    build_nav_main()

    # 2) Rebuild the static site the app serves at /docs-site — only when the
    #    app itself serves the docs (no external DOCS_BASE). If mkdocs isn't
    #    installed this raises and is caught by the worker (refresh is skipped).
    if not config.DOCS_BASE:
        subprocess.run(
            [sys.executable, "-m", "mkdocs", "build", "--clean"],
            cwd=str(_REPO_ROOT),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        # Docs are served by the compose 'docs' container (mkdocs serve with
        # live reload). It picks up the regenerated markdown on its own; a
        # restart is a harmless best-effort nudge for non-watching setups.
        try:
            subprocess.run(
                ["docker", "compose", "-f", "compose/docker-compose.yml", "restart", "docs"],
                cwd=str(_REPO_ROOT),
                check=True,
                timeout=60,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass


def _worker() -> None:
    # Only one worker rebuilds at a time; others return and rely on _pending.
    if not _lock.acquire(blocking=False):
        return
    try:
        while _pending.is_set():
            _pending.clear()
            try:
                _run_once()
            except Exception as exc:  # pragma: no cover - best-effort refresh
                print(f"[docs_build] docs refresh skipped: {exc}")
    finally:
        _lock.release()


def schedule_refresh() -> None:
    """Queue a background docs refresh. Returns immediately and never raises."""
    _pending.set()
    threading.Thread(target=_worker, name="docs-refresh", daemon=True).start()
