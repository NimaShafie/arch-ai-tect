"""Tests for the demo-project seed (no LLM, idempotent)."""
import os

os.environ.setdefault("AW_DB_PATH", os.path.join("data", "test_smoke.sqlite"))
os.environ.setdefault("APP_ENV", "dev")

from sqlmodel import select

from server.db import get_session, init_db
from server.models import Project
from server.routers import brief
from server.services import seed


def _remove_demo():
    with get_session() as s:
        row = s.exec(select(Project).where(Project.slug == seed.DEMO_SLUG)).first()
        if row:
            s.delete(row)
            s.commit()


def test_seed_demo_is_idempotent_and_writes_artifacts(tmp_path, monkeypatch):
    init_db()
    monkeypatch.setattr(brief, "DOCS_ROOT", tmp_path)
    _remove_demo()
    try:
        # First call creates; second is a no-op; --force recreates.
        assert seed.seed_demo_project() is True
        assert seed.seed_demo_project() is False
        assert seed.seed_demo_project(force=True) is True

        brief_file = tmp_path / seed.DEMO_SLUG / "brief.json"
        assert brief_file.exists()
        assert seed.DEMO_BRIEF["domain"] in brief_file.read_text(encoding="utf-8")

        package = tmp_path / seed.DEMO_SLUG / "package"
        for name in ("spec.md", "srs.md", "reference-arch.md", "implementation-guide.md"):
            assert (package / name).exists()

        with get_session() as s:
            assert s.exec(select(Project).where(Project.slug == seed.DEMO_SLUG)).one()
    finally:
        _remove_demo()
