"use strict";
/** Pure navigation policy, unit-tested without Electron. */

const PAYSTACK_HOSTS = new Set(["checkout.paystack.com", "standard.paystack.co", "paystack.com"]);

function normaliseAppUrl(raw) {
  const url = new URL(String(raw || "").trim());
  if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname))) {
    throw new Error("appUrl must be https:// (http is allowed only for localhost testing)");
  }
  url.pathname = url.pathname.replace(/\/+$/, "");
  url.search = "";
  url.hash = "";
  return url;
}

/** "inside" = load in the app window; "external" = open in the default browser; "block" = ignore. */
function classify(target, appUrl) {
  let url;
  try {
    url = new URL(target);
  } catch {
    return "block";
  }
  if (url.protocol === "mailto:" || url.protocol === "tel:") return "external";
  if (url.protocol !== "https:" && url.protocol !== "http:") return "block";
  if (url.origin === appUrl.origin) return "inside";
  if (url.protocol === "https:" && PAYSTACK_HOSTS.has(url.hostname)) return "inside";
  return url.protocol === "https:" ? "external" : "block";
}

module.exports = { classify, normaliseAppUrl };
