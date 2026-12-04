/**
 * flags.js - Review Flags Queue with status/severity filters and Review/Dismiss actions.
 */

import { apiFetch } from "./api.js";
import { el, renderEmptyState, renderErrorBanner, showToast } from "./components.js";
import { getReviewerName, initNav } from "./nav.js";

const listEl = document.getElementById("flags-list");
const statusSel = document.getElementById("filter-status");
const sevSel = document.getElementById("filter-severity");

async function loadFlags() {
  const params = new URLSearchParams();
  if (statusSel.value) params.set("status", statusSel.value);
  if (sevSel.value) params.set("severity", sevSel.value);

  listEl.textContent = "";
  listEl.appendChild(el("div", { className: "card" }, el("div", { className: "skeleton", style: "height:80px;" })));

  try {
    const data = await apiFetch(`/api/flags?${params.toString()}`);
    document.getElementById("cnt-total").textContent = String(data.counts.total);
    document.getElementById("cnt-high").textContent = String(data.counts.high);
    document.getElementById("cnt-medium").textContent = String(data.counts.medium);
    document.getElementById("cnt-low").textContent = String(data.counts.low);

    listEl.textContent = "";
    if (!data.items.length) {
      renderEmptyState(listEl, "No matching review flags", "Try changing the status or severity filter above.");
      return;
    }

    data.items.forEach((flag) => {
      const noteInput = el("input", {
        type: "text", className: "nav-select", placeholder: "Required review note...",
        style: "flex:1; min-width:180px;", value: flag.note || "",
      });
      const msgEl = el("div", { style: "font-size:0.8125rem; color:var(--sem-high); margin-top:4px;" });

      const act = async (nextStatus) => {
        const note = noteInput.value.trim();
        if (!note) {
          msgEl.textContent = "Please enter a note before updating this flag.";
          return;
        }
        msgEl.textContent = "";
        try {
          await apiFetch(`/api/flags/${flag.id}`, {
            method: "PATCH",
            headers: { "X-Reviewer-Name": getReviewerName() },
            body: JSON.stringify({ status: nextStatus, note, reviewed_by: getReviewerName() }),
          });
          showToast(`Flag marked ${nextStatus}.`);
          await loadFlags();
        } catch (err) {
          msgEl.textContent = err.message || "Update failed.";
        }
      };

      const actionRow = flag.status === "open"
        ? el("div", { style: "display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; align-items:center;" }, [
            noteInput,
            el("button", { type: "button", className: "btn btn-primary btn-sm", onClick: () => act("reviewed") }, "Review"),
            el("button", { type: "button", className: "btn btn-secondary btn-sm", onClick: () => act("dismissed") }, "Dismiss"),
          ])
        : el("div", { className: "muted", style: "font-size:0.8125rem; margin-top:8px;" },
            `${flag.status.toUpperCase()} by ${flag.reviewed_by || "Credit Analyst"} — "${flag.note || ""}"`);

      listEl.appendChild(
        el("div", { className: "card reveal", style: "margin-bottom:12px;" }, [
          el("div", { style: "display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; align-items:center;" }, [
            el("div", { style: "display:flex; align-items:center; gap:8px; flex-wrap:wrap;" }, [
              el("span", { className: `badge severity-${flag.severity}` }, flag.severity.toUpperCase()),
              el("span", { className: "mono", style: "font-weight:700;" }, flag.flag_code),
              el("a", { href: `/customer.html?id=${flag.customer_id}`, style: "font-weight:600;" },
                `${flag.customer_name || "Customer"} (#${flag.customer_id})`),
            ]),
            el("span", { className: "badge badge-muted mono" }, flag.status.toUpperCase()),
          ]),
          el("p", { style: "margin:8px 0 0;" }, flag.detail),
          actionRow,
          msgEl,
        ])
      );
    });
  } catch (err) {
    renderErrorBanner(listEl, err.message || "Unable to load review flags.", loadFlags);
  }
}

statusSel.addEventListener("change", loadFlags);
sevSel.addEventListener("change", loadFlags);

(async () => {
  await initNav();
  await loadFlags();
})();
