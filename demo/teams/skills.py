"""Tallowmere Brewing, a small brewery: the team in the skills video.

The take installs a community Agent Skill from a public GitHub repository and then uses it:

- AgentFather is asked to install ``diagram-design`` (cathrynlavery/diagram-design, MIT, a
  third-party skill that is not part of Olano). ``olano_list_repo_skills`` and
  ``olano_install_skill_from_repo`` are the product's own tools run for real: the repository is
  fetched from GitHub, its license is read, and the skill folder lands in the take's home with a
  record of where it came from. The approval card is the one the install tool requires.
- Pip, who runs operations, is asked for a diagram of how an order moves. ``read_file`` returns
  the first lines of the SKILL.md that was just installed; the page is the skill's own
  architecture template with the brewery's labels (``assets/skills-order-flow.html``), saved with
  the product's ``write_file`` shape and turned into a PNG by the product's own
  ``render_html_image`` tool.

Needs network access (GitHub, and Google Fonts for the diagram's typefaces).
"""

from __future__ import annotations

import contextlib
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "cathrynlavery/diagram-design"
SKILL = "diagram-design"
PAGE = "diagrams/order-flow.html"
PNG = "diagrams/order-flow.png"
ASSET = Path(__file__).resolve().parent.parent / "assets" / "skills-order-flow.html"


@contextlib.contextmanager
def _as_agent(agent: str) -> Iterator[Path]:
    """The context a tool call of this agent runs in: its identity and its workspace."""
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    workspace = Path(os.environ["LIONCLAW_HOME"]) / "agents" / agent / "workspace"
    with (
        agent_runtime_context(agent, {}),
        push_request_context(metadata={"workspace_root": str(workspace)}),
    ):
        yield workspace


def _json(text: Any) -> Any:
    try:
        return json.loads(str(text or ""))
    except ValueError:
        return None


def _list(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_repo_skills

    with _as_agent(ctx["agent"]):
        ctx["listed"] = str(olano_list_repo_skills.invoke(ctx["args"]))
    return ctx["listed"]


def _install(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_install_skill_from_repo

    with _as_agent(ctx["agent"]):
        ctx["installed"] = str(olano_install_skill_from_repo.invoke(ctx["args"]))
    return ctx["installed"]


def _find(obj: Any, key: str) -> Any:
    """The first value stored under ``key`` anywhere in a tool's JSON answer."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        obj = list(obj.values())
    if isinstance(obj, list):
        for item in obj:
            found = _find(item, key)
            if found is not None:
                return found
    return None


def _found_reply(ctx: dict[str, Any]) -> str:
    data = _json(ctx.get("listed"))
    lic = _find(data, "license")
    lic = str(lic.get("id") or "").upper() if isinstance(lic, dict) else lic
    commit = str(_find(data, "commit") or "")[:7]
    if not data or "error" in str(ctx.get("listed", ""))[:40].lower():
        return "I could not read that repository just now, so I have installed nothing."
    return (
        f"I read **{REPO}**. It holds one skill, **{SKILL}**: diagrams drawn as a single web page."
        f"\n\n- License: **{lic or 'not stated'}**, which allows this use"
        + (f"\n- Commit: `{commit}`" if commit else "")
        + "\n- It is third-party: its instructions and scripts will run in your agents' sandboxes"
        "\n\nMay I install it for the whole team?\n\n"
    )


def _done_reply(ctx: dict[str, Any]) -> str:
    out = str(ctx.get("installed") or "")
    skill = Path(os.environ["LIONCLAW_HOME"]) / "skills" / SKILL / "SKILL.md"
    if not skill.is_file():
        return f"The install did not go through: {out[:200]}"
    return (
        f"Installed **{SKILL}** for every agent. I recorded the repository, the commit and the "
        "license inside the skill's folder, so you can always see where it came from. "
        "Agents pick it up on their next restart."
    )


def _skill_path(ctx: dict[str, Any]) -> dict[str, Any]:
    return {"file_path": str(Path(os.environ["LIONCLAW_HOME"]) / "skills" / SKILL / "SKILL.md")}


def _read_skill(ctx: dict[str, Any]) -> str:
    path = Path(ctx["args"]["file_path"])
    if not path.is_file():
        return f"Error: File '{path}' not found"
    lines = path.read_text(encoding="utf-8").splitlines()[:40]
    return "\n".join(f"{i + 1:>6}\t{line}" for i, line in enumerate(lines))


def _write_page(ctx: dict[str, Any]) -> str:
    path = Path(os.environ["LIONCLAW_HOME"]) / "agents" / ctx["agent"] / "workspace" / PAGE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ASSET.read_text(encoding="utf-8"), encoding="utf-8")
    return f"Updated file {PAGE}"


def _render(ctx: dict[str, Any]) -> str:
    from olano.tools.render_tools import render_html_image

    with _as_agent(ctx["agent"]):
        ctx["rendered"] = str(render_html_image.invoke(ctx["args"]))
    return ctx["rendered"]


def _diagram_reply(ctx: dict[str, Any]) -> str:
    if "Saved:" not in str(ctx.get("rendered") or ""):
        return "I drew the page but could not turn it into an image this time. I can try again."
    return (
        "Here is how one order moves at Tallowmere, drawn with the diagram-design skill.\n\n"
        f"Saved: {PNG}\n\n"
        "- The **taproom** is the centre: every order is packed there\n"
        "- The **courier** and the **stock ledger** hang off it, one for delivery, one for counting\n"
        "- The customer hears back from the order desk, not from the taproom\n\n"
        f"The page it came from is {PAGE} if you want to change a label."
    )


TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the team's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": ["pip"],
        },
        {
            "name": "pip",
            "emoji": "🍺",
            "description": "Orders, stock and deliveries for the brewery.",
            "title": "Operations",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {"AGENTS.md": "# agentfather\n\nTeam admin at Tallowmere Brewing.\n"},
        "pip": {"AGENTS.md": "# pip\n\nOperations at Tallowmere Brewing, a small brewery.\n"},
    },
    "turns": {
        "agentfather": [
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "olano_list_repo_skills",
                        "args": {"source": REPO},
                        "result": _list,
                        "took": 0.3,
                    },
                    {"text": _found_reply, "wps": 20},
                    {
                        "approve": [
                            {
                                "name": "olano_install_skill_from_repo",
                                "args": {"source": REPO, "skills": SKILL},
                                "risk": "high",
                            }
                        ]
                    },
                    {
                        "tool": "olano_install_skill_from_repo",
                        "args": {"source": REPO, "skills": SKILL},
                        "result": _install,
                        "took": 0.3,
                    },
                    {"text": _done_reply, "wps": 20},
                ],
            },
        ],
        "pip": [
            {
                "steps": [
                    {"wait": 0.4},
                    {"tool": "read_file", "args": _skill_path, "result": _read_skill, "took": 0.6},
                    {
                        "tool": "write_file",
                        "args": {"file_path": PAGE},
                        "result": _write_page,
                        "took": 0.8,
                    },
                    {
                        "tool": "render_html_image",
                        "args": {"html": PAGE, "save_path": PNG, "width": 1100, "height": 640},
                        "result": _render,
                        "took": 0.2,
                    },
                    {"text": _diagram_reply, "wps": 22},
                ],
            },
        ],
    },
}
