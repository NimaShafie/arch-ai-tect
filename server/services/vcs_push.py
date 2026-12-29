# server/services/vcs_push.py
"""
Provider-agnostic "push a set of files as one commit" helper.

Supports GitHub, GitLab (incl. self-hosted), and Bitbucket Cloud. Each provider
takes the same inputs and returns the same result shape so callers (the export
pipeline) don't care which backend is in use. GitHub keeps its existing,
battle-tested implementation in github_push.py; this module dispatches to it.

Tokens:
  - GitHub:    fine-grained or classic PAT with Contents: Read & Write
  - GitLab:    personal/project/group access token with `api` (or write_repository) scope
  - Bitbucket: repository/workspace access token (sent as a Bearer token)
"""
from __future__ import annotations

import re
from typing import Dict, Optional
from urllib.parse import quote, urlsplit

import httpx

from server.services.github_push import push_files_to_github, GitHubPushError

VALID_PROVIDERS = ("github", "gitlab", "bitbucket")

# Public SaaS API hosts used when no explicit host is configured.
_DEFAULT_GITLAB_HOST = "https://gitlab.com"
_DEFAULT_BITBUCKET_HOST = "https://api.bitbucket.org"


class VcsPushError(Exception):
    """Raised when a push to any VCS provider fails."""


def normalise_provider(provider: Optional[str]) -> str:
    p = (provider or "").strip().lower()
    return p if p in VALID_PROVIDERS else "github"


# Web hosts we recognise in a pasted URL -> provider. Self-hosted instances are
# matched against the configured API host instead.
_SAAS_HOSTS = {
    "github.com": "github",
    "gitlab.com": "gitlab",
    "bitbucket.org": "bitbucket",
}
_REPO_SEGMENT = re.compile(r"[A-Za-z0-9_.-]+")


def _hostname(value: Optional[str]) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    try:
        name = urlsplit(value if "://" in value else f"//{value}").hostname or ""
    except ValueError:
        return ""
    return name[4:] if name.startswith("www.") else name


def parse_repo(raw: Optional[str]) -> tuple[str, str]:
    """
    Split user input into (web_host, repo_path). web_host is "" for a bare path.

    Accepts owner/repo, group/subgroup/project, http(s):// and ssh:// URLs,
    git@host:owner/repo, and an optional trailing ".git" or slash.
    """
    raw = (raw or "").strip()
    host, path = "", raw
    scp = re.fullmatch(r"[^@/\s]+@([^:/\s]+):(.+)", raw)
    if scp:
        host, path = scp.group(1).lower(), scp.group(2)
    elif "://" in raw:
        try:
            path = urlsplit(raw).path
        except ValueError:
            path = ""
        host = _hostname(raw)
        if not host:
            raise VcsPushError("The repository URL is not valid")
    elif _hostname(raw.split("/", 1)[0]) in _SAAS_HOSTS and "/" in raw:
        first, path = raw.split("/", 1)
        host = _hostname(first)
    return host, path.strip("/").removesuffix(".git")


def resolve_repo(
    raw: Optional[str], provider: Optional[str], api_host: Optional[str]
) -> tuple[str, str, Optional[str]]:
    """
    Normalise a repo given as a path or URL. Returns (repo, provider, api_host).

    A github.com / gitlab.com / bitbucket.org URL decides the provider, so the
    token is never sent to a different service than the one in the URL. Any
    other host must be the configured API host.
    """
    provider = normalise_provider(provider)
    web_host, repo = parse_repo(raw)

    if web_host in _SAAS_HOSTS:
        provider = _SAAS_HOSTS[web_host]
        api_host = {
            "gitlab": _DEFAULT_GITLAB_HOST,
            "bitbucket": _DEFAULT_BITBUCKET_HOST,
        }.get(provider)
    elif web_host and (provider == "github" or web_host != _hostname(api_host)):
        raise VcsPushError(
            f"Repository host '{web_host}' is not configured. Use a github.com, "
            "gitlab.com or bitbucket.org URL, or set the provider and host first."
        )

    segments = repo.split("/")
    valid = all(
        _REPO_SEGMENT.fullmatch(s) and s not in (".", "..", "-") for s in segments
    )
    if not valid or len(segments) < 2 or (provider != "gitlab" and len(segments) != 2):
        raise VcsPushError(
            "repo must be 'owner/repo' (or 'group/project' on GitLab), "
            "or the repository's URL"
        )
    return repo, provider, api_host


def push_files(
    provider: str,
    repo: str,
    token: str,
    files: Dict[str, str],
    message: str,
    *,
    host: Optional[str] = None,
    branch: Optional[str] = None,
) -> dict:
    """
    Push `files` ({repo_path: content}) to `repo` ("owner/name" or
    "group/project") as a single commit on the given (or default) branch.

    Returns: commit_sha, commit_sha_short, commit_url, files_pushed, branch,
    repo_url, repo_tree_url.
    """
    provider = normalise_provider(provider)
    repo = (repo or "").strip().strip("/")
    if "/" not in repo:
        raise VcsPushError(
            "repo must be in 'owner/repo' (GitHub/Bitbucket) or "
            "'group/project' (GitLab) format"
        )
    if not token:
        raise VcsPushError("An access token is required to push")
    if not files:
        raise VcsPushError("No files to push")

    if provider == "github":
        owner, name = repo.split("/", 1)
        try:
            return push_files_to_github(
                owner, name, token, files, message, branch=branch
            )
        except GitHubPushError as exc:
            raise VcsPushError(str(exc)) from exc
    if provider == "gitlab":
        return _push_gitlab(repo, token, files, message, host=host, branch=branch)
    if provider == "bitbucket":
        return _push_bitbucket(repo, token, files, message, host=host, branch=branch)

    raise VcsPushError(f"Unsupported VCS provider: {provider}")


# --- GitLab ----------------------------------------------------------------

def _push_gitlab(
    repo: str,
    token: str,
    files: Dict[str, str],
    message: str,
    *,
    host: Optional[str],
    branch: Optional[str],
) -> dict:
    base = (host or _DEFAULT_GITLAB_HOST).rstrip("/")
    api = f"{base}/api/v4"
    project_id = quote(repo, safe="")  # URL-encoded 'group/project'
    headers = {"Authorization": f"Bearer {token}"}

    try:
        with httpx.Client(headers=headers, timeout=30) as client:
            # Project metadata: default branch + web_url
            r = client.get(f"{api}/projects/{project_id}")
            if r.status_code == 401:
                raise VcsPushError("Invalid GitLab token — check the token and its scope")
            if r.status_code == 404:
                raise VcsPushError(
                    f"GitLab project '{repo}' not found or token lacks access"
                )
            r.raise_for_status()
            meta = r.json()
            target_branch = branch or meta.get("default_branch") or "main"
            web_url = meta.get("web_url", f"{base}/{repo}")

            # Decide create vs update per file (GitLab has no upsert action).
            actions = []
            for path, content in files.items():
                enc_path = quote(path, safe="")
                exists = client.get(
                    f"{api}/projects/{project_id}/repository/files/{enc_path}",
                    params={"ref": target_branch},
                )
                action = "update" if exists.status_code == 200 else "create"
                actions.append(
                    {"action": action, "file_path": path, "content": content}
                )

            r = client.post(
                f"{api}/projects/{project_id}/repository/commits",
                json={
                    "branch": target_branch,
                    "commit_message": message,
                    "actions": actions,
                },
            )
            r.raise_for_status()
            commit = r.json()
            sha = commit.get("id", "")
    except VcsPushError:
        raise
    except httpx.HTTPStatusError as exc:
        raise VcsPushError(
            f"GitLab API error ({exc.response.status_code}): {exc.response.text[:300]}"
        ) from exc
    except httpx.RequestError as exc:
        raise VcsPushError(f"Network error reaching GitLab: {exc}") from exc

    return {
        "commit_sha": sha,
        "commit_sha_short": sha[:8],
        "commit_url": commit.get("web_url") or f"{web_url}/-/commit/{sha}",
        "files_pushed": list(files.keys()),
        "branch": target_branch,
        "repo_url": web_url,
        "repo_tree_url": f"{web_url}/-/tree/{target_branch}",
    }


# --- Bitbucket Cloud --------------------------------------------------------

def _push_bitbucket(
    repo: str,
    token: str,
    files: Dict[str, str],
    message: str,
    *,
    host: Optional[str],
    branch: Optional[str],
) -> dict:
    base = (host or _DEFAULT_BITBUCKET_HOST).rstrip("/")
    api = f"{base}/2.0"
    workspace, repo_slug = repo.split("/", 1)
    headers = {"Authorization": f"Bearer {token}"}

    try:
        with httpx.Client(headers=headers, timeout=30) as client:
            # Repo metadata: main branch
            r = client.get(f"{api}/repositories/{workspace}/{repo_slug}")
            if r.status_code == 401:
                raise VcsPushError("Invalid Bitbucket token — check the token and its scope")
            if r.status_code == 404:
                raise VcsPushError(
                    f"Bitbucket repo '{repo}' not found or token lacks access"
                )
            r.raise_for_status()
            meta = r.json()
            target_branch = (
                branch or (meta.get("mainbranch") or {}).get("name") or "main"
            )

            # The /src endpoint commits all provided files at once. Each file is
            # a form field keyed by its repo path; `message` and `branch` are
            # reserved control fields.
            form: Dict[str, str] = {"message": message, "branch": target_branch}
            for path, content in files.items():
                form[path] = content

            r = client.post(
                f"{api}/repositories/{workspace}/{repo_slug}/src",
                data=form,
            )
            r.raise_for_status()
            # The new commit hash is returned via the Location header.
            location = r.headers.get("Location", "")
            sha = location.rstrip("/").split("/")[-1] if location else ""
    except VcsPushError:
        raise
    except httpx.HTTPStatusError as exc:
        raise VcsPushError(
            f"Bitbucket API error ({exc.response.status_code}): {exc.response.text[:300]}"
        ) from exc
    except httpx.RequestError as exc:
        raise VcsPushError(f"Network error reaching Bitbucket: {exc}") from exc

    web_base = base.replace("api.bitbucket.org", "bitbucket.org")
    repo_url = f"{web_base}/{workspace}/{repo_slug}"
    return {
        "commit_sha": sha,
        "commit_sha_short": sha[:8] if sha else "",
        "commit_url": f"{repo_url}/commits/{sha}" if sha else repo_url,
        "files_pushed": list(files.keys()),
        "branch": target_branch,
        "repo_url": repo_url,
        "repo_tree_url": f"{repo_url}/src/{target_branch}",
    }
