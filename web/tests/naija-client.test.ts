import assert from "node:assert/strict";
import test from "node:test";

import { prepareBackendForwardHeaders, CLIENT_IP_HEADER } from "../lib/backend-forward";
import { clock, naira } from "../lib/naija/format";
import { withNaijaDevice } from "../lib/naija/device";

test("naira formats kobo amounts", () => {
  assert.equal(naira(150000), "₦1,500");
  assert.equal(naira(150050), "₦1,500.50");
  assert.equal(naira(0), "₦0");
});

test("clock formats exam timers", () => {
  assert.equal(clock(65), "01:05");
  assert.equal(clock(7200), "2:00:00");
  assert.equal(clock(-5), "00:00");
});

test("withNaijaDevice leaves URLs alone outside a browser", () => {
  assert.equal(withNaijaDevice("/ws"), "/ws");
});

test("client IP header is never forwarded from the browser, and only set when trusted", () => {
  const incoming = new Headers({ "x-forwarded-for": "102.89.1.7, 10.0.0.1", [CLIENT_IP_HEADER]: "6.6.6.6", host: "app.test" });
  delete process.env.NAIJATUTOR_TRUST_PROXY_HEADERS;
  assert.equal(prepareBackendForwardHeaders(incoming).get(CLIENT_IP_HEADER), null);
  process.env.NAIJATUTOR_TRUST_PROXY_HEADERS = "true";
  assert.equal(prepareBackendForwardHeaders(incoming).get(CLIENT_IP_HEADER), "102.89.1.7");
  delete process.env.NAIJATUTOR_TRUST_PROXY_HEADERS;
});
