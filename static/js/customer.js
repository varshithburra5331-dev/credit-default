/**
 * customer.js - Full Customer Profile, Latest Assessment, Statements, Timeline, and History.
 */

import { apiFetch } from "./api.js";
import { convertToInr, formatInr, inrToBase } from "./currency.js";
import {
  createAvatarSvg,
  el,
  renderBillPayChart,
  renderCardVisual,
  renderErrorBanner,
  renderRiskGauge,
  renderRiskLineChart,
  showToast,
} from "./components.js";
import { getReviewerName, initNav } from "./nav.js";

const root = document.getElementById("customer-root");
const SEED_MAX_ID = 1060;
let brandInfo = { bank_name: "Kestrel Trust Bank" };

const SEX_MAP = { 1: "Male", 2: "Female" };
const EDU_MAP = { 1: "Graduate School", 2: "University", 3: "High School", 4: "Other" };
const MAR_MAP = { 1: "Married", 2: "Single", 3: "Other" };

function formatPayStatus(code) {
  const n = Number(code);
  if (n <= -2) return "No bill / credit";
  if (n === -1) return "Paid in full";
  if (n === 0) return "Minimum paid";
  return `${n} month${n === 1 ? "" : "s"} late`;
}

function showSkeleton() {
  root.textContent = "";
  root.appendChild(
    el("div", { className: "card" }, [
      el("div", { className: "skeleton", style: "width: 40%; height: 28px; margin-bottom: 14px;" }),
      el("div", { className: "skeleton", style: "width: 100%; height: 140px; margin-bottom: 12px;" }),
      el("div", { className: "skeleton", style: "width: 75%; height: 22px;" }),
    ])
  );
}

function renderAssessmentBody(container, assess, customerId, onReassessed) {
  container.textContent = "";
  if (!assess) {
    container.appendChild(el("p", { className: "muted" }, "No assessment recorded yet."));
    return;
  }

  const gaugeWrap = el("div", { style: "display:flex; flex-direction:column; align-items:center;" });
  renderRiskGauge(gaugeWrap, Number(assess.risk_probability) * 100, assess.risk_band);

  const bandClass = `badge badge-${assess.risk_band}`;
  const decisionClass = `badge badge-${String(assess.decision).replace(" ", "_")}`;
  const snapReasons = (assess.snapshot && assess.snapshot.reason_codes) || [];
  const riskReasons = snapReasons.filter((r) => r.kind === "risk");
  const strengths = snapReasons.filter((r) => r.kind === "strength");

  const rerunBtn = el("button", {
    type: "button", className: "btn btn-primary btn-sm",
    onClick: async () => {
      rerunBtn.disabled = true;
      rerunBtn.textContent = "Running...";
      try {
        await apiFetch(`/api/customers/${customerId}/assess`, { method: "POST" });
        await onReassessed();
      } catch (err) {
        rerunBtn.disabled = false;
        rerunBtn.textContent = "Re-run assessment";
        alert(err.message);
      }
    },
  }, "Re-run assessment");

  container.appendChild(
    el("div", { style: "display:flex; flex-wrap:wrap; align-items:center; justify-content:space-around; gap:20px; margin-bottom:16px;" }, [
      gaugeWrap,
      el("div", {}, [
        el("div", { className: "kpi-label" }, "Risk Band & Eligibility (Demo Policy)"),
        el("div", { style: "display:flex; gap:8px; margin:8px 0;" }, [
          el("span", { className: bandClass }, assess.risk_band),
          el("span", { className: decisionClass }, assess.decision),
        ]),
        el("div", { className: "mono", style: "font-weight:700; margin-bottom:10px;" },
          `Suggested Limit: ${formatInr(assess.suggested_limit)}`),
        rerunBtn,
      ]),
    ])
  );

  container.appendChild(
    el("div", { className: "grid-2" }, [
      el("div", {}, [
        el("h4", { style: "margin:0 0 8px;" }, "Reason Codes (Analyst View)"),
        el("div", { className: "reason-list" },
          riskReasons.length
            ? riskReasons.map((r) =>
                el("div", { className: "reason-chip" }, [
                  el("div", {}, [
                    el("div", { className: "reason-code-tag" }, `${r.code} · ${r.title}`),
                    el("div", { style: "font-size:0.875rem;" }, r.analyst_text),
                  ]),
                  r.impact_points !== null && r.impact_points !== undefined
                    ? el("span", { className: "badge badge-HIGH mono" }, `-${r.impact_points} pts`)
                    : null,
                ])
              )
            : el("p", { className: "muted" }, "Run 'Re-run assessment' to populate reason codes.")
        ),
      ]),
      el("div", {}, [
        el("h4", { style: "margin:0 0 8px;" }, "Strengths"),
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
            : el("p", { className: "muted" }, "No strength signals in latest snapshot.")
        ),
      ]),
    ])
  );
}

function renderPage(profile, assessments) {
  root.textContent = "";
  const latestBill = profile.statements.length ? profile.statements[0].bill_amount : 0;
  const usagePct = profile.credit_limit > 0 ? ((latestBill / profile.credit_limit) * 100).toFixed(1) : "0.0";

  const isEditable = Number(profile.id) > SEED_MAX_ID;
  const editProfileWrap = el("div", { style: "margin-top:14px; display:none;" });

  const actionButtons = [
    el("a", { href: "/index.html", className: "btn btn-secondary btn-sm" }, "← Back to workbench"),
    el("a", { href: `/journey.html?id=${profile.id}`, className: "btn btn-primary btn-sm" }, "Preview as customer"),
  ];
  if (isEditable) {
    const editBtn = el("button", { type: "button", className: "btn btn-secondary btn-sm" }, "Edit customer");
    editBtn.addEventListener("click", () => {
      const hidden = editProfileWrap.style.display === "none";
      editProfileWrap.style.display = hidden ? "block" : "none";
      if (hidden) {
        profileSec.open = true;
        profileSec.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
    const deleteBtn = el("button", { type: "button", className: "btn btn-danger btn-sm" }, "Delete customer");
    deleteBtn.addEventListener("click", async () => {
      if (!window.confirm("Are you sure? This deletes the customer and all their statements, flags, and assessments.")) {
        return;
      }
      deleteBtn.disabled = true;
      try {
        await apiFetch(`/api/customers/${profile.id}`, { method: "DELETE" });
        showToast(`Customer #${profile.id} deleted.`, "success");
        window.location.href = "/index.html";
      } catch (err) {
        showToast(err.message || "Failed to delete customer.", "error");
        deleteBtn.disabled = false;
      }
    });
    actionButtons.push(editBtn, deleteBtn);
  }

  // Header
  const header = el("section", {
    className: "card reveal",
    style: "display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; margin-bottom:16px;",
  }, [
    el("div", { style: "display:flex; align-items:center; gap:16px;" }, [
      createAvatarSvg(profile.avatar_key, profile.full_name, 72),
      el("div", {}, [
        el("div", { style: "display:flex; align-items:center; gap:8px; flex-wrap:wrap;" }, [
          el("h1", { style: "margin:0; font-size:1.5rem;" }, profile.full_name),
          el("span", { className: `badge ${profile.status === "active" ? "badge-LOW" : "badge-HIGH"}` }, profile.status.toUpperCase()),
        ]),
        el("div", { className: "muted mono", style: "font-size:0.875rem; margin-top:4px;" }, `Customer ID #${profile.id}`),
        el("div", { style: "display:flex; flex-wrap:wrap; gap:8px; margin-top:8px;" }, actionButtons),
      ]),
    ]),
    (() => {
      const cardWrap = el("div");
      renderCardVisual(cardWrap, profile, brandInfo.bank_name);
      return cardWrap;
    })(),
  ]);

  // Sticky section nav
  const secNav = el("nav", { className: "section-nav", "aria-label": "Customer sections" }, [
    el("a", { href: "#sec-profile", className: "nav-link" }, "Profile"),
    el("a", { href: "#sec-assessment", className: "nav-link" }, "Latest Assessment"),
    el("a", { href: "#sec-statements", className: "nav-link" }, "Statements"),
    el("a", { href: "#sec-history", className: "nav-link" }, "History"),
    el("a", { href: "#sec-upcoming", className: "nav-link" }, "More Tools"),
  ]);

  // Profile Card (demographics shown ONLY as plain profile fields)
  const profileFields = [
    ["Email", profile.email || "—"],
    ["Phone", profile.phone || "—"],
    ["City", profile.city || "—"],
    ["Member Since", profile.opened_on || "—"],
    ["Credit Limit", formatInr(profile.credit_limit)],
    ["Current Usage", `${usagePct}%`],
    ["Age", String(profile.age)],
    ["Sex (Profile)", SEX_MAP[profile.sex] || String(profile.sex)],
    ["Education (Profile)", EDU_MAP[profile.education] || String(profile.education)],
    ["Marital Status (Profile)", MAR_MAP[profile.marriage] || String(profile.marriage)],
  ];
  if (isEditable) {
    const fnIn = el("input", { className: "input", type: "text", required: "true", value: profile.full_name || "" });
    const emIn = el("input", { className: "input", type: "email", value: profile.email || "" });
    const phIn = el("input", { className: "input", type: "text", value: profile.phone || "" });
    const ctIn = el("input", { className: "input", type: "text", value: profile.city || "" });
    const ageIn = el("input", { className: "input", type: "number", min: "18", max: "100", required: "true", value: String(profile.age) });
    const limIn = el("input", { className: "input", type: "number", step: "0.01", min: "1", required: "true", value: String(convertToInr(profile.credit_limit)) });
    const sexSel = el("select", { className: "select" }, Object.entries(SEX_MAP).map(([k, v]) => el("option", { value: k }, v)));
    sexSel.value = String(profile.sex);
    const eduSel = el("select", { className: "select" }, Object.entries(EDU_MAP).map(([k, v]) => el("option", { value: k }, v)));
    eduSel.value = String(profile.education);
    const marSel = el("select", { className: "select" }, Object.entries(MAR_MAP).map(([k, v]) => el("option", { value: k }, v)));
    marSel.value = String(profile.marriage);
    const saveProfileBtn = el("button", { type: "submit", className: "btn btn-primary btn-sm" }, "Save changes");
    const cancelProfileBtn = el("button", { type: "button", className: "btn btn-secondary btn-sm" }, "Cancel");
    cancelProfileBtn.addEventListener("click", () => { editProfileWrap.style.display = "none"; });

    const editForm = el("form", { className: "metric-box", style: "display:flex; flex-direction:column; gap:12px;" }, [
      el("h4", { style: "margin:0;" }, "Edit Customer Details"),
      el("div", { className: "kv-grid" }, [
        el("div", {}, [el("label", { className: "kpi-label" }, "Full Name"), fnIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Email"), emIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Phone"), phIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "City"), ctIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Age"), ageIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Credit Limit (INR)"), limIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Sex"), sexSel]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Education"), eduSel]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Marital Status"), marSel]),
      ]),
      el("div", { style: "display:flex; gap:8px;" }, [saveProfileBtn, cancelProfileBtn]),
    ]);
    editForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      saveProfileBtn.disabled = true;
      try {
        await apiFetch(`/api/customers/${profile.id}`, {
          method: "PUT",
          body: JSON.stringify({
            full_name: fnIn.value.trim(),
            email: emIn.value.trim() || null,
            phone: phIn.value.trim() || null,
            city: ctIn.value.trim() || null,
            age: Number(ageIn.value),
            credit_limit: inrToBase(Number(limIn.value)),
            sex: Number(sexSel.value),
            education: Number(eduSel.value),
            marriage: Number(marSel.value),
          }),
        });
        showToast("Customer profile updated.", "success");
        await loadCustomer();
      } catch (err) {
        showToast(err.message || "Failed to update customer.", "error");
        saveProfileBtn.disabled = false;
      }
    });
    editProfileWrap.appendChild(editForm);
  }

  const profileSec = el("details", { id: "sec-profile", className: "card reveal", open: "", style: "margin-bottom:16px;" }, [
    el("summary", {}, "Customer Profile"),
    editProfileWrap,
    el("div", { className: "kv-grid", style: "margin-top:14px;" },
      profileFields.map(([k, v]) =>
        el("div", { className: "metric-box" }, [
          el("div", { className: "kpi-label" }, k),
          el("div", { style: "font-weight:600; margin-top:4px; word-break:break-word;" }, v),
        ])
      )
    ),
  ]);

  // Latest Assessment Section
  const assessBody = el("div", { style: "margin-top:14px;" });
  const assessSec = el("details", { id: "sec-assessment", className: "card reveal", open: "", style: "margin-bottom:16px;" }, [
    el("summary", {}, "Latest Risk Assessment"),
    assessBody,
  ]);
  const refreshAssessments = async () => {
    const updated = await apiFetch(`/api/customers/${profile.id}/assessments`);
    renderAssessmentBody(assessBody, updated[0], profile.id, refreshAssessments);
    renderHistoryBody(historyBody, updated);
  };
  renderAssessmentBody(assessBody, assessments[0], profile.id, refreshAssessments);

  // Statements + Outstanding Dues + Chart + Timeline
  const latestDue = profile.statements.length
    ? Math.max(0, Number(profile.statements[0].bill_amount) - Number(profile.statements[0].amount_paid))
    : 0;
  const sixMonthDue = profile.statements
    .slice(0, 6)
    .reduce((acc, s) => acc + Math.max(0, Number(s.bill_amount) - Number(s.amount_paid)), 0);

  const duesRow = el("div", { className: "kpi-grid", style: "margin:14px 0 0;" }, [
    el("div", { className: "metric-box" }, [
      el("div", { className: "kpi-label" }, "Latest Outstanding Dues"),
      el("div", { className: "kpi-value mono", style: "font-size:1.25rem;" }, formatInr(latestDue)),
      el("div", { className: "kpi-sub" }, "Latest bill minus amount paid"),
    ]),
    el("div", { className: "metric-box" }, [
      el("div", { className: "kpi-label" }, "6-Month Total Outstanding"),
      el("div", { className: "kpi-value mono", style: "font-size:1.25rem;" }, formatInr(sixMonthDue)),
      el("div", { className: "kpi-sub" }, "Sum of unpaid balances over 6 months"),
    ]),
  ]);

  const chartWrap = el("div", { style: "margin:16px 0;" });
  renderBillPayChart(chartWrap, profile.statements);

  const timelineWrap = el("div", { className: "timeline" },
    profile.statements.slice(0, 6).map((s) =>
      el("div", { className: `timeline-item ${s.pay_status > 0 ? "late" : "ok"}` }, [
        el("div", { className: "mono", style: "font-size:0.75rem; font-weight:700;" }, String(s.statement_month).slice(0, 7)),
        el("div", { style: "font-size:0.8125rem; margin-top:4px;" }, s.pay_status_label || formatPayStatus(s.pay_status)),
      ])
    )
  );

  const editStmtWrap = el("div", { style: "margin-top:14px; display:none;" });
  const openStatementEditor = (stmt) => {
    editStmtWrap.textContent = "";
    editStmtWrap.style.display = "block";
    const monthIn = el("input", { className: "input", type: "month", required: "true", value: String(stmt.statement_month).slice(0, 7) });
    const billIn = el("input", { className: "input", type: "number", step: "0.01", required: "true", value: String(convertToInr(stmt.bill_amount)) });
    const paidIn = el("input", { className: "input", type: "number", step: "0.01", min: "0", required: "true", value: String(convertToInr(stmt.amount_paid)) });
    const saveStmtBtn = el("button", { type: "submit", className: "btn btn-primary btn-sm" }, "Save statement");
    const cancelStmtBtn = el("button", { type: "button", className: "btn btn-secondary btn-sm" }, "Cancel");
    cancelStmtBtn.addEventListener("click", () => { editStmtWrap.style.display = "none"; });

    const stmtForm = el("form", { className: "metric-box", style: "display:flex; flex-direction:column; gap:12px;" }, [
      el("h4", { style: "margin:0;" }, `Edit Statement (${String(stmt.statement_month).slice(0, 7)})`),
      el("div", { className: "kv-grid" }, [
        el("div", {}, [el("label", { className: "kpi-label" }, "Month"), monthIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Bill Amount (INR)"), billIn]),
        el("div", {}, [el("label", { className: "kpi-label" }, "Amount Paid (INR)"), paidIn]),
      ]),
      el("div", { style: "display:flex; gap:8px;" }, [saveStmtBtn, cancelStmtBtn]),
    ]);
    stmtForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      saveStmtBtn.disabled = true;
      try {
        await apiFetch(`/api/customers/${profile.id}/statements/${stmt.id}`, {
          method: "PUT",
          body: JSON.stringify({
            statement_month: `${monthIn.value}-01`,
            bill_amount: inrToBase(Number(billIn.value)),
            amount_paid: inrToBase(Number(paidIn.value)),
          }),
        });
        showToast("Statement updated and risk refreshed.", "success");
        await loadCustomer();
      } catch (err) {
        showToast(err.message || "Failed to update statement.", "error");
        saveStmtBtn.disabled = false;
      }
    });
    editStmtWrap.appendChild(stmtForm);
    editStmtWrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const stmtHeaders = isEditable
    ? ["Month", "Bill", "Paid", "Outstanding", "Status", "Actions"]
    : ["Month", "Bill", "Paid", "Outstanding", "Status"];

  const stmtTable = el("div", { className: "table-wrap", style: "margin-top:14px;" }, [
    el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, stmtHeaders.map((h) => el("th", {}, h)))),
      el("tbody", {},
        profile.statements.map((s) => {
          const outstanding = Math.max(0, Number(s.bill_amount) - Number(s.amount_paid));
          const cells = [
            el("td", { className: "mono" }, String(s.statement_month).slice(0, 7)),
            el("td", { className: "mono" }, formatInr(s.bill_amount)),
            el("td", { className: "mono" }, formatInr(s.amount_paid)),
            el("td", { className: "mono" }, formatInr(outstanding)),
            el("td", {}, s.pay_status_label || formatPayStatus(s.pay_status)),
          ];
          if (isEditable) {
            const editRowBtn = el("button", { type: "button", className: "btn btn-secondary btn-sm", title: "Edit statement" }, "✎ Edit");
            editRowBtn.addEventListener("click", () => openStatementEditor(s));
            const delRowBtn = el("button", { type: "button", className: "btn btn-danger btn-sm", title: "Delete statement" }, "🗑 Delete");
            delRowBtn.addEventListener("click", async () => {
              if (!window.confirm(`Delete statement for ${String(s.statement_month).slice(0, 7)}?`)) {
                return;
              }
              delRowBtn.disabled = true;
              try {
                const res = await apiFetch(`/api/customers/${profile.id}/statements/${s.id}`, { method: "DELETE" });
                showToast(res.message || "Statement deleted.", "success");
                await loadCustomer();
              } catch (err) {
                showToast(err.message || "Failed to delete statement.", "error");
                delRowBtn.disabled = false;
              }
            });
            cells.push(el("td", { style: "display:flex; gap:6px; white-space:nowrap;" }, [editRowBtn, delRowBtn]));
          }
          return el("tr", {}, cells);
        })
      ),
    ]),
  ]);

  const stmtSec = el("details", { id: "sec-statements", className: "card reveal", open: "", style: "margin-bottom:16px;" }, [
    el("summary", {}, "Statements & Payment Timeline"),
    duesRow,
    editStmtWrap,
    stmtTable,
    chartWrap,
    el("h4", { style: "margin:12px 0 4px;" }, "Payment-Status Timeline"),
    timelineWrap,
  ]);

  // History Section
  const historyBody = el("div", { style: "margin-top:14px;" });
  function renderHistoryBody(container, list) {
    container.textContent = "";
    const lineWrap = el("div", { style: "margin-bottom:14px;" });
    renderRiskLineChart(lineWrap, list);
    container.appendChild(lineWrap);
    container.appendChild(
      el("div", { className: "table-wrap" }, [
        el("table", { className: "data-table" }, [
          el("thead", {}, el("tr", {}, ["Run At", "Risk %", "Band", "Decision", "Suggested Limit"].map((h) => el("th", {}, h)))),
          el("tbody", {},
            list.map((a) =>
              el("tr", {}, [
                el("td", { className: "mono" }, String(a.run_at).slice(0, 16).replace("T", " ")),
                el("td", { className: "mono" }, `${(Number(a.risk_probability) * 100).toFixed(1)}%`),
                el("td", {}, el("span", { className: `badge badge-${a.risk_band}` }, a.risk_band)),
                el("td", {}, a.decision),
                el("td", { className: "mono" }, formatInr(a.suggested_limit)),
              ])
            )
          ),
        ]),
      ])
    );
  }
  renderHistoryBody(historyBody, assessments);

  const historySec = el("details", { id: "sec-history", className: "card reveal", open: "", style: "margin-bottom:16px;" }, [
    el("summary", {}, "Assessment History"),
    historyBody,
  ]);

  // Record Statement / Payment Form + Reserved Sections
  const nowMonth = new Date().toISOString().slice(0, 7);
  const monthInput = el("input", { type: "month", className: "nav-select", max: nowMonth, value: nowMonth, required: "" });
  const billInput = el("input", { type: "number", className: "nav-select", step: "0.01", min: "0", placeholder: "e.g. 25000", required: "" });
  const paidInput = el("input", { type: "number", className: "nav-select", step: "0.01", min: "0", placeholder: "e.g. 5000", required: "" });
  const formFeedback = el("div", { style: "margin-top:10px; font-size:0.875rem;" });
  const submitBtn = el("button", { type: "submit", className: "btn btn-primary btn-sm" }, "Save Statement & Re-Assess");

  const recordForm = el("form", {
    style: "display:grid; gap:10px; margin-top:12px;",
    onSubmit: async (e) => {
      e.preventDefault();
      formFeedback.textContent = "";
      const mVal = monthInput.value.trim();
      const bVal = Number(billInput.value);
      const pVal = Number(paidInput.value);

      if (!mVal) {
        formFeedback.style.color = "var(--sem-high)";
        formFeedback.textContent = "Please choose a statement month.";
        return;
      }
      if (mVal > nowMonth) {
        formFeedback.style.color = "var(--sem-high)";
        formFeedback.textContent = "Statement month cannot be in the future.";
        return;
      }
      if (!Number.isFinite(bVal) || bVal < 0 || !Number.isFinite(pVal) || pVal < 0) {
        formFeedback.style.color = "var(--sem-high)";
        formFeedback.textContent = "Bill amount and amount paid must be zero or greater.";
        return;
      }

      const prevAssess = assessments[0] || null;
      submitBtn.disabled = true;
      submitBtn.textContent = "Saving...";
      try {
        const saved = await apiFetch(`/api/customers/${profile.id}/statements`, {
          method: "POST",
          body: JSON.stringify({
            statement_month: `${mVal}-01`,
            bill_amount: inrToBase(bVal),
            amount_paid: inrToBase(pVal),
          }),
        });
        const nextAssess = await apiFetch(`/api/customers/${profile.id}/assess`, { method: "POST" });
        const [freshProfile, freshAssessments] = await Promise.all([
          apiFetch(`/api/customers/${profile.id}`),
          apiFetch(`/api/customers/${profile.id}/assessments`),
        ]);
        renderPage(freshProfile, freshAssessments);

        const banner = document.getElementById("record-change-banner");
        if (banner) {
          const prevPct = prevAssess ? (Number(prevAssess.risk_probability) * 100).toFixed(1) : "—";
          const nextPct = nextAssess.risk_percent.toFixed(1);
          const prevDec = prevAssess ? prevAssess.decision : "—";
          banner.classList.remove("hidden");
          banner.textContent = `Saved ${String(saved.statement_month).slice(0, 7)} (${saved.pay_status_label}). Risk ${prevPct}% → ${nextPct}%, decision ${prevDec} → ${nextAssess.decision}.`;
        }
      } catch (err) {
        formFeedback.style.color = "var(--sem-high)";
        formFeedback.textContent = err.message || "Failed to save statement.";
        submitBtn.disabled = false;
        submitBtn.textContent = "Save Statement & Re-Assess";
      }
    },
  }, [
    el("label", { className: "kpi-label" }, ["Statement Month", monthInput]),
    el("label", { className: "kpi-label" }, ["Bill Amount (₹)", billInput]),
    el("label", { className: "kpi-label" }, ["Amount Paid (₹)", paidInput]),
    submitBtn,
    formFeedback,
  ]);

  const changeBanner = el("div", {
    id: "record-change-banner",
    className: "badge badge-MEDIUM hidden",
    style: "display:block; padding:10px 12px; border-radius:8px; margin-top:10px; font-weight:600;",
  });

  const recordCard = el("div", { className: "card" }, [
    el("h3", { style: "margin-top:0;" }, "Record Statement & Payment"),
    el("p", { className: "muted", style: "margin-top:0; font-size:0.875rem;" }, "Derives payment status automatically and re-scores the 6-month window."),
    recordForm,
    changeBanner,
  ]);

  const flagsBody = el("div", { style: "margin-top:10px;" }, el("p", { className: "muted" }, "Loading review flags..."));
  const flagsCard = el("div", { className: "card" }, [
    el("div", { style: "display:flex; justify-content:space-between; align-items:center;" }, [
      el("h3", { style: "margin:0;" }, "Review Flags"),
      el("a", { href: "/flags.html", className: "btn btn-secondary btn-sm" }, "Queue"),
    ]),
    flagsBody,
  ]);

  const loadCustomerFlags = async () => {
    try {
      const items = await apiFetch(`/api/customers/${profile.id}/flags`);
      flagsBody.textContent = "";
      if (!items.length) {
        flagsBody.appendChild(el("p", { className: "muted", style: "margin-bottom:0;" }, "No review flags for this customer."));
        return;
      }
      items.forEach((f) => {
        const noteIn = el("input", { type: "text", className: "nav-select", placeholder: "Required note...", style: "flex:1; min-width:120px;" });
        const errLine = el("div", { style: "font-size:0.75rem; color:var(--sem-high); margin-top:4px;" });
        const act = async (nextStatus) => {
          if (!noteIn.value.trim()) { errLine.textContent = "Note required."; return; }
          await apiFetch(`/api/flags/${f.id}`, {
            method: "PATCH",
            headers: { "X-Reviewer-Name": getReviewerName() },
            body: JSON.stringify({ status: nextStatus, note: noteIn.value.trim(), reviewed_by: getReviewerName() }),
          });
          await loadCustomerFlags();
        };
        flagsBody.appendChild(
          el("div", { className: "metric-box", style: "margin-top:8px;" }, [
            el("div", { style: "display:flex; justify-content:space-between; gap:6px; align-items:center;" }, [
              el("span", { className: `badge severity-${f.severity}` }, `${f.flag_code} · ${f.severity.toUpperCase()}`),
              el("span", { className: "mono muted", style: "font-size:0.75rem;" }, f.status.toUpperCase()),
            ]),
            el("div", { style: "font-size:0.875rem; margin:6px 0;" }, f.detail),
            f.status === "open"
              ? el("div", { style: "display:flex; flex-wrap:wrap; gap:6px;" }, [
                  noteIn,
                  el("button", { type: "button", className: "btn btn-primary btn-sm", onClick: () => act("reviewed") }, "Review"),
                  el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: () => act("dismissed") }, "Dismiss"),
                ])
              : el("div", { className: "muted", style: "font-size:0.75rem;" }, `${f.reviewed_by || "Credit Analyst"}: "${f.note || ""}"`),
            errLine,
          ])
        );
      });
    } catch (err) {
      flagsBody.textContent = err.message || "Unable to load flags.";
    }
  };

  const advisorBody = el("div", { style: "margin-top:10px;" }, el("p", { className: "muted" }, "Loading path-to-eligibility simulation..."));
  const advisorCard = el("div", { className: "card" }, [
    el("div", { style: "display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;" }, [
      el("h3", { style: "margin:0;" }, "Path to Eligibility"),
      el("span", { className: "badge badge-muted" }, "Model-based estimate, not a guarantee"),
    ]),
    advisorBody,
  ]);

  const loadAdvisor = async () => {
    try {
      const adv = await apiFetch(`/api/customers/${profile.id}/advisor`);
      advisorBody.textContent = "";

      const highlightClass = adv.already_eligible || adv.earliest_eligible_month ? "badge-LOW" : "badge-MEDIUM";
      advisorBody.appendChild(
        el("div", { className: `badge ${highlightClass}`, style: "margin:8px 0; display:inline-flex;" }, adv.status_message)
      );

      if (adv.blockers && adv.blockers.length) {
        advisorBody.appendChild(
          el("ul", { style: "margin:6px 0; padding-left:18px; color:var(--sem-high); font-size:0.875rem;" },
            adv.blockers.map((b) => el("li", {}, b))
          )
        );
      }

      advisorBody.appendChild(
        el("div", { className: "metric-box", style: "margin:10px 0; font-size:0.875rem;" }, [
          el("strong", {}, "Immediate step: "),
          el("span", {}, adv.immediate_step.summary),
        ])
      );

      advisorBody.appendChild(
        el("ol", { style: "margin:8px 0 12px; padding-left:20px; font-size:0.875rem;" },
          adv.plan_steps.map((st) => el("li", { style: "margin-bottom:4px;" }, st))
        )
      );

      const chartBox = el("div");
      renderRiskLineChart(
        chartBox,
        adv.projections
          .map((p) => ({
            run_at: `Month ${p.month} (${p.decision})`,
            risk_probability: p.risk_probability,
            risk_band: p.risk_band,
          }))
          .reverse()
      );
      advisorBody.appendChild(chartBox);
      advisorBody.appendChild(
        el("div", { className: "muted", style: "font-size:0.75rem; margin-top:6px;" },
          adv.projections.map((p) => `M${p.month}: ${p.risk_percent}% (${p.decision})`).join(" · ")
        )
      );
    } catch (err) {
      advisorBody.textContent = err.message || "Unable to run advisor simulation.";
    }
  };

  const costBody = el("div", { style: "margin-top:10px;" }, el("p", { className: "muted" }, "Loading cost view..."));
  const costCard = el("div", { className: "card" }, [
    el("div", { style: "display:flex; justify-content:space-between; align-items:center;" }, [
      el("h3", { style: "margin:0;" }, "Cost-Sensitive View"),
      el("a", { href: "/cost.html", className: "btn btn-secondary btn-sm" }, "Cost Lab"),
    ]),
    costBody,
  ]);

  const loadCostView = async () => {
    try {
      const cv = await apiFetch(`/api/customers/${profile.id}/cost-view`);
      costBody.textContent = "";
      costBody.appendChild(
        el("div", { className: `badge ${cv.recommendation === "Approve" ? "badge-LOW" : "badge-HIGH"}`, style: "margin:6px 0 10px;" },
          `Recommended Action: ${cv.recommendation} (Ratio ${cv.cost_ratio}:1 · Threshold ${(cv.cost_threshold * 100).toFixed(1)}%)`)
      );
      costBody.appendChild(
        el("div", { className: "kv-grid" }, [
          el("div", { className: "metric-box" }, [
            el("div", { className: "kpi-label" }, "Expected Cost if Approve"),
            el("div", { className: "kpi-value mono", style: "font-size:1.15rem;" }, formatInr(cv.expected_cost_approve_ntd)),
            el("div", { className: "kpi-sub mono" }, `${cv.expected_cost_approve_units} cost units`),
          ]),
          el("div", { className: "metric-box" }, [
            el("div", { className: "kpi-label" }, "Expected Cost if Flag / Review"),
            el("div", { className: "kpi-value mono", style: "font-size:1.15rem;" }, formatInr(cv.expected_cost_flag_ntd)),
            el("div", { className: "kpi-sub mono" }, `${cv.expected_cost_flag_units} cost units`),
          ]),
        ])
      );
      costBody.appendChild(el("div", { className: "muted", style: "font-size:0.75rem; margin-top:8px;" }, cv.disclaimer));
    } catch (err) {
      costBody.textContent = err.message || "Unable to load cost view.";
    }
  };

  const upcomingSec = el("section", { id: "sec-upcoming", className: "grid-2 reveal" }, [
    recordCard,
    flagsCard,
    advisorCard,
    costCard,
  ]);
  loadCustomerFlags();
  loadAdvisor();
  loadCostView();

  root.appendChild(header);
  root.appendChild(secNav);
  root.appendChild(profileSec);
  root.appendChild(assessSec);
  root.appendChild(stmtSec);
  root.appendChild(historySec);
  root.appendChild(upcomingSec);
}

async function loadCustomer() {
  const params = new URLSearchParams(window.location.search);
  const id = (params.get("id") || "").trim();
  if (!id || !/^\d+$/.test(id)) {
    renderErrorBanner(root, "Missing or invalid customer ID in URL (expected e.g. customer.html?id=1001).");
    return;
  }

  showSkeleton();
  try {
    const [profile, assessments] = await Promise.all([
      apiFetch(`/api/customers/${encodeURIComponent(id)}`),
      apiFetch(`/api/customers/${encodeURIComponent(id)}/assessments`),
    ]);
    renderPage(profile, assessments);
  } catch (err) {
    if (err.status === 404) {
      renderErrorBanner(root, `Customer #${id} not found.`);
    } else {
      renderErrorBanner(root, err.message || "Unable to load customer.", loadCustomer);
    }
  }
}

(async () => {
  const navData = await initNav();
  brandInfo = navData.brand || brandInfo;
  await loadCustomer();
})();
