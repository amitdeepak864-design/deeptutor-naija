"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { classify, normaliseAppUrl } = require("../src/policy.cjs");

const APP = normaliseAppUrl("https://naijatutor.example.ng/");

test("own origin and Paystack checkout stay inside the app", () => {
  assert.equal(classify("https://naijatutor.example.ng/naija/cbt", APP), "inside");
  assert.equal(classify("https://checkout.paystack.com/abc", APP), "inside");
});

test("other sites open in the browser; dangerous schemes are blocked", () => {
  assert.equal(classify("https://www.jamb.gov.ng", APP), "external");
  assert.equal(classify("mailto:help@example.com", APP), "external");
  assert.equal(classify("javascript:alert(1)", APP), "block");
  assert.equal(classify("file:///C:/Windows/system32", APP), "block");
  assert.equal(classify("http://checkout.paystack.com/abc", APP), "block");
  assert.equal(classify("https://naijatutor.example.ng.evil.com/", APP), "external");
});

test("app URL must be https except localhost", () => {
  assert.throws(() => normaliseAppUrl("http://naijatutor.example.ng"));
  assert.equal(normaliseAppUrl("http://localhost:3782").origin, "http://localhost:3782");
});
