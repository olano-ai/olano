import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  clampHeight,
  MAX_HEIGHT,
  MIN_HEIGHT,
  parseToolArguments,
  SANDBOX,
  SCREEN_CSP,
  SHELL_HTML,
} from "./mcpAppSandbox.ts";

describe("the MCP Apps sandbox", () => {
  it("runs scripts and grants nothing else", () => {
    assert.equal(SANDBOX, "allow-scripts");
    assert.ok(!SHELL_HTML.includes("allow-same-origin"));
  });

  it("names no network source in its policy", () => {
    const directives = new Map(
      SCREEN_CSP.split("; ").map((d) => [d.split(" ")[0], d.split(" ").slice(1).join(" ")]),
    );
    for (const name of ["default-src", "connect-src", "frame-src", "form-action", "base-uri"]) {
      assert.equal(directives.get(name), "'none'", name);
    }
    assert.ok(!/https?:|wss?:|\*|'self'|'unsafe-eval'/.test(SCREEN_CSP));
  });

  it("puts the policy before any script of the shell", () => {
    const policy = SHELL_HTML.indexOf("Content-Security-Policy");
    assert.ok(policy > 0 && policy < SHELL_HTML.indexOf("<script"));
    assert.ok(!SCREEN_CSP.includes('"'));
  });

  it("keeps the height a screen asks for within bounds", () => {
    assert.equal(clampHeight(300.2), 301);
    assert.equal(clampHeight(1e9), MAX_HEIGHT);
    assert.equal(clampHeight(-5), MIN_HEIGHT);
    for (const bad of [NaN, Infinity, "300", undefined, null]) assert.equal(clampHeight(bad), null);
  });

  it("reads arguments only when they are an object", () => {
    assert.deepEqual(parseToolArguments('{"a":1}'), { a: 1 });
    for (const bad of ["", "{", "[1]", "null", '"x"']) assert.deepEqual(parseToolArguments(bad), {});
  });
});
