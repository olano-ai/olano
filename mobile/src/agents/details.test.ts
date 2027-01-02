import assert from "node:assert/strict";
import { test } from "node:test";

import type { Me } from "../net/types.ts";
import { canEditAgent, changesIn, draftOf } from "./details.ts";

const me = (is_admin: boolean, multi_user = true, role = "member"): Me => ({
  user: { id: "1", email: "a@example.com", name: "A", is_admin },
  multi_user,
  agents: [{ agent_name: "nova", role }],
});

test("administrators edit an agent, members read it", () => {
  assert.equal(canEditAgent(me(true)), true);
  assert.equal(canEditAgent(me(false)), false);
  // The runtime refuses an owner's save too, so the app does not offer it.
  assert.equal(canEditAgent(me(false, true, "owner")), false);
  assert.equal(canEditAgent(null), false);
});

test("a deployment without accounts has one person, who edits", () => {
  assert.equal(canEditAgent(me(false, false)), true);
});

test("a save sends only what changed", () => {
  const opened = draftOf({ name: "nova", description: "Research", system_prompt: "Be brief.\n" });
  assert.deepEqual(opened, { display_name: "", description: "Research", system_prompt: "Be brief.\n" });
  assert.equal(changesIn(opened, { ...opened }), null);
  assert.equal(changesIn(opened, { ...opened, description: " Research " }), null);
  assert.deepEqual(changesIn(opened, { ...opened, display_name: " Nova the Analyst " }), { display_name: "Nova the Analyst" });
  assert.deepEqual(changesIn(opened, { ...opened, description: "", system_prompt: "Be thorough." }), {
    description: "",
    system_prompt: "Be thorough.",
  });
});
