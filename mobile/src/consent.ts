/**
 * The one-time "Before you start" agreement, per deployment.
 *
 * Two store rules ask for it. Apple's guideline 5.1.2(i) wants a clear
 * disclosure, and explicit permission, before personal data goes to a third
 * party, third-party AI included: what a person sends an agent goes to their
 * deployment, which hands it to whatever models its operator configured. Google
 * Play's User Generated Content policy wants people to accept the app's terms
 * of use, which prohibit objectionable content, before they can post any. The
 * app names no AI provider: the operator chooses them, outside the app.
 *
 * Kept per deployment (origin) because what is disclosed depends on who runs
 * it, and per terms version so a significant change to the terms asks again.
 * Stored in the app's own localStorage like the recent deployments
 * (src/recents.ts): losing it costs one more tap on Agree, never a skipped
 * disclosure, so every read treats a broken store as "not agreed".
 *
 * Pure: no DOM, no storage of its own, so `node --test` can import it.
 */

import { MANAGED_DOMAIN } from "./address.ts";

/** Bump when the App Terms of Use change significantly: everyone is asked again. */
export const TERMS_VERSION = "2026-12-01";
export const CONSENT_KEY = "olano.consent";

export const APP_TERMS_URL = "https://olano.ai/app-terms";
export const PRIVACY_URL = "https://olano.ai/privacy.html";
export const SUPPORT_URL = "https://olano.ai/support";

type Store = Pick<Storage, "getItem" | "setItem">;

/** origin -> { version, at } */
type Agreements = Record<string, { version: string; at: number }>;

function read(store: Store | null): Agreements {
  if (!store) return {};
  try {
    const raw: unknown = JSON.parse(store.getItem(CONSENT_KEY) ?? "{}");
    return typeof raw === "object" && raw !== null && !Array.isArray(raw) ? (raw as Agreements) : {};
  } catch {
    return {};
  }
}

export function hasConsented(origin: string | null, store: Store | null): boolean {
  if (!origin) return false;
  const entry = read(store)[origin];
  return typeof entry === "object" && entry !== null && entry.version === TERMS_VERSION;
}

/** Returns false when the store would not take it (the screen then still lets the person in, once). */
export function recordConsent(origin: string, store: Store | null, now = Date.now()): boolean {
  if (!store) return false;
  const all = read(store);
  all[origin] = { version: TERMS_VERSION, at: now };
  try {
    store.setItem(CONSENT_KEY, JSON.stringify(all));
    return true;
  } catch {
    return false;
  }
}

/**
 * Who runs the deployment, as far as the address tells: one under the managed
 * domain (or the demo, which the remote config names) is Olano's; anything
 * else is self-hosted, and the screen says that Olano does not run it.
 */
export function operatorOf(origin: string, demoOrigin: string | null): "olano" | "self-hosted" {
  if (demoOrigin && origin === demoOrigin) return "olano";
  let host: string;
  try {
    host = new URL(origin).hostname.toLowerCase();
  } catch {
    return "self-hosted";
  }
  return host.endsWith(`.${MANAGED_DOMAIN}`) && new URL(origin).protocol === "https:" ? "olano" : "self-hosted";
}
