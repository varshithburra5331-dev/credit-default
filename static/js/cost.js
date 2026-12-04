/**
 * cost.js - Interactive Cost Lab (FN/FP ratio, Threshold-vs-Cost SVG, PR SVG, Strategy Table).
 */

import { apiFetch } from "./api.js";
import { el, renderErrorBanner } from "./components.js";
import { initNav } from "./nav.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const fnRange = document.getElementById("fn-range");
const fpRange = document.getElementById("fp-range");
const fnValEl = document.getElementById("fn-val");
const fpValEl = document.getElementById("fp-val");
const ratioEl = document.getElementById("ratio-display");
const summaryEl = document.getElementById("cost-summary");
const costChartEl = document.getElementById("cost-curve-chart");
const prChartEl = document.getElementById("pr-curve-chart");
const tableWrapEl = document.getElementById("strategy-table-wrap");

let timer = null;

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
}

function renderCostCurveChart(data) {
  costChartEl.textContent = "";
  const pts = data.curve;
  const maxCost = Math.max(0.01, ...pts.flatMap((p) => [p.validation_cost_per_client, p.test_cost_per_client]));
  const w = 520; const h = 230; const padL = 44; const padR = 16; const padT = 18; const padB = 30;
  const plotW = w - padL - padR; const plotH = h - padT - padB;
  const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, style: "width:100%; height:auto;" });

  svg.appendChild(svgEl("line", { x1: padL, y1: padT + plotH, x2: w - padR, y2: padT + plotH, stroke: "var(--border)" }));
  svg.appendChild(svgEl("line", { x1: padL, y1: padT, x2: padL, y2: padT + plotH, stroke: "var(--border)" }));

  const toX = (t) => padL + t * plotW;
  const toY = (c) => padT + plotH - (c / maxCost) * plotH;

  const valPath = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${toX(p.threshold)} ${toY(p.validation_cost_per_client)}`).join(" ");
  const testPath = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${toX(p.threshold)} ${toY(p.test_cost_per_client)}`).join(" ");

  svg.appendChild(svgEl("path", { d: valPath, fill: "none", stroke: "var(--color-primary)", "stroke-width": 2.5 }));
  svg.appendChild(svgEl("path", { d: testPath, fill: "none", stroke: "var(--color-accent)", "stroke-width": 2, "stroke-dasharray": "5 4" }));

  // Mark best_threshold & f1_threshold
  const markLine = (t, color, label) => {
    const x = toX(t);
    svg.appendChild(svgEl("line", { x1: x, y1: padT, x2: x, y2: padT + plotH, stroke: color, "stroke-width": 1.5, "stroke-dasharray": "3 3" }));
    const txt = svgEl("text", { x: x + 4, y: padT + 12, fill: color, "font-size": "10", "font-weight": "700" });
    txt.textContent = `${label} (${t.toFixed(2)})`;
    svg.appendChild(txt);
  };
  markLine(data.best_threshold, "var(--sem-low)", "Best");
  markLine(data.f1_threshold, "var(--sem-medium)", "F1");

  costChartEl.appendChild(svg);
  costChartEl.appendChild(
    el("div", { className: "muted", style: "display:flex; gap:14px; font-size:0.75rem; margin-top:6px;" }, [
      el("span", {}, "— Validation Cost/Client"),
      el("span", { style: "color:var(--color-accent);" }, "- - Test Cost/Client"),
    ])
  );
}

function renderPrChart(data) {
  prChartEl.textContent = "";
  const pts = data.pr_curve;
  const w = 520; const h = 230; const padL = 44; const padR = 16; const padT = 18; const padB = 30;
  const plotW = w - padL - padR; const plotH = h - padT - padB;
  const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, style: "width:100%; height:auto;" });

  svg.appendChild(svgEl("line", { x1: padL, y1: padT + plotH, x2: w - padR, y2: padT + plotH, stroke: "var(--border)" }));
  svg.appendChild(svgEl("line", { x1: padL, y1: padT, x2: padL, y2: padT + plotH, stroke: "var(--border)" }));

  const toX = (r) => padL + r * plotW;
  const toY = (p) => padT + plotH - p * plotH;

  const sorted = [...pts].sort((a, b) => a.recall - b.recall);
  const d = sorted.map((p, i) => `${i === 0 ? "M" : "L"} ${toX(p.recall)} ${toY(p.precision)}`).join(" ");
  svg.appendChild(svgEl("path", { d, fill: "none", stroke: "var(--color-primary)", "stroke-width": 2.5 }));

  const ops = [
    [data.best_threshold, "var(--sem-low)", "Best"],
    [data.f1_threshold, "var(--sem-medium)", "F1"],
    [0.50, "var(--sem-high)", "0.50"],
  ];
  ops.forEach(([t, color, lbl]) => {
    const pt = pts.find((x) => Math.abs(x.threshold - t) < 0.005);
    if (!pt) return;
    const dot = svgEl("circle", { cx: toX(pt.recall), cy: toY(pt.precision), r: 5, fill: color });
    const tip = svgEl("title");
    tip.textContent = `${lbl} (${t.toFixed(2)}): Precision ${(pt.precision * 100).toFixed(1)}%, Recall ${(pt.recall * 100).toFixed(1)}%`;
    dot.appendChild(tip);
    svg.appendChild(dot);
  });

  prChartEl.appendChild(svg);
  prChartEl.appendChild(el("div", { className: "muted", style: "font-size:0.75rem; margin-top:6px;" }, "X: Recall (0–1) · Y: Precision (0–1). Hover operating points for details."));
}

function renderStrategyTable(strategies) {
  tableWrapEl.textContent = "";
  tableWrapEl.appendChild(
    el("div", { className: "table-wrap" }, [
      el("table", { className: "data-table" }, [
        el("thead", {}, el("tr", {}, ["Strategy", "Threshold", "TP", "FP", "FN", "TN", "Total Cost", "Cost/Client", "Precision", "Recall"].map((h) => el("th", {}, h)))),
        el("tbody", {},
          strategies.map((s) =>
            el("tr", { style: s.strategy === "Cost-optimal threshold" ? "font-weight:700; background:var(--sem-low-bg);" : "" }, [
              el("td", {}, s.strategy),
              el("td", { className: "mono" }, s.threshold > 1 ? "—" : s.threshold.toFixed(2)),
              el("td", { className: "mono" }, String(s.tp)),
              el("td", { className: "mono" }, String(s.fp)),
              el("td", { className: "mono" }, String(s.fn)),
              el("td", { className: "mono" }, String(s.tn)),
              el("td", { className: "mono" }, s.total_cost.toLocaleString()),
              el("td", { className: "mono" }, s.cost_per_client.toFixed(3)),
              el("td", { className: "mono" }, `${(s.precision * 100).toFixed(1)}%`),
              el("td", { className: "mono" }, `${(s.recall * 100).toFixed(1)}%`),
            ])
          )
        ),
      ]),
    ])
  );
}

async function refreshCostLab() {
  const fn = Number(fnRange.value);
  const fp = Number(fpRange.value);
  fnValEl.textContent = String(fn);
  fpValEl.textContent = String(fp);
  ratioEl.textContent = `${(fn / fp).toFixed(1)} : 1`;

  try {
    const data = await apiFetch(`/api/cost/curve?fn=${encodeURIComponent(fn)}&fp=${encodeURIComponent(fp)}`);
    summaryEl.textContent = data.summary_text;
    renderCostCurveChart(data);
    renderPrChart(data);
    renderStrategyTable(data.strategies);
  } catch (err) {
    renderErrorBanner(tableWrapEl, err.message || "Unable to compute Cost Lab.", refreshCostLab);
  }
}

const scheduleRefresh = () => {
  clearTimeout(timer);
  timer = setTimeout(refreshCostLab, 120);
};
fnRange.addEventListener("input", scheduleRefresh);
fpRange.addEventListener("input", scheduleRefresh);

(async () => {
  await initNav();
  await refreshCostLab();
})();
