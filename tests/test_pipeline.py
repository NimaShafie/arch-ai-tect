"""Tests for the project -> repository push endpoint. The provider API is mocked."""
import os
import uuid

os.environ.setdefault("AW_DB_PATH", os.path.join("data", "test_smoke.sqlite"))
os.environ.setdefault("APP_ENV", "dev")

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from server.app import app
from server.core.secrets import decrypt_secret
from server.db import get_session, init_db
from server.models import Project, Setting, User
from server.routers import pipeline
from server.services.vcs_push import VcsPushError, resolve_repo

TOKEN = "ghp_test_secret_value"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A public project with generated docs; returns (client, slug, pushes)."""
    os.makedirs("data", exist_ok=True)
    init_db()
    slug = f"p-{uuid.uuid4().hex[:8]}"
    with get_session() as s:
        s.add(Project(slug=slug, name=slug, nav_title=slug))
        s.commit()

    root = tmp_path / slug
    (root / "diagrams").mkdir(parents=True)
    (root / "index.md").write_text(
        f'## My App\n\n---\n\n{pipeline.PUSH_FORM_START}">form</div><script>x</script>\n',
        encoding="utf-8",
    )
    (root / "package").mkdir()
    (root / "package" / "spec.md").write_text("# Spec\n", encoding="utf-8")
    filename = pipeline.DIAGRAM_FILES[0][1]
    (root / "diagrams" / filename).write_text(
        "# T\n\n```plantuml\n@startuml\nA -> B\n@enduml\n```\n", encoding="utf-8"
    )
    monkeypatch.setattr(pipeline, "PROJECTS_ROOT", tmp_path)

    pushes = []

    def fake_push(**kw):
        pushes.append(kw)
        url = f"https://example.test/{kw['repo']}"
        return {
            "files_pushed": list(kw["files"]),
            "commit_sha_short": "abc1234",
            "commit_url": f"{url}/commit/abc1234",
            "repo_url": url,
            "repo_tree_url": f"{url}/tree/main",
            "branch": "main",
        }

    monkeypatch.setattr(pipeline, "push_files", fake_push)
    yield TestClient(app), slug, pushes

    with get_session() as s:
        for row in s.exec(select(Setting).where(Setting.key.startswith(f"project:{slug}:"))):
            s.delete(row)
        s.delete(s.exec(select(Project).where(Project.slug == slug)).one())
        s.commit()


def _push(client, slug, **body):
    return client.post(f"/api/projects/{slug}/pipeline", json=body)


@pytest.mark.parametrize("raw,expected", [
    ("owner/repo", ("owner/repo", "github")),
    ("https://github.com/owner/repo", ("owner/repo", "github")),
    ("https://github.com/owner/repo.git", ("owner/repo", "github")),
    ("https://www.github.com/owner/repo/", ("owner/repo", "github")),
    ("https://user:pw@github.com/owner/repo", ("owner/repo", "github")),
    ("git@github.com:owner/repo.git", ("owner/repo", "github")),
    ("ssh://git@github.com/owner/repo.git", ("owner/repo", "github")),
    ("github.com/owner/repo", ("owner/repo", "github")),
    ("https://gitlab.com/group/sub/project", ("group/sub/project", "gitlab")),
    ("git@bitbucket.org:ws/repo.git", ("ws/repo", "bitbucket")),
])
def test_resolve_repo_accepts_paths_and_urls(raw, expected):
    assert resolve_repo(raw, None, None)[:2] == expected


@pytest.mark.parametrize("raw", [
    "", "no-slash", "https://github.com/owner", "a/b/c", "owner/..",
    "https://github.com/owner/repo/tree/main", "https://evil.test/owner/repo",
])
def test_resolve_repo_rejects_bad_input(raw):
    with pytest.raises(VcsPushError):
        resolve_repo(raw, "github", None)


def test_resolve_repo_self_hosted_must_match_configured_host():
    host = "https://git.corp.test"
    assert resolve_repo(f"{host}/grp/proj.git", "gitlab", host) == ("grp/proj", "gitlab", host)
    with pytest.raises(VcsPushError):
        resolve_repo("https://other.test/grp/proj", "gitlab", host)


def test_push_full_url_into_chosen_folder(project):
    client, slug, pushes = project
    r = _push(client, slug, repo="https://github.com/owner/repo.git",
              token=TOKEN, target_folder="/team docs/app/")
    assert r.status_code == 200, r.text
    assert pushes[0]["repo"] == "owner/repo"
    files = pushes[0]["files"]
    assert set(files) == {
        "team docs/app/README.md",
        "team docs/app/package/spec.md",
        f"team docs/app/diagrams/{pipeline.DIAGRAM_FILES[0][1]}",
    }
    readme = files["team docs/app/README.md"]
    assert readme.startswith("## My App\n\n---\n\n_Source:")
    assert "<script>" not in readme
    data = r.json()
    assert data["target_folder"] == "team docs/app"
    assert data["repo_tree_url"].endswith("/tree/main/team%20docs/app")


def test_folder_default_saved_and_reset(project):
    client, slug, pushes = project
    assert _push(client, slug, repo="o/r", token=TOKEN).json()["target_folder"] == slug
    assert _push(client, slug, target_folder="docs").json()["target_folder"] == "docs"
    assert _push(client, slug).json()["target_folder"] == "docs"  # saved
    assert _push(client, slug, target_folder="").json()["target_folder"] == slug
    assert pushes[-1]["token"] == TOKEN  # saved token reused


@pytest.mark.parametrize("folder", ["../x", "a/../b", "a//b", "a\\b", ".git/hooks", "a/./b"])
def test_unsafe_folder_rejected(project, folder):
    client, slug, pushes = project
    r = _push(client, slug, repo="o/r", token=TOKEN, target_folder=folder)
    assert r.status_code == 400
    assert not pushes


def test_missing_repo_or_token(project):
    client, slug, pushes = project
    assert _push(client, slug).status_code == 400
    assert _push(client, slug, repo="o/r").status_code == 400
    assert _push(client, slug, token=TOKEN).status_code == 400
    assert not pushes


def test_saved_token_not_sent_to_another_provider(project):
    client, slug, pushes = project
    assert _push(client, slug, repo="o/r", token=TOKEN).status_code == 200
    r = _push(client, slug, repo="https://gitlab.com/g/p")
    assert r.status_code == 400 and "gitlab" in r.json()["detail"]
    assert len(pushes) == 1


def test_config_never_returns_token(project):
    client, slug, _ = project
    url = f"/api/projects/{slug}/pipeline/config"
    assert client.get(url).json() == {"repo": "", "folder": slug, "token_saved": False}
    _push(client, slug, repo="o/r", token=TOKEN, target_folder="docs")
    r = client.get(url)
    assert r.json() == {"repo": "o/r", "folder": "docs", "token_saved": True}
    assert TOKEN not in r.text
    with get_session() as s:
        saved = s.exec(
            select(Setting).where(Setting.key == f"project:{slug}:github_token")
        ).one().value
    assert saved != TOKEN and decrypt_secret(saved) == TOKEN


def test_get_does_not_push(project):
    client, slug, pushes = project
    assert client.get(f"/api/projects/{slug}/pipeline").status_code == 405
    assert not pushes


def test_other_users_project_refused(project):
    client, slug, pushes = project
    with get_session() as s:
        owner = User(email=f"{slug}@example.test", password_hash="x", display_name="Owner")
        s.add(owner)
        s.commit()
        s.refresh(owner)
        p = s.exec(select(Project).where(Project.slug == slug)).one()
        p.user_id = owner.id
        s.add(p)
        s.commit()
    assert _push(client, slug, repo="o/r", token=TOKEN).status_code == 404
    assert client.get(f"/api/projects/{slug}/pipeline/config").status_code == 404
    assert not pushes


def test_mkdocs_nav_update_keeps_env_tags(tmp_path, monkeypatch):
    from server.services import mkdocs_nav

    cfg = tmp_path / "mkdocs.yml"
    monkeypatch.setattr(mkdocs_nav, "MKDOCS_YML", cfg)
    text = 'site_name: !ENV [SITE_NAME, "X"]\nnav:\n- Old: old.md\n'
    cfg.write_text(text, encoding="utf-8")
    mkdocs_nav._update_mkdocs_nav([])
    updated = cfg.read_text(encoding="utf-8")
    assert "site_name: !ENV [SITE_NAME, X]" in updated
    assert "projects/index.md" in updated and "old.md" not in updated
    mkdocs_nav._update_mkdocs_nav([])  # already current: file untouched
    assert cfg.read_text(encoding="utf-8") == updated


def test_pages_render(project, monkeypatch):
    from server.routers import ui

    client, slug, _ = project
    monkeypatch.setattr(ui, "build_nav", lambda: None)  # writes into docs/
    monkeypatch.setitem(ui.templates.env.globals, "DOCS_BASE", "https://docs.example.test")
    assert 'href="https://docs.example.test/"' in client.get("/").text
    r = client.get(f"/ui/{slug}")
    assert f'href="https://docs.example.test/projects/{slug}/"' in r.text
    assert "ArchAiTect Workbench" in r.text
    assert r.status_code == 200 and "pushFolder" in r.text
    r = client.post("/auth/login", data={"email": "nobody@example.test", "password": "x"})
    assert r.status_code == 400 and "Invalid credentials" in r.text


@pytest.mark.parametrize("conflicts,ok", [(0, True), (1, True), (99, False)])
def test_github_push_never_forces(monkeypatch, conflicts, ok):
    import json
    import httpx
    from server.services import github_push

    parents, forced, real_client = [], [], httpx.Client

    def handler(request):
        path = request.url.path
        if request.method == "PATCH":
            assert path.endswith("/refs/heads/dev")
            forced.append(json.loads(request.read())["force"])
            return httpx.Response(422 if len(forced) <= conflicts else 200, json={})
        if request.method == "POST":
            if path.endswith("/git/commits"):
                parents.extend(json.loads(request.read())["parents"])
            return httpx.Response(201, json={"sha": "c" * 40})
        if "/git/ref/heads/" in path:
            return httpx.Response(200, json={"object": {"sha": f"head{len(forced)}"}})
        if "/git/commits/" in path:
            return httpx.Response(200, json={"tree": {"sha": "t"}})
        return httpx.Response(200, json={"default_branch": "main"})

    monkeypatch.setattr(
        github_push.httpx, "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    args = ("o", "r", "tok", {"a.md": "x"}, "msg")
    if ok:
        assert github_push.push_files_to_github(*args, branch="dev")["branch"] == "dev"
        # Each retry builds on the newest head.
        assert parents == [f"head{i}" for i in range(conflicts + 1)]
    else:
        with pytest.raises(github_push.GitHubPushError, match="Nothing was overwritten"):
            github_push.push_files_to_github(*args, branch="dev")
    assert not any(forced)


def test_site_config_points_docs_js_at_workbench(tmp_path, monkeypatch):
    from server.services import run_build_nav as nav

    monkeypatch.setattr(nav, "PROJECTS_ROOT", tmp_path / "projects")
    monkeypatch.setattr(nav.config, "WORKBENCH_BASE", "https://wb.example.test")
    nav.write_site_config()
    js = (tmp_path / "assets" / "site-config.js").read_text(encoding="utf-8")
    assert 'window.__WB_API_BASE = window.AW_WORKBENCH_BASE = "https://wb.example.test";' in js
