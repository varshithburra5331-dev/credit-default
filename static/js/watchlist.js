/**
 * watchlist.js - Rising-Risk Watchlist sortable table, tier filters, and trend arrows.
 */

import { apiFetch } from "./api.js";
import { createAvatarSvg, el, renderEmptyState, renderErrorBanner } from "./components.js";
import { initNav } from "./nav.js";

const wrap = document.getElementById("watchlist-wrap");
const tierFilter = document.getElementById("tier-filter");

let allItems = [];
let sortKey = "score";
let sortAsc = false;

function trendArrow(tier) {
  if (tier === "Rising") return "↑";
  if (tier === "Improving") return "↓";
  return "→";
}

function renderTable() {
  const tier = tierFilter.value;
  const filtered = tier ? allItems.filter((i) => i.tier === tier) : [...allItems];
  filtered.sort((a, b) => {
    const va = a[sortKey] ?? -1;
    const vb = b[sortKey] ?? -1;
    if (typeof va === "string") return sortAsc ? va.localeCompare(vb) : vb.localeCompare(va);
    return sortAsc ? va - vb : vb - va;
  });

  wrap.textContent = "";
  if (!filtered.length) {
    renderEmptyState(wrap, "No customers match this tier", "Try selecting All Tiers above.");
    return;
  }

  const thSort = (label, key) =>
    el("th", {
      style: "cursor:pointer;",
      onClick: () => {
        if (sortKey === key) sortAsc = !sortAsc;
        else { sortKey = key; sortAsc = key === "full_name"; }
        renderTable();
      },
    }, `${label}${sortKey === key ? (sortAsc ? " ▲" : " ▼") : ""}`);

  wrap.appendChild(
    el("div", { className: "table-wrap" }, [
      el("table", { className: "data-table" }, [
        el("thead", {}, el("tr", {}, [
          thSort("Customer", "full_name"),
          thSort("Momentum", "score"),
          el("th", {}, "Tier"),
          thSort("Latest Risk", "risk_percent"),
          el("th", {}, "Risk Δ"),
          el("th", {}, "Main Driver"),
        ])),
        el("tbody", {},
          filtered.map((item) =>
            el("tr", {}, [
              el("td", {}, el("a", {
                href: `/customer.html?id=${item.customer_id}`,
                style: "display:flex; align-items:center; gap:10px; font-weight:600;",
              }, [
                createAvatarSvg(item.avatar_key, item.full_name, 32),
                el("span", {}, `${item.full_name} (#${item.customer_id})`),
              ])),
              el("td", { className: "mono", style: "font-weight:700;" }, `${trendArrow(item.tier)} ${item.score}`),
              el("td", {}, el("span", { className: `badge tier-${item.tier}` }, item.tier)),
              el("td", {}, item.risk_band
                ? el("span", { className: `badge badge-${item.risk_band}` }, `${item.risk_percent}% (${item.risk_band})`)
                : el("span", { className: "muted" }, "—")),
              el("td", { className: "mono" }, item.risk_change !== null && item.risk_change !== undefined
                ? `${item.risk_change > 0 ? "+" : ""}${item.risk_change} pts`
                : "—"),
              el("td", { style: "white-space:normal; min-width:200px;" }, item.reason),
            ])
          )
        ),
      ]),
    ])
  );
}

async function loadWatchlist() {
  wrap.textContent = "";
  wrap.appendChild(el("div", { className: "skeleton", style: "height:120px;" }));
  try {
    const data = await apiFetch("/api/watchlist");
    allItems = data.items || [];
    document.getElementById("wl-rising").textContent = String(data.counts.Rising ?? 0);
    document.getElementById("wl-stable").textContent = String(data.counts.Stable ?? 0);
    document.getElementById("wl-improving").textContent = String(data.counts.Improving ?? 0);
    renderTable();
  } catch (err) {
    renderErrorBanner(wrap, err.message || "Unable to load watchlist.", loadWatchlist);
  }
}

tierFilter.addEventListener("change", renderTable);

(async () => {
  await initNav();
  await loadWatchlist();
})();
