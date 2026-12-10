"""Crimpwell Bouldering, a climbing gym: the team in the hyperframes video.

The video is about HyperFrames (heygen-com/hyperframes, Apache-2.0, an open source project by
HeyGen that is not part of Olano): Olano's admin agent installs its Agent Skills with the
product's community installer, and another agent uses them to write, check and render a real
vertical promo.

What is real in the take:

- **The install.** ``olano_list_repo_skills`` and ``olano_install_skill_from_repo`` are the
  product's own tools, run for real against GitHub at release v0.10.30. AgentFather's first reply
  is built from what the listing returned (the skills, their license, the commit, and whatever
  else the listing included); the second checks that both skill folders and their source records
  landed in the take's home. The approval card is the one the install tool requires.
- **The skill.** Mira's two ``read_file`` steps return the installed SKILL.md and its notes on
  vertical clips, read from the take's home in the shape the product's ``read_file`` returns.
- **The commands.** Every ``execute`` step runs the skill's own launcher
  (``scripts/plugin-cli.mjs``, which runs the ``hyperframes`` CLI from npm) through the product's
  own shell path (``deepagents_middleware._run_shell_command``: the managed-deployment gate, the
  command guard, the host lane and the output summary) in Mira's workspace. The take has the open
  posture of a self-hosted install, so the commands run on the host, not in a sandbox.
- **The page.** ``assets/hyperframes/late-nights.html`` is the composition Mira writes. It was
  written ahead of the take, following the skill's rules, and it passes the skill's ``check``.
- **The video.** The MP4 in the chat, played there with a real click, is the one the CLI
  rendered during the take. Mira's last reply is built from that run (the file's length and
  size, the check's result, the render time); if the render fails, the reply says so and the
  flow stops.

Needs network access (GitHub for the install, the npm registry for the CLI through npx, and
cdn.jsdelivr.net for GSAP, which the page loads while it renders), Node.js and a Chromium for the
CLI (``HYPERFRAMES_BROWSER_PATH``, set below to the one this machine has).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "heygen-com/hyperframes"
REF = "v0.10.30"
SKILLS = ("hyperframes", "hyperframes-cli")
PROJECT = "videos/late-nights"
PAGE = f"{PROJECT}/index.html"
MP4 = f"{PROJECT}/late-nights.mp4"
ASSET = Path(__file__).resolve().parent.parent / "assets" / "hyperframes" / "late-nights.html"

# The CLI renders in a Chromium; use the one already on this machine instead of a download.
os.environ.setdefault("HYPERFRAMES_BROWSER_PATH", "/opt/pw-browsers/chromium_headless_shell")

LICENSE_NAMES = {"apache-2.0": "Apache-2.0", "mit": "MIT"}


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


def _workspace(agent: str) -> Path:
    return _home() / "agents" / agent / "workspace"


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


def _json(text: Any) -> Any:
    try:
        return json.loads(str(text or ""))
    except ValueError:
        return None


# --- AgentFather: the install ---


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


def _plural(n: int, word: str) -> str:
    return f"{'a' if n == 1 else n} {word}{'' if n == 1 else 's'}"


def _found_reply(ctx: dict[str, Any]) -> str:
    data = _json(ctx.get("listed"))
    entries = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        return "I could not read that repository just now, so I have installed nothing."
    in_folder = [e for e in entries if str(e.get("path") or "").startswith("skills/")]
    wanted = [e for e in in_folder if e.get("name") in SKILLS]
    if len(wanted) != len(SKILLS):
        return f"I read **{REPO}**, but its skills folder does not hold both video skills, so I have installed nothing."
    ids = {str((e.get("license") or {}).get("id") or "") for e in wanted}
    permissive = all((e.get("license") or {}).get("permissive") for e in wanted)
    lic = " and ".join(sorted(LICENSE_NAMES.get(i, i.upper()) for i in ids if i)) or "not stated"
    commit = str(data.get("commit") or "")[:7]
    others = [e for e in entries if e not in in_folder]
    blocks = sum(1 for e in others if str(e.get("path") or "").startswith("registry/"))
    fixtures = sum(1 for e in others if "fixture" in str(e.get("path") or ""))
    rest = len(others) - blocks - fixtures
    kinds = [
        _plural(blocks, "registry block") if blocks else "",
        _plural(fixtures, "test fixture") if fixtures else "",
        _plural(rest, "other folder") if rest else "",
    ]
    extra = ""
    if others:
        kinds = [k for k in kinds if k]
        count = f"{len(others)} folder{'' if len(others) == 1 else 's'}"
        extra = (
            f"\n\nThe listing also shows {count} outside the skills folder "
            f"({' and '.join(kinds)}). You do not need those for videos."
        )
    return (
        f"I read the repository at release {REF}"
        + (f" (commit `{commit}`)" if commit else "")
        + "."
        f"\n\n- **{len(in_folder)} skills** in its skills folder. A video needs two: "
        "**hyperframes** (how to plan, write and render one) and **hyperframes-cli** "
        "(the command line it drives)"
        f"\n- License: **{lic}**"
        + (", which allows this use" if permissive else ", which needs your review first")
        + "\n- They are third-party: their instructions and scripts run when an agent uses them"
        + extra
        + "\n\nMay I install **hyperframes** and **hyperframes-cli** for the whole team?\n\n"
    )


def _not_installed(out: str) -> str:
    """The failure in words: the tool's own message, never its raw JSON."""
    try:
        data = json.loads(out)
    except ValueError:
        data = None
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
    folders = [_home() / "skills" / name for name in SKILLS]
    if not all((f / "SKILL.md").is_file() for f in folders):
        return _not_installed(out)
    recorded = all((f / PROVENANCE_FILENAME).is_file() for f in folders)
    return (
        "Installed **hyperframes** and **hyperframes-cli** for every agent. "
        + (
            "Each skill's folder records the repository, the commit and the license, "
            "so you can always see where it came from. "
            if recorded
            else ""
        )
        + "Any agent can use them from its next conversation."
    )


# --- Mira: the video ---


def _cli() -> str:
    return f"node {_home() / 'skills' / 'hyperframes' / 'scripts' / 'plugin-cli.mjs'}"


def _skill_file(rel: str):
    def args(ctx: dict[str, Any]) -> dict[str, Any]:
        return {"file_path": str(_home() / "skills" / "hyperframes" / rel)}

    return args


def _read(ctx: dict[str, Any]) -> str:
    """The installed file, in the shape the product's read_file returns (first 100 lines)."""
    path = Path(ctx["args"]["file_path"])
    if not path.is_file():
        return f"Error: File '{path}' not found"
    lines = path.read_text(encoding="utf-8").splitlines()
    shown = lines[:100]
    more = " | next offset 100" if len(lines) > len(shown) else ""
    return f"@@ lines 1-{len(shown)} of {len(lines)}{more} @@\n" + "\n".join(shown)


def _cmd(template: str, timeout: int):
    """An ``execute`` call; ``{cli}`` is the installed skill's launcher."""

    def args(ctx: dict[str, Any]) -> dict[str, Any]:
        return {"command": template.format(cli=_cli()), "timeout": timeout}

    return args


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
        log = Path(str((msg.artifact or {}).get("log_path") or ""))
        full = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else content
        ctx[key] = {"content": content, "full": full, "ok": msg.status == "success"}
        return content

    return run


def _write_page(ctx: dict[str, Any]) -> str:
    path = _workspace(ctx["agent"]) / ctx["args"]["file_path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ctx["args"]["content"], encoding="utf-8")
    return f"Updated file {ctx['args']['file_path']}"


def _probe(path: Path) -> tuple[int, int, float] | None:
    """Width, height and length of the rendered file, read from the file itself."""
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height:format=duration",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
        data = json.loads(out)
        stream = data["streams"][0]
        return int(stream["width"]), int(stream["height"]), float(data["format"]["duration"])
    except Exception:
        return None


def _video_reply(ctx: dict[str, Any]) -> str:
    render = ctx.get("render") or {}
    full = str(render.get("full") or "")
    mp4 = _workspace(ctx["agent"]) / MP4
    probe = _probe(mp4) if mp4.is_file() else None
    if not render.get("ok") or probe is None:
        why = next((ln.strip() for ln in full.splitlines() if "rror" in ln), "")
        return "The render did not finish, so there is no video yet. " + (
            why or str(render.get("content") or "")[:200]
        )
    width, height, seconds = probe
    check = str((ctx.get("check") or {}).get("full") or "")
    if "Check passed" in check:
        verdict = "Its check passed with no errors"
        if "needs_subcomposition" in check or "track_too_dense" in check:
            verdict += " (it suggests one file per scene; for a clip this short I kept the scenes on one page)"
    else:
        verdict = "Its check reported problems, so look before you post it"
    took = re.search(r"rendered in ([\d.]+)s", full)
    app = "desktop app" in full
    return (
        f"Your promo is ready: {seconds:.0f} seconds, vertical, {width} × {height}.\n\n"
        f"Saved: {MP4}\n\n"
        "- Opens on **Late nights, this winter**\n"
        "- Then **open till 11 pm, Thursday to Sunday**, and the gym's name\n"
        "- Ends big on a lime panel: **your first climb, free**\n\n"
        f"I followed the HyperFrames skill. {verdict}"
        + (f", and the render took {took.group(1)} s." if took else ".")
        + (
            " HyperFrames also has a desktop app if you want to keep editing it by hand."
            if app
            else ""
        )
    )


PAGE_HTML = ASSET.read_text(encoding="utf-8")

TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the team's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": ["mira"],
        },
        {
            "name": "mira",
            "emoji": "🧗",
            "description": "Social posts and short videos for the gym.",
            "title": "Social media",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {
            "AGENTS.md": "# agentfather\n\nTeam admin at Crimpwell Bouldering, a climbing gym.\n"
        },
        "mira": {
            "AGENTS.md": (
                "# mira\n\nSocial media at Crimpwell Bouldering, a climbing gym: posts and short videos.\n\n"
                "- Brand: slate #1c2630, lime #c9f43a and chalk white; bold, condensed headlines.\n"
                "- We have no HyperFrames account: skip its usage note and its usage check.\n"
                "- Send finished files in chat. Nobody here edits in a preview.\n"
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
                                "args": {"source": REPO, "skills": ",".join(SKILLS), "ref": REF},
                                "risk": "high",
                            }
                        ]
                    },
                    {
                        "tool": "olano_install_skill_from_repo",
                        "args": {"source": REPO, "skills": ",".join(SKILLS), "ref": REF},
                        "result": _install,
                        "took": 0.3,
                    },
                    {"text": _done_reply, "wps": 20},
                ],
            },
        ],
        "mira": [
            {
                "steps": [
                    {"wait": 0.5},
                    {
                        "tool": "read_file",
                        "args": _skill_file("SKILL.md"),
                        "result": _read,
                        "took": 0.5,
                    },
                    {
                        "tool": "read_file",
                        "args": _skill_file("references/types/vertical.md"),
                        "result": _read,
                        "took": 0.4,
                    },
                    {"wait": 0.4},
                    {
                        "tool": "execute",
                        "args": _cmd(
                            "{cli} memory --json && {cli} doctor --json && "
                            "{cli} init videos/late-nights --skip-skills --skill=hyperframes",
                            120,
                        ),
                        "result": _shell("setup"),
                        "took": 0.1,
                    },
                    {"wait": 0.6},
                    {
                        "tool": "write_file",
                        "args": {"file_path": PAGE, "content": PAGE_HTML},
                        "result": _write_page,
                        "took": 0.8,
                    },
                    {
                        "tool": "execute",
                        "args": _cmd("cd videos/late-nights && {cli} check", 120),
                        "result": _shell("check"),
                        "took": 0.1,
                    },
                    {"wait": 0.3},
                    {
                        "tool": "execute",
                        "args": _cmd(
                            "cd videos/late-nights && {cli} render -o late-nights.mp4", 600
                        ),
                        "result": _shell("render"),
                        "took": 0.1,
                    },
                    {"text": _video_reply, "wps": 22},
                ],
            },
        ],
    },
}
