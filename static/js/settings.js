/**
 * settings.js - Admin Settings editor (save/reset per section) and Add Customer form.
 */

import { apiFetch } from "./api.js";
import { el, renderErrorBanner, showToast } from "./components.js";
import { inrToBase } from "./currency.js";
import { getReviewerName, initNav } from "./nav.js";

const grid = document.getElementById("settings-grid");
const addForm = document.getElementById("add-customer-form");
const addFeedback = document.getElementById("add-cust-feedback");

const SETTING_META = {
  eligibility_policy: {
    title: "Eligibility Policy", fields: [
      ["max_months_late", "Max Months Late (0–6)", "number", 0, 6, 1],
      ["max_utilization", "Max Utilization (0.05–2.0)", "number", 0.05, 2, 0.05],
      ["severe_pay_status", "Severe Pay Status (1–9)", "number", 1, 9, 1],
      ["increase_percent", "Limit Increase % (0–200)", "number", 0, 200, 1],
    ]
  },
  risk_bands: {
    title: "Risk Bands", fields: [
      ["threshold", "High-Risk Threshold (0.05–0.95)", "number", 0.05, 0.95, 0.01],
      ["low_cutoff", "Medium-Risk Cutoff (0.01–0.90)", "number", 0.01, 0.90, 0.01],
    ]
  },
  minimum_due_percent: { title: "Minimum Due Percent", scalar: true, min: 1, max: 100, step: 0.5 },
  cost_model: {
    title: "Cost Model (Demo Ratio)", fields: [
      ["fn", "Missed Defaulter Cost (FN)", "number", 0.1, 1000, 0.5],
      ["fp", "False Alarm Cost (FP)", "number", 0.1, 1000, 0.5],
      ["unit_value", "Unit Value (₹)", "number", 1, 1000000, 100],
    ]
  },
  watchlist_weights: {
    title: "Watchlist Weights", fields: [
      ["status_worsening", "Status Worsening (0–1)", "number", 0, 1, 0.05],
      ["usage_growth", "Usage Growth (0–1)", "number", 0, 1, 0.05],
      ["payment_decline", "Payment Decline (0–1)", "number", 0, 1, 0.05],
      ["risk_change", "Risk Change (0–1)", "number", 0, 1, 0.05],
    ]
  },
  advisor_config: {
    title: "Advisor Assumptions", fields: [
      ["usage_cap", "Usage Cap (0.05–1.0)", "number", 0.05, 1, 0.05],
      ["horizon_months", "Horizon Months (1–24)", "number", 1, 24, 1],
    ]
  },
  flag_rules: { title: "Flag Rules (JSON)", jsonMode: true },
};

function buildSettingCard(item) {
  const key = item.setting_key;
  const meta = SETTING_META[key] || { title: key, jsonMode: true };
  const val = item.setting_value;
  const inputs = {};
  let jsonArea = null;

  const bodyNodes = [];
  if (meta.scalar) {
    const inp = el("input", { type: "number", className: "nav-select", value: String(val), min: meta.min, max: meta.max, step: meta.step, style: "width:100%; margin-top:4px;" });
    inputs._scalar = inp;
    bodyNodes.push(el("label", { className: "kpi-label" }, ["Minimum Due %", inp]));
  } else if (meta.jsonMode) {
    jsonArea = el("textarea", { className: "nav-select mono", rows: "7", style: "width:100%; font-size:0.75rem;" }, JSON.stringify(val, null, 2));
    bodyNodes.push(jsonArea);
  } else {
    meta.fields.forEach(([fKey, label, type, min, max, step]) => {
      const inp = el("input", { type, className: "nav-select", value: String(val[fKey] ?? ""), min, max, step, style: "width:100%; margin-top:4px;" });
      inputs[fKey] = inp;
      bodyNodes.push(el("label", { className: "kpi-label" }, [label, inp]));
    });
  }

  const msgEl = el("div", { style: "font-size:0.8125rem; margin-top:8px;" });
  const stampEl = el("div", { className: "muted mono", style: "font-size:0.75rem; margin-bottom:10px;" },
    `Last changed: ${String(item.updated_at).slice(0, 16).replace("T", " ")} by ${item.updated_by || "schema"}`);

  const saveBtn = el("button", {
    type: "button", className: "btn btn-primary btn-sm",
    onClick: async () => {
      msgEl.textContent = "";
      let nextVal;
      try {
        if (meta.scalar) nextVal = Number(inputs._scalar.value);
        else if (meta.jsonMode) nextVal = JSON.parse(jsonArea.value);
        else {
          nextVal = {};
          for (const [k, inp] of Object.entries(inputs)) nextVal[k] = Number(inp.value);
        }
        const updated = await apiFetch(`/api/settings/${key}`, {
          method: "PUT",
          headers: { "X-Reviewer-Name": getReviewerName() },
          body: JSON.stringify({ value: nextVal, updated_by: getReviewerName() }),
        });
        stampEl.textContent = `Last changed: ${String(updated.updated_at).slice(0, 16).replace("T", " ")} by ${updated.updated_by}`;
        msgEl.style.color = "var(--sem-low)";
        msgEl.textContent = "Saved! Applies to the next assessment.";
        showToast(`${meta.title} saved.`);
      } catch (err) {
        msgEl.style.color = "var(--sem-high)";
        msgEl.textContent = err.message || "Invalid value.";
      }
    },
  }, "Save");

  const resetBtn = el("button", {
    type: "button", className: "btn btn-secondary btn-sm",
    onClick: async () => {
      try {
        await apiFetch(`/api/settings/${key}/reset`, {
          method: "POST",
          headers: { "X-Reviewer-Name": getReviewerName() },
        });
        await loadSettings();
      } catch (err) {
        msgEl.style.color = "var(--sem-high)";
        msgEl.textContent = err.message || "Reset failed.";
      }
    },
  }, "Reset to defaults");

  return el("div", { className: "card reveal" }, [
    el("h3", { style: "margin:0 0 4px;" }, meta.title),
    stampEl,
    el("div", { style: "display:grid; gap:10px;" }, bodyNodes),
    el("div", { style: "display:flex; gap:8px; margin-top:12px;" }, [saveBtn, resetBtn]),
    msgEl,
  ]);
}

async function loadSettings() {
  grid.textContent = "";
  try {
    const data = await apiFetch("/api/settings");
    data.items.forEach((item) => grid.appendChild(buildSettingCard(item)));
  } catch (err) {
    renderErrorBanner(grid, err.message || "Unable to load settings.", loadSettings);
  }
}

addForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  addFeedback.textContent = "";
  const fd = new FormData(addForm);
  const payload = {
    full_name: String(fd.get("full_name") || "").trim(),
    email: String(fd.get("email") || "").trim() || null,
    phone: String(fd.get("phone") || "").trim() || null,
    city: String(fd.get("city") || "").trim() || null,
    sex: Number(fd.get("sex")),
    education: Number(fd.get("education")),
    marriage: Number(fd.get("marriage")),
    age: Number(fd.get("age")),
    credit_limit: inrToBase(Number(fd.get("credit_limit"))),
    card_last4: String(fd.get("card_last4") || "").trim(),
    avatar_key: String(fd.get("avatar_key") || "avatar-01").trim(),
  };
  try {
    const created = await apiFetch("/api/customers", { method: "POST", body: JSON.stringify(payload) });
    addFeedback.style.color = "var(--sem-low)";
    addFeedback.textContent = `Created customer #${created.id} (${created.full_name}). `;
    addFeedback.appendChild(el("a", { href: `/customer.html?id=${created.id}` }, "Open profile →"));
    showToast(`Created customer #${created.id}.`);
    addForm.reset();
  } catch (err) {
    addFeedback.style.color = "var(--sem-high)";
    addFeedback.textContent = err.message || "Failed to create customer.";
  }
});

(async () => {
  await initNav();
  await loadSettings();
})();
