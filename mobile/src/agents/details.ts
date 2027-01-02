/**
 * What an agent is called, what it is for and the instructions it follows:
 * who may change them, and what a save sends.
 */

import type { AgentDetail, Me } from "../net/types.ts";

/**
 * Whether this person can change who an agent is. The same rule the runtime
 * applies to `PUT /api/agents/{name}` (olano/runtime/auth.py,
 * `assert_agent_edit`), and to its mascot and photo: administrators and the agent's owner can, everyone
 * else reads. It only decides what the app draws; the deployment checks every
 * save itself.
 */
export function canEditAgent(me: Me | null, agent: string): boolean {
  if (!me) return false;
  return !!me.user?.is_admin || me.multi_user === false || !!me.agents?.some((a) => a.agent_name === agent && a.role === "owner");
}

export interface AgentDraft {
  display_name: string;
  description: string;
  system_prompt: string;
}

export function draftOf(detail: AgentDetail): AgentDraft {
  return {
    // A stopped agent's roster row repeats the handle as its display name; the config never does.
    display_name: detail.display_name ?? "",
    description: detail.description ?? "",
    system_prompt: detail.system_prompt ?? "",
  };
}

/**
 * The fields that differ from what was opened, and only those: a save must not
 * put back an old prompt somebody changed in the dashboard meanwhile. Null
 * when nothing changed.
 */
export function changesIn(opened: AgentDraft, draft: AgentDraft): Partial<AgentDraft> | null {
  const changes: Partial<AgentDraft> = {};
  if (draft.display_name.trim() !== opened.display_name.trim()) changes.display_name = draft.display_name.trim();
  if (draft.description.trim() !== opened.description.trim()) changes.description = draft.description.trim();
  if (draft.system_prompt !== opened.system_prompt) changes.system_prompt = draft.system_prompt;
  return Object.keys(changes).length ? changes : null;
}
