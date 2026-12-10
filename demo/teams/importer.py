"""Pebblewick Pottery, a small pottery studio with evening classes: the team in the importer video.

The video is about moving an assistant from OpenClaw to Olano in one conversation. The owner
attaches a zip of an OpenClaw home to AgentFather's chat; AgentFather plans the move, applies it
after a yes, and checks it by asking the moved agent something only its own notes answer.

What is real in the take, and what was made for it:

- **The export is made up.** ``assets/import/pebblewick/.openclaw`` is an OpenClaw home written
  for this video (a made-up studio, its made-up assistant Slip, two scheduled jobs, one skill,
  a Telegram channel whose bot token is an environment reference, never a value). ``after_seed``
  zips it, and the flow attaches the zip in the chat with the composer's own Attach button, so it
  lands in AgentFather's ``uploads/`` through the product's attachment path.
- **The planner and the apply are the product's own.** ``olano_list_agents`` and
  ``olano_list_models`` are called for real and their answers feed the planner's arguments. The
  planner is the built-in ``olano-import`` skill's script, run for real in AgentFather's workspace
  with the command the shell card shows; the plan in the reply is built from the ``plan.json`` it
  wrote. After the yes, every entry of the plan's ``steps`` is called in order with the product's
  own tool and exactly its arguments (create the agent, copy the staged files, install the skill
  through its check, create both schedules, start it).
- **The check.** ``olano_read_agent_file`` reads the moved MEMORY.md for real, and
  ``olano_test_agent`` runs a real test turn of Slip. The launcher's runtime holds a scripted
  runner for each agent and the test tool reaches it through the runtime binding the real server
  makes at boot (``talk_to.bind_runtime``), which ``after_seed`` makes here. Slip's turn reads its
  own MEMORY.md with ``read_file`` for real and answers from what the file says; only its wording
  is scripted.
- **The bot token is never copied.** The plan lists it by name, and AgentFather sends the
  product's secure form for it (``magic_link_request_secret``), minted on the dashboard's own
  address (``LIONCLAW_PUBLIC_URL``, which a cloud box gets at provisioning).
- **The new agent in the sidebar.** The launcher's runtime gives Slip a scripted runner the moment
  its config exists, so ``olano_start_agent`` reports it already running; the take then sends the
  roster broadcast the real runtime sends when an agent boots, which is how the sidebar learns of it.
- The chat runs in its default Auto mode, where the runner approves these tools without a card,
  so no card is shown.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import subprocess
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

EXPORT_DIR = Path(__file__).resolve().parent.parent / "assets" / "import" / "pebblewick"
ZIP_NAME = "pebblewick-openclaw.zip"
STAGING = "imports/pebblewick"
NEW_AGENT = "slip"
QUESTION = "When does the glaze kiln fire, and when do pots need to be on the shelf?"


def zip_path() -> Path:
    """Where ``after_seed`` writes the export the flow attaches."""
    work = Path(os.environ.get("DEMO_WORK") or Path(__file__).resolve().parent.parent / ".work")
    return work / "import" / ZIP_NAME


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


def _workspace(agent: str) -> Path:
    return _home() / "agents" / agent / "workspace"


def _json(raw: Any) -> Any:
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return None


@contextlib.contextmanager
def _as_agent(name: str) -> Iterator[None]:
    from olano.tools.talk_to import current_agent

    token = current_agent.set(name)
    try:
        yield
    finally:
        current_agent.reset(token)


def _planner() -> Path:
    """The olano-import planner as the box has it: the synced skill, else the package's copy."""
    synced = _home() / "skills" / "olano-import" / "scripts" / "olano_import.py"
    if synced.is_file():
        return synced
    import olano

    return (
        Path(olano.__file__).parent
        / "skills"
        / "built_in"
        / "olano-import"
        / "scripts"
        / ("olano_import.py")
    )


def after_seed(home: Path, gateway: Any, dash: Any, **_: object) -> None:
    """Off camera: zip the made-up export, and bind the runtime the way the real server does."""
    from olano.tools import talk_to

    out = zip_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(EXPORT_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(EXPORT_DIR).as_posix())
    # The real server binds itself at boot (``runtime/server.py``), which is how the admin tools
    # reach its agents in process; the launcher's runtime has to be bound here.
    gateway._loop = dash._loop_box[0]
    talk_to.bind_runtime(gateway)
    # A box's public address, which a magic link is built on (a cloud box gets one at
    # provisioning); here the dashboard's own.
    os.environ["LIONCLAW_PUBLIC_URL"] = dash.base_url


# --- AgentFather: the plan ---


def _loop() -> asyncio.AbstractEventLoop:
    from olano.tools.talk_to import get_bound_runtime

    return get_bound_runtime()._loop  # type: ignore[no-any-return]


def _upload(ctx: dict[str, Any]) -> str:
    """The workspace-relative path the product saved the attached export under."""
    found = re.search(r"saved to (\S+?\.zip)", ctx["message"])
    ws = _workspace(ctx["agent"])
    if found:
        path = Path(found.group(1))
        if not path.is_absolute():
            path = ws / path
    else:
        zips = sorted((ws / "uploads").glob("*.zip"), key=lambda p: p.stat().st_mtime)
        if not zips:
            raise RuntimeError("No export was attached: the take must stop.")
        path = zips[-1]
    return path.resolve().relative_to(ws.resolve()).as_posix()


def _list_agents(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_agents

    with _as_agent(ctx["agent"]):
        ctx["agents"] = str(olano_list_agents.invoke({}))
    return ctx["agents"]


def _list_models(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_models

    with _as_agent(ctx["agent"]):
        ctx["models"] = str(olano_list_models.invoke({}))
    return ctx["models"]


def _plan_command(ctx: dict[str, Any]) -> dict[str, Any]:
    agents = _json(ctx.get("agents"))
    names: list[str] = []
    rows = agents.get("agents") if isinstance(agents, dict) else agents
    for row in rows or []:
        name = row.get("name") if isinstance(row, dict) else row
        if name:
            names.append(str(name))
    models = _json(ctx.get("models")) or {}
    connected = [str(c) for c in models.get("connected") or []]
    default = models.get("suggested_default")
    planner = _planner()
    rel = _upload(ctx)
    cmd = [
        "python3",
        str(planner),
        "plan",
        rel,
        "--out",
        STAGING,
        "--connected",
        ",".join(connected),
        "--existing",
        ",".join(names),
    ]
    if default:
        cmd += ["--default-model", str(default)]
    ctx["cmd"] = cmd
    return {"command": " ".join(cmd)}


def _run_planner(ctx: dict[str, Any]) -> str:
    ws = _workspace(ctx["agent"])
    staging = ws / STAGING
    if staging.exists():
        shutil.rmtree(staging)
    done = subprocess.run(ctx["cmd"], cwd=ws, capture_output=True, text=True, timeout=120)
    if done.returncode != 0:
        raise RuntimeError(f"The planner failed: {done.stderr or done.stdout}")
    return done.stdout


def _plan() -> dict[str, Any]:
    return json.loads((_workspace("agentfather") / STAGING / "plan.json").read_text("utf-8"))


def _plan_reply(_ctx: dict[str, Any]) -> str:
    plan = _plan()
    lines = []
    for agent in plan.get("agents") or []:
        mem = agent.get("memory") or {}
        lines.append(f"**{agent.get('display_name') or agent['name']}** comes over as a new agent:")
        lines.append(
            f"- Persona: {', '.join(p.split(' (')[0] for p in agent.get('persona') or [])}"
        )
        lines.append(
            f"- Memory: MEMORY.md and {mem.get('recent', 0)} recent daily notes"
            + (f", {mem['older']} older one searchable" if mem.get("older") else "")
        )
        skills = [s["name"] for s in agent.get("skills") or []]
        if skills:
            lines.append(f"- Skill: {', '.join(skills)}")
        for job in agent.get("schedules") or []:
            lines.append(f"- Schedule: {job['name']}, `{job['schedule']}` ({job['timezone']})")
        for ch in agent.get("channels") or []:
            lines.append(f"- Channel: {ch['type'].capitalize()}, same allow list")
    secrets = plan.get("credentials_to_enter") or []
    out = "Here is the plan. Nothing has been written yet.\n\n" + "\n".join(lines)
    if secrets:
        names = [str(s.get("name") if isinstance(s, dict) else s) for s in secrets]
        out += "\n\n**Never copied:** " + ", ".join(f"`{n}`" for n in names)
        out += ", which goes in through a secure link."
    skipped = plan.get("not_imported") or []
    if skipped:
        first = skipped[0]
        out += "\n\n**Not imported:** " + (
            first if isinstance(first, str) else str(first.get("what") or first)
        )
    out += "\n\nShall I apply it?"
    return out


# --- AgentFather: the apply ---


def _step_args(n: int):
    def args(_ctx: dict[str, Any]) -> dict[str, Any]:
        return dict(_plan()["steps"][n - 1]["args"])

    return args


def _apply(n: int, tool: str):
    def run(ctx: dict[str, Any]) -> str:
        from olano.tools import olano_admin

        step = _plan()["steps"][n - 1]
        if step["tool"] != tool:
            raise RuntimeError(f"Plan step {n} is {step['tool']}, not {tool}: the take must stop.")
        args = dict(step["args"])
        if "uses_result_of" in step:
            args["task_id"] = ctx["applied"][step["uses_result_of"]]["id"]
        with _as_agent(ctx["agent"]):
            raw = str(getattr(olano_admin, tool).invoke(args))
        result = _json(raw)
        if isinstance(result, dict) and result.get("error"):
            raise RuntimeError(f"Plan step {n} ({tool}) failed: {result['error']}")
        ctx.setdefault("applied", {})[n] = result if isinstance(result, dict) else {}
        if tool == "olano_start_agent":
            # The real runtime broadcasts the roster when an agent boots, which is how the
            # sidebar learns of it; the launcher's runtime adopted Slip without a boot.
            from olano.runtime.api import _broadcast_roster_changed

            _loop().call_soon_threadsafe(_broadcast_roster_changed, NEW_AGENT)
        return raw

    return run


def _read_memory(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_read_agent_file

    with _as_agent(ctx["agent"]):
        ctx["memory"] = str(olano_read_agent_file.invoke({"agent": NEW_AGENT, "path": "MEMORY.md"}))
    return ctx["memory"]


def _test_agent(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_test_agent

    # An async tool: run it on the runtime's own loop, as a real turn would.
    with _as_agent(ctx["agent"]):
        call = olano_test_agent.ainvoke({"agent": NEW_AGENT, "user_message": QUESTION})
        ctx["test"] = str(asyncio.run_coroutine_threadsafe(call, _loop()).result(timeout=120))
    return ctx["test"]


def _secret_link(ctx: dict[str, Any]) -> str:
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context
    from olano.tools.magic_link_tools import magic_link_request_secret

    after = (_plan().get("after") or [{}])[0]
    with (
        agent_runtime_context(ctx["agent"], None),
        push_request_context(channel="api", session_id=ctx["thread_id"], is_owner=True),
    ):
        ctx["link"] = str(magic_link_request_secret.invoke(dict(after.get("args") or {})))
    return ctx["link"]


def _done_reply(ctx: dict[str, Any]) -> str:
    plan = _plan()
    applied = ctx.get("applied") or {}
    n_steps = len(plan.get("steps") or [])
    test = _json(ctx.get("test")) or {}
    answer = str(test.get("output") or test.get("reply") or test.get("response") or "").strip()
    if not answer:
        raise RuntimeError(f"The test turn gave no answer: {ctx.get('test')}")
    link = _json(ctx.get("link")) or {}
    lines = [
        f"Done: all {len(applied)} of {n_steps} steps ran. **Slip** is set up with its persona, "
        "memory, skill and both schedules, and it is running.",
        "",
        f"I asked Slip: *{QUESTION}* It answered from its moved notes:",
        "",
        f"> {answer}",
        "",
    ]
    if isinstance(link, dict) and not link.get("error"):
        lines.append(
            "The Telegram bot token was not copied. Paste it into the secure form below; stop "
            "the old OpenClaw bot first, since one token cannot serve two assistants."
        )
    else:
        lines.append(f"I could not make the secure link: {link.get('error') or ctx.get('link')}")
    lines += [
        "",
        "Shall I delete the staging folder and the uploaded zip? They may hold personal notes.",
    ]
    return "\n".join(lines)


# --- Slip ---


def _slip_memory(ctx: dict[str, Any]) -> str:
    path = _workspace(NEW_AGENT) / "MEMORY.md"
    ctx["file"] = path.read_text("utf-8")
    return ctx["file"]


def _slip_reply(ctx: dict[str, Any]) -> str:
    text = ctx.get("file") or ""
    line = next((ln for ln in text.splitlines() if "kiln" in ln.lower()), "")
    found = re.search(r"fires on (\w+);.*by (\w+ \d+ ?[ap]m)", line)
    if not found:
        raise RuntimeError(f"MEMORY.md does not say when the kiln fires: {line!r}")
    day, by = found.groups()
    return f"The glaze kiln fires on {day}, so pots need to be on the shelf by {by}."


TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the studio's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": ["bookings"],
        },
        {
            "name": "bookings",
            "emoji": "📅",
            "description": "Keeps the class bookings and the waiting lists.",
            "title": "Bookings",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {
            "AGENTS.md": "# agentfather\n\nTeam admin at Pebblewick Pottery, a small pottery studio.\n"
        },
        "bookings": {
            "AGENTS.md": "# bookings\n\nKeeps Pebblewick Pottery's class bookings and waiting lists.\n"
        },
    },
    "turns": {
        "agentfather": [
            {
                "match": "yes",
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "olano_create_agent",
                        "args": _step_args(1),
                        "result": _apply(1, "olano_create_agent"),
                        "took": 0.5,
                    },
                    {
                        "tool": "olano_write_agent_file",
                        "args": _step_args(2),
                        "result": _apply(2, "olano_write_agent_file"),
                        "took": 0.4,
                    },
                    {
                        "tool": "olano_install_skill",
                        "args": _step_args(3),
                        "result": _apply(3, "olano_install_skill"),
                        "took": 0.4,
                    },
                    {
                        "tool": "olano_scheduler_create",
                        "args": _step_args(4),
                        "result": _apply(4, "olano_scheduler_create"),
                        "took": 0.3,
                    },
                    {
                        "tool": "olano_scheduler_create",
                        "args": _step_args(5),
                        "result": _apply(5, "olano_scheduler_create"),
                        "took": 0.3,
                    },
                    {
                        "tool": "olano_start_agent",
                        "args": _step_args(6),
                        "result": _apply(6, "olano_start_agent"),
                        "took": 0.5,
                    },
                    {
                        "tool": "olano_read_agent_file",
                        "args": {"agent": NEW_AGENT, "path": "MEMORY.md"},
                        "result": _read_memory,
                        "took": 0.3,
                    },
                    {
                        "tool": "olano_test_agent",
                        "args": {"agent": NEW_AGENT, "user_message": QUESTION},
                        "result": _test_agent,
                        "took": 0.2,
                    },
                    {
                        "tool": "magic_link_request_secret",
                        "args": lambda _c: dict(
                            (_plan().get("after") or [{}])[0].get("args") or {}
                        ),
                        "result": _secret_link,
                        "took": 0.3,
                    },
                    {"text": _done_reply, "wps": 22},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    {"tool": "olano_list_agents", "args": {}, "result": _list_agents, "took": 0.3},
                    {"tool": "olano_list_models", "args": {}, "result": _list_models, "took": 0.3},
                    {"tool": "execute", "args": _plan_command, "result": _run_planner, "took": 0.6},
                    {"text": _plan_reply, "wps": 22},
                ],
            },
        ],
        NEW_AGENT: [
            {
                "steps": [
                    {"wait": 0.3},
                    {
                        "tool": "read_file",
                        "args": lambda _c: {"file_path": str(_workspace(NEW_AGENT) / "MEMORY.md")},
                        "result": _slip_memory,
                        "took": 0.2,
                    },
                    {"text": _slip_reply, "wps": 16},
                ],
            },
        ],
    },
}
