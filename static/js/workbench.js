/**
 * workbench.js - Analyst Workbench search, KPIs, and live customer risk analysis.
 */

import { apiFetch } from "./api.js";
import { formatInr } from "./currency.js";
import {
  animateCountUp,
  createAvatarSvg,
  el,
  renderBillPayChart,
  renderCardVisual,
  renderEmptyState,
  renderErrorBanner,
  renderRiskGauge,
} from "./components.js";
import { initNav } from "./nav.js";

const searchInput = document.getElementById("search-input");
const searchForm = document.getElementById("search-form");
const suggestionsBox = document.getElementById("search-suggestions");
const quickPicksEl = document.getElementById("quick-picks");
const analysisArea = document.getElementById("analysis-area");

let brandInfo = { bank_name: "Kestrel Trust Bank" };
let debounceTimer = null;
let suggestionItems = [];
let activeIdx = -1;

const METRIC_INFO = [
  ["utilization", "Credit Utilization", "Share of credit limit used by latest bill."],
  ["pay_ratio", "Repayment Ratio", "Total paid divided by total billed over 6 months."],
  ["avg_delay", "Average Delay", "Mean repayment status across the last 6 months."],
  ["delay_trend", "Delay Trend", "Latest status minus 6-month-old status (positive = worsening)."],
  ["months_late", "Months Late", "Count of the last 6 months paid after due date."],
];

function showSkeleton() {
  analysisArea.textContent = "";
  analysisArea.appendChild(
    el("div", { className: "card" }, [
      el("div", { className: "skeleton", style: "width: 45%; height: 24px; margin-bottom: 14px;" }),
      el("div", { className: "skeleton", style: "width: 100%; height: 110px; margin-bottom: 12px;" }),
      el("div", { className: "skeleton", style: "width: 80%; height: 18px;" }),
    ])
  );
}

function formatMetric(key, val) {
  if (key === "utilization" || key === "pay_ratio") return `${(Number(val) * 100).toFixed(1)}%`;
  return String(val);
}

function renderSuggestions(items) {
  suggestionItems = items;
  activeIdx = -1;
  suggestionsBox.textContent = "";
  if (!items.length) {
    suggestionsBox.classList.add("hidden");
    return;
  }
  items.forEach((cust, idx) => {
    const row = el("div", {
      className: "suggestion-item", role: "option",
      onClick: () => {
        searchInput.value = String(cust.id);
        suggestionsBox.classList.add("hidden");
        runCustomerAnalysis(cust.id);
      },
    }, [
      createAvatarSvg(cust.avatar_key, cust.full_name, 34),
      el("div", { style: "flex:1;" }, [
        el("div", { style: "font-weight:600;" }, cust.full_name),
        el("div", { className: "muted mono", style: "font-size:0.75rem;" }, `ID ${cust.id} · •••• ${cust.card_last4}`),
      ]),
    ]);
    row.dataset.index = String(idx);
    suggestionsBox.appendChild(row);
  });
  suggestionsBox.classList.remove("hidden");
}

function highlightSuggestion() {
  const nodes = suggestionsBox.querySelectorAll(".suggestion-item");
  nodes.forEach((n, i) => n.classList.toggle("active", i === activeIdx));
}

function renderAnalysis(profile, assess) {
  analysisArea.textContent = "";
  const decisionClass = `badge badge-${assess.decision.replace(" ", "_")}`;
  const bandClass = `badge badge-${assess.risk_band}`;

  const headerCard = el("div", {
    className: "card reveal",
    style: "display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; margin-bottom:16px;",
  }, [
    el("div", { style: "display:flex; align-items:center; gap:14px;" }, [
      createAvatarSvg(profile.avatar_key, profile.full_name, 56),
      el("div", {}, [
        el("h2", { style: "margin:0;" }, profile.full_name),
        el("div", { className: "muted mono", style: "font-size:0.875rem;" }, `ID ${profile.id} · ${profile.city || "—"} · ${profile.status.toUpperCase()}`),
        el("a", { href: `/customer.html?id=${profile.id}`, className: "btn btn-secondary btn-sm", style: "margin-top:8px;" }, "View more details"),
      ]),
    ]),
    (() => {
      const wrap = el("div");
      renderCardVisual(wrap, profile, brandInfo.bank_name);
      return wrap;
    })(),
  ]);

  const gaugeWrap = el("div", { style: "display:flex; flex-direction:column; align-items:center;" });
  renderRiskGauge(gaugeWrap, assess.risk_percent, assess.risk_band);

  const summaryCard = el("div", { className: "card reveal", style: "display:flex; flex-wrap:wrap; align-items:center; justify-content:space-around; gap:20px; margin-bottom:16px;" }, [
    gaugeWrap,
    el("div", { style: "min-width:220px;" }, [
      el("div", { className: "kpi-label" }, "Risk Band"),
      el("div", { style: "margin:6px 0 14px;" }, el("span", { className: bandClass }, assess.risk_band)),
      el("div", { className: "kpi-label" }, "Eligibility Decision (Demo Policy)"),
      el("div", { style: "margin:6px 0 8px;" }, el("span", { className: decisionClass }, assess.decision)),
      el("div", { className: "mono", style: "font-size:1rem; font-weight:700;" }, `Suggested Limit: ${formatInr(assess.suggested_limit)}`),
      el("div", { className: "muted", style: "font-size:0.75rem; margin-top:4px;" }, "Model-based estimate for educational demonstration only, not a guarantee."),
    ]),
  ]);

  const riskReasons = assess.reason_codes.filter((r) => r.kind === "risk");
  const strengths = assess.reason_codes.filter((r) => r.kind === "strength");

  const reasonsCard = el("div", { className: "grid-2 reveal", style: "margin-bottom:16px;" }, [
    el("div", { className: "card" }, [
      el("h3", { style: "margin-top:0;" }, "Key Risk Drivers"),
      el("div", { className: "reason-list" },
        riskReasons.length
          ? riskReasons.map((r) =>
              el("div", { className: "reason-chip" }, [
                el("div", {}, [
                  el("div", { className: "reason-code-tag" }, `${r.code} · ${r.title}`),
                  el("div", { style: "font-size:0.875rem;" }, r.analyst_text),
                ]),
                r.impact_points !== null
                  ? el("span", { className: "badge badge-HIGH mono" }, `-${r.impact_points} pts`)
                  : null,
              ])
            )
          : el("p", { className: "muted" }, "No major risk drivers triggered.")
      ),
    ]),
    el("div", { className: "card" }, [
      el("h3", { style: "margin-top:0;" }, "Strengths"),
      el("div", { className: "reason-list" },
        strengths.length
          ? strengths.map((s) =>
              el("div", { className: "reason-chip strength" }, [
                el("div", {}, [
                  el("div", { className: "reason-code-tag" }, `${s.code} · ${s.title}`),
                  el("div", { style: "font-size:0.875rem;" }, s.analyst_text),
                ]),
              ])
            )
          : el("p", { className: "muted" }, "No strength signals triggered yet.")
      ),
    ]),
  ]);

  const metricsCard = el("div", { className: "card reveal", style: "margin-bottom:16px;" }, [
    el("h3", { style: "margin-top:0;" }, "6-Month Behaviour Metrics"),
    el("div", { className: "metrics-grid" },
      METRIC_INFO.map(([key, label, desc]) =>
        el("div", { className: "metric-box" }, [
          el("div", { className: "kpi-label" }, label),
          el("div", { className: "kpi-value mono", style: "font-size:1.25rem;" }, formatMetric(key, assess.engineered_metrics[key])),
          el("div", { className: "kpi-sub" }, desc),
        ])
      )
    ),
  ]);

  const chartWrap = el("div");
  renderBillPayChart(chartWrap, profile.statements);
  const chartCard = el("div", { className: "card reveal" }, [
    el("h3", { style: "margin-top:0;" }, "6-Month Bill vs Payment"),
    chartWrap,
  ]);

  analysisArea.appendChild(headerCard);
  analysisArea.appendChild(summaryCard);
  analysisArea.appendChild(reasonsCard);
  analysisArea.appendChild(metricsCard);
  analysisArea.appendChild(chartCard);
}

async function runCustomerAnalysis(rawQuery) {
  const query = String(rawQuery || "").trim();
  if (!query) {
    renderEmptyState(analysisArea, "Enter a Customer ID or Name", "Search above or click a quick-pick chip to inspect a customer.");
    return;
  }

  showSkeleton();
  try {
    let targetId = query;
    if (!/^\d+$/.test(query)) {
      const matches = await apiFetch(`/api/customers?q=${encodeURIComponent(query)}`);
      if (!matches.length) {
        renderErrorBanner(analysisArea, `Customer "${query}" not found.`);
        return;
      }
      targetId = String(matches[0].id);
    }

    const profile = await apiFetch(`/api/customers/${encodeURIComponent(targetId)}`);
    const assess = await apiFetch(`/api/customers/${encodeURIComponent(targetId)}/assess`, { method: "POST" });
    renderAnalysis(profile, assess);
  } catch (err) {
    if (err.status === 404) {
      renderErrorBanner(analysisArea, `Customer "${query}" not found.`);
    } else if (err.status === 422 && /not enough history/i.test(err.message)) {
      renderErrorBanner(analysisArea, err.message);
    } else {
      renderErrorBanner(analysisArea, err.message || "Unable to reach the server.", () => runCustomerAnalysis(query));
    }
  }
}

async function loadPortfolioKpis() {
  try {
    const summary = await apiFetch("/api/portfolio/summary");
    animateCountUp(document.getElementById("kpi-total"), summary.total_customers);
    animateCountUp(document.getElementById("kpi-low"), summary.risk_bands.LOW ?? 0);
    animateCountUp(document.getElementById("kpi-med"), summary.risk_bands.MEDIUM ?? 0);
    animateCountUp(document.getElementById("kpi-high"), summary.risk_bands.HIGH ?? 0);
    const kpiFlags = document.getElementById("kpi-flags");
    if (kpiFlags) animateCountUp(kpiFlags, summary.open_flags ?? 0);
    const kpiRising = document.getElementById("kpi-rising");
    if (kpiRising) animateCountUp(kpiRising, summary.rising_risk_count ?? 0);
    const kpiCost = document.getElementById("kpi-cost");
    if (kpiCost && summary.expected_cost !== null && summary.expected_cost !== undefined) {
      kpiCost.textContent = formatInr(summary.expected_cost, { minimumFractionDigits: 0, maximumFractionDigits: 0 });
    }

    const wlBox = document.getElementById("workbench-watchlist");
    if (wlBox) {
      wlBox.textContent = "";
      const topWl = summary.top_rising || [];
      if (!topWl.length) {
        wlBox.appendChild(el("p", { className: "muted", style: "margin:0;" }, "No watchlist entries yet."));
      } else {
        wlBox.appendChild(
          el("div", { className: "reason-list" },
            topWl.map((w) =>
              el("div", { className: "reason-chip" }, [
                el("div", {}, [
                  el("div", { style: "display:flex; gap:6px; align-items:center;" }, [
                    el("span", { className: `badge tier-${w.tier}` }, `${w.tier} · ${w.score}`),
                    el("a", { href: `/customer.html?id=${w.customer_id}`, style: "font-weight:600;" }, `${w.full_name} (#${w.customer_id})`),
                  ]),
                  el("div", { style: "font-size:0.8125rem; margin-top:4px;" }, w.reason),
                ]),
              ])
            )
          )
        );
      }
    }

    const flagsBox = document.getElementById("workbench-open-flags");
    if (flagsBox) {
      flagsBox.textContent = "";
      const recent = summary.recent_open_flags || [];
      if (!recent.length) {
        flagsBox.appendChild(el("p", { className: "muted", style: "margin:0;" }, "No open review flags right now."));
      } else {
        flagsBox.appendChild(
          el("div", { className: "reason-list" },
            recent.map((f) =>
              el("div", { className: "reason-chip" }, [
                el("div", {}, [
                  el("div", { style: "display:flex; gap:6px; align-items:center;" }, [
                    el("span", { className: `badge severity-${f.severity}` }, f.severity.toUpperCase()),
                    el("a", { href: `/customer.html?id=${f.customer_id}`, style: "font-weight:600;" }, `${f.customer_name} (#${f.customer_id})`),
                  ]),
                  el("div", { style: "font-size:0.8125rem; margin-top:4px;" }, f.detail),
                ]),
                el("span", { className: "mono", style: "font-size:0.75rem;" }, f.flag_code),
              ])
            )
          )
        );
      }
    }

    for (const band of ["LOW", "MEDIUM", "HIGH"]) {
      const cid = summary.sample_ids && summary.sample_ids[band];
      if (cid) {
        quickPicksEl.appendChild(
          el("button", {
            type: "button", className: "chip-btn",
            onClick: () => {
              searchInput.value = String(cid);
              suggestionsBox.classList.add("hidden");
              runCustomerAnalysis(cid);
            },
          }, `${band} #${cid}`)
        );
      }
    }
  } catch (_) {
    // Keep default dashes if summary fails
  }
}

searchInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  const q = searchInput.value.trim();
  if (!q) {
    renderSuggestions([]);
    return;
  }
  debounceTimer = setTimeout(async () => {
    try {
      const items = await apiFetch(`/api/customers?q=${encodeURIComponent(q)}`);
      renderSuggestions(items);
    } catch (_) {
      renderSuggestions([]);
    }
  }, 250);
});

searchInput.addEventListener("keydown", (e) => {
  if (suggestionsBox.classList.contains("hidden") || !suggestionItems.length) return;
  if (e.key === "ArrowDown") {
    e.preventDefault();
    activeIdx = (activeIdx + 1) % suggestionItems.length;
    highlightSuggestion();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    activeIdx = (activeIdx - 1 + suggestionItems.length) % suggestionItems.length;
    highlightSuggestion();
  } else if (e.key === "Enter" && activeIdx >= 0) {
    e.preventDefault();
    const chosen = suggestionItems[activeIdx];
    searchInput.value = String(chosen.id);
    suggestionsBox.classList.add("hidden");
    runCustomerAnalysis(chosen.id);
  } else if (e.key === "Escape") {
    suggestionsBox.classList.add("hidden");
  }
});

searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  suggestionsBox.classList.add("hidden");
  runCustomerAnalysis(searchInput.value);
});

document.addEventListener("click", (e) => {
  if (!e.target.closest(".search-wrap")) suggestionsBox.classList.add("hidden");
});

(async () => {
  const navData = await initNav();
  brandInfo = navData.brand || brandInfo;
  renderEmptyState(analysisArea, "Ready to Analyze", "Search a customer ID or name above, or choose a quick-pick chip.");
  await loadPortfolioKpis();
})();

