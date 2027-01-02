import assert from "node:assert/strict";
import { test } from "node:test";

import type { Issue, IssueEvent } from "../net/types.ts";
import {
  agentPrincipal,
  assigneeLabel,
  bareName,
  eventLine,
  issueDraft,
  issueListFilter,
  issueListKey,
  mergeIssues,
  myPrincipal,
  principalKind,
  withIssue,
  type IssueFilter,
} from "./issues.ts";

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

test("a person is named as the tracker names them", () => {
  assert.equal(myPrincipal({ user: { username: "carlos" } }), "human-carlos");
  assert.equal(myPrincipal(null), "human-owner");
});

const CARLOS = "human-carlos";
const issue = (id: number, state: Issue["state"], assignee = CARLOS, updated_at = "") => ({ id, state, assignee, updated_at }) as Issue;
const ids = (list: Issue[] | undefined) => list?.map((i) => i.id);

test("a list's key gives its filter back, whatever order people were picked in", () => {
  const filter: IssueFilter = { status: "closed", assignees: [CARLOS, "ai-nova"] };
  assert.equal(issueListKey(filter), issueListKey({ status: "closed", assignees: ["ai-nova", CARLOS] }));
  assert.deepEqual(issueListFilter(issueListKey(filter)), { status: "closed", assignees: ["ai-nova", CARLOS] });
  assert.deepEqual(issueListFilter(issueListKey({ status: "open", assignees: [] })), { status: "open", assignees: [] });
  assert.equal(issueListFilter("issues:people"), null);
});

test("several people's issues read as one list, newest first, each once", () => {
  const merged = mergeIssues([
    [issue(4, "open", CARLOS, "2027-01-04"), issue(1, "open", CARLOS, "2027-01-01")],
    // #1 changed hands between the two requests: the newer copy counts.
    [issue(3, "open", "ai-nova", "2027-01-03"), issue(1, "open", "ai-nova", "2027-01-02")],
  ]);
  assert.deepEqual(ids(merged), [4, 3, 1]);
  assert.equal(merged[2].assignee, "ai-nova");
});

test("a changed issue moves between the filters' lists at once", () => {
  const show = (status: IssueFilter["status"], ...assignees: string[]): IssueFilter => ({ status, assignees });
  const open = [issue(3, "open"), issue(2, "open"), issue(1, "open")];
  const closed = issue(2, "closed");
  assert.deepEqual(ids(withIssue(open, show("open"), closed)), [3, 1]);
  assert.deepEqual(ids(withIssue(open, show("open", CARLOS), closed)), [3, 1]);
  assert.deepEqual(ids(withIssue([issue(9, "closed")], show("closed"), closed)), [2, 9]);
  const all = withIssue(open, show("all"), closed);
  assert.deepEqual(ids(all), [2, 3, 1]);
  assert.equal(all?.[0].state, "closed");
  // Reopened: back among the open ones.
  assert.deepEqual(ids(withIssue([issue(3, "open")], show("open"), issue(2, "open"))), [2, 3]);
  // Handed to an agent: gone from Carlos's, still there when both are picked.
  const handed = issue(3, "open", "ai-nova");
  assert.deepEqual(ids(withIssue(open, show("open", CARLOS), handed)), [2, 1]);
  assert.deepEqual(ids(withIssue(open, show("open", CARLOS, "ai-nova"), handed)), [3, 2, 1]);
  // Not loaded yet: one issue must not pass for the whole list.
  assert.equal(withIssue(undefined, show("closed"), closed), undefined);
});

test("the button says who is picked", () => {
  assert.equal(assigneeLabel([], bareName), "Assigned to");
  assert.equal(assigneeLabel(["ai-nova"], bareName), "Assigned to nova");
  assert.equal(assigneeLabel(["ai-nova", CARLOS], bareName), "Assigned to 2");
});
