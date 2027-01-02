import assert from "node:assert/strict";
import { test } from "node:test";

import type { Me } from "../net/types.ts";
import { agentFace, mascotPath, mayChangeFace, shuffled } from "./mascot.ts";

const OPTIONS = { shapes: ["star", "circle"], colors: ["#ff5829", "#161613"], version: 1 };

test("a mascot's address says its shape and color, and builds back the same", () => {
  const path = "/api/mascots/star?color=ff5829&v=1";
  const face = agentFace(path);
  assert.deepEqual(face, { kind: "mascot", look: { shape: "star", color: "#ff5829" } });
  assert.equal(face.kind === "mascot" && mascotPath(face.look, 1), path);
});

test("a picture is a photo and no address is the emoji", () => {
  assert.equal(agentFace("/api/agents/nova/avatar?v=abc").kind, "photo");
  assert.equal(agentFace("https://example.com/face.png").kind, "photo");
  assert.equal(agentFace(null).kind, "emoji");
  assert.equal(agentFace("").kind, "emoji");
});

test("surprise me always changes both", () => {
  assert.deepEqual(shuffled(OPTIONS, { shape: "star", color: "#ff5829" }, () => 0), { shape: "circle", color: "#161613" });
  // A color of the person's own is replaced by a suggested one.
  assert.equal(shuffled(OPTIONS, { shape: "star", color: "#123456" }, () => 0.99).color, "#161613");
});

test("administrators and the agent's owners change its face, members do not", () => {
  const me = (is_admin: boolean, role: string, multi_user = true): Me => ({
    user: { id: "1", email: "a@example.com", name: "A", is_admin },
    multi_user,
    agents: [{ agent_name: "nova", role }],
  });
  assert.equal(mayChangeFace(me(true, "member"), "nova"), true);
  assert.equal(mayChangeFace(me(false, "owner"), "nova"), true);
  assert.equal(mayChangeFace(me(false, "owner"), "atlas"), false);
  assert.equal(mayChangeFace(me(false, "member"), "nova"), false);
  assert.equal(mayChangeFace(me(false, "member", false), "nova"), true);
  assert.equal(mayChangeFace(null, "nova"), false);
});
