/**
 * The "Before you start" agreement (src/consent.ts) as app state: whether the
 * deployment on screen has been agreed to, and recording a new agreement.
 *
 * `agreed` remembers this run's agreements as well, so a phone whose storage
 * refuses the write still gets in after tapping Agree (and is asked again on
 * the next launch, which is the safe direction).
 */

import { hasConsented, recordConsent } from "../consent.ts";
import { createStore } from "./store.ts";

export const agreed = createStore<ReadonlySet<string>>(new Set());

function storage(): Pick<Storage, "getItem" | "setItem"> | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

export function isAgreed(origin: string | null): boolean {
  if (!origin) return false;
  return agreed.get().has(origin) || hasConsented(origin, storage());
}

export function agree(origin: string): void {
  recordConsent(origin, storage());
  agreed.set((set) => new Set(set).add(origin));
}
