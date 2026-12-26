<a id="readme-top"></a>

<div align="center">

<img src=".github/readme/banner.jpg" alt="Olano: AI agents that get things done. A self-hosted team of agents with memory, tools, channels and a schedule, shown in the dashboard on a desktop and a phone" width="960">

### Your own team of AI agents, on your own machine.<br>Give them jobs, connect their tools, and watch every step in a dashboard you control.

[![CI](https://github.com/olano-ai/olano/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/olano-ai/olano/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/olano-ai/olano?logo=github&color=ff6a3d&labelColor=15151a)](https://github.com/olano-ai/olano/releases)
[![GitHub stars](https://img.shields.io/github/stars/olano-ai/olano?style=flat&logo=github&color=ff6a3d&labelColor=15151a)](https://github.com/olano-ai/olano/stargazers)
[![Forks](https://img.shields.io/github/forks/olano-ai/olano?style=flat&logo=github&color=ff6a3d&labelColor=15151a)](https://github.com/olano-ai/olano/forks)
[![Contributors](https://img.shields.io/github/contributors/olano-ai/olano?color=ff6a3d&labelColor=15151a)](https://github.com/olano-ai/olano/graphs/contributors)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-ff6a3d?logo=python&logoColor=white&labelColor=15151a)](pyproject.toml)
[![Docs](https://img.shields.io/badge/docs-docs.olano.ai-ff6a3d?labelColor=15151a)](https://docs.olano.ai)
[![License: MIT](https://img.shields.io/badge/license-MIT-ff6a3d?labelColor=15151a)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/olano-ai/olano?color=ff6a3d&labelColor=15151a)](https://github.com/olano-ai/olano/commits/main)

[![Install in one line](https://img.shields.io/badge/⚡_Install_in_one_line-ff6a3d?style=for-the-badge&labelColor=15151a)](#-quick-start)
[![Watch the demos](https://img.shields.io/badge/▶_Watch_the_demos-15151a?style=for-the-badge)](demo/README.md#the-videos)
[![Get the Android app](https://img.shields.io/badge/📱_Get_the_Android_app-15151a?style=for-the-badge)](https://play.google.com/store/apps/details?id=ai.olano.app)
[![Read the docs](https://img.shields.io/badge/📖_Read_the_docs-15151a?style=for-the-badge)](https://docs.olano.ai)
[![Star Olano](https://img.shields.io/badge/⭐_Star_Olano-15151a?style=for-the-badge)](https://github.com/olano-ai/olano/stargazers)

[**See it work**](#-see-it-work) · [**Quick start**](#-quick-start) · [**Phone app**](#-phone-app) · [**Tour the dashboard**](#-tour-the-dashboard) · [**Features**](#-features) · [**Architecture**](#-architecture) · [**Contribute**](#-contributing) · [**Website**](https://olano.ai)

<img src=".github/readme/demo-hero.gif" alt="Animated tour: the overview of an AI team, each agent's job, a chat where you watch the agent work step by step" width="880">

<sub>From the <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-tour-landscape.mp4">one-minute tour</a>, recorded from the real dashboard with a fictional business.</sub>

</div>

---

## 💡 What can you do with Olano?

Olano is a free, open-source platform for running AI agents on your own machine
or server. Give an agent a job, connect the tools it needs, and follow its work
in a web dashboard. Agents can research, write, work with files, remember context,
and work together as a team.

| | |
|---|---|
| 🎯 **Give an agent a useful job** | Research a topic, compare suppliers, draft content, or help with a codebase using the tools you enable. |
| 👥 **Build a team** | Start from an agent template or let Agent Father, Olano's built-in assistant, help create agents that delegate work to specialists. |
| 🧠 **Keep context between conversations** | Each agent has its own files, memory, instructions and skills. |
| ⏰ **Run recurring work** | Schedule tasks and reach agents through the dashboard or connected channels such as Telegram, Slack and Discord. |
| 🔐 **Choose how it runs** | Use your preferred model providers, configure tool access and approvals, and keep agent workspaces on your infrastructure. |

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 🎬 See it work

Every clip below is cut from a demo recorded from the real dashboard, driven by a script, with a made-up business.

<table>
<tr>
<td width="50%" valign="top"><b>Ask, and watch every step</b><br><sub>One question: the steps, a chart in the answer, the report saved as a file. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-chat-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-chat.gif" alt="Animated demo: an agent reads a file, runs the numbers and answers with a chart"></td>
<td width="50%" valign="top"><b>Hire an agent like a new colleague</b><br><sub>Name it, describe the job in your own words, pick how it thinks. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-create-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-create.gif" alt="Animated demo: creating a new agent from the New agent dialog"></td>
</tr>
<tr>
<td width="50%" valign="top"><b>One agent asks another</b><br><sub>Hand-offs between agents, all on the record. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-team-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-team.gif" alt="Animated demo: one agent asks two others for help and the exchange is shown"></td>
<td width="50%" valign="top"><b>Work on the clock</b><br><sub>Weekday reports and checks, on a timetable you can see. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-schedule-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-schedule.gif" alt="Animated demo: scheduled tasks and the calendar"></td>
</tr>
<tr>
<td width="50%" valign="top"><b>It asks before it acts</b><br><sub>Approve or decline before an email is sent. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-control-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-control.gif" alt="Animated demo: an approval card before an email is sent, then approving it"></td>
<td width="50%" valign="top"><b>It remembers</b><br><sub>Memory you can read and edit, notes, and searchable documents. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-memory-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-memory.gif" alt="Animated demo: the agent memory file, adding a fact, notes and knowledge search"></td>
</tr>
<tr>
<td width="50%" valign="top"><b>Ideas while you sleep</b><br><sub>Cortex: background workers that notice things and score ideas for you to approve. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-cortex-landscape.mp4">Full video</a></sub><br><img src=".github/readme/demo-cortex.gif" alt="Animated demo: Cortex finds something, brainstorms and scores ideas, then one is approved"></td>
<td width="50%" valign="top" align="center"><b>In your pocket</b><br><sub>The phone app: chats, Cortex and approvals. <a href="https://play.google.com/store/apps/details?id=ai.olano.app">On Google Play</a>, iOS coming soon. <a href="https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-mobile-portrait.mp4">Full video</a></sub><br><img src=".github/readme/demo-mobile.gif" alt="Animated demo: the Olano phone app, a chat with an agent" width="260"></td>
</tr>
</table>

<p align="center">▶ <b>More films</b>, including the one-line install, connections, group chats and published pages, are listed in <a href="demo/README.md#the-videos"><code>demo/README.md</code></a>.</p>

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 🚀 Quick start

The recommended installation uses Docker Compose. You need:

- Linux, macOS with Docker Desktop, or Windows with Docker Desktop and WSL 2.
- Docker Engine and the Compose plugin. On Linux, the installer can help install them.
- At least 2 CPUs, 4 GB RAM and 10 GB of disk space.
- Access to a model provider. You can use your own API keys; an Olano Cloud account is optional.

### 1. Install Olano

```bash
curl -fsSL https://raw.githubusercontent.com/olano-ai/olano/main/install.sh | bash
```

This starts the runtime, dashboard and Postgres in three containers under
`~/olano` and prints your dashboard address and a **one-time setup code**.

### 2. Open the dashboard

Open the address printed by the installer, usually `http://localhost:3200` on a
laptop. Enter the setup code, create your admin account, and connect your model
provider in the setup wizard.

### 3. Give your first agent a job

The wizard introduces **Agent Father**, which helps you create and manage agents.
Try asking:

> Create a research assistant that can search the web and save reports to its workspace.

Then open your new agent in Chat and give it a small, concrete task:

> Compare three open-source note-taking apps. Save a short Markdown report with sources.

You can follow the work in Chat and inspect the saved report in Files. Enable the
needed tools and model access when configuring the agent.

Installation options, updates, backups and troubleshooting are covered in the
[self-hosting guide](deploy/self-host/README.md). Developers can also
[run from source](#-from-source).

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 📱 Phone app

**Anyone can use the Olano app with their own self-hosted Olano.** Chat with your
agents, follow Cortex and approve work from your phone, connected to your own server.
An Olano Cloud account is not required.

[![Get it on Google Play](https://img.shields.io/badge/Get_it_on_Google_Play-ff6a3d?style=for-the-badge&logo=googleplay&logoColor=white&labelColor=15151a)](https://play.google.com/store/apps/details?id=ai.olano.app)
![iOS app coming soon](https://img.shields.io/badge/iOS_app-coming_soon-15151a?style=for-the-badge&logo=apple&logoColor=white&labelColor=15151a)

1. Give your deployment an `https://` address your phone can reach. The app does not
   open plain `http://` addresses such as `http://localhost:3200`; the self-hosting guide
   shows [how to set the address](deploy/self-host/README.md#the-address).
2. Install the app, enter that address, and sign in with your dashboard account.

No deployment yet? Tap **Try the demo** on the app's first screen. The
[phone app guide](docs/user-guide/feature-guides/mobile-app.md) covers the rest, and
the source is in [`mobile/`](mobile/README.md).

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 💻 Tour the dashboard

Mission Control is a React single-page app served by the runtime, with desktop and phone layouts.

<table>
<tr>
<td width="33%" valign="top"><b>Overview</b><br><sub>Your team at a glance.</sub><br><img src="docs/user-guide/assets/screenshots/overview.webp" alt="Dashboard overview with agents, chats and scheduled tasks"></td>
<td width="33%" valign="top"><b>Agents</b><br><sub>One card per agent and its job.</sub><br><img src="docs/user-guide/assets/screenshots/agents.webp" alt="The agents list with four agents"></td>
<td width="33%" valign="top"><b>Agent settings</b><br><sub>Model, access, tools, skills and more.</sub><br><img src="docs/user-guide/assets/screenshots/agent-detail.webp" alt="An agent's settings page"></td>
</tr>
<tr>
<td width="33%" valign="top"><b>Chat</b><br><sub>Every tool call, then the answer.</sub><br><img src="docs/user-guide/assets/screenshots/chat.webp" alt="A chat in which an agent compares three suppliers and saves a report"></td>
<td width="33%" valign="top"><b>Files</b><br><sub>Each agent's own workspace.</sub><br><img src="docs/user-guide/assets/screenshots/files.webp" alt="The files view showing a saved report"></td>
<td width="33%" valign="top"><b>Memory</b><br><sub>A plain file you can read.</sub><br><img src="docs/user-guide/assets/screenshots/memory.webp" alt="The memory view with preferences, suppliers and team notes"></td>
</tr>
<tr>
<td width="33%" valign="top"><b>Org chart</b><br><sub>Who works with whom.</sub><br><img src="docs/user-guide/assets/screenshots/org-chart.webp" alt="An org chart of four agents and the owner"></td>
<td width="33%" valign="top"><b>Agent to agent</b><br><sub>Every hand-off on record.</sub><br><img src="docs/user-guide/assets/screenshots/agent-to-agent.webp" alt="The agent-to-agent activity log"></td>
<td width="33%" valign="top"><b>Issues</b><br><sub>A tracker shared by agents and people.</sub><br><img src="docs/user-guide/assets/screenshots/issues.webp" alt="A shared issues list"></td>
</tr>
<tr>
<td width="33%" valign="top"><b>Scheduler</b><br><sub>Recurring jobs per agent.</sub><br><img src="docs/user-guide/assets/screenshots/scheduler.webp" alt="Scheduled tasks with their next run"></td>
<td width="33%" valign="top"><b>Calendar</b><br><sub>The month at a glance.</sub><br><img src="docs/user-guide/assets/screenshots/calendar.webp" alt="A calendar of scheduled runs"></td>
<td width="33%" valign="top"><b>Connections</b><br><sub>Google, Microsoft 365, Slack, Notion and more.</sub><br><img src="docs/user-guide/assets/screenshots/connections.webp" alt="The connections tab with service cards"></td>
</tr>
<tr>
<td width="33%" valign="top"><b>Tools</b><br><sub>A large catalog of tools, switched on per agent.</sub><br><img src="docs/user-guide/assets/screenshots/tools.webp" alt="The tools catalog with toggles"></td>
<td width="33%" valign="top"><b>Providers</b><br><sub>Bring your own key, or a managed tier.</sub><br><img src="docs/user-guide/assets/screenshots/providers.webp" alt="The model providers page"></td>
<td width="33%" valign="top"><b>Vault</b><br><sub>Encrypted credentials, scoped per agent.</sub><br><img src="docs/user-guide/assets/screenshots/vault.webp" alt="The locked credentials vault"></td>
</tr>
</table>

<table>
<tr>
<td width="30%" valign="top" align="center"><img src="docs/user-guide/assets/screenshots/chat-mobile.webp" alt="The dashboard chat at phone width" width="230"></td>
<td valign="middle">
<h3>📱 Works on your phone</h3>
The dashboard has a phone layout and installs as a PWA, and the <a href="#-phone-app">phone app</a> is on Google Play, with iOS coming soon. Agents also answer in the channels you already use: Telegram, Slack, Discord, WhatsApp, email and more.
</td>
</tr>
</table>

<sub>Screenshots come from the <a href="docs/user-guide/">user guide</a>, captured from a fictional four-agent team with no keys and no model calls.</sub>

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 🧩 Open source, with optional managed hosting

The Olano runtime in this repository is **MIT licensed**. You can self-host it,
read the code, modify it and contribute improvements. Self-hosting does not
require an Olano Cloud subscription. You cover your infrastructure and any model
or external service usage.

Prefer to have hosting managed for you? [Olano Cloud](https://cloud.olano.ai)
is an optional service. It also provides model credits for deployments that
choose to use them.

## 📦 Add skills and agent templates

<div align="center">
<img src=".github/readme/ecosystem.png" alt="Three repositories: olano, the app and runtime; skills, how to do a task; olano-agents, a role to start from" width="960">
</div>

These three repositories work together:

| Repository | What it provides |
| --- | --- |
| **[olano](https://github.com/olano-ai/olano)** | The app and runtime: dashboard, tools, memory, scheduling and agent execution. Start here. |
| **[skills](https://github.com/olano-ai/skills)** | Reusable instructions for tasks such as web research, design, debugging and social content. |
| **[olano-agents](https://github.com/olano-ai/olano-agents)** | Agent and team templates for engineering, marketing, design and other roles. |

A skill teaches an agent **how to do a task**. An agent template defines **a role
and its starting configuration**. Olano runs the agent and connects its tools.
The catalog READMEs explain how to install and customize each one.

## ✨ Features

<details>
<summary><b>Explore tools, channels, memory, models and platform features</b></summary>
<br>

| Area | What ships |
|---|---|
| **Agents and tools** | One `agent.json5` per agent: model, prompt, tools, subagents, skills, channels, schedule, memory and security settings. Tool integrations covering Google Workspace, Microsoft 365, GitHub, Git, Slack, Notion, Jira, Linear, Asana, Trello, HubSpot, Salesforce, Airtable, Stripe, PayPal, QuickBooks, Shopify, Zapier, Composio, X, LinkedIn, Reddit, YouTube, several market-data and trading venues, crypto wallets, web search, page reading, a headless browser, HTML to PNG/PDF/SVG rendering, SQL, files and more. Ready-made toolkit subagents, built-in skills (charts, web research, browser use, design, debugging, planning, code review, and the platform's own self-configuration skills), a document toolchain in the sandbox (LibreOffice, OCR, PDF tools), and starter archetypes with a larger catalog synced from Olano Cloud. |
| **Channels** | Platform adapters: Telegram, Discord, Slack, Email (IMAP/SMTP), Signal, Matrix, WhatsApp (bundled Node bridge, plus Twilio and Meta Cloud API variants), Mattermost, Home Assistant, SMS (Twilio), inbound webhooks, DingTalk, Feishu/Lark, WeCom, Weixin, iMessage via BlueBubbles, QQ, DeBox, and an OpenAI-compatible HTTP API. Live progress messages, approvals from chat, per-channel allowlists, and a multi-user mode with per-customer memory. |
| **Memory and learning** | `MEMORY.md` plus daily logs, a markdown notes wiki with backlinks, RAG over workspace documents (Chroma with torch-free embeddings), typed memory and a memory graph, background self-learning that distills transcripts into memory, and Cortex: background reasoning workers (Pulse briefings, ideation, memory gardening, skill authoring) that file their results in an approval queue. |
| **Dashboard** | Mission Control, a React/Vite single-page app served by the runtime: chat, agents, group chats, approvals, scheduler and calendar, memory, knowledge, notes, files, a terminal into the agent's shell, tools, vault, connections, providers, config, logs, activity, insights, issues, revision history, org chart, Cortex, external access and team accounts. Installable as a PWA; desktop and phone layouts. |
| **Security and sandboxing** | Shell commands run in a per-agent Docker sandbox with an egress firewall, or on the host behind an allow-list. Human-in-the-loop approval gates by tool category, trust levels, PII scanning on input and output, prompt-injection input scan and output scrubbing, skill audit, SSRF guard, rate limits and reply policies on external channels, an encrypted credentials vault with per-agent scoping, and automatic revision history of configuration files. |
| **Scheduling and autonomy** | Cron jobs per agent with timezones (APScheduler), `HEARTBEAT.md` polling, an issue tracker shared by agents and humans, outbound webhooks, and autonomy levels with categories that always require approval. |
| **Interoperability** | MCP client (stdio and HTTP, OAuth, connection health loop); MCP server that exposes agents as tools behind a built-in OAuth 2.1 authorization server; A2A client and server on the official `a2a-sdk`; ACP for editor integrations; agent-to-agent messaging inside one deployment. |
| **Model providers** | Bring your own key for Anthropic, OpenAI (API key or ChatGPT/Codex OAuth), Google Gemini, Google Vertex AI, Azure OpenAI, AWS Bedrock, Ollama (local), Groq, Mistral, DeepSeek, xAI, Qwen (DashScope), Moonshot, OpenRouter, Cohere, Fireworks, Together, Hugging Face, NVIDIA NIM and Perplexity. A managed `olano:*` tier exists for deployments connected to Olano Cloud. A deterministic `fake:` model exists for offline tests. |

</details>

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 🔧 From source

Requirements: Python 3.11 or newer (CI runs 3.13) and [uv](https://docs.astral.sh/uv/).
Optional: Node.js (dashboard build, WhatsApp bridge) and Docker (shell sandbox,
Postgres). To work on the runtime, clone the repository and run the installer:

```bash
git clone https://github.com/olano-ai/olano.git
cd olano
./install.sh        # Python, uv, deps, Node, Docker, Chromium, pre-commit; idempotent
                    # (./install.sh --docker from a clone is the Docker install)
# or, with Python and uv already present:
uv sync
```

The installer leaves a project `.venv`; either `source .venv/bin/activate` or
prefix commands with `uv run`.

```bash
export ANTHROPIC_API_KEY=...   # or configure another supported provider
uv run olano setup                    # interactive: home directory, provider, first agent
uv run olano doctor                   # health check: dependencies, workspace, vault, model access

uv run olano agents create --name scout --model anthropic:claude-sonnet-4-6
uv run olano --agent scout --message "What can you do?" --stream
uv run olano --agent scout -n "Summarize README.md"   # one-shot, pipe-safe with --quiet

uv run olano serve                    # all agents, channels, scheduler; API on :8765
uv run olano dashboard                # runtime plus the web UI (port 3200 by default)
```

Thread state is checkpointed to Postgres or SQLite: `install.sh` provisions a
Postgres container when Docker is available and falls back to SQLite otherwise.
The repository's own `docker-compose.yml` builds the image from this checkout
(`cp .env.example .env && docker compose up`), which is what you want when
changing the runtime itself.

## 📝 Configuration

<details>
<summary><b>An example <code>agent.json5</code>, the home directory and where the docs live</b></summary>
<br>

Agents are JSON5 files (comments and trailing commas allowed). A trimmed example:

```json5
{
  "name": "scout",
  "description": "Research assistant",
  "emoji": "🔎",
  "model": "anthropic:claude-sonnet-4-6",

  "tools": ["safe_shell", "web_search", "page_read"],

  "subagents": [
    {
      "name": "WebAgent",
      "description": "Web research, HTTP, download and screenshot specialist.",
      "system_prompt": "Handle live web research and compare sources.",
      "tools": ["page_read", "page_extract", "http_request", "url_download", "web_search"]
    }
  ],

  "memory": { "markdown": true, "rag": true, "self_learning": true },
  "backend": { "type": "local_shell", "root_dir": "workspace" },
  "security": { "profile": "developer", "trust_level": 3, "hitl_enabled": true, "hitl_shell": true },

  // Bot tokens live in the vault, never in this file.
  "channels": [{ "type": "telegram", "allowed_users": [123456789] }],

  "schedule": [
    {
      "cron": "0 9 * * 1-5",
      "timezone": "America/Costa_Rica",
      "message": "Summarize what changed overnight.",
      "thread_id": "morning-brief"
    }
  ]
}
```

Everything lives under one home directory:

```
~/.olano/                          # new installs; an existing ~/olano/ keeps being used
  config.yaml                      # deployment-wide settings
  organization.yaml                # org chart for agent-to-agent messaging
  agents/<name>/agent.json5        # one agent
  agents/<name>/workspace/         # AGENTS.md, SOUL.md, MEMORY.md, memories/, notes/, skills/ ...
  sessions/  vault/  skills/  catalog/
```

The home is resolved from `--home`, then `OLANO_HOME`, then `~/.olano` if it
exists, then `~/olano` if it exists (an install made while that visible name
was the default), and is created at `~/.olano` otherwise. A `~/olano` that is a source checkout
(this repository cloned from your home directory, so it holds `pyproject.toml`
or `.git`) is never the home, so the vault and the agents never land inside a
git work tree. A project-local `agents/` directory is also searched
during development only. Environment variables are named `OLANO_*`.

The user guide is published at [docs.olano.ai](https://docs.olano.ai): the
dashboard tab by tab, the full field references for `agent.json5` and
`config.yaml`, feature guides and troubleshooting. Its source is
`docs/user-guide/` in this repository (`uv sync --group docs && uv run mkdocs
serve` previews it), and the same pages are concatenated into
`olano/archetypes/knowledge_user_guide.md`, the copy seeded into every agent
workspace so an agent can answer platform questions from it.

</details>

## 🧱 Architecture

<div align="center">
<img src=".github/readme/architecture.png" alt="Architecture: agent.json5 becomes an AgentConfig, build_agent() wires it into a deepagents graph, and AgentRunner streams each turn to the CLI, the runtime server, channels, the scheduler and Cortex, and the dashboard" width="960">
</div>

<details>
<summary><b>How the pieces fit, and a map of the packages</b></summary>
<br>

Olano builds on LangChain's [Deep Agents](https://github.com/langchain-ai/deepagents)
and [LangGraph](https://github.com/langchain-ai/langgraph). Deep Agents provides
planning, tool use, delegation and context management. Olano adds agent
configuration, workspaces, integrations, channels, scheduling, the dashboard and
the server that keeps agents running.

```
agent.json5 -> AgentConfig -> build_agent() -> AgentRunner -> CLI (one-shot)
                                                     |-> runtime server (REST + SSE)
                                                     |-> channel adapters
                                                     |-> scheduler and Cortex workers
                                                     '-> dashboard (over the API)
```

`build_agent()` wires the model, a filesystem or sandbox backend, tools, skills,
middleware and a checkpointer into one deepagents graph; `AgentRunner` streams
a turn as typed events that every surface consumes.

| Package | Role |
|---|---|
| `olano/core` | Agent builder, runner, prompt assembly, checkpointers, MCP setup and health, detached turn execution |
| `olano/config` | `AgentConfig` and the `agent.json5` schema, home resolution, `config.yaml` settings, JSON5 parsing |
| `olano/runtime` | The long-running server: agent boot, FastAPI REST/SSE API, auth, uploads, disk monitor |
| `olano/platforms` | Messaging adapters and the shared progress, delivery and approval machinery |
| `olano/tools` | Toolkit modules, the generated tool-name index, per-agent credential resolution |
| `olano/skills` | Skill discovery, gating and the built-in skills |
| `olano/memory` | Markdown memory, notes store, RAG, typed memory, memory graph, self-learning |
| `olano/scheduler` | APScheduler cron jobs, heartbeat polling, scheduled-job database |
| `olano/security` | HITL policy, trust levels, PII and input/output scanning, shell guard, egress firewall, SSRF guard |
| `olano/dashboard_2.0` | Mission Control (React, Vite, TypeScript) |
| `olano/mcp_server` | Inbound MCP: agents as tools, token store, OAuth 2.1 authorization server |
| `olano/a2a` | A2A client and server, task store |
| `olano/cognition` | Cortex background workers, FAST/DEEP routing, approval guard |
| `olano/catalog` | Cloud catalog sync: models, MCP directory, connectors, skills, archetypes |
| `olano/backends` | The Docker sandbox backend and the interpreter shims every shell lane gets |

Other packages worth knowing: `olano/cli` (Click CLI and the Textual setup
wizard), `olano/vault` (encrypted credentials), `olano/archetypes` (templates,
installer, user guide), `olano/magic_links` (phone-friendly one-time links for
sign-in and secrets), `olano/issues`, `olano/revisions`, `olano/groups` and
`olano/pages`.

</details>

<p align="right"><a href="#readme-top">back to top ↑</a></p>

## 🧪 Development

```bash
make dev            # uv sync --group dev, pre-commit install
make check          # ruff lint, format check, mypy
make test           # the full pytest suite, serial
make test-fast      # same suite in parallel (pytest-xdist)
make test-sandbox   # live tests against a real sandbox container (Docker + the sandbox image)
make test-e2e       # Playwright tests for the dashboard (Node + Chromium)
```

Dashboard development runs Vite against a separately started runtime:

```bash
uv run olano serve                                   # API on :8765
cd olano/dashboard_2.0 && npm install && npm run dev   # UI on :3201, proxies /api
npm run build && npm run typecheck && npm run test:unit
```

Where to read next:

- [`CONTRIBUTING.md`](CONTRIBUTING.md): development setup, the checks a change must pass, and the review conventions.
- `CLAUDE.md`: the environment facts and module map maintained for coding agents and humans alike.
- `docs/user-guide/`: the source of [docs.olano.ai](https://docs.olano.ai); `docs/channels/` holds per-channel setup guides and `docs/RELEASING.md` the release procedure.
- `deploy/`: the self-hosted compose stack (`deploy/self-host/`), plus host and all-in-one container deployment scripts.

GitHub Actions: `ci.yml` (lint, format, type check and dependency audit; the
test suite; a package build), `e2e.yml` (browser tests on dashboard changes),
`sandbox-live.yml` (the container suite against the real sandbox image),
`build-images.yml` (`:edge` runtime images from `main` once its checks are
green) and `release.yml` (a `vX.Y.Z` tag, pushed or created by dispatching the
workflow with a version, promotes that commit's images to `:X.Y.Z`, `:X.Y` and
`:latest`, and publishes a GitHub Release).
`docs/RELEASING.md` has the release procedure.

## 🤝 Contributing

> **Olano is built in the open, and there is room for you in it.** Bug reports, ideas and pull requests are all welcome.

### Why contribute?

- 🔌 **Your work reaches real agents.** A new tool, channel adapter or dashboard view is something every self-hosted team can use the next day.
- 🧪 **Tests run offline.** A deterministic `fake:` model lets you run agents and the full test suite with no provider key.
- 🗺️ **The map is written down.** `CLAUDE.md` is a detailed engineering reference, kept for coding agents and humans alike, and `docs/user-guide/` explains every feature.
- 🤖 **AI-assisted contributions welcome.** The same reference that guides people guides coding agents, so they start with the right context.

### 🌱 Your first pull request

1. **Find something to do.** Browse issues labelled [good first issue](https://github.com/olano-ai/olano/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [help wanted](https://github.com/olano-ai/olano/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22), or open an issue to propose a change first.
2. **Set up:** `git clone https://github.com/olano-ai/olano.git && cd olano && make dev`.
3. **Talk to an agent offline:** `OLANO_CHECKPOINT_BACKEND=sqlite uv run olano --agent test-agent-fake --message "Hello" --stream`.
4. **Run the checks:** `make check` and `make test-fast`, plus the extra checks in [CONTRIBUTING.md](CONTRIBUTING.md) for what you touched.
5. **Open a pull request** and fill in the template. A maintainer reviews every one.

| Good places to start | Where |
|---|---|
| 🧰 A new tool or toolkit | `olano/tools` |
| 💬 A messaging channel adapter | `olano/platforms` |
| 🖥️ Dashboard views, at desktop and phone width | `olano/dashboard_2.0` |
| 📖 Clearer user guide pages | `docs/user-guide/` |
| 🧠 Memory, notes and knowledge | `olano/memory` |
| 🎬 A demo film of a feature | `demo/` |

Start with [CONTRIBUTING.md](CONTRIBUTING.md); everyone taking part agrees to the
[Code of Conduct](CODE_OF_CONDUCT.md).

### 💛 Contributors

<a href="https://github.com/olano-ai/olano/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=olano-ai/olano" alt="Contributors to Olano">
</a>

## 📈 Status and history

The project started in March 2026. Installs made under its earlier name keep
working unchanged. Releases are tagged `vX.Y.Z` and
listed on the [releases page](https://github.com/olano-ai/olano/releases); the
deepagents dependency is pinned to an exact release.

### Star history

[![Star history chart](https://api.star-history.com/svg?repos=olano-ai/olano&type=Date)](https://star-history.com/#olano-ai/olano&Date)

Daily counts of stars and forks are recorded on the
[`stats` branch](https://github.com/olano-ai/olano/tree/stats) (`history.csv`).

<div align="center">

**If Olano is useful to you, a ⭐ helps other people find it.**

</div>

## 📄 License, security, acknowledgements

Olano is released under the MIT License ([LICENSE](LICENSE)). Bundled
third-party components keep their own licenses, listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Security practices and how to report an issue are in
[SECURITY.md](SECURITY.md).

Olano builds on [deepagents](https://github.com/langchain-ai/deepagents) and
[LangGraph](https://github.com/langchain-ai/langgraph) from LangChain. The
messaging adapter package was originally ported from the gateway of
[hermes-agent](https://github.com/NousResearch/hermes-agent) and has been
extended since. The WhatsApp bridge uses
[Baileys](https://github.com/WhiskeySockets/Baileys); the dashboard terminal
uses [xterm.js](https://xtermjs.org/); the charts skill vendors
[Vega-Lite](https://vega.github.io/vega-lite/). Copyright notices and licences
for the third-party code and assets bundled in this repository are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

<p align="right"><a href="#readme-top">back to top ↑</a></p>
