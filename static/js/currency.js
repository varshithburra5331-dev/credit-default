/**
 * currency.js - Centralized USD-to-INR conversion and formatting (en-IN).
 * Reads exchange_rate (1 USD = 93.13 INR) from /config/currency.json.
 */

let currencyConfig = {
  base_currency: "USD",
  display_currency: "INR",
  symbol: "₹",
  locale: "en-IN",
  exchange_rate: 93.13,
};

let loaded = false;

/** Load currency configuration once from /config/currency.json. */
export async function initCurrency() {
  if (loaded) return currencyConfig;
  try {
    const res = await fetch("/config/currency.json");
    if (res.ok) {
      currencyConfig = await res.json();
    }
  } catch (_) {
    // Keep default fallback rate 93.13
  }
  loaded = true;
  return currencyConfig;
}

export function getExchangeRate() {
  return Number(currencyConfig.exchange_rate) || 93.13;
}

/** Convert base stored amount to INR. */
export function convertToInr(baseAmount) {
  const n = Number(baseAmount);
  if (!Number.isFinite(n)) return 0;
  return Math.round(n * getExchangeRate() * 100) / 100;
}

/** Convert user-entered INR amount back to base stored currency. */
export function inrToBase(inrAmount) {
  const n = Number(inrAmount);
  if (!Number.isFinite(n)) return 0;
  return Math.round((n / getExchangeRate()) * 100) / 100;
}

/** Convert base amount to INR and format with ₹ and en-IN grouping. */
export function formatInr(baseAmount, { minimumFractionDigits = 2, maximumFractionDigits = 2 } = {}) {
  const inrVal = convertToInr(baseAmount);
  return new Intl.NumberFormat(currencyConfig.locale || "en-IN", {
    style: "currency",
    currency: currencyConfig.display_currency || "INR",
    minimumFractionDigits,
    maximumFractionDigits,
  }).format(inrVal);
}
