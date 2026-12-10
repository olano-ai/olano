---
name: olano-import
category: platform
tier: light
requires_tools: [olano_create_agent, olano_write_agent_file, olano_install_skill, olano_scheduler_create, olano_list_models]
description: "Move someone's assistant from OpenClaw or Hermes Agent to Olano in one conversation: read the export they upload (a zip of ~/.openclaw or ~/.hermes, a folder, or an OpenClaw backup archive), show a plan of the agents, persona, memory, skills, scheduled jobs, MCP servers, channels and models that will move, and only after they say yes apply it with the olano_* tools. Secrets and sign-ins are never copied: they are listed by name and collected through secure links. Use when the person mentions OpenClaw, Hermes Agent, ~/.openclaw, ~/.hermes, or moving, migrating or importing an assistant they already have. AgentFather only: it needs the olano_* tools."
trigger: The person wants to bring an assistant over from OpenClaw or Hermes Agent.
---

# Moving an assistant from OpenClaw or Hermes Agent

A planner script reads the person's export and writes a plan plus a staging
folder. You show the plan, wait for a yes, then apply it step by step with
your own tools. The planner reads files and never runs anything from the
export; it writes only inside the staging folder.

`scripts/olano_import.py` is relative to this skill's base directory (shown
where the skill was loaded). Standard library only.

## What moves, and what does not

| From the export | Lands in Olano as |
|---|---|
| Each OpenClaw agent, or each Hermes profile | One new agent (`olano_create_agent`) |
| SOUL.md, USER.md, IDENTITY.md, the person's own part of AGENTS.md | The same files in the new agent's workspace |
| MEMORY.md (Hermes entries become bullets), daily notes | MEMORY.md; notes from the last two weeks in `memories/`, older ones in `knowledgebase/` where search finds them |
| Workspace and user skills | Installed with `olano_install_skill`, which checks each one |
| Scheduled jobs (agent turns) | `olano_scheduler_create`: standard 5-field cron, timezone kept, paused jobs stay paused |
| MCP servers | `olano_add_mcp_server`, credentials as `${vault:NAME}` references |
| Model | The same `provider:model` when that provider is connected here, otherwise the default you pass |
| Telegram, Discord and Slack settings (allow lists) | The agent's channel entry; the token goes in through a secure link |

Never moved: API keys, bot tokens, passwords, OAuth sign-ins, WhatsApp
pairing, chat history and the memory search index. Stock template files the
person never edited are left behind. Command and script jobs (no agent turn)
and channels Olano has no connector for are listed in the plan under
"Not imported".

## The procedure

**1. Get the export.** Ask the person to zip their `~/.openclaw` folder (or
`~/.hermes`) on the old machine and attach the zip here; an OpenClaw backup
archive (`.tar.gz`) or a folder in your workspace works too. Attachments land
in your `uploads/` folder. Tell them they can leave `.env`, `credentials/` and
`auth-profiles.json` out of the zip: nothing in them is imported anyway, and
the plan lists every secret by name either way.

**2. Learn this deployment.** Call `olano_list_agents` (names already taken)
and `olano_list_models` (connected providers and its `suggested_default`).

**3. Plan.** Run the planner with your shell, from your workspace:

```bash
python3 <skill>/scripts/olano_import.py plan uploads/<export> \
  --out imports/<short-name> \
  --connected <provider,provider> \
  --existing <name,name> \
  --default-model <suggested_default>
```

Pass exactly what step 2 returned, never a guess: a provider missing from
`--connected` loses its model, and a `--default-model` this deployment cannot
run is given to every agent whose model does not carry over (the plan warns
about both).

It prints the plan (also saved as `plan.md`) and writes `plan.json`. Show the
person the plan in full: what each new agent gets, the schedules with their
timezones, the secrets they will be asked for, and everything under
"Not imported" and "Warnings". Then stop and wait for an explicit yes.

To change the plan, run the planner again into an empty `--out` folder (or the
same one, which it reuses) with any of:
`--rename <source>=<name>`, `--model <source>=<provider:model>`,
`--only <source>,<source>`. A `<source>` is the OpenClaw agent id or the
Hermes profile name shown in each heading.

**4. Apply, only after a yes.** Read `plan.json` and call every entry of
`steps` in order, with exactly its `tool` and `args`. A step with
`uses_result_of` pauses a job: put the `id` returned by that earlier
`olano_scheduler_create` step in its `task_id`. If a step fails, stop, tell the
person which steps ran and which did not, and fix the cause before going on;
never skip a step silently.

This import is the one time you write into a new agent's workspace before it
first boots: the `olano_write_agent_file` step copies the staged persona,
memory and notes in on purpose, and the workspace set-up adds only the files
that are still missing. Do not edit the staged files unless the person asks.

**5. Reconnect what could not be copied.** Offer every entry of `after`, one
by one, in the same message as the summary:

- a channel token or a tool's key: `magic_link_request_secret` with the
  `name` and `agent` given; after a channel token is saved, restart that agent
  with `olano_restart_agent` so it connects;
- a model provider key: `magic_link_request_secret(provider=...)`, only if
  they want that provider here;
- WhatsApp or WeChat: `magic_link_connect_channels`, which pairs with a QR
  code;
- OpenAI Codex or an MCP server that signs in with OAuth:
  `magic_link_connect_service`.

Never ask for a secret in the chat and never repeat one the person pastes;
send the link instead. Before a channel is reconnected, tell them to stop the
old OpenClaw or Hermes gateway: one bot token or WhatsApp number cannot serve
two assistants at once, and the old one would keep answering.

**6. Check and tidy up.** Follow `finish` in `plan.json`. For each entry of
`finish.check`, read the file it names (a path inside that agent's workspace,
such as `MEMORY.md`), then ask the agent with `olano_test_agent` something only
that file answers (a client, a price or a date), and tell the person what it
said. Then offer to delete the staging folder and the uploaded export, which
may hold personal notes. The message that ends the import holds all of it:
what was done, the links from step 5, each test's answer and this offer. Once
the person says yes, run `finish.cleanup_once_they_say_yes`, which is:

```bash
python3 <skill>/scripts/olano_import.py cleanup imports/<short-name> --export uploads/<export>
```

`cleanup` refuses a folder that is not an import plan, and keeps an export
that is not the one the plan was made from.

## Good to know

- Daily notes older than two weeks are searchable but not in the prompt; a
  Hermes MEMORY.md arrives as bullets under "Moved from Hermes Agent".
- OpenClaw's six-field cron drops its seconds; an interval becomes cron only
  when cron can say it exactly (otherwise the job is listed, not created). A
  Hermes repeat count is not kept: the job repeats until paused, and the plan
  says so on that job.
- A job that posted to a chat in the old tool now runs in the agent's own
  thread; the plan notes where it used to post, so the person can ask the agent
  to send it to a channel.
- An MCP server started with a local path (a folder on the old machine) is
  flagged under "Warnings": check the path, or change it after the import.
- Credential-shaped text inside copied notes is replaced with a marker, and
  the plan lists which files had something removed.
