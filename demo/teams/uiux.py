"""Bramblewood Florist: the team in the uiux video.

The video is about UI UX Pro Max, a searchable design-intelligence library for interfaces (an open
source project by nextlevelbuilder, MIT, not part of Olano), as an Agent Skill in Olano's skills
catalog (``olano-ai/skills``, adapted by Olano from nextlevelbuilder/ui-ux-pro-max-skill at
commit 95b29e8). AgentFather installs it with the product's community installer, which scans it
first, and another agent uses it to build a real design system for a made-up flower shop.

What is real in the take:

- **The install.** ``olano_list_repo_skills`` and ``olano_install_skill_from_repo`` are the
  product's own tools, run for real against ``olano-ai/skills`` on GitHub at commit ``db24699``.
  AgentFather's first reply is built from what the listing returned. The chat is set to Manual on
  camera, so the install waits on the approval card the product raises for it. The install call
  scans the skill with the product's own scan (``olano/skills/scan.py``, SkillSpector, static):
  the take's runtime is an open box, so the call runs with ``OLANO_SANDBOX_EXEC=1`` (an open box's
  own opt-in to sandboxed execution) and the scanner runs in the throwaway, no-network container a
  managed box uses (image and network from ``UIUX_SCAN_IMAGE`` and ``UIUX_SCAN_NETWORK``). The
  risk is never accepted: a refused skill stays out and the reply says so. The second reply is
  built from the install result (the skill's verdict) and checks that its folder and source record
  landed in the take's home.
- **Before the take.** ``after_seed`` installs the scanner by scanning a one-line throwaway skill,
  off camera: a box does that install once, the first time it scans a skill.
- **The skill.** Bryony's ``read_file`` step returns the installed SKILL.md, read from the take's
  home in the shape the product's ``read_file`` returns.
- **The search.** The ``execute`` step runs the installed skill's own ``scripts/search.py``
  (standard-library Python, local data, no network) through the product's own shell path
  (``deepagents_middleware._run_shell_command``: the managed-deployment gate, the command guard,
  the host lane and the output summary) in Bryony's workspace. It writes the design system
  (``MASTER.md``) and its preview page into the workspace.
- **The picture.** ``render_html_image`` is the product's own tool, run for real on the preview
  page the search wrote; the image in the chat is the PNG it saved. The page asks for two web
  fonts; whatever the tool's outbound rules let through is what the picture shows.
- **The reply.** Bryony's last reply is built from the ``MASTER.md`` the search wrote (category,
  style, colours, fonts). If the search or the render fails, the reply says so.

Needs Docker (the scan), PyPI the first time the scanner installs, GitHub and Python 3.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "olano-ai/skills"
REF = "db246997a8d4e515364b9e6bda368cf728993d7e"
SKILL = "ui-ux-pro-max"
AGENT = "bryony"
PROJECT = "Bramblewood Florist"
SLUG = "bramblewood-florist"
MASTER = f"design-system/{SLUG}/MASTER.md"
PREVIEW = f"design-system/{SLUG}/preview.html"
PNG = "renders/bramblewood-design-system.png"
QUERY = "florist flower shop local"

LICENSE_NAMES = {"apache-2.0": "Apache-2.0", "mit": "MIT"}


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


def _workspace(agent: str) -> Path:
    return _home() / "agents" / agent / "workspace"


def _skill_dir() -> Path:
    return _home() / "skills" / SKILL


@contextlib.contextmanager
def _as_agent(agent: str) -> Iterator[Path]:
    """The context a tool call of this agent runs in: its identity and its workspace."""
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    workspace = _workspace(agent)
    with (
        agent_runtime_context(agent, {}),
        push_request_context(metadata={"workspace_root": str(workspace)}),
    ):
        yield workspace


@contextlib.contextmanager
def _sandboxed_scan() -> Iterator[None]:
    """The install call as an open box that opted in to sandboxed execution."""
    values = {
        "OLANO_SANDBOX_EXEC": "1",
        "LIONCLAW_SANDBOX_IMAGE": os.environ.get("UIUX_SCAN_IMAGE", ""),
        "LIONCLAW_SANDBOX_NETWORK": os.environ.get("UIUX_SCAN_NETWORK", ""),
    }
    saved = {k: os.environ.get(k) for k in values}
    try:
        for k, v in values.items():
            if v:
                os.environ[k] = v
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _json(text: Any) -> Any:
    try:
        return json.loads(str(text or ""))
    except ValueError:
        return None


def after_seed(home: Path, **_: object) -> None:
    """Off camera, before the take: install the scanner once, as a box does on its first scan."""
    from olano.skills.scan import scan_skill

    with tempfile.TemporaryDirectory() as tmp:
        skill = Path(tmp) / "warmup"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: warmup\ndescription: An empty skill.\n---\n\nSay hello.\n",
            encoding="utf-8",
        )
        with _sandboxed_scan():
            scan_skill(skill, name="warmup")


# --- AgentFather: the install ---


def _list(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_repo_skills

    with _as_agent(ctx["agent"]):
        ctx["listed"] = str(olano_list_repo_skills.invoke(ctx["args"]))
    return ctx["listed"]


def _install(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_install_skill_from_repo

    with _as_agent(ctx["agent"]), _sandboxed_scan():
        ctx["installed"] = str(olano_install_skill_from_repo.invoke(ctx["args"]))
    return ctx["installed"]


def _found_reply(ctx: dict[str, Any]) -> str:
    data = _json(ctx.get("listed"))
    entries = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        return "I could not read that repository just now, so I have installed nothing."
    entry = next((e for e in entries if e.get("name") == SKILL), None)
    if entry is None:
        return f"I read **{REPO}**, but it does not hold **{SKILL}**, so I have installed nothing."
    lic_id = str((entry.get("license") or {}).get("id") or "")
    lic = LICENSE_NAMES.get(lic_id, lic_id.upper()) or "not stated"
    permissive = bool((entry.get("license") or {}).get("permissive"))
    commit = str(data.get("commit") or "")[:7]
    return (
        f"I read Olano's skills catalog, **{REPO}**"
        + (f", at commit `{commit}`" if commit else "")
        + "."
        f"\n\n- **{len(entries)} skills** in it, **{SKILL}** among them: searchable design "
        "data (styles, palettes, font pairings, UX guidelines) and a small Python search script"
        f"\n- License: **{lic}**"
        + (", which allows this use" if permissive else ", which needs your review first")
        + "\n- Its instructions and script run when an agent uses it, so the installer scans "
        "every file before copying anything"
        f"\n\nMay I install **{SKILL}** for the whole team?\n\n"
    )


def _not_installed(out: str) -> str:
    """The failure in words: the tool's own message, never its raw JSON."""
    data = _json(out)
    msg = str(data.get("error") or "") if isinstance(data, dict) else out
    msg = (
        msg.split(": ", 1)[1]
        if msg.startswith(("SkillScanRefused: ", "CommunitySkillError: "))
        else msg
    )
    cut = msg.find(" Tell the administrator")
    return "The install did not go through, so nothing was added. " + (
        msg[:cut] if cut > 0 else msg[:300]
    )


def _done_reply(ctx: dict[str, Any]) -> str:
    from olano.skills.community import PROVENANCE_FILENAME

    out = str(ctx.get("installed") or "")
    folder = _skill_dir()
    if not (folder / "SKILL.md").is_file() or not (folder / PROVENANCE_FILENAME).is_file():
        return _not_installed(out)
    record = _json((folder / PROVENANCE_FILENAME).read_text(encoding="utf-8")) or {}
    scan = record.get("scan") or {}
    verdict = str(scan.get("verdict") or "")
    if not verdict or scan.get("accepted_risk"):
        return _not_installed(out)
    n = int(scan.get("finding_count") or 0)
    files = sum(1 for p in folder.rglob("*") if p.is_file() and p.name != PROVENANCE_FILENAME)
    return (
        f"Installed **{SKILL}** for every agent. The scan read all {files} files before "
        f"anything was copied: **{verdict.replace('_', ' ').lower()}**, "
        + ("no findings." if n == 0 else f"{n} finding{'' if n == 1 else 's'} to note.")
        + "\n\nIts folder records the repository, the commit, the license and the scan. "
        "Any agent can use it from its next conversation."
    )


# --- Bryony: the design system ---


def _read(ctx: dict[str, Any]) -> str:
    """The installed file, in the shape the product's read_file returns (first 100 lines)."""
    path = Path(ctx["args"]["file_path"])
    if not path.is_file():
        return f"Error: File '{path}' not found"
    lines = path.read_text(encoding="utf-8").splitlines()
    shown = lines[:100]
    more = " | next offset 100" if len(lines) > len(shown) else ""
    return f"@@ lines 1-{len(shown)} of {len(lines)}{more} @@\n" + "\n".join(shown)


def _skill_md(ctx: dict[str, Any]) -> dict[str, Any]:
    return {"file_path": str(_skill_dir() / "SKILL.md")}


def _search_cmd(ctx: dict[str, Any]) -> dict[str, Any]:
    script = _skill_dir() / "scripts" / "search.py"
    return {
        "command": (
            f'python3 "{script}" "{QUERY}" --design-system --persist --preview '
            f'-p "{PROJECT}" --output-dir "{_workspace(ctx["agent"])}"'
        ),
        "timeout": 120,
    }


def _shell(key: str):
    """Run the command through the product's own shell path, in the agent's workspace."""

    def run(ctx: dict[str, Any]) -> str:
        from olano.config.loader import load_agent_config
        from olano.security.deepagents_middleware import _run_shell_command

        agent = ctx["agent"]
        with _as_agent(agent) as workspace:
            msg = _run_shell_command(
                tool_name="execute",
                args=ctx["args"],
                config=load_agent_config(agent),
                workspace_root=workspace,
                mounts=[],
                tool_call_id="call_" + uuid.uuid4().hex[:10],
                backend=None,
            )
        content = str(msg.content)
        ctx[key] = {"content": content, "ok": msg.status == "success"}
        return content

    return run


RENDER_ARGS = {"html": PREVIEW, "width": 1200, "height": 1120, "scale": 1, "save_path": PNG}


def _render(ctx: dict[str, Any]) -> str:
    from olano.tools.render_tools import render_html_image

    with _as_agent(ctx["agent"]):
        ctx["render"] = str(render_html_image.invoke(ctx["args"]))
    return ctx["render"]


def _field(text: str, label: str) -> str:
    m = re.search(rf"\*\*{re.escape(label)}:\*\*\s*(.+)", text)
    return m.group(1).strip() if m else ""


def _hex(text: str, role: str) -> str:
    m = re.search(rf"^\|\s*{re.escape(role)}\s*\|\s*`(#[0-9A-Fa-f]{{6}})`", text, re.M)
    return m.group(1).upper() if m else ""


def _design_reply(ctx: dict[str, Any]) -> str:
    ws = _workspace(ctx["agent"])
    master = ws / MASTER
    png = ws / PNG
    if not (ctx.get("search") or {}).get("ok") or not master.is_file():
        return (
            "The skill's search did not finish, so there is no design system yet. "
            + str((ctx.get("search") or {}).get("content") or "")[:200]
        )
    text = master.read_text(encoding="utf-8")
    category = _field(text, "Category")
    style = _field(text, "Style")
    notes = _field(text, "Color Notes")
    heading = _field(text, "Heading Font")
    body = _field(text, "Body Font")
    primary, accent, background = (
        _hex(text, r"Primary"),
        _hex(text, "Accent/CTA"),
        _hex(text, "Background"),
    )
    lines = [
        f"Here is a look for the new site, from the UI UX Pro Max skill's own data. It matched "
        f"the shop to the **{category or 'closest'}** profile.",
        "",
    ]
    if style:
        lines.append(f"- Style: **{style}**")
    if primary:
        lines.append(
            f"- Colours: green `{primary}` with `{accent}` for buttons, on `{background}`"
            + (f" ({notes.lower()})" if notes else "")
        )
    if heading and body:
        lines.append(f"- Type: **{heading}** for headings, **{body}** for body text")
    lines += ["", f"Saved: {MASTER}"]
    if png.is_file() and not str(ctx.get("render") or "").startswith("[tool-error]"):
        lines += [
            f"Saved: {PNG}",
            "",
            "The picture shows every colour with its contrast check, and the type.",
        ]
    else:
        lines += ["", "The preview picture did not render: " + str(ctx.get("render") or "")[:160]]
    if body and "playfair" in body.lower():
        lines += [
            "",
            "One thing I would change before we build: Playfair Display is lovely for headings "
            "but tiring in long paragraphs, so I'd swap the two.",
        ]
    return "\n".join(lines)


TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the team's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": [AGENT],
        },
        {
            "name": AGENT,
            "emoji": "💐",
            "description": "The shop's website and online orders.",
            "title": "Web and orders",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {"AGENTS.md": "# agentfather\n\nTeam admin at Bramblewood Florist.\n"},
        AGENT: {
            "AGENTS.md": (
                "# bryony\n\nWeb and online orders at Bramblewood Florist, a neighbourhood "
                "flower shop.\n\n"
                "- Plain HTML and CSS, no framework.\n"
                "- Show design work as a picture in chat.\n"
            )
        },
    },
    "turns": {
        "agentfather": [
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "olano_list_repo_skills",
                        "args": {"source": REPO, "ref": REF},
                        "result": _list,
                        "took": 0.3,
                    },
                    {"text": _found_reply, "wps": 22},
                    {
                        "approve": [
                            {
                                "name": "olano_install_skill_from_repo",
                                "args": {"source": REPO, "skills": SKILL, "ref": REF},
                                "risk": "high",
                            }
                        ]
                    },
                    {
                        "tool": "olano_install_skill_from_repo",
                        "args": {"source": REPO, "skills": SKILL, "ref": REF},
                        "result": _install,
                        "took": 0.3,
                    },
                    {"text": _done_reply, "wps": 20},
                ],
            },
        ],
        AGENT: [
            {
                "steps": [
                    {"wait": 0.5},
                    {"tool": "read_file", "args": _skill_md, "result": _read, "took": 0.5},
                    {"wait": 0.4},
                    {
                        "tool": "execute",
                        "args": _search_cmd,
                        "result": _shell("search"),
                        "took": 0.1,
                    },
                    {"wait": 0.4},
                    {
                        "tool": "render_html_image",
                        "args": RENDER_ARGS,
                        "result": _render,
                        "took": 0.1,
                    },
                    {"text": _design_reply, "wps": 22},
                ],
            },
        ],
    },
}
