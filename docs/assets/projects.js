// docs/assets/projects.js
// Dynamic project listings for the MkDocs site:
// - On /projects/ index: fills #wb-projects with project cards.
// - On the home page: fills #wb-latest-projects with nice "card" layout.
//
// Uses the Workbench API: GET /api/projects
// Falls back to a static list if the API can't be reached.

(function () {
  const cfg = window.__WB_CFG || {};
  // Default to same-origin so the docs site talks to whatever host serves it.
  // WORKBENCH_BASE overrides it through the generated assets/site-config.js.
  const DEFAULT_API = "";

  // Static fallback projects (used only if the API call fails). Empty by
  // default so no instance leaks example data; the live API is the source
  // of truth. Populate this list if you want a curated offline fallback.
  const STATIC_PROJECTS = [];

  // Resolved Workbench base (config override, global override, else same-origin).
  // Used both for API calls and for "Open in Workbench" links.
  const API_BASE =
    cfg.API_BASE ||
    window.__WB_API_BASE ||
    DEFAULT_API;
  const WB_BASE = API_BASE;

  async function fetchProjects() {
    const bust = Date.now().toString();
    const url =
      API_BASE.replace(/\/+$/, "") +
      "/api/projects?_bust=" +
      encodeURIComponent(bust);

    const resp = await fetch(url, {
      credentials: "omit",
      cache: "no-store",
      mode: "cors",
    });

    if (!resp.ok) throw new Error("HTTP " + resp.status);
    return await resp.json();
  }

  // ---- Icon picker --------------------------------------------------------

  // Generic, instance-independent heuristics: a project keeps the neutral
  // puzzle-piece unless its slug clearly hints at a common domain.
  function pickIconForSlug(slug) {
    const s = (slug || "").toLowerCase();
    if (s.includes("test")) return "🧪";
    if (s.includes("auth") || s.includes("security")) return "🔐";
    if (s.includes("api") || s.includes("service")) return "🔌";
    if (s.includes("data") || s.includes("db")) return "🗄️";
    if (s.includes("web") || s.includes("ui") || s.includes("portal")) return "🖥️";
    return "🧩";
  }

  // ---- Projects index: chip row -------------------------------------------

  function renderProjectsList(items) {
    const host = document.getElementById("wb-projects");
    if (!host) return;

    const row = document.createElement("div");
    row.className = "wb-project-chips";

    for (const p of items) {
      const name =
        p.name ||
        p.title ||
        p.nav_title ||
        p.project_name ||
        p.slug ||
        "Unnamed project";

      const a = document.createElement("a");
      a.className = "wb-chip";
      // Relative to the /projects/ index page this runs on, so the link works
      // whether the docs are served at an origin root or under a sub-path
      // (e.g. the Workbench's own /docs-site mount).
      a.href = encodeURIComponent(p.slug) + "/";
      a.innerHTML =
        '<span class="wb-chip-icon">' + pickIconForSlug(p.slug) + "</span>" +
        '<span class="wb-chip-label">' + name + "</span>";
      row.appendChild(a);
    }

    host.innerHTML = "";
    host.appendChild(row);
  }

  // ---- Home page: "Latest projects" cards ---------------------------------

  function renderLatestProjects(items) {
    const host = document.getElementById("wb-latest-projects");
    if (!host) return;

    const maxAttr = host.getAttribute("data-max");
    const max = maxAttr ? parseInt(maxAttr, 10) || 2 : 2;
    const latest = items.slice(0, max);

    if (!latest.length) {
      host.innerHTML = "<p>No projects available yet.</p>";
      return;
    }

    const container = document.createElement("div");
    container.className = "latest-projects-grid";

    latest.forEach((p) => {
      const slug = p.slug;
      const name = p.name || p.title || p.nav_title || p.project_name || slug || "Unnamed project";
      const summary = p.summary || p.description || "Architecture workspace managed by the ArchAiTect Workbench.";
      const icon = pickIconForSlug(slug);

      const card = document.createElement("div");
      card.className = "project-card";

      const iconDiv = document.createElement("div");
      iconDiv.className = "project-icon";
      iconDiv.textContent = icon;

      const bodyDiv = document.createElement("div");
      bodyDiv.className = "project-body";

      const titleDiv = document.createElement("div");
      titleDiv.className = "project-title";
      titleDiv.textContent = name;

      const metaDiv = document.createElement("div");
      metaDiv.className = "project-meta";
      metaDiv.textContent = (p.tagline || "Architecture workspace").toUpperCase();

      const textP = document.createElement("p");
      textP.className = "project-text";
      textP.textContent = summary;

      const linksDiv = document.createElement("div");
      linksDiv.className = "project-links";

      const docsBtn = document.createElement("a");
      docsBtn.className = "md-button md-button--primary";
      docsBtn.href = "./projects/" + encodeURIComponent(slug) + "/";
      docsBtn.textContent = "Open project docs";
      linksDiv.appendChild(docsBtn);

      const wbBtn = document.createElement("a");
      wbBtn.className = "md-button";
      wbBtn.href = WB_BASE + "/ui/" + encodeURIComponent(slug);
      wbBtn.target = "_blank";
      wbBtn.rel = "noopener";
      wbBtn.textContent = "Open in Workbench ↗";
      linksDiv.appendChild(wbBtn);

      if (p.github_url) {
        const ghBtn = document.createElement("a");
        ghBtn.className = "md-button";
        ghBtn.href = p.github_url;
        ghBtn.target = "_blank";
        ghBtn.rel = "noopener";
        ghBtn.textContent = "GitHub ↗";
        linksDiv.appendChild(ghBtn);
      }

      bodyDiv.appendChild(titleDiv);
      bodyDiv.appendChild(metaDiv);
      bodyDiv.appendChild(textP);
      bodyDiv.appendChild(linksDiv);

      card.appendChild(iconDiv);
      card.appendChild(bodyDiv);
      container.appendChild(card);
    });

    host.innerHTML = "";
    host.appendChild(container);
  }

  // ---- Wire everything up -------------------------------------------------

  document.addEventListener("DOMContentLoaded", async () => {
    const projectsHost = document.getElementById("wb-projects");
    const latestHost = document.getElementById("wb-latest-projects");
    const statCount = document.getElementById("wb-stat-project-count");

    if (!projectsHost && !latestHost && !statCount) return;

    let items = null;

    try {
      items = await fetchProjects();
    } catch (e) {
      console.warn("projects.js: live fetch failed, using static fallback", e);
    }

    // Always fall back to static list if API failed or returned nothing.
    if (!items || !items.length) {
      items = STATIC_PROJECTS.slice();
    }

    if (!items.length) return;

    // Sort newest first.
    items.sort((a, b) => {
      const ak = (a.created_at || "") + (a.slug || "");
      const bk = (b.created_at || "") + (b.slug || "");
      return bk.localeCompare(ak);
    });

    if (statCount) {
      statCount.textContent = items.length;
    }

    if (projectsHost) renderProjectsList(items);
    if (latestHost) renderLatestProjects(items);
  });
})();
