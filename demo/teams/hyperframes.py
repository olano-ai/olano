"""Starling Roller Rink: the team in the hyperframes video.

The video is about HyperFrames, HTML rendered to video (an open source project by HeyGen,
Apache-2.0, not part of Olano), as two Agent Skills in Olano's skills catalog
(``olano-ai/skills``, adapted by Olano from heygen-com/hyperframes v0.10.30). AgentFather installs
them with the product's community installer, which scans each skill first, and another agent uses
them to write, check and render a real vertical promo.

What is real in the take:

- **The install.** ``olano_list_repo_skills`` and ``olano_install_skill_from_repo`` are the
  product's own tools, run for real against ``olano-ai/skills`` on GitHub at commit ``db24699``.
  AgentFather's first reply is built from what the listing returned. The chat is set to Manual on
  camera, so the install waits on the approval card the product raises for it. The install call
  scans both skills with the product's own scan (``olano/skills/scan.py``, SkillSpector, static):
  the take's runtime is an open box, so the call runs with ``OLANO_SANDBOX_EXEC=1`` (an open box's
  own opt-in to sandboxed execution) and the scanner runs in the throwaway, no-network container a
  managed box uses (image and network from ``HYPERFRAMES_SCAN_IMAGE`` and
  ``HYPERFRAMES_SCAN_NETWORK``). The risk is never accepted: a refused skill stays out and the
  reply says so. The second reply is built from the install result (each skill's verdict) and
  checks that both folders and their source records landed in the take's home.
- **Before the take.** ``after_seed`` installs the scanner by scanning a one-line throwaway skill,
  off camera: a box does that install once, the first time it scans a skill.
- **The usage note.** The skill asks before it sends HyperFrames a usage note; Rory asks in its
  reply and nobody answers, which the skill reads as no, so ``events`` is never run. Every CLI
  command Rory runs starts with ``HYPERFRAMES_NO_TELEMETRY=1`` (the rink's standing rule in its
  AGENTS.md), so the CLI's own usage counters stay off too. Nothing is sent to HeyGen; ``usage``
  (which reads a HeyGen account) is not run either.
- **The skill.** Rory's two ``read_file`` steps return the installed SKILL.md and its notes on
  vertical clips, read from the take's home in the shape the product's ``read_file`` returns.
- **The commands.** Every ``execute`` step runs the skill's own launcher
  (``scripts/plugin-cli.mjs``, which runs the ``hyperframes`` CLI from npm) through the product's
  own shell path (``deepagents_middleware._run_shell_command``: the managed-deployment gate, the
  command guard, the host lane and the output summary) in Rory's workspace. The take has the open
  posture of a self-hosted install, so the commands run on the host, not in a sandbox.
- **The page.** ``assets/hyperframes/disco-skate.html`` is the composition Rory writes. It was
  written ahead of the take, following the skill's rules, and it passes the skill's ``check``.
- **The video.** The MP4 in the chat, played there with a real click, is the one the CLI
  rendered during the take. Rory's last reply is built from that run (the file's length and
  size, the check's result, the render time); if the render fails, the reply says so and the
  flow stops.

Needs Docker (the scan), PyPI the first time the scanner installs, GitHub, the npm registry for
the CLI through npx, cdn.jsdelivr.net for GSAP (which the page loads while it renders), Node.js
and a Chromium for the CLI (``HYPERFRAMES_BROWSER_PATH``, set below to the one this machine has).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "olano-ai/skills"
REF = "db246997a8d4e515364b9e6bda368cf728993d7e"
SKILLS = ("hyperframes", "hyperframes-cli")
AGENT = "rory"
PROJECT = "videos/disco-skate"
PAGE = f"{PROJECT}/index.html"
MP4 = f"{PROJECT}/disco-skate.mp4"
ASSET = Path(__file__).resolve().parent.parent / "assets" / "hyperframes" / "disco-skate.html"
USAGE_QUESTION = "May I send HyperFrames a usage note (linked to your account if signed in)?"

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


@contextlib.contextmanager
def _sandboxed_scan() -> Iterator[None]:
    """The install call as an open box that opted in to sandboxed execution."""
    values = {
        "OLANO_SANDBOX_EXEC": "1",
        "LIONCLAW_SANDBOX_IMAGE": os.environ.get("HYPERFRAMES_SCAN_IMAGE", ""),
        "LIONCLAW_SANDBOX_NETWORK": os.environ.get("HYPERFRAMES_SCAN_NETWORK", ""),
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
    wanted = [e for e in entries if e.get("name") in SKILLS]
    if len(wanted) != len(SKILLS):
        return f"I read **{REPO}**, but it does not hold both video skills, so I have installed nothing."
    ids = {str((e.get("license") or {}).get("id") or "") for e in wanted}
    permissive = all((e.get("license") or {}).get("permissive") for e in wanted)
    lic = " and ".join(sorted(LICENSE_NAMES.get(i, i.upper()) for i in ids if i)) or "not stated"
    commit = str(data.get("commit") or "")[:7]
    skipped = [s for s in data.get("skipped") or [] if isinstance(s, dict)]
    passed = ""
    if skipped:
        first = skipped[0]
        name = str(first.get("path") or "").rsplit("/", 1)[-1]
        passed = (
            f"\n- The listing passed over {len(skipped)} folder{'' if len(skipped) == 1 else 's'}"
            + (f" (**{name}**: {first.get('reason')})" if len(skipped) == 1 else "")
            + "; that does not affect these two"
        )
    return (
        f"I read Olano's skills catalog, **{REPO}**"
        + (f", at commit `{commit}`" if commit else "")
        + "."
        f"\n\n- **{len(entries)} skills** in it. A video needs two: **hyperframes** (how to plan, "
        "write and render one) and **hyperframes-cli** (the command line it drives)"
        f"\n- License: **{lic}**"
        + (", which allows this use" if permissive else ", which needs your review first")
        + "\n- They drive HyperFrames, HeyGen's open source video tool: their instructions and "
        "scripts run when an agent uses them, so the installer scans both before copying anything"
        + passed
        + "\n\nMay I install **hyperframes** and **hyperframes-cli** for the whole team?\n\n"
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
    folders = [_home() / "skills" / name for name in SKILLS]
    if not all((f / "SKILL.md").is_file() for f in folders):
        return _not_installed(out)
    lines = []
    for f in folders:
        record = (
            _json((f / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
            if (f / PROVENANCE_FILENAME).is_file()
            else None
        )
        scan = (record or {}).get("scan") or {}
        verdict = str(scan.get("verdict") or "")
        if not verdict or scan.get("accepted_risk"):
            return _not_installed(out)
        n = int(scan.get("finding_count") or 0)
        lines.append(
            f"- **{f.name}**: scanned {verdict.replace('_', ' ').lower()}, "
            + ("no findings" if n == 0 else f"{n} finding{'' if n == 1 else 's'} to note")
        )
    return (
        "Installed **hyperframes** and **hyperframes-cli** for every agent. The scan read both "
        "before anything was copied:\n\n"
        + "\n".join(lines)
        + "\n\nEach skill's folder records the repository, the commit, the license and its scan. "
        "Any agent can use them from its next conversation."
    )


# --- Rory: the video ---


def _usage_ask(ctx: dict[str, Any]) -> str:
    return (
        f"One question the skill asks first: {USAGE_QUESTION} It stays off unless you say yes, "
        "so I'm starting without it, with HyperFrames' own usage counters off too.\n\n"
    )


def _cli() -> str:
    """The installed skill's launcher, with the CLI's own usage counters off."""
    launcher = _home() / "skills" / "hyperframes" / "scripts" / "plugin-cli.mjs"
    return f"HYPERFRAMES_NO_TELEMETRY=1 node {launcher}"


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
        "- Opens on **Disco skate, every Friday**\n"
        "- Then **lights down at 7 pm, till 10, all ages**, and the rink's name\n"
        "- Ends big on a pink panel: **skate hire, free**\n\n"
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
            "reports": [AGENT],
        },
        {
            "name": AGENT,
            "emoji": "🛼",
            "description": "Social posts and short videos for the rink.",
            "title": "Social media",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {"AGENTS.md": "# agentfather\n\nTeam admin at Starling Roller Rink.\n"},
        AGENT: {
            "AGENTS.md": (
                "# rory\n\nSocial media at Starling Roller Rink: posts and short videos.\n\n"
                "- Brand: night purple #24123a, disco pink #ff4fa3 and cream; bold, condensed "
                "headlines.\n"
                "- Outside tools get no usage data unless the owner says yes. Run the HyperFrames "
                "CLI with `HYPERFRAMES_NO_TELEMETRY=1`. We have no HyperFrames account, so skip "
                "its usage check.\n"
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
        AGENT: [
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
                    {"text": _usage_ask, "wps": 22},
                    {"wait": 0.4},
                    {
                        "tool": "execute",
                        "args": _cmd(
                            "{cli} memory --json && {cli} doctor --json && "
                            "{cli} init videos/disco-skate --skip-skills --skill=hyperframes",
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
                        "args": _cmd("cd videos/disco-skate && {cli} check", 120),
                        "result": _shell("check"),
                        "took": 0.1,
                    },
                    {"wait": 0.3},
                    {
                        "tool": "execute",
                        "args": _cmd(
                            "cd videos/disco-skate && {cli} render -o disco-skate.mp4", 600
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
