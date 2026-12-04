/**
 * components.js - Safe DOM builders, deterministic SVG avatars, gauge, card visual & SVG charts.
 * Never inserts raw API strings into innerHTML.
 */

const SVG_NS = "http://www.w3.org/2000/svg";
import { formatInr } from "./currency.js";

/** Create a DOM element safely using textContent for strings. */
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "className") node.className = v;
    else if (k.startsWith("on") && typeof v === "function") {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else if (v !== null && v !== undefined) {
      node.setAttribute(k, String(v));
    }
  }
  for (const child of Array.isArray(children) ? children : [children]) {
    if (child === null || child === undefined) continue;
    node.appendChild(
      typeof child === "string" || typeof child === "number"
        ? document.createTextNode(String(child))
        : child
    );
  }
  return node;
}

function svgEl(tag, attrs = {}, children = []) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== null && v !== undefined) node.setAttribute(k, String(v));
  }
  for (const child of Array.isArray(children) ? children : [children]) {
    if (child) node.appendChild(child);
  }
  return node;
}

const AVATAR_PALETTES = [
  ["#1E3A8A", "#93C5FD"], ["#0D9488", "#99F6E4"], ["#6D28D9", "#DDD6FE"],
  ["#B45309", "#FDE68A"], ["#BE123C", "#FECDD3"], ["#0369A1", "#BAE6FD"],
  ["#15803D", "#BBF7D0"], ["#4338CA", "#C7D2FE"], ["#0F766E", "#A7F3D0"],
  ["#7C2D12", "#FED7AA"], ["#334155", "#CBD5E1"], ["#9333EA", "#F3E8FF"],
];

/** Deterministic illustrated SVG avatar from avatarKey + fullName (12+ looks). */
export function createAvatarSvg(avatarKey = "avatar-01", fullName = "Customer", size = 44) {
  let hash = 0;
  const seed = `${avatarKey}:${fullName}`;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  const [bg, fg] = AVATAR_PALETTES[hash % AVATAR_PALETTES.length];
  const variant = hash % 4;

  const svg = svgEl("svg", {
    viewBox: "0 0 48 48", width: size, height: size,
    role: "img", "aria-label": `${fullName} avatar`,
    style: "border-radius: 50%; flex-shrink: 0;",
  });
  svg.appendChild(svgEl("rect", { x: 0, y: 0, width: 48, height: 48, rx: 24, fill: bg }));
  // Shoulders
  svg.appendChild(svgEl("path", { d: "M10 44c2-9 26-9 28 0", fill: fg, opacity: "0.9" }));
  // Head
  svg.appendChild(svgEl("circle", { cx: 24, cy: 20, r: 8.5, fill: "#FFF7ED" }));
  // Hair / cap variants
  if (variant === 0) {
    svg.appendChild(svgEl("path", { d: "M15.5 19c0-6 17-6 17 0-2-3-15-3-17 0Z", fill: "#1E293B" }));
  } else if (variant === 1) {
    svg.appendChild(svgEl("circle", { cx: 24, cy: 13, r: 5, fill: "#334155" }));
  } else if (variant === 2) {
    svg.appendChild(svgEl("path", { d: "M14 21c1-9 19-9 20 0v6h-3v-5c-3-2-11-2-14 0v5h-3v-6Z", fill: "#0F172A" }));
  } else {
    svg.appendChild(svgEl("path", { d: "M15 17h18l-2-5H17l-2 5Z", fill: fg }));
  }
  // Eyes
  svg.appendChild(svgEl("circle", { cx: 21, cy: 20.5, r: 1.1, fill: "#0F172A" }));
  svg.appendChild(svgEl("circle", { cx: 27, cy: 20.5, r: 1.1, fill: "#0F172A" }));
  return svg;
}

/** Semicircular animated SVG risk gauge. */
export function renderRiskGauge(container, riskPercent, riskBand) {
  container.textContent = "";
  const pct = Math.max(0, Math.min(100, Number(riskPercent) || 0));
  const colorMap = { LOW: "var(--sem-low)", MEDIUM: "var(--sem-medium)", HIGH: "var(--sem-high)" };
  const strokeColor = colorMap[riskBand] || "var(--color-primary)";
  const arcLen = 251.2; // pi * 80
  const offset = arcLen * (1 - pct / 100);

  const svg = svgEl("svg", { viewBox: "0 0 200 120", width: "210", height: "126", role: "img", "aria-label": `Risk ${pct}%` });
  svg.appendChild(svgEl("path", {
    d: "M 20 100 A 80 80 0 0 1 180 100",
    fill: "none", stroke: "var(--border)", "stroke-width": "16", "stroke-linecap": "round",
  }));
  const fgArc = svgEl("path", {
    d: "M 20 100 A 80 80 0 0 1 180 100",
    fill: "none", stroke: strokeColor, "stroke-width": "16", "stroke-linecap": "round",
    "stroke-dasharray": arcLen, "stroke-dashoffset": arcLen,
    style: "transition: stroke-dashoffset 600ms ease-out;",
  });
  svg.appendChild(fgArc);
  const label = svgEl("text", { x: "100", y: "88", "text-anchor": "middle", fill: "var(--text-primary)", "font-size": "24", "font-weight": "700" });
  label.textContent = `${pct.toFixed(1)}%`;
  svg.appendChild(label);
  const sub = svgEl("text", { x: "100", y: "106", "text-anchor": "middle", fill: "var(--text-secondary)", "font-size": "11" });
  sub.textContent = "Default Risk";
  svg.appendChild(sub);

  container.appendChild(svg);
  requestAnimationFrame(() => {
    fgArc.setAttribute("stroke-dashoffset", String(offset));
  });
}

/** Credit-card visual showing fictional brand and last 4 digits only. */
export function renderCardVisual(container, customer, bankName = "Kestrel Trust Bank") {
  container.textContent = "";
  const card = el("div", { className: "card-visual" }, [
    el("div", { className: "card-visual-top" }, [
      el("span", {}, bankName),
      el("span", { className: "mono" }, customer.status.toUpperCase()),
    ]),
    el("div", { className: "card-visual-num" }, `•••• •••• •••• ${customer.card_last4}`),
    el("div", { className: "card-visual-bottom" }, [
      el("span", {}, customer.full_name),
      el("span", { className: "mono" }, formatInr(customer.credit_limit, { minimumFractionDigits: 0, maximumFractionDigits: 0 })),
    ]),
  ]);
  container.appendChild(card);
}

/** 6-month grouped SVG bar chart (Bill vs Paid). */
export function renderBillPayChart(container, statementsDesc) {
  container.textContent = "";
  const stmts = [...statementsDesc].slice(0, 6).reverse(); // oldest -> newest
  if (!stmts.length) return;

  const maxVal = Math.max(1, ...stmts.flatMap((s) => [Math.max(0, s.bill_amount), s.amount_paid]));
  const w = 520; const h = 210; const padL = 48; const padB = 34; const plotH = h - padB - 18;
  const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, style: "width: 100%; max-width: 560px; height: auto;" });

  // Baseline
  svg.appendChild(svgEl("line", { x1: padL, y1: h - padB, x2: w - 10, y2: h - padB, stroke: "var(--border)" }));

  const groupW = (w - padL - 20) / stmts.length;
  stmts.forEach((s, i) => {
    const x0 = padL + i * groupW + 10;
    const barW = Math.max(10, groupW * 0.32);
    const billH = (Math.max(0, s.bill_amount) / maxVal) * plotH;
    const paidH = (Math.max(0, s.amount_paid) / maxVal) * plotH;

    const billBar = svgEl("rect", {
      x: x0, y: h - padB - billH, width: barW, height: billH, rx: 3, fill: "var(--color-primary)",
    });
    const billTip = svgEl("title");
    billTip.textContent = `${String(s.statement_month).slice(0, 7)} Billed: ${formatInr(s.bill_amount)}`;
    billBar.appendChild(billTip);
    svg.appendChild(billBar);

    const paidBar = svgEl("rect", {
      x: x0 + barW + 4, y: h - padB - paidH, width: barW, height: paidH, rx: 3, fill: "var(--color-accent)",
    });
    const paidTip = svgEl("title");
    paidTip.textContent = `${String(s.statement_month).slice(0, 7)} Paid: ${formatInr(s.amount_paid)}`;
    paidBar.appendChild(paidTip);
    svg.appendChild(paidBar);

    const lbl = svgEl("text", {
      x: x0 + barW, y: h - 14, "text-anchor": "middle", fill: "var(--text-secondary)", "font-size": "10",
    });
    lbl.textContent = String(s.statement_month).slice(0, 7);
    svg.appendChild(lbl);
  });

  const legend = el("div", { style: "display:flex; gap:16px; font-size:0.75rem; margin-top:6px;", className: "muted" }, [
    el("span", {}, "■ Billed"),
    el("span", { style: "color: var(--color-accent);" }, "■ Paid"),
  ]);
  container.appendChild(svg);
  container.appendChild(legend);
}

/** Empty-state illustration (inline SVG). */
export function renderEmptyState(container, title, subtitle) {
  container.textContent = "";
  const svg = svgEl("svg", { viewBox: "0 0 80 80", width: 64, height: 64, "aria-hidden": "true" }, [
    svgEl("circle", { cx: 36, cy: 36, r: 22, fill: "var(--bg-subtle)", stroke: "var(--border)", "stroke-width": 2 }),
    svgEl("line", { x1: 52, y1: 52, x2: 68, y2: 68, stroke: "var(--color-primary)", "stroke-width": 4, "stroke-linecap": "round" }),
  ]);
  container.appendChild(
    el("div", { className: "empty-state" }, [
      svg,
      el("h3", { style: "margin: 12px 0 4px; color: var(--text-primary);" }, title),
      el("p", { style: "margin: 0;" }, subtitle),
    ])
  );
}

/** Error banner with optional Retry button. */
export function renderErrorBanner(container, message, onRetry = null) {
  container.textContent = "";
  const children = [el("span", {}, message)];
  if (onRetry) {
    children.push(el("button", { className: "btn btn-secondary btn-sm", type: "button", onClick: onRetry }, "Retry"));
  }
  container.appendChild(el("div", { className: "error-banner", role: "alert" }, children));
}

/** SVG line chart of risk probability (%) over time with hover tooltips. */
export function renderRiskLineChart(container, assessmentsDesc) {
  container.textContent = "";
  const items = [...assessmentsDesc].reverse(); // oldest -> newest
  if (!items.length) {
    container.appendChild(el("p", { className: "muted" }, "No assessment history yet."));
    return;
  }

  const w = 540; const h = 190; const padL = 42; const padR = 16; const padT = 18; const padB = 30;
  const plotW = w - padL - padR; const plotH = h - padT - padB;
  const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, style: "width:100%; max-width:600px; height:auto;" });

  svg.appendChild(svgEl("line", { x1: padL, y1: padT + plotH, x2: w - padR, y2: padT + plotH, stroke: "var(--border)" }));
  svg.appendChild(svgEl("line", { x1: padL, y1: padT, x2: padL, y2: padT + plotH, stroke: "var(--border)" }));

  const points = items.map((a, idx) => {
    const x = items.length === 1 ? padL + plotW / 2 : padL + (idx / (items.length - 1)) * plotW;
    const pct = Math.max(0, Math.min(100, Number(a.risk_probability) * 100));
    const y = padT + plotH - (pct / 100) * plotH;
    return { x, y, pct, label: String(a.run_at).slice(0, 16).replace("T", " "), band: a.risk_band };
  });

  if (points.length > 1) {
    const d = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
    svg.appendChild(svgEl("path", { d, fill: "none", stroke: "var(--color-primary)", "stroke-width": 2.5 }));
  }

  points.forEach((p) => {
    const dot = svgEl("circle", { cx: p.x, cy: p.y, r: 5, fill: "var(--color-accent)", stroke: "var(--bg-surface)", "stroke-width": 2 });
    const tip = svgEl("title");
    tip.textContent = `${p.label}: ${p.pct.toFixed(1)}% (${p.band})`;
    dot.appendChild(tip);
    svg.appendChild(dot);
  });

  const y100 = svgEl("text", { x: 6, y: padT + 6, fill: "var(--text-secondary)", "font-size": "10" });
  y100.textContent = "100%";
  svg.appendChild(y100);
  const y0 = svgEl("text", { x: 14, y: padT + plotH, fill: "var(--text-secondary)", "font-size": "10" });
  y0.textContent = "0%";
  svg.appendChild(y0);

  container.appendChild(svg);
}

/** Smooth number count-up respecting prefers-reduced-motion. */
export function animateCountUp(node, targetValue, formatter = (n) => String(Math.round(n))) {
  if (!node) return;
  const target = Number(targetValue);
  if (!Number.isFinite(target) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    node.textContent = formatter(targetValue);
    return;
  }
  const duration = 350;
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration);
    node.textContent = formatter(target * t);
    if (t < 1) requestAnimationFrame(step);
    else node.textContent = formatter(target);
  };
  requestAnimationFrame(step);
}

/** Toast notification helper. */
export function showToast(message, variant = "success") {
  let box = document.getElementById("toast-container");
  if (!box) {
    box = el("div", { id: "toast-container", className: "toast-container", "aria-live": "polite" });
    document.body.appendChild(box);
  }
  const item = el("div", { className: `toast toast-${variant}`, role: "status" }, message);
  box.appendChild(item);
  setTimeout(() => item.remove(), 3200);
}

