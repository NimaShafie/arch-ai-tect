# server/services/mkdocs_nav.py

from pathlib import Path
from typing import Any, Dict, List

import yaml
from sqlmodel import select

from server.core import config
from server.db import get_session
from server.models import Project

DOCS_ROOT = Path("docs")
PROJECTS_ROOT = DOCS_ROOT / "projects"
GENERATED_YAML = DOCS_ROOT / "_generated_projects_nav.yml"
MKDOCS_YML = Path("mkdocs.yml")


# mkdocs.yml uses MkDocs' "!ENV [VAR, default]" tag, which plain safe_load
# rejects. Read it as an opaque value and write it back unchanged.
class _EnvTag(list):
    pass


class _MkdocsLoader(yaml.SafeLoader):
    pass


class _MkdocsDumper(yaml.SafeDumper):
    pass


_MkdocsLoader.add_constructor(
    "!ENV",
    lambda loader, node: _EnvTag(
        loader.construct_sequence(node)
        if isinstance(node, yaml.SequenceNode)
        else [loader.construct_scalar(node)]
    ),
)
_MkdocsDumper.add_representer(
    _EnvTag, lambda dumper, v: dumper.represent_sequence("!ENV", v, flow_style=True)
)


# -------------------------------------------------------------------
# Ensure project docs directory exists
# -------------------------------------------------------------------

def _ensure_docs_root() -> None:
    PROJECTS_ROOT.mkdir(parents=True, exist_ok=True)


# -------------------------------------------------------------------
# RENDER: Projects Index Page (rich layout – correct, non-indented)
# -------------------------------------------------------------------

def _render_projects_index(projects: List[Project]) -> str:
    """Render a clean, non-indented Markdown Projects page."""

    if not projects:
        return (
            "# Projects\n\n"
            "_No projects have been created yet via the Workbench UI._\n"
        )

    # Jump list — replaced at runtime by projects.js with rendered <a> elements.
    # Links are RELATIVE to this page (docs/projects/index.md) so they resolve
    # correctly whether the site is served at an origin root (DOCS_BASE) or under
    # a sub-path such as the app's own /docs-site mount.
    jump_list = "\n".join(
        f"- [{p.name}]({p.slug}/index.md)"
        for p in projects
    )

    # (label, path-relative-to-project) for the per-project link table. Only
    # entries whose source file actually exists are linked, so a project that
    # hasn't generated diagrams yet (e.g. the seed demo) doesn't render dead
    # links. Paths are relative to this page — see the jump_list note.
    package_entries = [
        ("Spec", "package/spec.md"),
        ("SRS", "package/srs.md"),
        ("Ref Arch", "package/reference-arch.md"),
        ("Impl Guide", "package/implementation-guide.md"),
    ]
    diagram_entries = [
        ("C4 Context", "diagrams/c4_context.md"),
        ("C4 Container", "diagrams/c4_container.md"),
        ("C4 Component", "diagrams/c4_component.md"),
        ("Logical", "diagrams/logical.md"),
        ("Deployment", "diagrams/deployment.md"),
        ("Sequence", "diagrams/sequence.md"),
    ]

    def _links_for(slug: str, entries: List[tuple]) -> str:
        parts = [
            f"[{label}]({slug}/{rel})"
            for label, rel in entries
            if (PROJECTS_ROOT / slug / rel).exists()
        ]
        return " · ".join(parts)

    # Detailed sections for each project
    sections: List[str] = []
    for p in projects:
        title = p.name
        slug = p.slug
        created = p.created_at.date().isoformat() if p.created_at else "—"

        rows: List[str] = []
        pkg_links = _links_for(slug, package_entries)
        if pkg_links:
            rows.append(f"| Package docs | {pkg_links} |")
        diag_links = _links_for(slug, diagram_entries)
        if diag_links:
            rows.append(f"| Diagrams     | {diag_links} |")

        if rows:
            links_block = (
                "| Category     | Links |\n"
                "| ------------ | ----- |\n" + "\n".join(rows) + "\n"
            )
        else:
            links_block = "_No generated docs or diagrams yet._\n"

        # Relative links (see jump_list note) — resolved against this page's
        # own directory, so they survive a sub-path mount like /docs-site.
        section_md = (
            f"## [{title}]({slug}/index.md)\n\n"
            f"**Created:** {created}  \n"
            f"**Slug:** `{slug}`  \n"
            f"**Summary:** Architecture workspace managed by the {config.BRAND_NAME}.\n\n"
            f"{links_block}"
        )

        sections.append(section_md)

    # Join all project sections
    sections_block = "\n\n---\n\n".join(sections)

    # Build full page (NO indentation!)
    final_md = (
        "# Projects\n\n"
        f"These architecture projects are managed by the **{config.BRAND_NAME}**.\n\n"
        "Use this page as the hub to jump into each project's package docs and diagrams.\n\n"
        "<div id=\"wb-projects\">\n\n"
        f"{jump_list}\n\n"
        "</div>\n\n"
        "---\n\n"
        f"{sections_block}\n"
    )

    return final_md


# -------------------------------------------------------------------
# WRITE: Projects index markdown file
# -------------------------------------------------------------------

def _write_projects_index(projects: List[Project]) -> None:
    PROJECTS_ROOT.mkdir(parents=True, exist_ok=True)
    markdown = _render_projects_index(projects)
    (PROJECTS_ROOT / "index.md").write_text(markdown, encoding="utf-8")


# -------------------------------------------------------------------
# YAML generation for possible future use
# -------------------------------------------------------------------

def _write_generated_yaml(projects: List[Project]) -> None:
    payload: Dict[str, Any] = {
        "projects": [
            {
                "slug": p.slug,
                "title": p.name,
                "url": f"/projects/{p.slug}/",
            }
            for p in projects
        ]
    }
    GENERATED_YAML.write_text(
        yaml.safe_dump(payload, sort_keys=False),
        encoding="utf-8"
    )


# -------------------------------------------------------------------
# Update mkdocs.yml navigation
# -------------------------------------------------------------------

def _update_mkdocs_nav(projects: List[Project]) -> None:
    if not MKDOCS_YML.exists():
        return

    cfg = yaml.load(MKDOCS_YML.read_text(encoding="utf-8"), Loader=_MkdocsLoader) or {}

    nav = [
        {"Home": "index.md"},
        {"Projects": "projects/index.md"},
    ]
    if cfg.get("nav") == nav:
        return
    cfg["nav"] = nav

    MKDOCS_YML.write_text(
        yaml.dump(cfg, Dumper=_MkdocsDumper, sort_keys=False),
        encoding="utf-8"
    )


# -------------------------------------------------------------------
# Main entry point
# -------------------------------------------------------------------

def build_nav() -> None:
    """
    Sync MkDocs with Workbench state:

    - Ensures docs/projects/<slug>/ exists
    - Creates stub index.md for each project (if missing)
    - Regenerates the rich Projects landing page
    - Updates mkdocs.yml nav
    - Regenerates generated YAML
    """

    _ensure_docs_root()

    with get_session() as session:
        projects: List[Project] = list(
            session.exec(select(Project).order_by(Project.created_at.asc()))
        )

    # Ensure each project folder & stub page exists
    for p in projects:
        project_dir = PROJECTS_ROOT / p.slug
        project_dir.mkdir(parents=True, exist_ok=True)

        index_md = project_dir / "index.md"
        if not index_md.exists():
            title = p.name
            index_md.write_text(
                f"# {title}\n\n"
                "This is the architecture workspace for this project.\n\n"
                "## Package\n\n"
                "- [Architecture Spec](./package/spec.md)\n"
                "- [Software Requirements Spec (SRS)](./package/srs.md)\n"
                "- [Reference Architecture](./package/reference-arch.md)\n"
                "- [Implementation Guide](./package/implementation-guide.md)\n\n"
                "## Diagrams\n\n"
                "- Diagrams are available under the `diagrams/` section of the docs.\n",
                encoding="utf-8",
            )

    # Regenerate full Projects page
    _write_projects_index(projects)

    # Update helper YAML
    _write_generated_yaml(projects)

    # Update mkdocs navigation
    _update_mkdocs_nav(projects)
