"""
Minimal smoke tests for the ArchAiTect Workbench server.

These are intentionally lightweight: they verify the app wires up and that the
security-relevant helpers behave, without requiring Docker, Ollama, or network.
Run with:  pytest -q
"""
import os
import importlib

# Use an isolated throwaway DB so tests never touch real data.
os.environ.setdefault("AW_DB_PATH", os.path.join("data", "test_smoke.sqlite"))
os.environ.setdefault("APP_ENV", "dev")


def test_app_imports_and_has_routes():
    from server.app import app
    assert len(app.routes) > 0


def test_secret_encrypt_roundtrip():
    from server.core.secrets import encrypt_secret, decrypt_secret

    token = "ghp_exampletoken1234567890"
    enc = encrypt_secret(token)
    assert enc != token
    assert enc.startswith("enc:v1:")
    assert decrypt_secret(enc) == token


def test_secret_legacy_plaintext_passthrough():
    from server.core.secrets import decrypt_secret

    # Values written before encryption was added must still read back.
    assert decrypt_secret("plaintext-legacy") == "plaintext-legacy"


def test_password_hash_roundtrip():
    from passlib.hash import bcrypt

    h = bcrypt.hash("correct horse battery staple")
    assert bcrypt.verify("correct horse battery staple", h)
    assert not bcrypt.verify("wrong", h)


def test_login_rate_limiter():
    auth = importlib.import_module("server.routers.auth")

    key = "1.2.3.4:user@example.com"
    auth._failed_attempts.pop(key, None)
    for _ in range(auth._RATE_MAX_ATTEMPTS):
        assert not auth._is_rate_limited(key)
        auth._record_failure(key)
    assert auth._is_rate_limited(key)
    auth._clear_failures(key)
    assert not auth._is_rate_limited(key)


def test_vcs_provider_normalisation():
    from server.services.vcs_push import normalise_provider

    assert normalise_provider("GitHub") == "github"
    assert normalise_provider("gitlab") == "gitlab"
    assert normalise_provider("bitbucket") == "bitbucket"
    # Unknown / empty falls back to github (safe default).
    assert normalise_provider("svn") == "github"
    assert normalise_provider(None) == "github"


def test_vcs_push_rejects_bad_repo():
    from server.services.vcs_push import push_files, VcsPushError

    for provider in ("github", "gitlab", "bitbucket"):
        try:
            push_files(provider, "no-slash", "tok", {"a.md": "x"}, "msg")
            assert False, "expected VcsPushError"
        except VcsPushError:
            pass


def _patch_vcs_httpx(monkeypatch, handler):
    """Route vcs_push's httpx.Client through a MockTransport using `handler`."""
    import httpx
    from server.services import vcs_push

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def factory(**kwargs):
        kwargs.pop("transport", None)
        return real_client(transport=transport, **kwargs)

    monkeypatch.setattr(vcs_push.httpx, "Client", factory)


def test_gitlab_push_roundtrip(monkeypatch):
    import httpx
    from server.services import vcs_push

    def handler(request):
        path = request.url.path
        if "/repository/files/" in path:
            # File does not exist yet -> should become a "create" action.
            return httpx.Response(404, json={"message": "404 Not Found"})
        if path.endswith("/repository/commits"):
            body = request.read().decode().replace(" ", "")
            assert '"action":"create"' in body
            assert '"branch":"main"' in body
            return httpx.Response(
                201,
                json={
                    "id": "abc1234def",
                    "web_url": "https://gitlab.com/grp/proj/-/commit/abc1234def",
                },
            )
        if "/projects/" in path:  # project metadata
            return httpx.Response(
                200,
                json={"default_branch": "main", "web_url": "https://gitlab.com/grp/proj"},
            )
        return httpx.Response(500)

    _patch_vcs_httpx(monkeypatch, handler)
    res = vcs_push.push_files(
        "gitlab", "grp/proj", "tok", {"docs/a.md": "x"}, "msg"
    )
    assert res["commit_sha"] == "abc1234def"
    assert res["branch"] == "main"
    assert res["commit_url"].endswith("abc1234def")


def test_bitbucket_push_roundtrip(monkeypatch):
    import httpx
    from server.services import vcs_push

    def handler(request):
        path = request.url.path
        if request.method == "GET":  # repo metadata
            return httpx.Response(200, json={"mainbranch": {"name": "develop"}})
        if request.method == "POST" and path.endswith("/src"):
            body = request.read().decode()
            assert "message=msg" in body
            assert "branch=develop" in body
            return httpx.Response(
                201,
                headers={
                    "Location": "https://api.bitbucket.org/2.0/repositories/ws/repo/commit/deadbeef99"
                },
            )
        return httpx.Response(500)

    _patch_vcs_httpx(monkeypatch, handler)
    res = vcs_push.push_files(
        "bitbucket", "ws/repo", "tok", {"docs/a.md": "x"}, "msg"
    )
    assert res["commit_sha"] == "deadbeef99"
    assert res["branch"] == "develop"
    assert res["repo_url"] == "https://bitbucket.org/ws/repo"


def test_gitlab_push_surfaces_auth_error(monkeypatch):
    import httpx
    from server.services import vcs_push

    def handler(request):
        return httpx.Response(401, json={"message": "401 Unauthorized"})

    _patch_vcs_httpx(monkeypatch, handler)
    try:
        vcs_push.push_files("gitlab", "grp/proj", "bad", {"a.md": "x"}, "m")
        assert False, "expected VcsPushError"
    except vcs_push.VcsPushError as exc:
        assert "token" in str(exc).lower()


def test_database_url_env_is_honored(monkeypatch):
    import server.db as db

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./_tmp_dburl_test.sqlite")
    try:
        importlib.reload(db)
        assert db.DATABASE_URL.endswith("_tmp_dburl_test.sqlite")
        assert db._IS_SQLITE is True
    finally:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        importlib.reload(db)


def test_health_and_capabilities_endpoints():
    from fastapi.testclient import TestClient
    from server.app import app

    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200 and h.json()["status"] == "ok"

    c = client.get("/api/capabilities")
    assert c.status_code == 200
    body = c.json()
    assert set(["github", "gitlab", "bitbucket"]).issubset(
        set(body["vcs"]["supported_providers"])
    )
    assert body["features"]["vcs_export"] is True
    assert "ai_generation" in body["features"]


def test_trusted_header_disabled_by_default():
    # With TRUSTED_AUTH_ENABLED unset (default), the trusted-header path must be
    # inert even if a header is present — no silent auth bypass.
    from server.core import session as sess

    class _Req:
        headers = {"X-Auth-Request-Email": "attacker@example.com"}
        cookies = {}

    assert sess.TRUSTED_AUTH_ENABLED is False
    assert sess._trusted_header_user(_Req()) is None


def test_production_requires_real_secret(monkeypatch):
    # In production, importing config with the default secret must fail fast.
    import server.core.config as cfg

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AW_SECRET", "dev-aw-secret-change-me")
    try:
        importlib.reload(cfg)
        raised = False
    except RuntimeError:
        raised = True
    finally:
        monkeypatch.setenv("APP_ENV", "dev")
        monkeypatch.setenv("AW_SECRET", "test-secret")
        importlib.reload(cfg)
    assert raised
