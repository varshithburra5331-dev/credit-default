/**
 * journey.js - Customer-facing Credit Health Journey (warm, motivating, zero raw risk %).
 */

import { apiFetch } from "./api.js";
import { createAvatarSvg, el, renderErrorBanner } from "./components.js";
import { initNav } from "./nav.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const root = document.getElementById("journey-root");

function badgeSvg(iconKey, earned) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 48 48");
  svg.setAttribute("width", "44");
  svg.setAttribute("height", "44");
  svg.setAttribute("aria-hidden", "true");

  const bg = document.createElementNS(SVG_NS, "circle");
  bg.setAttribute("cx", "24");
  bg.setAttribute("cy", "24");
  bg.setAttribute("r", "21");
  bg.setAttribute("fill", earned ? "var(--color-accent)" : "var(--border)");
  svg.appendChild(bg);

  const path = document.createElementNS(SVG_NS, "path");
  const shapes = {
    check: "M16 24l5 5 11-11",
    flame: "M24 12c4 5 7 9 7 14a7 7 0 1 1-14 0c0-4 3-7 5-10 0 3 2 4 2-4z",
    shield: "M24 12l10 4v7c0 6-4 10-10 13-6-3-10-7-10-13v-7l10-4z",
    star: "M24 12l3.5 7.5 8 1-6 5.5 1.5 8-7-4-7 4 1.5-8-6-5.5 8-1z",
    trend: "M14 30l7-7 5 5 8-10",
    crown: "M13 31h22l2-13-7 5-6-8-6 8-7-5 2 13z",
  };
  path.setAttribute("d", shapes[iconKey] || shapes.check);
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#ffffff");
  path.setAttribute("stroke-width", "2.8");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("stroke-linejoin", "round");
  svg.appendChild(path);
  return svg;
}

async function renderStartScreen() {
  root.textContent = "";
  const idIn = el("input", {
    type: "number", className: "search-input", placeholder: "Enter your customer ID (e.g. 1001)",
    "aria-label": "Customer ID", min: "1",
  });
  const form = el("form", {
    className: "search-bar",
    style: "max-width:440px; margin-top:14px;",
    onSubmit: (e) => {
      e.preventDefault();
      if (idIn.value.trim()) window.location.href = `/journey.html?id=${encodeURIComponent(idIn.value.trim())}`;
    },
  }, [
    idIn,
    el("button", { type: "submit", className: "btn btn-primary" }, "View Journey"),
  ]);

  const picksWrap = el("div", { className: "quick-picks", style: "margin-top:14px;" }, [
    el("span", { style: "font-size:0.8125rem; opacity:0.9;" }, "Quick pick:"),
  ]);
  try {
    const summary = await apiFetch("/api/portfolio/summary");
    for (const band of ["LOW", "MEDIUM", "HIGH"]) {
      const cid = summary.sample_ids && summary.sample_ids[band];
      if (cid) {
        picksWrap.appendChild(
          el("a", { href: `/journey.html?id=${cid}`, className: "chip-btn" }, `Sample #${cid}`)
        );
      }
    }
  } catch (_) {
    // Optional quick picks
  }

  root.appendChild(
    el("section", { className: "hero-banner banner-journey" }, [
      el("div", { className: "hero-top" }, [
        el("img", { src: "/static/assets/images/brand-logo.svg", alt: "Bank Logo", width: 42, height: 42 }),
        el("div", {}, [
          el("h1", {}, "Enter your customer ID"),
          el("p", {}, "See your credit health level, on-time streak, badges, and your next step."),
        ]),
      ]),
      form,
      picksWrap,
    ])
  );
}

function renderJourney(data) {
  root.textContent = "";

  // Hero welcome banner
  root.appendChild(
    el("section", { className: "hero-banner banner-journey reveal" }, [
      el("div", { style: "display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:16px;" }, [
        el("div", { style: "display:flex; align-items:center; gap:14px;" }, [
          createAvatarSvg(data.avatar_key, data.full_name, 60),
          el("div", {}, [
            el("h1", { style: "margin:0;" }, `Welcome, ${data.full_name}`),
            el("p", { style: "margin:4px 0 0; opacity:0.9;" }, `Card ending in •••• ${data.card_last4} · Your Credit Health Journey`),
          ]),
        ]),
        el("a", { href: "/journey.html", className: "btn btn-secondary btn-sm" }, "Switch Customer"),
      ]),
    ])
  );

  // Level, Streak, Usage Meter
  const usageRatio = Math.min(100, data.usage_percent);
  const usageHealthy = data.usage_percent <= data.usage_goal_percent;
  root.appendChild(
    el("section", { className: "kpi-grid reveal" }, [
      el("div", { className: "card" }, [
        el("div", { className: "kpi-label" }, "Credit Health Level"),
        el("div", { className: "kpi-value", style: "color:var(--color-primary);" }, data.level.name),
        el("div", { className: "progress-track", style: "margin:8px 0;" },
          el("div", { className: "progress-fill", style: `width:${data.level.progress}%;` })
        ),
        el("div", { className: "kpi-sub" }, data.level.next ? `Next level: ${data.level.next}` : "Top level reached!"),
      ]),
      el("div", { className: "card" }, [
        el("div", { className: "kpi-label" }, "On-Time Streak"),
        el("div", { className: "kpi-value", style: "color:var(--color-accent);" }, `${data.on_time_streak} month${data.on_time_streak === 1 ? "" : "s"}`),
        el("div", { className: "kpi-sub" }, "Consecutive bills paid on time or minimum paid"),
      ]),
      el("div", { className: "card" }, [
        el("div", { className: "kpi-label" }, `Credit Usage (Goal ≤ ${data.usage_goal_percent}%)`),
        el("div", { className: "kpi-value", style: `color:${usageHealthy ? "var(--sem-low)" : "var(--sem-medium)"};` }, `${data.usage_percent}%`),
        el("div", { className: "progress-track", style: "margin:8px 0;" },
          el("div", { className: "progress-fill", style: `width:${usageRatio}%; background:${usageHealthy ? "var(--sem-low)" : "var(--sem-medium)"};` })
        ),
        el("div", { className: "kpi-sub" }, usageHealthy ? "Within healthy target" : "Lowering balance helps your level"),
      ]),
    ])
  );

  // Next Step + Tips
  root.appendChild(
    el("section", { className: "grid-2 reveal", style: "margin-bottom:16px;" }, [
      el("div", { className: "card" }, [
        el("h3", { style: "margin-top:0;" }, "Your Next Step"),
        el("p", { style: "font-size:1rem; font-weight:500;" }, data.next_step),
        el("p", { className: "muted", style: "font-size:0.75rem; margin-bottom:0;" }, data.disclaimer),
      ]),
      el("div", { className: "card" }, [
        el("h3", { style: "margin-top:0;" }, "Simple Tips for You"),
        el("ul", { style: "margin:0; padding-left:18px;" },
          data.tips.map((t) => el("li", { style: "margin-bottom:6px;" }, t))
        ),
      ]),
    ])
  );

  // Badges Shelf
  root.appendChild(
    el("section", { className: "card reveal", style: "margin-bottom:16px;" }, [
      el("h3", { style: "margin-top:0;" }, "Your Badges"),
      el("div", { className: "badge-shelf" },
        data.badges.map((b) =>
          el("div", { className: `badge-medal ${b.earned ? "earned" : "locked"}` }, [
            badgeSvg(b.icon, b.earned),
            el("div", { style: "font-weight:700; margin-top:8px; font-size:0.875rem;" }, b.name),
            el("div", { className: "muted", style: "font-size:0.75rem; margin-top:4px;" }, b.earned ? "Earned!" : b.condition),
          ])
        )
      ),
    ])
  );

  // Goals + Friendly Reasons
  root.appendChild(
    el("section", { className: "grid-2 reveal" }, [
      el("div", { className: "card" }, [
        el("h3", { style: "margin-top:0;" }, "Your Goals"),
        el("div", { style: "display:flex; flex-direction:column; gap:12px;" },
          data.goals.map((g) =>
            el("div", {}, [
              el("div", { style: "display:flex; justify-content:space-between; font-size:0.875rem; font-weight:600;" }, [
                el("span", {}, g.title),
                el("span", { className: "mono" }, `${g.current} / ${g.target} ${g.unit}`),
              ]),
              el("div", { className: "progress-track", style: "margin-top:6px;" },
                el("div", { className: "progress-fill", style: `width:${g.progress_percent}%;` })
              ),
            ])
          )
        ),
      ]),
      el("div", { className: "card" }, [
        el("h3", { style: "margin-top:0;" }, "What Is Helping & What to Watch"),
        el("div", { className: "reason-list" },
          data.friendly_reasons.length
            ? data.friendly_reasons.map((r) =>
                el("div", { className: `reason-chip ${r.kind === "strength" ? "strength" : ""}` }, [
                  el("div", {}, [
                    el("div", { style: "font-weight:700; font-size:0.875rem;" }, r.title),
                    el("div", { style: "font-size:0.875rem;" }, r.text),
                  ]),
                ])
              )
            : el("p", { className: "muted" }, "Keep building your monthly payment history.")
        ),
      ]),
    ])
  );
}

async function init() {
  await initNav();
  const params = new URLSearchParams(window.location.search);
  const id = (params.get("id") || "").trim();
  if (!id) {
    await renderStartScreen();
    return;
  }
  root.textContent = "";
  root.appendChild(el("div", { className: "card" }, el("div", { className: "skeleton", style: "height:140px;" })));
  try {
    const data = await apiFetch(`/api/customers/${encodeURIComponent(id)}/journey`);
    renderJourney(data);
  } catch (err) {
    renderErrorBanner(root, err.message || "Unable to load your journey.", () => init());
  }
}

init();
