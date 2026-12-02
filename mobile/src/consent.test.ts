import assert from "node:assert/strict";
import { test } from "node:test";

import { CONSENT_KEY, TERMS_VERSION, hasConsented, operatorOf, recordConsent } from "./consent.ts";

function memory(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
    data,
  };
}

test("consent is per deployment and per terms version", () => {
  const store = memory();
  assert.equal(hasConsented("https://acme.olano.run", store), false);
  assert.equal(recordConsent("https://acme.olano.run", store, 1), true);
  assert.equal(hasConsented("https://acme.olano.run", store), true);
  assert.equal(hasConsented("https://agents.example.com", store), false);

  // An agreement to older terms asks again.
  store.setItem(CONSENT_KEY, JSON.stringify({ "https://acme.olano.run": { version: "2000-01-01", at: 1 } }));
  assert.equal(hasConsented("https://acme.olano.run", store), false);
  recordConsent("https://acme.olano.run", store);
  assert.equal(JSON.parse(store.getItem(CONSENT_KEY) ?? "{}")["https://acme.olano.run"].version, TERMS_VERSION);
});

test("a missing, broken or failing store never counts as agreed", () => {
  assert.equal(hasConsented("https://acme.olano.run", null), false);
  assert.equal(hasConsented(null, memory()), false);
  for (const raw of ["not json", "[]", "null", JSON.stringify({ "https://acme.olano.run": "yes" })]) {
    assert.equal(hasConsented("https://acme.olano.run", memory({ [CONSENT_KEY]: raw })), false, raw);
  }
  // A broken record is replaced, not kept.
  const broken = memory({ [CONSENT_KEY]: "not json" });
  assert.equal(recordConsent("https://acme.olano.run", broken), true);
  assert.equal(hasConsented("https://acme.olano.run", broken), true);

  const full = { getItem: () => null, setItem: () => { throw new Error("QuotaExceededError"); } };
  assert.equal(recordConsent("https://acme.olano.run", full), false);
  assert.equal(recordConsent("https://acme.olano.run", null), false);
});

test("operatorOf: managed addresses and the demo are Olano's, everything else is self-hosted", () => {
  assert.equal(operatorOf("https://acme.olano.run", null), "olano");
  assert.equal(operatorOf("https://demo.olano.run", "https://demo.olano.run"), "olano");
  assert.equal(operatorOf("https://try.olano.ai", "https://try.olano.ai"), "olano");
  assert.equal(operatorOf("https://agents.example.com", null), "self-hosted");
  assert.equal(operatorOf("https://olano.run.evil.example", null), "self-hosted");
  assert.equal(operatorOf("https://evilolano.run", null), "self-hosted");
  assert.equal(operatorOf("http://acme.olano.run", null), "self-hosted");
  assert.equal(operatorOf("http://192.168.1.20:3200", null), "self-hosted");
  assert.equal(operatorOf("not a url", null), "self-hosted");
});
