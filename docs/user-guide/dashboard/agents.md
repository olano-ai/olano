# Agents

The roster: every agent, online or offline, with its emoji, model, and status.
From here you create agents (from a ready-made archetype or from scratch),
start, stop and restart them, and open one for editing.

<figure markdown="span">
  ![The Agents roster with one card per agent showing its title, model, status, subagents and tools](../assets/screenshots/agents.webp){ loading=lazy }
  <figcaption>The roster. Each card shows the agent's title, model and status, with quick Chat, Restart and Stop buttons.</figcaption>
</figure>

**Stopping is not deleting.** A stopped agent keeps its config, workspace,
memory and history, and stays offline across runtime restarts until you start it
again. Prefer stopping over deleting when you just want an agent out of the way.

Opening an agent gives you a detail page with these tabs:

| Tab | What you set there |
|---|---|
| **Overview** | Name, emoji, colour, avatar, description, model, system prompt, and the core behaviour switches. |
| **Subagents** | Specialists this agent can delegate to (see [Agent-to-agent and the org chart](../feature-guides/agent-to-agent.md)). |
| **Tools** | Which tools the agent may use, by category, with a description of each. |
| **Connectors** | Messaging channels — Telegram, Slack, WhatsApp, email and the rest (see [Channels and connectors](../feature-guides/channels-and-connectors.md)). |
| **MCP** | External MCP servers this agent connects to, with live connection health (see [MCP servers](../feature-guides/mcp-servers.md)). |
| **Browser** | The agent's web browser: what it has open, who is in control, and whether it has saved sign-ins. Watching the screen and **Take control** happen in the browser window in the agent's chat; **Open chat** goes there, and **Hand back to the agent** shows here while you hold control. **Close browser** and **Forget sign-ins** are here too. Below them, **When a site asks for a person** (wait for you, hold with no time limit, or skip; empty uses Config → Browser, see [Browser control](../feature-guides/browser.md#when-a-site-asks-for-a-person)) a **Debug trace** for a check that keeps coming back (see [Browser control](../feature-guides/browser.md#when-the-check-keeps-coming-back)), and **Actions that don't ask**: the narrow rules (a site, and send / submit / sign up on it) that let the agent act there without an approval card; admins and the agent's owners edit them, everyone else sees them read-only (see [Browser control](../feature-guides/browser.md#actions-that-dont-ask)). |
| **Webhooks** | Inbound and outbound webhooks (see [Webhooks](../feature-guides/webhooks.md)). |
| **Commands** | Which slash commands are exposed, plus your own custom ones. What you enable here is what the messengers' slash menus offer; changes apply without a restart. |
| **Monetization** | Paid subscriptions for this agent's end users (see [Subscriptions and monetization](../feature-guides/subscriptions-and-monetization.md)). |
| **Multi-user** | Per-end-user isolation for a shared agent (see [Multi-user: two different features](../feature-guides/multi-user.md)), plus **Message policy** — message length caps, silence rules and a reply-length ceiling, which apply to any agent (see [`agent.json5` reference](../agent-json5.md#message_policy-message-length-caps-and-silence-rules)). |
| **Skills** | Reusable procedures the agent can follow. Every skill opens: see [Reading a skill](#reading-a-skill). |
| **Talk to Agent** | Who may message this agent and who it may message, plus its place in the org chart (see [Agent-to-agent and the org chart](../feature-guides/agent-to-agent.md)). |
| **Pages** | Pages this agent publishes at `/pages/<slug>/`: each page's kind (files, static build or server), its state, last error and logs, with Restart and Stop, plus the viewer password that guards all of them. See [Pages](../feature-guides/pages.md). |
| **Variables** | Per-agent environment values. |
| **Advanced** | Backend/sandbox, ACP, budgets, prompt mode, iteration limits. |
| **Config** | The raw `agent.json5`, when the raw editor is enabled. |

<figure markdown="span">
  ![An agent's detail page on the Overview tab, with its avatar, model picker and reasoning effort](../assets/screenshots/agent-detail.webp){ loading=lazy }
  <figcaption>An agent's detail page, Overview tab: identity, model and reasoning effort.</figcaption>
</figure>

The **Avatar** card sets the agent's face. An agent without a photo wears a
**mascot**: a small shape with two eyes, shown in the agent list, its chats, the
org chart and the phone app. Every new agent starts with a random shape and
color. Pick another **Shape** (star, circle, square, triangle, flower or spark)
and **Color** (one of the suggested colors, or your own with the last swatch),
or press **Surprise me** for a random one. Each change saves at once and needs no
restart. **Upload photo** puts a picture in the mascot's place, and **Use a
mascot** removes the picture again. **Use the emoji instead** shows the agent's
emoji. In the simple view the same pickers are under **Edit** in an agent's
profile, and in the phone app they are on
[the agent's page](../feature-guides/mobile-app.md#an-agents-page). Administrators
and the agent's owners can change the mascot and the photo.

The Overview tab also carries an **Observability (Langfuse)** card: whether
this agent's turns are traced, what each trace contains and the share of turns
traced. Each choice can be **Follow Config**, which keeps the deployment's
setting from Config → Observability, or a value of this agent's own. The line
at the bottom says what is in effect right now, including where the keys come
from. Changes apply from the agent's next turn, with no restart. To send this
agent's traces to a different Langfuse project, an admin saves keys for it; the
card's settings and the Config card's keys are admin-only.

Most changes need a **Restart** of that agent to take effect. The UI tells you
when one is pending.

## Reading a skill

The **Skills** tab lists every skill this agent can actually reach, and each row
carries two labels that tell you what you are looking at before you open it:

- **Where it lives.** *Common skill* — the shared set every agent on the box
  loads. *Agent skill* — this agent's own, in its workspace. *Learned skill* —
  one the agent wrote for itself. *Configured skill* — from an extra directory
  named in the agent's `skills` setting.
- **Whether you can change it here.** *Editable* or *Read-only*. Common skills
  are read-only from an agent's page on purpose: they are shared, so editing one
  from a single agent would quietly change what every other agent loads. Change
  those in the shared skills folder on the box, or ask AgentFather
  (`olano_install_skill` for every agent, `olano_create_skill` for a new one).

**Community skills from GitHub.** Many skills are published as public GitHub
repositories in the open Agent Skills format. Ask AgentFather to install one by
naming the repository, for example "install the skill from
`cathrynlavery/diagram-design` for the Support agent". It lists what the
repository holds (`olano_list_repo_skills`), tells you each skill's license,
and installs the ones you pick (`olano_install_skill_from_repo`) for one agent
or for every agent. Only public github.com repositories are accepted. To pin a
version, name a branch, a tag or a full commit id (the 40-character id GitHub
shows on a commit's page; a shortened id is refused).

A folder counts as a skill when its `SKILL.md` opens with a frontmatter block
that has a `name` and a `description`, the same check an agent makes before it
loads a skill. Besides the ordinary folders, the listing looks in the project
folders repositories keep for coding assistants (`.claude/skills/` and
`.agents/skills/`) and in `skills/.curated/`, `skills/.system/` and
`skills/.experimental/`. Other hidden folders, and folders named `test`,
`tests`, `__tests__`, `fixtures`, `__fixtures__` or `testdata`, are searched
only when you name that folder in the repository path. Folders it passes over
(a `SKILL.md` with no valid frontmatter, a component registry item) are listed
with the reason. A skill a repository ships in several places is listed once.
Two *different* skills with the same name are both listed, and you pick one by
its path (for example `skills/seo-image-gen`), because an agent holds one skill
per name.

A skill with no license, or one that is not a recognised permissive license
(MIT, Apache-2.0, BSD, ISC and similar), is refused until you say you have read
its terms and accept them. An administrator must be in the conversation and
approve the install, since a skill is third-party instructions and scripts
that run with the agent's access: read what a skill does before giving it to
an agent that holds sensitive connections. The installed skill records the
repository, commit and license it came from. No restart is needed: agents
pick it up in their next new conversation, and a conversation already open is
told about it on a later turn.

**Community skills from ClawHub.** ClawHub (clawhub.ai) is OpenClaw's public
registry of skills, published in the same format. Ask AgentFather to install
one by naming it as `clawhub:<owner>/<slug>` or by pasting its ClawHub page
address, for example "install `https://clawhub.ai/steipete/skills/weather` for
the Support agent". A ClawHub skill goes through every check a GitHub skill
does: the frontmatter check, the license, the security scan below and
an administrator's approval. Some points are particular to ClawHub:

- **Owner and version.** Several publishers can use the same slug; when they
  do, AgentFather tells you who they are and asks which one you mean. Each
  release has a version number. Without one, the latest release is installed;
  to pin a release, name it (`clawhub:<owner>/<slug>@1.2.0`, or ask for
  version 1.2.0). The installed skill records the owner, slug, version and the
  page it came from, so you can always tell which release is on the
  deployment.
- **License.** Recent ClawHub releases carry the registry's MIT-0 license,
  which installs without a second look. Older releases often carry no license,
  and those are refused until you say you have read the terms on the skill's
  page and accept them.
- **The files must match the release.** Every file is checked against the
  list and checksums ClawHub publishes for that release; an archive holding
  anything else is refused.
- **ClawHub's own checks.** ClawHub scans what is published to it and shows
  the result on each page; AgentFather passes that summary on, but it is
  information only, and Olano scans the skill itself before it installs. A
  skill ClawHub has blocked as malware is refused, and accepting the risk does
  not change that.
- Some ClawHub entries are mirrors of a GitHub repository; those are fetched
  from GitHub at the exact commit ClawHub names.

**The security scan.** Before anything is copied, every skill is scanned for
security problems with SkillSpector, an open-source scanner for agent skills.
The scan reads the skill's files without running them and calls no AI model, so
nothing about the skill leaves your deployment; on a managed deployment it runs
in a throwaway container with no network access. Its verdict decides what
happens:

- **Safe**: the skill installs.
- **Caution**: the skill installs, and AgentFather tells you what the scan found.
  One combination is never treated as *Caution*: a skill that both reads
  credentials (such as an SSH key or a token file) and sends data out is
  treated like *Do not install*, whatever its score.
- **Do not install**: nothing is installed. AgentFather tells you what the scan
  found (each finding's severity, kind and file) and installs the skill only if
  you then say you accept the risk.
- **No verdict**, because the scanner could not run (for example on a
  deployment that cannot start containers): treated like *Do not install*.
  AgentFather tells you why, and an unscanned skill installs only if you accept
  the risk.

When several skills are requested and one is refused, none of them is
installed; you can then install the others on their own. The verdict, the
findings and whether you accepted the risk are recorded with the installed
skill. The first scan on a deployment downloads the scanner, which takes a
minute or two and about 320 MB of disk. An administrator can turn the scan off
in `config.yaml` (see
[`skill_scan:`](../config-yaml.md#skill_scan-checking-community-skills-before-they-install));
agents cannot.

## A skill that cannot load

An agent loads a skill only when the frontmatter at the top of its `SKILL.md`
is valid YAML with a `name` and a `description`. A skill that fails that check
is skipped: it never appears in the agent's prompt, whatever else the file
says. So Olano checks it the same way at every point where you could otherwise
miss it:

- **Installing.** A skill whose frontmatter would not load is refused, and the
  reason names what is wrong and where (for example *not valid YAML at line 4,
  column 44: mapping values are not allowed here*). Accepting the security scan's
  risk does not change this: a broken frontmatter is not a risk you can accept,
  it is a file to fix. AgentFather's own `olano_create_skill` writes its
  frontmatter so that it always loads.
- **Skills already on the box.** When an agent starts, any skill it would skip
  is reported on the notification bell, one notification per agent naming each
  skill folder and the reason. It clears by itself once the file is fixed.
- **In chat.** The `/skills` command lists such a skill apart, under *Cannot
  load, broken SKILL.md frontmatter*, with the reason.

The usual cause is a value that contains a colon followed by a space, such as
`description: How to use the tools: a guide`. YAML reads the second colon as the
start of another field. Wrap the whole value in double quotes:
`description: "How to use the tools: a guide"`. The agent picks the fixed skill
up in its next new conversation.

## Switching a skill on or off

Every row also carries an **on/off switch**. It decides whether *this* agent
loads that skill — nothing more:

- **Off** means the skill is not described in the agent's prompt, cannot be
  delegated to, and is ignored by the agent's self-learning. The agent behaves
  as though it does not have it.
- The skill is **not deleted**. It stays on disk and stays in this list, marked
  *Off*, so you can switch it back on whenever you want.
- Turning off a **common skill affects only this agent**. Every other agent on
  the box keeps it. That is the whole reason the switch exists: common skills
  live in one shared folder, so before this the only way to take one away from a
  single agent was to delete it for everybody.
- All skills are **on** by default.

Changes save immediately and apply the next time the agent restarts — the page
reminds you when a restart is pending. Under the hood this writes the agent's
`disabled_skills` list (see [`agent.json5` reference](../agent-json5.md)), so you can also set
it by hand in the raw config.

A row marked **Needs admin tools** has no switch. That skill declares the
tools it is written for (the AgentFather playbooks *olano-admin* and
*olano-agent-builder* need the `olano_*` tools) and this agent does not have
them, so it is never described in the agent's prompt whatever the switch
would say. Granting the tools — the agent's **Tools** tab, or `tools` in its
config — is what makes it appear; *Turn all on* leaves such rows alone.

An agent can work its own switches from a conversation too (*"stop using the
spreadsheet skill"*), if **Manage its own skills** is on in its
self-configuration settings — see
[Ask the agent: self-configuration, magic links and admin tools](../feature-guides/ask-the-agent.md). It can list its skills and switch
them on and off for itself; it can never install, edit or delete one that way.

Click any row to open the skill. The viewer takes most of the screen, because
a `SKILL.md` is a document you are meant to read, not a summary to glance at.
You get it rendered — the actual instructions the agent follows — with the YAML
header folded away above it, and a list of everything bundled with the skill
beside it: scripts, forms, reference documents, example images. Click a file to
preview it; images render inline, and anything the browser cannot show offers a
link to open it raw. On a phone the file list becomes a short index above the
text.

Under the labels, every skill explains in a line where it lives and what that
means for changing it. Editable ones also get an **Open in Files** button that
jumps straight to the folder in the Files tab, which is where you edit it.
