// Unit tests for the reply block order. Run with `npm run test:unit`.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { ToolCall } from "./sessionStore";
import { buildTurnBlocks, type TurnBlock } from "./buildTurnBlocks.ts";
import { appendText, applyToolResult, markTurnPosition, upsertToolCall, type GrowingTurn } from "./turnText.ts";

function tool(id: string, name = "read_file"): ToolCall {
  return { id, name, args: "{}", hasResult: true };
}
const A = tool("a");
const B = tool("b");
const C = tool("c");

// Compact shape for assertions: "T:<text>", "tools:<ids>" and "approval:<index>".
function shape(blocks: TurnBlock[]): string[] {
  return blocks.map((b) =>
    b.kind === "text"
      ? `T:${b.text}`
      : b.kind === "approval"
        ? `approval:${b.index}`
        : `tools:${b.tools.map((t) => t.id).join(",")}`,
  );
}

describe("buildTurnBlocks", () => {
  it("no tools, no segments: just the body", () => {
    assert.deepEqual(shape(buildTurnBlocks([], undefined, "hello")), ["T:hello"]);
  });

  it("no tools, one segment: just the text", () => {
    assert.deepEqual(shape(buildTurnBlocks([], [{ text: "hello", after: null }], "hello")), ["T:hello"]);
  });

  it("nothing at all renders nothing", () => {
    assert.deepEqual(buildTurnBlocks([], undefined, ""), []);
    assert.deepEqual(buildTurnBlocks([], [], ""), []);
  });

  it("without segments: every tool first, then the body (today's layout)", () => {
    assert.deepEqual(shape(buildTurnBlocks([A, B], undefined, "done")), ["tools:a,b", "T:done"]);
  });

  it("tools first then text, from segments", () => {
    const segs = [{ text: "done", after: "b" }];
    assert.deepEqual(shape(buildTurnBlocks([A, B], segs, "done")), ["tools:a,b", "T:done"]);
  });

  it("text, tools, text", () => {
    const segs = [
      { text: "Let me look.", after: null },
      { text: "\n\nFound it.", after: "a" },
    ];
    const body = "Let me look.\n\nFound it.";
    assert.deepEqual(shape(buildTurnBlocks([A], segs, body)), ["T:Let me look.", "tools:a", "T:\n\nFound it."]);
  });

  it("splits the tool list at each boundary", () => {
    const segs = [
      { text: "one", after: null },
      { text: "two", after: "a" },
      { text: "three", after: "c" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A, B, C], segs, "onetwothree")), [
      "T:one",
      "tools:a",
      "T:two",
      "tools:b,c",
      "T:three",
    ]);
  });

  it("an unknown id flushes every pending tool — nothing is dropped", () => {
    const segs = [
      { text: "one", after: null },
      { text: "two", after: "zzz" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A, B], segs, "onetwo")), ["T:one", "tools:a,b", "T:two"]);
  });

  it("an empty-string id (a frame with no id) behaves like an unknown one", () => {
    const segs = [{ text: "two", after: "" }];
    assert.deepEqual(shape(buildTurnBlocks([A], segs, "two")), ["tools:a", "T:two"]);
  });

  it("tools after the last segment close the turn", () => {
    const segs = [{ text: "Looking…", after: null }];
    assert.deepEqual(shape(buildTurnBlocks([A, B], segs, "Looking…")), ["T:Looking…", "tools:a,b"]);
  });

  it("a whitespace-only segment draws nothing but still places its tools", () => {
    const segs = [
      { text: "one", after: null },
      { text: "\n\n", after: "a" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A, B], segs, "one\n\n")), ["T:one", "tools:a", "tools:b"]);
  });

  it("a whitespace-only body with no segments draws no text block", () => {
    assert.deepEqual(shape(buildTurnBlocks([A], undefined, "  \n")), ["tools:a"]);
  });

  it("adjacent text spans with no tool between them join into one block", () => {
    const segs = [
      { text: "one", after: null },
      { text: "\n\ntwo", after: "a" },
      { text: "\n\nthree", after: "a" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A], segs, "one\n\ntwo\n\nthree")), [
      "T:one",
      "tools:a",
      "T:\n\ntwo\n\nthree",
    ]);
  });

  it("segments that do not add up to the body fall back to the body", () => {
    // e.g. an error tail appended to the body only
    const segs = [{ text: "one", after: null }];
    assert.deepEqual(shape(buildTurnBlocks([A], segs, "one\n\n**Error:** boom")), [
      "tools:a",
      "T:one\n\n**Error:** boom",
    ]);
  });

  it("whitespace differences between segments and body are tolerated", () => {
    const segs = [
      { text: "one", after: null },
      { text: "two", after: "a" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A], segs, "one\n\ntwo")), ["T:one", "tools:a", "T:two"]);
  });

  it("never mutates its inputs", () => {
    const tools = [A, B];
    const segs = [{ text: "x", after: "a" }];
    buildTurnBlocks(tools, segs, "x");
    assert.deepEqual(tools, [A, B]);
    assert.deepEqual(segs, [{ text: "x", after: "a" }]);
  });
});

// A live turn grown frame by frame the way sessionStore.applyFrame grows it.
type LiveTurn = GrowingTurn & { tools: ToolCall[]; approvals: { at?: { tools: number; segments: number } }[] };
function live(): LiveTurn {
  return { body: "", tools: [], approvals: [] };
}
const text = (m: LiveTurn, t: string) => appendText(m, t);
const call = (m: LiveTurn, id: string, name = "read_file") => {
  m.pendingAfter = id;
  upsertToolCall(m.tools, id, name, "{}");
};
const result = (m: LiveTurn, id: string, name = "read_file") => applyToolResult(m.tools, id, name, "ok");
const approval = (m: LiveTurn) => m.approvals.push({ at: markTurnPosition(m, m.tools.length) });
const blocksOf = (m: LiveTurn) => shape(buildTurnBlocks(m.tools, m.segments, m.body, m.approvals));

describe("buildTurnBlocks: approval cards", () => {
  it("the runner's order: the card above the approved call and the text after it", () => {
    // AgentFather installs a skill. The runner yields the approval before the
    // gated call is announced (a normal tool is announced with its result).
    const m = live();
    text(m, "I'll install it.");
    approval(m);
    call(m, "inst", "skills_install");
    result(m, "inst", "skills_install");
    text(m, "\n\n");
    text(m, "Installed the skill.");
    assert.deepEqual(blocksOf(m), ["T:I'll install it.", "approval:0", "tools:inst", "T:\n\nInstalled the skill."]);
  });

  it("a card raised mid-call sits between the call and the text that followed it", () => {
    const m = live();
    text(m, "Opening the page.");
    call(m, "nav", "browser_navigate");
    result(m, "nav", "browser_navigate");
    call(m, "clk", "browser_click");
    approval(m);
    result(m, "clk", "browser_click");
    text(m, "\n\nOrder placed.");
    assert.deepEqual(blocksOf(m), ["T:Opening the page.", "tools:nav,clk", "approval:0", "T:\n\nOrder placed."]);
  });

  it("text written before the card stays above it, the gated call below it", () => {
    const m = live();
    call(m, "r");
    result(m, "r");
    text(m, "\n\nThe email is drafted. May I send it?");
    approval(m);
    call(m, "send", "gmail_send");
    result(m, "send", "gmail_send");
    text(m, "\n\nSent.");
    assert.deepEqual(blocksOf(m), [
      "tools:r",
      "T:\n\nThe email is drafted. May I send it?",
      "approval:0",
      "tools:send",
      "T:\n\nSent.",
    ]);
  });

  it("text that resumes after the card with no tool between is split around it", () => {
    const m = live();
    text(m, "May I go ahead?");
    approval(m);
    text(m, " Thanks, done.");
    assert.deepEqual(blocksOf(m), ["T:May I go ahead?", "approval:0", "T: Thanks, done."]);
  });

  it("a card that arrives between two calls splits their run of tool cards", () => {
    const m = live();
    call(m, "a");
    result(m, "a");
    approval(m);
    call(m, "b");
    result(m, "b");
    assert.deepEqual(blocksOf(m), ["tools:a", "approval:0", "tools:b"]);
  });

  it("a pending card closes the live turn", () => {
    const m = live();
    text(m, "Installing.");
    approval(m);
    assert.deepEqual(blocksOf(m), ["T:Installing.", "approval:0"]);
  });

  it("two cards keep their order, each at its own place", () => {
    const m = live();
    text(m, "First.");
    approval(m);
    call(m, "a");
    result(m, "a");
    text(m, "\n\nSecond.");
    approval(m);
    call(m, "b");
    result(m, "b");
    text(m, "\n\nDone.");
    assert.deepEqual(blocksOf(m), [
      "T:First.",
      "approval:0",
      "tools:a",
      "T:\n\nSecond.",
      "approval:1",
      "tools:b",
      "T:\n\nDone.",
    ]);
  });

  it("a card with no position closes the turn, as before", () => {
    const segs = [
      { text: "one", after: null },
      { text: "two", after: "a" },
    ];
    assert.deepEqual(shape(buildTurnBlocks([A], segs, "onetwo", [{}])), ["T:one", "tools:a", "T:two", "approval:0"]);
  });

  it("without segments the card follows the tools it came after and precedes the body", () => {
    assert.deepEqual(shape(buildTurnBlocks([A, B], undefined, "", [{ at: { tools: 1, segments: 0 } }])), [
      "tools:a",
      "approval:0",
      "tools:b",
    ]);
  });
});
