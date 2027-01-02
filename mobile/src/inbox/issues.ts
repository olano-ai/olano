/**
 * Issues as the app shows them. Who did what is a principal on the
 * deployment's tracker: `human-<username>` for a person, `ai-<agent>` for an
 * agent (olano/issues/principals.py).
 *
 * Pure: no DOM, no network, so `node --test` covers it.
 */

import type { Issue, IssueEvent } from "../net/types.ts";

export function principalKind(principal: string): "human" | "agent" | "other" {
  if (principal.startsWith("human-")) return "human";
  if (principal.startsWith("ai-")) return "agent";
  return "other";
}

/** The name without its prefix ("ai-nova" is "nova"). */
export function bareName(principal: string): string {
  return principal.replace(/^(human|ai)-/, "");
}

/** A principal for an agent, to hand an issue to it. */
export function agentPrincipal(agent: string): string {
  return `ai-${agent}`;
}

/** One line for an event that is not a comment ("nova closed this"), or null for a comment. */
export function eventLine(event: IssueEvent, name: (principal: string) => string): string | null {
  const who = name(event.actor);
  const reason = event.payload.reason ? `: ${event.payload.reason}` : "";
  switch (event.kind) {
    case "comment":
      return null;
    case "close":
      return `${who} closed this${reason}`;
    case "reopen":
      return `${who} reopened this${reason}`;
    case "assign":
      return event.payload.assignee ? `${who} assigned it to ${name(event.payload.assignee)}` : `${who} unassigned it`;
    case "label":
      return event.payload.labels?.length ? `${who} set the labels to ${event.payload.labels.join(", ")}` : `${who} removed the labels`;
    case "type":
      return `${who} made it a ${event.payload.type ?? "task"}`;
    default:
      return `${who}: ${event.kind}`;
  }
}

/** The message that asks an agent about the issue, for the person to send (or change first). */
export function issueDraft(issue: { id: number; title: string }): string {
  return `Let's talk about issue #${issue.id}, "${issue.title}". Read it with its comments first.`;
}

/** The signed-in person as the tracker names them (the runtime's `_actor`). */
export function myPrincipal(me: { user?: { username?: string } } | null | undefined): string {
  return `human-${me?.user?.username || "owner"}`;
}

export type IssueStatus = "open" | "closed" | "all";

export const ISSUE_STATUSES: IssueStatus[] = ["open", "closed", "all"];

/** What the Issues list shows. No assignees means everyone's, unassigned ones included. */
export interface IssueFilter {
  status: IssueStatus;
  /** Principals. */
  assignees: string[];
}

const LIST_KEY = "issues:list:";

/** The cache key of a filter's list; the order people were picked in does not matter. */
export function issueListKey(filter: IssueFilter): string {
  return `${LIST_KEY}${filter.status}:${[...filter.assignees].sort().join(",")}`;
}

/** The filter a list's key stands for, so a change can be applied to every list kept. */
export function issueListFilter(key: string): IssueFilter | null {
  const match = /^issues:list:(open|closed|all):(.*)$/.exec(key);
  if (!match) return null;
  return { status: match[1] as IssueStatus, assignees: match[2] ? match[2].split(",") : [] };
}

/** Several people's lists as one, most recently updated first, as the tracker sorts each. */
export function mergeIssues(lists: Issue[][]): Issue[] {
  const byId = new Map<number, Issue>();
  for (const issue of lists.flat()) {
    const seen = byId.get(issue.id);
    if (!seen || seen.updated_at < issue.updated_at) byId.set(issue.id, issue);
  }
  return [...byId.values()].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

/**
 * A filter's list after `issue` changed, so a closed issue leaves the open
 * ones at once instead of when the list is next loaded. Most recently updated
 * first. A list not loaded yet stays that way.
 */
export function withIssue(list: Issue[] | undefined, filter: IssueFilter, issue: Issue): Issue[] | undefined {
  if (!list) return undefined;
  const belongs =
    (filter.status === "all" || issue.state === filter.status) &&
    (!filter.assignees.length || filter.assignees.includes(issue.assignee));
  const others = list.filter((i) => i.id !== issue.id);
  return belongs ? [issue, ...others] : others;
}

/** What the "Assigned to" button says: nobody picked, one name, or how many. */
export function assigneeLabel(assignees: string[], name: (principal: string) => string): string {
  if (!assignees.length) return "Assigned to";
  return `Assigned to ${assignees.length === 1 ? name(assignees[0]) : assignees.length}`;
}
