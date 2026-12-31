#!/usr/bin/env python3
"""Create a sample project so a fresh Workbench shows the workflow immediately.

Usage:
    python -m scripts.seed_demo            # create if missing
    python -m scripts.seed_demo --force    # recreate even if it exists

No LLM required. Also runs automatically at startup when AW_SEED_DEMO=1.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.db import init_db
from server.services.seed import DEMO_SLUG, seed_demo_project


def main() -> None:
    init_db()
    created = seed_demo_project(force="--force" in sys.argv)
    if created:
        print(f"Seeded demo project '{DEMO_SLUG}'. Open the Workbench to explore it.")
    else:
        print(f"Demo project '{DEMO_SLUG}' already exists (use --force to recreate).")


if __name__ == "__main__":
    main()
