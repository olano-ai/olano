import assert from "node:assert/strict";
import { test } from "node:test";

import { agentFace, mascotPath, shuffled } from "./mascot.ts";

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
