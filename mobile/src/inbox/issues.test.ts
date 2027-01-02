import assert from "node:assert/strict";
import { test } from "node:test";

import type { Issue, IssueEvent } from "../net/types.ts";
import { agentPrincipal, bareName, eventLine, issueDraft, issueQuery, myPrincipal, principalKind, withIssue } from "./issues.ts";

const event = (kind: string, payload: IssueEvent["payload"] = {}, actor = "human-carlos"): IssueEvent => ({
  id: 1,
  issue_id: 5,
  ts: "2026-10-17T10:00:00Z",
  actor,
  kind,
  payload,
});

test("principals name people and agents", () => {
  assert.equal(principalKind("human-carlos"), "human");
  assert.equal(principalKind("ai-nova"), "agent");
  assert.equal(principalKind("system"), "other");
  assert.equal(bareName("ai-nova"), "nova");
  assert.equal(agentPrincipal("nova"), "ai-nova");
});

test("each event that is not a comment reads as one line", () => {
  const name = bareName;
  assert.equal(eventLine(event("comment", { body: "hi" }), name), null);
  assert.equal(eventLine(event("close", { reason: "done" }), name), "carlos closed this: done");
  assert.equal(eventLine(event("reopen"), name), "carlos reopened this");
  assert.equal(eventLine(event("assign", { assignee: "ai-nova" }), name), "carlos assigned it to nova");
  assert.equal(eventLine(event("assign", { assignee: "" }), name), "carlos unassigned it");
  assert.equal(eventLine(event("label", { labels: ["bug", "ui"] }), name), "carlos set the labels to bug, ui");
  assert.equal(eventLine(event("type", { type: "bug" }), name), "carlos made it a bug");
});

test("asking an agent about an issue names it", () => {
  assert.equal(issueDraft({ id: 56, title: "Fix login" }), 'Let\'s talk about issue #56, "Fix login". Read it with its comments first.');
});

test("the issue filters ask the tracker for open, closed, all, or mine", () => {
  assert.equal(myPrincipal({ user: { username: "carlos" } }), "human-carlos");
  assert.equal(myPrincipal(null), "human-owner");
  assert.deepEqual(issueQuery("open", "human-carlos"), { state: "open", assignee: "" });
  assert.deepEqual(issueQuery("mine", "human-carlos"), { state: "open", assignee: "human-carlos" });
  assert.deepEqual(issueQuery("all", "human-carlos"), { state: "all", assignee: "" });
  assert.deepEqual(issueQuery("closed", "human-carlos"), { state: "closed", assignee: "" });
});

test("a changed issue moves between the filters' lists at once", () => {
  const me = "human-carlos";
  const issue = (id: number, state: Issue["state"], assignee = me) => ({ id, state, assignee }) as Issue;
  const ids = (list: Issue[] | undefined) => list?.map((i) => i.id);
  const open = [issue(3, "open"), issue(2, "open"), issue(1, "open")];
  const closed = issue(2, "closed");
  assert.deepEqual(ids(withIssue(open, "open", closed, me)), [3, 1]);
  assert.deepEqual(ids(withIssue(open, "mine", closed, me)), [3, 1]);
  assert.deepEqual(ids(withIssue([issue(9, "closed")], "closed", closed, me)), [2, 9]);
  const all = withIssue(open, "all", closed, me);
  assert.deepEqual(ids(all), [2, 3, 1]);
  assert.equal(all?.[0].state, "closed");
  // Reopened: back among the open ones. Handed to an agent: no longer mine.
  assert.deepEqual(ids(withIssue([issue(3, "open")], "open", issue(2, "open"), me)), [2, 3]);
  assert.deepEqual(ids(withIssue(open, "mine", issue(3, "open", "ai-nova"), me)), [2, 1]);
  // Not loaded yet: one issue must not pass for the whole list.
  assert.equal(withIssue(undefined, "closed", closed, me), undefined);
});
