#!/usr/bin/env python3
"""Build the MkDocs documentation site the Workbench serves at /docs-site.

Cross-platform convenience (Windows / macOS / Linux, no Makefile required):
regenerates the Projects nav + per-project index pages, then runs
``mkdocs build`` so a fresh clone can produce the docs with one command:

    python scripts/build_docs.py

Run it from the repo root using the same interpreter the Workbench runs under
(so MkDocs and its plugins resolve from the same environment). After it
finishes, ``./site`` exists and the app's "View docs site" link works offline.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    # Make `server.*` importable regardless of the current working directory.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    # 1) Regenerate the Projects nav, index pages and docs site-config.
    from server.services.run_build_nav import main as build_nav_main

    build_nav_main()

    # 2) Build the static site into ./site (what the app mounts at /docs-site).
    #    --clean removes stale pages from deleted projects.
    print("Running mkdocs build...")
    result = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--clean"],
        cwd=str(ROOT),
    )
    if result.returncode != 0:
        print(
            "\nmkdocs build failed. Install the docs toolchain first:\n"
            "    python -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        return result.returncode

    print(f"\nDocs built into {ROOT / 'site'}. The app serves them at /docs-site.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
