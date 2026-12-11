# Moving from OpenClaw or Hermes Agent

If you already run an assistant on OpenClaw or Hermes Agent, AgentFather can
move it to Olano in one conversation: its persona, its memory, its skills, its
scheduled jobs, its MCP servers and its model. You see the whole plan before
anything is written, and nothing secret ever travels: keys, bot tokens and
sign-ins are listed by name and entered again through secure links.

## What you need

- **The export.** On the old machine, zip the assistant's home folder:
  `~/.openclaw` for OpenClaw, `~/.hermes` for Hermes Agent. An OpenClaw backup
  archive (`.tar.gz`) works as it is. You may leave out the files that hold
  secrets (`.env`, and also `credentials/` and `auth-profiles.json` for
  OpenClaw, `auth.json` for Hermes Agent): nothing in them is imported, and
  the plan names every secret either way.
- **AgentFather, and an admin.** The import uses AgentFather's admin tools, so
  it runs in AgentFather's chat, and every change it makes waits for the usual
  approval cards (see [Human in the loop](human-in-the-loop.md)).

## How it goes

1. Attach the zip in AgentFather's chat and say what you want, for example
   *"Move my OpenClaw assistant to Olano"*. The file is saved in AgentFather's
   workspace.
2. AgentFather reads the export (it only reads: nothing in the export is run)
   and shows you the plan: the agents it will create and their names, the
   model each one gets, the persona, memory and skills that move, every
   scheduled job with its timezone, the MCP servers and channels, the secrets
   you will be asked for, and everything it cannot move, with the reason.
   Nothing has been written at this point.
3. Ask for changes in plain words (*"call it Quire"*, *"use the default
   model for the orders agent"*, *"only import the main agent"*), and
   AgentFather plans again. When it looks right, say yes.
4. AgentFather applies the plan one step at a time: it creates each agent,
   copies the persona, memory and notes into its workspace, installs its
   skills, adds its MCP servers, schedules its jobs and starts it. If a step
   fails it stops and tells you which steps ran.
5. It then sends you a secure link for each secret and channel (see
   [Ask the agent](ask-the-agent.md#magic-links-the-default-whenever-a-browser-is-needed)):
   `magic_link_request_secret` for a bot token or a key,
   `magic_link_connect_channels` to pair WhatsApp or WeChat with a QR code, and
   `magic_link_connect_service` for an OpenAI Codex or MCP sign-in.
6. Finally it sends each new agent a test question only its imported memory
   can answer, tells you the reply, and offers to delete the upload and its
   working copy.

## What moves where

| From OpenClaw | From Hermes Agent | In Olano |
|---|---|---|
| Each agent in `openclaw.json` (one, if there is no list) | The main home and each profile under `profiles/` | One new agent each, named after the agent or profile (you can rename it) |
| `SOUL.md`, `USER.md`, `IDENTITY.md` (or the identity in `openclaw.json`), the part of `AGENTS.md` you wrote | `SOUL.md`, `memories/USER.md` | The same files in the new agent's workspace, read into its prompt |
| `MEMORY.md`, daily notes in `memory/` | `memories/MEMORY.md` | `MEMORY.md` (Hermes entries become bullets under "Moved from Hermes Agent"); notes from the last two weeks in `memories/`, older ones in `knowledgebase/`, where the agent's search finds them |
| `HEARTBEAT.md`, `BOOT.md`, dream notes, `.learnings/` | | Kept for reference in `knowledgebase/imported-openclaw/` |
| Skills in the workspace and in `~/.openclaw/skills` | Skills you made or changed | Installed on the new agent, each one checked like any other skill install |
| Scheduled jobs that run an agent turn | Scheduled jobs | Scheduled tasks on the [Scheduler](../dashboard/scheduler.md) tab |
| MCP servers | MCP servers in `config.yaml` | The agent's **MCP** tab, with credentials as vault references |
| The agent's model | The model in `config.yaml` | The same model when its provider is connected here, otherwise the deployment's default (the plan says which) |
| Telegram, Discord and Slack settings, with their allow lists | Telegram, Discord and Slack settings from `.env` | The agent's **Connectors** tab; the bot token goes in through a link |
| Other workspace files | | Copied into the new workspace as they are |

Files that are still the projects' stock templates, never edited, are left
behind: Olano writes its own.

## Scheduled jobs

- Every job becomes standard five-field cron (`0 8 * * 1-5` is weekdays at
  08:00). OpenClaw's six-field form loses its seconds; `@daily` and the other
  nicknames are spelled out.
- A job keeps its timezone. A job without one takes the assistant's timezone
  (OpenClaw's user timezone, Hermes Agent's `HERMES_TIMEZONE` or `timezone`
  setting), and UTC when there is none.
- A paused job arrives paused. A one-off that has not run yet arrives as a
  one-off at the same time.
- An interval becomes cron when cron can say it exactly (every 15 minutes,
  every 2 hours at :15, every day at 07:30). Otherwise the plan lists the job
  so you can set a schedule yourself.
- A job that posted its result to a chat now runs in the agent's own thread;
  the plan notes where it used to post, so you can ask the agent to send it to
  a channel. A Hermes repeat count ("run 3 times") is not kept: the job repeats
  until you pause it, and the plan says so on that job.

## What never moves

| Not moved | What to do instead |
|---|---|
| API keys, bot tokens, passwords | Enter them through the links AgentFather sends; they go straight into the [vault](../dashboard/vault.md) |
| OpenAI Codex and MCP sign-ins, WhatsApp pairing | Sign in or pair again through a link |
| Chat history | It stays with the old assistant |
| The memory search index | Olano builds its own from the notes |
| Jobs that run a command or a script instead of an agent turn, one-offs already in the past, cron syntax standard cron does not have (`L`, `W`, `#`) | Listed in the plan; recreate them as agent tasks if you still want them |
| Channels Olano has no connector for (IRC, for example), and Signal or Matrix settings | Listed in the plan; Signal and Matrix are set up again on the **Connectors** tab |
| Skills that came with OpenClaw or Hermes Agent and were never changed | Olano ships its own; ask an agent to find an equivalent |

If a copied note contained something shaped like a key or a token, the text is
replaced with a marker and the plan names the file.

## After the move

- **Stop the old assistant before reconnecting a channel.** One Telegram bot
  token or WhatsApp number cannot serve two assistants: the old one would keep
  answering.
- After a bot token is entered, AgentFather restarts that agent so the channel
  connects.
- An MCP server that was started with a folder on the old machine (a
  filesystem server, for example) is flagged in the plan: check the path, or
  change it on the agent's **MCP** tab.
- Everything that moved is ordinary Olano configuration: the files are on the
  agent's [Files](../dashboard/files.md) tab, the jobs on the Scheduler, the
  skills on its **Skills** tab, and you can change any of it as usual.
