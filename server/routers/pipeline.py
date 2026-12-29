# server/routers/pipeline.py

from __future__ import annotations

from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import select

from server.db import get_session
from server.models import Setting
from server.core import config
from server.core.session import current_user
from server.core.projects import get_project_or_404
from server.core.secrets import encrypt_secret, decrypt_secret
from server.services.run_build_nav import (
    PROJECTS_ROOT,
    DIAGRAM_FILES,
    PUSH_FORM_START,
    WORKBENCH_BASE,
    _read_without_leading_title,
    build_pipeline_diagram_markdown,
)
from server.services.vcs_push import (
    push_files,
    normalise_provider,
    resolve_repo,
    VcsPushError,
)

router = APIRouter(prefix="/api/projects", tags=["pipeline"])

PACKAGE_FILES = ("spec.md", "srs.md", "reference-arch.md", "implementation-guide.md")


class PipelineRequest(BaseModel):
    repo: Optional[str] = None       # "owner/repo", "group/project" or full URL
    token: Optional[str] = None      # provider access token with write permission
    provider: Optional[str] = None   # github | gitlab | bitbucket
    host: Optional[str] = None        # API host for self-hosted instances
    branch: Optional[str] = None      # target branch (defaults to repo default)
    # Folder inside the repo. Omitted => last saved folder; blank => project slug.
    target_folder: Optional[str] = None


def _clean_folder(raw: Optional[str], slug: str) -> str:
    """Return a safe repo-relative folder, falling back to the project slug."""
    folder = (raw or "").strip().strip("/")
    if not folder:
        return slug
    if (
        "\\" in folder
        or not folder.isprintable()
        or any(p.strip() in ("", ".", "..") or p.lower() == ".git" for p in folder.split("/"))
    ):
        raise HTTPException(
            status_code=400,
            detail="target_folder must be a plain folder path inside the repo (no '..')",
        )
    return folder


def _build_pipeline_files(slug: str, folder: str) -> dict[str, str]:
    """
    Build all markdown file contents in memory for the pipeline export.
    Every file is placed under `folder`.
    Returns {repo_relative_path: file_content_string}.
    """
    project_dir = PROJECTS_ROOT / slug
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Unknown project slug")

    files: dict[str, str] = {}
    footer = (
        "\n\n---\n\n"
        f"_Source: generated from [ArchAiTect Workbench]({WORKBENCH_BASE}/projects/{slug}/)_\n"
    )

    # --- Project index and package docs ---
    docs = [("index.md", "README.md")]
    docs += [(f"package/{name}", f"package/{name}") for name in PACKAGE_FILES]
    for src, dest in docs:
        src_path = project_dir / src
        if not src_path.exists():
            continue
        content = src_path.read_text(encoding="utf-8").split(PUSH_FORM_START)[0].strip()
        content = content.removesuffix("\n---").rstrip()
        if content:
            files[f"{folder}/{dest}"] = content + footer

    # --- Diagram files: one markdown file per diagram type ---
    diagrams_src_root = project_dir / "diagrams"
    for section_title, filename in DIAGRAM_FILES:
        src_path = diagrams_src_root / filename
        if not src_path.exists():
            continue

        body = _read_without_leading_title(src_path)
        if not body:
            continue

        diag_lines = body.splitlines()
        while diag_lines and not diag_lines[-1].strip():
            diag_lines.pop()
        if diag_lines and diag_lines[-1].lstrip().startswith("_Source:"):
            diag_lines.pop()
        while diag_lines and diag_lines[-1].strip() == "---":
            diag_lines.pop()
        body_clean = "\n".join(diag_lines).rstrip()
        if not body_clean:
            continue

        rendered = build_pipeline_diagram_markdown(
            body_clean, section_title, slug, image_rel_path=None,
        )
        files[f"{folder}/diagrams/{filename}"] = rendered.rstrip() + "\n"

    if not files:
        raise HTTPException(
            status_code=400,
            detail="No generated files found. Save a brief and generate diagrams first.",
        )
    return files


def _stored(session, slug: str, name: str) -> Optional[str]:
    s = session.exec(
        select(Setting).where(Setting.key == f"project:{slug}:{name}")
    ).first()
    return s.value if s else None


def _persist(session, slug: str, name: str, value: str) -> None:
    key = f"project:{slug}:{name}"
    s = session.exec(select(Setting).where(Setting.key == key)).first()
    if s:
        s.value = value
    else:
        session.add(Setting(key=key, value=value))


async def _do_pipeline(slug: str, req: PipelineRequest, session) -> dict:
    """Core pipeline logic: resolve config, build files, push to the VCS."""
    repo = req.repo or _stored(session, slug, "github_repo")
    token = req.token
    if not token:
        stored_tok = _stored(session, slug, "github_token")
        token = decrypt_secret(stored_tok) if stored_tok else None

    # Provider/host/branch: request > stored > global default. A saved or global
    # host only applies to the provider it was set for.
    stored_provider = _stored(session, slug, "vcs_provider")
    provider = normalise_provider(
        req.provider or stored_provider or config.GIT_PROVIDER
    )
    host = req.host or None
    if not host and provider == stored_provider:
        host = _stored(session, slug, "vcs_host") or None
    if not host and provider == normalise_provider(config.GIT_PROVIDER):
        host = config.GIT_HOST or None
    branch = req.branch or _stored(session, slug, "vcs_branch") or None

    if not repo or not token:
        raise HTTPException(
            status_code=400,
            detail=(
                "No repository configured for this project. Provide 'repo' "
                "('owner/repo' or 'group/project') and 'token' in the request body."
            ),
        )

    try:
        repo, provider, host = resolve_repo(repo, provider, host)
    except VcsPushError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # A saved token belongs to the provider it was saved for.
    if not req.token and stored_provider and provider != stored_provider:
        raise HTTPException(
            status_code=400,
            detail=f"The saved token is for {stored_provider}. Enter a {provider} token.",
        )

    folder = _clean_folder(
        _stored(session, slug, "github_folder")
        if req.target_folder is None
        else req.target_folder,
        slug,
    )
    files = _build_pipeline_files(slug, folder)

    # Persist config so future calls can omit it (token encrypted at rest).
    _persist(session, slug, "github_repo", repo)
    _persist(session, slug, "github_token", encrypt_secret(token))
    _persist(session, slug, "vcs_provider", provider)
    _persist(session, slug, "vcs_host", host or "")
    _persist(session, slug, "github_folder", folder)
    if branch:
        _persist(session, slug, "vcs_branch", branch)
    session.commit()

    # Push via the provider API (no local git required)
    try:
        result = push_files(
            provider=provider,
            repo=repo,
            token=token,
            files=files,
            message=f"Update architecture & diagrams for project '{slug}'",
            host=host,
            branch=branch,
        )
    except VcsPushError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return {
        "ok": True,
        "project": slug,
        "provider": provider,
        "target_folder": folder,
        "files_pushed": result["files_pushed"],
        "commit": result["commit_sha_short"],
        "commit_url": result["commit_url"],
        "repo_url": result["repo_url"],
        "repo_tree_url": f"{result['repo_tree_url']}/{quote(folder)}",
        "branch": result["branch"],
    }


@router.get("/{slug}/pipeline/config")
async def get_pipeline_config(slug: str, request: Request, session=Depends(get_session)):
    """Saved push settings for the form. Says whether a token exists, never its value."""
    get_project_or_404(slug, current_user(request), request=request)
    return {
        "repo": _stored(session, slug, "github_repo") or "",
        "folder": _stored(session, slug, "github_folder") or slug,
        "token_saved": bool(_stored(session, slug, "github_token")),
    }


@router.post("/{slug}/pipeline")
async def send_to_pipeline(
    slug: str,
    request: Request,
    req: Optional[PipelineRequest] = Body(default=None),
    session=Depends(get_session),
):
    """
    Export the latest architecture + diagrams for a project to its configured
    repository via the provider's API.

    Accepts optional JSON body:
        { "repo": "owner/repo", "token": "ghp_...", "target_folder": "docs/my-app" }

    If omitted, falls back to the per-project stored configuration.
    The provided values are saved for future calls.
    """
    get_project_or_404(slug, current_user(request), request=request)
    return await _do_pipeline(slug, req or PipelineRequest(), session)
