# server/routers/github.py
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import select
import httpx

from server.db import get_session
from server.models import Setting
from server.core.session import current_user
from server.core.projects import get_project_or_404
from server.core.secrets import encrypt_secret, decrypt_secret
from server.core.config import GIT_PROVIDER
from server.services.vcs_push import normalise_provider

router = APIRouter(prefix="/api/projects", tags=["github"])

GITHUB_API = "https://api.github.com"


class GitHubConfigIn(BaseModel):
    repo: str                        # "owner/repo" or "group/project"
    token: str                       # provider access token
    provider: str | None = None      # github | gitlab | bitbucket
    host: str | None = None           # API host for self-hosted instances


def _get(session, slug: str, name: str):
    return session.exec(
        select(Setting).where(Setting.key == f"project:{slug}:{name}")
    ).first()


def _set(session, slug: str, name: str, value: str) -> None:
    s = _get(session, slug, name)
    if s:
        s.value = value
    else:
        session.add(Setting(key=f"project:{slug}:{name}", value=value))


@router.get("/{slug}/github")
def get_github_config(slug: str, request: Request, session=Depends(get_session)):
    get_project_or_404(slug, current_user(request), request=request)
    repo_s = _get(session, slug, "github_repo")
    tok_s = _get(session, slug, "github_token")
    prov_s = _get(session, slug, "vcs_provider")
    host_s = _get(session, slug, "vcs_host")
    return {
        "repo": repo_s.value if repo_s else None,
        "has_token": tok_s is not None,
        "provider": prov_s.value if prov_s else GIT_PROVIDER,
        "host": host_s.value if host_s else None,
    }


@router.post("/{slug}/github")
def save_github_config(
    slug: str, config: GitHubConfigIn, request: Request, session=Depends(get_session)
):
    get_project_or_404(slug, current_user(request), request=request)
    if "/" not in config.repo.strip():
        raise HTTPException(
            status_code=400, detail="Repo must be in 'owner/repo' format"
        )
    if not config.token.strip():
        raise HTTPException(status_code=400, detail="Token cannot be empty")

    _set(session, slug, "github_repo", config.repo.strip())
    _set(session, slug, "github_token", encrypt_secret(config.token.strip()))
    _set(session, slug, "vcs_provider", normalise_provider(config.provider))
    if config.host:
        _set(session, slug, "vcs_host", config.host.strip().rstrip("/"))
    session.commit()
    return {"ok": True}


@router.post("/{slug}/github/verify")
def verify_github_config(slug: str, request: Request, session=Depends(get_session)):
    get_project_or_404(slug, current_user(request), request=request)
    repo_s = session.exec(
        select(Setting).where(Setting.key == f"project:{slug}:github_repo")
    ).first()
    tok_s = session.exec(
        select(Setting).where(Setting.key == f"project:{slug}:github_token")
    ).first()

    if not repo_s or not tok_s:
        raise HTTPException(
            status_code=400, detail="GitHub not configured for this project yet"
        )

    owner_repo = repo_s.value.strip()
    if "/" not in owner_repo:
        raise HTTPException(
            status_code=400, detail="Saved repo is not 'owner/repo' format — please reconfigure"
        )

    owner, repo = owner_repo.split("/", 1)
    headers = {
        "Authorization": f"Bearer {decrypt_secret(tok_s.value)}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        r = httpx.get(
            f"{GITHUB_API}/repos/{owner}/{repo}",
            headers=headers,
            timeout=10,
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=500, detail=f"Could not reach GitHub: {exc}"
        )

    if r.status_code == 200:
        data = r.json()
        return {
            "ok": True,
            "repo": data.get("full_name"),
            "default_branch": data.get("default_branch"),
            "private": data.get("private", False),
            "html_url": data.get("html_url"),
        }
    if r.status_code == 401:
        raise HTTPException(status_code=400, detail="Token invalid or expired")
    if r.status_code == 404:
        raise HTTPException(
            status_code=400,
            detail="Repo not found — check spelling and that your token has read access",
        )
    raise HTTPException(
        status_code=400, detail=f"GitHub returned status {r.status_code}"
    )
