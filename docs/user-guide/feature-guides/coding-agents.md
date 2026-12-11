# Coding agents

An agent can hand a programming job to **OpenCode**, an open-source coding
agent, and get back a plain account of what it did: its answer, every step it
took, the files it changed and what the run cost. OpenCode works on one
project folder in the agent's workspace, inside the agent's own sandbox, so it
reaches the same files and the same tools the agent has and nothing else.

Your agent stays in charge of the conversation. It decides when a job is worth
handing over, writes the task, reads the result and tells you what happened,
in chat or on any channel the agent answers on.

## Turning it on

1. Give the agent the **Coding agents (OpenCode)** toolkit on its **Tools**
   tab, or ask the agent to add it to itself (*"add the coding agents
   toolkit"*). It brings two tools: `coding_agent_list`, which says what is
   available, which model a run would use and whether its key is set, and
   `coding_agent_run`, which runs a job.
2. Store the API key of the model provider OpenCode should use in the
   [vault](../dashboard/vault.md), for example `OPENAI_API_KEY`. The agent can
   also send you a link to enter it. Olano credits do not pay for OpenCode:
   it calls the provider with your key, and Olano's own service key is never
   handed to it.

| Model provider in OpenCode | Key it reads |
|---|---|
| `openai/...` | `OPENAI_API_KEY` |
| `anthropic/...` | `ANTHROPIC_API_KEY` |
| `google/...` | `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) |
| `openrouter/...` | `OPENROUTER_API_KEY` |
| `xai/...`, `mistral/...`, `groq/...`, `deepseek/...` | that provider's usual `..._API_KEY` |

Only the one key the chosen model needs is passed to OpenCode, and only for
the length of the run.

## What a run looks like

You ask, for example: *"Have OpenCode fix the member discount bug in
projects/shop, then run the tests."*

1. The agent calls `coding_agent_run` with the task and the folder. A run is
   approved like a shell command. Under the *Supervised* and *Locked-down*
   modes (the `safe` and `production` profiles), or with *Ask before shell
   commands* switched on, an approval card names the folder and the task, and
   nothing starts until a person approves it. Under the default *Trusted* mode
   it starts at once; set `security.tools.coding_agent_run.approval` to
   `"always"` to have it ask there too. The setting that approves low-risk
   commands on its own never starts a run, but an agent with approvals
   switched off, or a chat in *Auto* mode, does not ask; see
   [Human in the loop](human-in-the-loop.md).
2. OpenCode starts in the agent's sandbox, in that folder. The first run
   installs the OpenCode release Olano pins, which takes a little longer. The
   install is kept in the folder every sandbox on the deployment shares for
   installed tools, so later runs reuse it, including other agents' runs and
   runs after a sandbox is rebuilt.
3. It reads the code, edits files and runs commands, much as a developer
   would. If it asks permission for something beyond that, Olano refuses on
   your behalf and lists the request in the result; the agent tells you, and
   you decide.
4. The agent gets back:

| Part of the result | What it holds |
|---|---|
| Header | How the run ended, how long it took, the model, the mode, and where it ran |
| Session | A reference to this run, such as `2026-12-10/101224-opencode`, that the agent passes back to continue the same OpenCode session; Olano finds OpenCode's own session id in the run's record |
| Its reply | OpenCode's own closing answer |
| What it did | One line per step: `read: pricing.py`, `edit: pricing.py`, `execute: python3 -m pytest -q` |
| Changes in the folder | The project's changed files and line counts, when the folder is a git repository |
| Refused requests | Anything it asked permission for, which Olano refused |
| Usage | Tokens and, when the provider reports it, the cost |
| Full transcript | A file under `.olano/coding-agents/` in the workspace with every event of the run |

To follow up (*"now add a test so it can't come back"*), the agent continues
the same session, so OpenCode still has the earlier work in front of it. A
session continues only in the folder it started in; for another folder the
agent starts a new one.

## Choosing the folder, model and mode

- **Folder.** A folder inside the agent's workspace, such as `projects/shop`.
  Not the workspace itself, and not its `.olano` folder. A git repository is
  best: the result then shows exactly what changed, and you can review or undo
  it like any other change.
- **Model.** As OpenCode names it, `provider/model`, for example
  `openai/gpt-6-luna`. Left out, a run uses the agent's own model when that
  model's provider is one of the above. An agent on an Olano model tier has
  no direct equivalent, so it must name one; nothing is sent to a provider you
  did not choose.
- **Mode.** `build` (the default) lets OpenCode edit files and run commands in
  the folder. `plan` is read-only: use it for questions, reviews and plans.
- **Time limit.** 20 minutes unless the agent asks for another (1 to 60). A
  run that reaches it is stopped, and whatever it had done so far is reported.

## Where it runs

On a deployment where agents have a sandbox (every managed deployment, and any
install with the sandbox turned on), OpenCode runs **inside the agent's
sandbox**, with the sandbox's network rules and limits. When the run ends,
Olano stops every process it started there, including any it left behind.

On an install without a sandbox, it runs on the machine itself only where
agents are already allowed to run commands there; otherwise the toolkit says
it has nowhere to run instead of falling back to the machine.

The sandbox needs to reach the npm registry (to install OpenCode the first
time) and the model provider. A sandbox whose network rules block either gets a
clear error naming what failed. A sandbox with no network at all is refused
before the run starts, with the reason, and `coding_agent_list` says so up
front: that is an agent whose `agent.json5` has a `lionclaw_docker` backend
block with `network: "none"`, which is also what that block gets when it names
no network (see [the `backend` block](../agent-json5.md)). Set
`network: "bridge"` in that block; the sandbox is rebuilt on the agent's next
start, and its workspace is kept. The sandboxes Olano creates for agents on
its own, including every one on a managed deployment, always have a network.

OpenCode also needs **at least 768 MB of sandbox memory**. With less it does
not fail, it stalls until the time limit, so a run in a smaller sandbox is
refused before it starts, with the reason, and `coding_agent_list` shows the
sandbox's memory up front. The automatic limit is a quarter of the machine's
memory, never below 512 MB, so this mostly concerns machines with less than
about 3 GB. Raise it for every agent in **Config → Sandbox resources**, or for
one agent with `sandbox: { memory: "2g" }` in its `agent.json5` (see
[the `sandbox` block](../agent-json5.md)). The sandbox is rebuilt on the
agent's next start, and its workspace is kept.

Above that floor OpenCode has no fixed size: it uses more memory the more the
sandbox has. With a session open and nothing to do it holds about 300 MB. On
the same small job (a one-line fix and its tests, then a follow-up), it
reached about 700 MB in a 768 MB sandbox and 1.3 to 1.6 GB in a 2 GB one. It
finished in both, but the fix took about twice as long in 768 MB: a little
under four minutes, against just under two. The project's own builds and
tests run in the same sandbox and share its memory.
