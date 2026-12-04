/**
 * nav.js - Shared navigation bar, "View as" switcher, reviewer-name box, and theme toggle.
 */

import { apiFetch } from "./api.js";
import { el } from "./components.js";
import { initCurrency } from "./currency.js";

const VIEW_KEY = "credit_tracker_view";
const REVIEWER_KEY = "credit_tracker_reviewer";
const THEME_KEY = "credit_tracker_theme";

export function getReviewerName() {
  return localStorage.getItem(REVIEWER_KEY) || "Credit Analyst";
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(THEME_KEY, theme);
}

export async function initNav(containerId = "shared-nav") {
  const container = document.getElementById(containerId);
  if (!container) return { brand: { bank_name: "Kestrel Trust Bank" } };

  const savedTheme = localStorage.getItem(THEME_KEY)
    || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  applyTheme(savedTheme);
  await initCurrency();

  let brand = { project_name: "CRD", bank_name: "Kestrel Trust Bank", logo_path: "/static/assets/images/brand-logo.svg" };
  let viewsCfg = { default_view: "analyst", views: [{ id: "analyst", label: "Credit Analyst", home: "/index.html", links: [{ label: "Workbench", href: "/index.html" }] }] };
  try {
    [brand, viewsCfg] = await Promise.all([apiFetch("/config/brand.json"), apiFetch("/config/views.json")]);
  } catch (_) {
    // Fallback defaults already set
  }

  const currentViewId = localStorage.getItem(VIEW_KEY) || viewsCfg.default_view;
  const activeView = viewsCfg.views.find((v) => v.id === currentViewId) || viewsCfg.views[0];
  const currentPath = window.location.pathname === "/" ? "/index.html" : window.location.pathname;

  const logoImg = el("img", { src: brand.logo_path, alt: brand.bank_name, width: 32, height: 32 });
  const brandLink = el("a", { href: "/index.html", className: "brand-link" }, [
    logoImg,
    el("div", {}, [
      el("span", {}, brand.bank_name),
      el("span", { className: "brand-sub" }, brand.project_name),
    ]),
  ]);

  const linksWrap = el("nav", { className: "nav-links", "aria-label": "Main navigation" },
    activeView.links.map((lk) =>
      el("a", {
        href: lk.href,
        className: `nav-link${currentPath === lk.href ? " active" : ""}`,
      }, lk.label)
    )
  );

  const viewSelect = el("select", { className: "nav-select", "aria-label": "View as" },
    viewsCfg.views.map((v) => {
      const opt = el("option", { value: v.id }, `View as: ${v.label}`);
      if (v.id === activeView.id) opt.selected = true;
      return opt;
    })
  );
  viewSelect.addEventListener("change", () => {
    const chosen = viewsCfg.views.find((v) => v.id === viewSelect.value);
    localStorage.setItem(VIEW_KEY, viewSelect.value);
    if (chosen && chosen.home && chosen.home !== currentPath) {
      window.location.href = chosen.home;
    } else {
      window.location.reload();
    }
  });

  const reviewerInput = el("input", {
    type: "text", className: "nav-input", value: getReviewerName(),
    placeholder: "Reviewer name", "aria-label": "Reviewer name",
  });
  reviewerInput.addEventListener("change", () => {
    localStorage.setItem(REVIEWER_KEY, reviewerInput.value.trim() || "Credit Analyst");
  });

  const themeBtn = el("button", {
    type: "button", className: "btn btn-secondary btn-sm",
    onClick: () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      themeBtn.textContent = next === "dark" ? "Light Mode" : "Dark Mode";
    },
  }, savedTheme === "dark" ? "Light Mode" : "Dark Mode");

  container.textContent = "";
  container.appendChild(
    el("header", { className: "topbar" }, [
      el("div", { className: "demo-banner" }, "Demo mode: views are for demonstration, there is no login."),
      el("div", { className: "topbar-inner" }, [
        brandLink,
        linksWrap,
        el("div", { className: "nav-controls" }, [viewSelect, reviewerInput, themeBtn]),
      ]),
    ])
  );
  return { brand, viewsCfg };
}

// Global keyboard shortcuts: '/' focuses search, 'Escape' closes suggestions
document.addEventListener("keydown", (e) => {
  const tag = (e.target && e.target.tagName) || "";
  if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(tag)) {
    const search = document.getElementById("search-input");
    if (search) {
      e.preventDefault();
      search.focus();
    }
  } else if (e.key === "Escape") {
    const sug = document.getElementById("search-suggestions");
    if (sug) sug.classList.add("hidden");
  }
});

