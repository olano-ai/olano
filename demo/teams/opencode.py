"""Quillfeather Books, an independent bookshop with a small web shop: the team in the opencode video.

The video is about the ``coding_agents`` toolkit: an Olano agent hands a programming job to
OpenCode (anomalyco/opencode, MIT, a third-party coding agent that is not part of Olano) over the
Agent Client Protocol, inside the agent's sandbox, and reports what it did.

What is real in the take:

- **The project.** ``assets/opencode/quillfeather-shop`` is a small Python project with one real
  bug (members lose their discount on a basket of exactly 30.00, ``>`` where ``>=`` belongs) and
  a test that catches it. The take copies it into Folio's workspace and commits it with git.
- **The sandbox.** The take starts a real ``OlanoDockerBackend`` container over Folio's
  workspace and registers it as Folio's sandbox, exactly what the runtime does for an agent with
  a sandbox. ``OPENCODE_DEMO_IMAGE`` picks the image (default ``olano-sandbox:latest``),
  ``OPENCODE_DEMO_NETWORK`` its network (default ``bridge``) and ``OPENCODE_DEMO_TOOLS`` the
  shared tool layer that keeps OpenCode's npm download between runs. The published take ran on a
  local stand-in image (Python, git and Node 24, with the sandbox's uid-1000 user) on the host
  network behind the recording machine's outbound proxy, because the published sandbox image is
  private there. The proxy settings reach the sandbox's commands the way the product gives a
  sandbox its egress proxy (``_recording_proxy_env``).
- **The approval.** Folio runs under *Supervised* (``security: {profile: "safe"}``), where a
  coding run asks like a shell command does, and the flow sets the chat's approval mode to
  *Manual* first: in the chat's default *Auto* mode the runner approves the run without a card.
  The card is raised only when the product's own decision, Folio's agent.json5 and then the
  chat's mode, says the call waits for a person (``_ask``); under the default *Trusted* profile
  or in an Auto chat a run starts at once, and the take stops instead of showing a card the
  product would not show.
- **The runs.** Both ``coding_agent_run`` calls are the product's own tool, run for real after
  the approval card is accepted: OpenCode is fetched with npx inside the container (pinned
  release), works on the folder with the ``openai/gpt-6-luna`` model on the recording machine's
  own key, and the tool's result is what the card shows. Folio's two replies are built from that
  result (OpenCode's own reply, its steps, the git changes, the duration); if a run fails, the
  reply says so instead. The second run continues the first one's OpenCode session.
- **The file.** The Files view at the end opens the test file as OpenCode left it.

Needs Docker, network access (the npm registry and the model provider) and ``OPENAI_API_KEY``.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "opencode" / "quillfeather-shop"
PROJECT = "projects/quillfeather-shop"
MODEL = "openai/gpt-6-luna"

FIX_TASK = (
    "Members are not getting their 10% discount on a basket of exactly 30.00. Find the cause, "
    "fix it, and run the tests. Reply in two sentences."
)
TEST_TASK = (
    "Add one test to test_pricing.py for a member basket of exactly 40.00, so we know the "
    "member discount and free shipping work together. Run the tests and reply in one sentence."
)

#: Carried from the first run to the second (the OpenCode session to continue).
STATE: dict[str, str] = {}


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


def _ensure_project(agent: str) -> Path:
    """Folio's copy of the shop's code, committed, at the buggy version."""
    proj = _workspace(agent) / PROJECT
    if not (proj / ".git").is_dir():
        proj.mkdir(parents=True, exist_ok=True)
        shutil.copy(ASSETS / "pricing.py", proj / "pricing.py")
        shutil.copy(ASSETS / "test_pricing.py", proj / "test_pricing.py")
        shutil.copy(ASSETS / "gitignore.txt", proj / ".gitignore")
        git = ["git", "-c", "user.name=Quillfeather", "-c", "user.email=shop@quillfeather.example"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "Shop pricing"]):
            subprocess.run([*git, *args], cwd=proj, check=True, capture_output=True)
    return proj


def _ensure_sandbox(agent: str) -> Any:
    """Folio's sandbox: a real Olano Docker sandbox over its workspace, registered as the runtime does."""
    from olano.backends.lionclaw_docker import _TOOL_LAYER_DIR, OlanoDockerBackend
    from olano.config.backend_config import OlanoDockerBackendConfig
    from olano.core import builder

    live = builder._SANDBOX_BACKENDS.get(agent)
    if live is not None:
        return live
    workspace = _workspace(agent)
    tools = Path(os.environ.get("OPENCODE_DEMO_TOOLS") or _home() / "sandbox" / "tools")
    builder._ensure_sandbox_shared_dir(workspace, recursive=True)
    builder.ensure_tool_layer_layout(tools)
    from olano.core.host_resources import resolve_sandbox_limits

    # Folio's agent.json5 would say sandbox: { memory: "2g" }: OpenCode needs at
    # least 768 MB, and the builds and tests it runs share the same sandbox.
    limits = resolve_sandbox_limits("2g")
    backend = OlanoDockerBackend(
        OlanoDockerBackendConfig(
            persistent=True,
            network=os.environ.get("OPENCODE_DEMO_NETWORK", "bridge"),  # type: ignore[arg-type]
            image=os.environ.get("OPENCODE_DEMO_IMAGE", "olano-sandbox:latest"),
            memory=limits.memory,
            cpus=limits.cpus,
        )
    )
    proxy_env = _recording_proxy_env(tools)
    if proxy_env:
        # The slot the product uses for a sandbox's egress proxy: the settings ride every
        # command's environment, so OpenCode and npm inside the container find the way out.
        backend._egress_proxy_env = lambda: dict(proxy_env)  # type: ignore[method-assign]
    backend.start(
        agent_name=agent,
        workspace_root=workspace,
        shared_mounts=[(str(tools), _TOOL_LAYER_DIR, "rw")],
    )
    builder._SANDBOX_BACKENDS[agent] = backend
    return backend


def _recording_proxy_env(tools: Path) -> dict[str, str]:
    """The recording machine's outbound proxy, for commands in Folio's sandbox.

    Every outbound connection on the recording machine goes through a proxy with its own
    certificate authority, so a container on the host network reaches nothing without these
    settings. Empty when the machine has no proxy (a box with direct internet needs none).
    The certificate is copied into the shared tool layer, not the workspace, so it never shows
    up in Folio's files. OpenCode's model-list download is switched off as in the probe runs;
    it uses the list it ships with.
    """
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
    if not proxy:
        return {}
    local = "localhost,127.0.0.1,::1"
    env = {
        "HTTPS_PROXY": proxy,
        "https_proxy": proxy,
        "HTTP_PROXY": proxy,
        "http_proxy": proxy,
        "NO_PROXY": local,
        "no_proxy": local,
        "OPENCODE_DISABLE_MODELS_FETCH": "1",
    }
    ca = os.environ.get("NODE_EXTRA_CA_CERTS") or os.environ.get("SSL_CERT_FILE") or ""
    if ca and Path(ca).is_file():
        from olano.backends.lionclaw_docker import _TOOL_LAYER_DIR

        (tools / "certs").mkdir(parents=True, exist_ok=True)
        shutil.copy(ca, tools / "certs" / "proxy-ca.crt")
        inside = f"{_TOOL_LAYER_DIR}/certs/proxy-ca.crt"
        env["NODE_EXTRA_CA_CERTS"] = inside
        env["SSL_CERT_FILE"] = inside
    return env


def _fix_args(ctx: dict[str, Any]) -> dict[str, Any]:
    return {"task": FIX_TASK, "workdir": PROJECT, "model": MODEL, "mode": "build"}


def _test_args(ctx: dict[str, Any]) -> dict[str, Any]:
    return {
        "task": TEST_TASK,
        "workdir": PROJECT,
        "model": MODEL,
        "mode": "build",
        "resume_session_id": STATE.get("session", ""),
    }


def _ask(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The approval the runtime raises for this call, when Folio's settings make it ask.

    ``coding_agent_run`` is approved like a shell command: it waits for a person under the
    Supervised and Locked-down profiles, with "Ask before shell commands", or when set to always
    ask. Folio is Supervised (see TEAM). The dashboard chat's approval mode decides too: in Auto
    (its default) and Act the runner approves the call without a card, so the flow sets the chat to
    Manual first. If the product, asked the way runner.astream_events asks it (the agent.json5 the
    take seeded, then the chat's mode), would not show the card, the take stops here.
    """
    from olano.config.loader import load_agent_config
    from olano.core.runner import (
        _always_asks_human,
        _classify_interrupt_action_risk,
        _manual_action_indices,
    )
    from olano.security.hitl_policy import resolve_approval_set

    config = load_agent_config(ctx["agent"])
    if "coding_agent_run" not in resolve_approval_set(config):
        raise RuntimeError(
            f"{ctx['agent']}'s settings do not make coding_agent_run ask for approval, so the "
            "product would not show this card. Give the agent a security profile that asks."
        )
    action: dict[str, Any] = {"name": "coding_agent_run", "args": dict(ctx["args"])}
    mode = str(ctx.get("session_mode") or "auto").lower()
    if mode in ("auto", "act"):
        shown = _always_asks_human(action)
    else:
        shown = bool(_manual_action_indices([action], config))
    if not shown:
        raise RuntimeError(
            f"In the chat's {mode!r} mode the runner approves coding_agent_run without a card, "
            "so the product would not show this card. Set the chat to Manual first."
        )
    _ensure_project(ctx["agent"])
    _ensure_sandbox(ctx["agent"])
    action["risk"] = _classify_interrupt_action_risk(action)
    return [action]


def _run(ctx: dict[str, Any]) -> str:
    """The product's tool, run for real once the person approved."""
    decisions = ctx.get("decisions") or []
    if decisions and str(decisions[0].get("type", "")).lower() in ("reject", "decline"):
        ctx["outcome"] = ""
        return "[declined] The owner declined this run."
    from olano.tools.coding_agent_tools import coding_agent_run

    with _as_agent(ctx["agent"]):
        out = str(asyncio.run(coding_agent_run.ainvoke(dict(ctx["args"]))))
    ctx["outcome"] = out
    session = re.search(r"^Session: (\S+)", out, re.MULTILINE)
    if session:
        STATE["session"] = session.group(1)
    return out


def _section(out: str, title: str) -> str:
    """The lines under one heading of the tool's result, up to the next blank line."""
    match = re.search(
        rf"^{re.escape(title)}[^\n]*\n(.*?)(?:\n\n|\Z)", out, re.MULTILINE | re.DOTALL
    )
    return match.group(1).strip() if match else ""


def _summary(out: str) -> tuple[str, str, list[str], str]:
    head = re.search(r"finished \(([^)]*)\) in (\d+)s", out)
    seconds = head.group(2) if head else "?"
    reply = _section(out, "Its reply:")
    steps = [
        line[2:] for line in _section(out, "What it did").splitlines() if line.startswith("- ")
    ]
    changes = _section(out, "Changes in the folder (git):")
    changed = [
        line.split()[-1] for line in changes.splitlines() if re.match(r"^\s*[MADR?]{1,2} ", line)
    ]
    return seconds, reply, steps, ", ".join(f"`{name}`" for name in changed)


def _fix_reply(ctx: dict[str, Any]) -> str:
    out = str(ctx.get("outcome") or "")
    if "finished (" not in out:
        first = out.strip().splitlines()[0] if out.strip() else "no result"
        return f"OpenCode did not finish this time: {first}"
    seconds, reply, steps, changed = _summary(out)
    lines = [f"**OpenCode fixed it in {seconds} seconds**, in my sandbox.", "", f"> {reply}", ""]
    lines.append("**What it did:**")
    lines += [f"- {step}" for step in steps]
    if changed:
        lines += ["", f"**Changed:** {changed}. The full transcript is saved in my workspace."]
    return "\n".join(lines)


def _test_reply(ctx: dict[str, Any]) -> str:
    out = str(ctx.get("outcome") or "")
    if "finished (" not in out:
        first = out.strip().splitlines()[0] if out.strip() else "no result"
        return f"OpenCode did not finish this time: {first}"
    seconds, reply, _steps, changed = _summary(out)
    tail = f" Changed so far: {changed}." if changed else ""
    return f"Done in {seconds} seconds, same OpenCode session. {reply}{tail}"


TEAM = {
    "default_agent": "folio",
    "agents": [
        {
            "name": "folio",
            "emoji": "📚",
            "description": "Runs the web shop: orders, stock and the shop's code.",
            "title": "Web shop",
            "manager": None,
            # Supervised: a coding run waits for the owner's approval (see _ask).
            "security": {"profile": "safe"},
        },
    ],
    "files": {
        "folio": {
            "AGENTS.md": "# folio\n\nRuns the web shop at Quillfeather Books, an independent "
            "bookshop. The shop's code is in projects/quillfeather-shop.\n"
        },
    },
    "turns": {
        "folio": [
            {
                "match": "40.00",
                "steps": [
                    {"wait": 0.4},
                    {"text": "Same session, so it still knows the fix.", "wps": 16},
                    {
                        "tool": "coding_agent_run",
                        "args": _test_args,
                        "ask": _ask,
                        "result": _run,
                        "took": 0.3,
                    },
                    {"text": _test_reply, "wps": 22},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    {"text": "I will hand this to OpenCode, in the shop's folder.", "wps": 16},
                    {
                        "tool": "coding_agent_run",
                        "args": _fix_args,
                        "ask": _ask,
                        "result": _run,
                        "took": 0.3,
                    },
                    {"text": _fix_reply, "wps": 24},
                ],
            },
        ],
    },
}


def after_seed(**_: Any) -> None:
    """Start Folio's sandbox and seed the project before the take, as a booted runtime would have."""
    _ensure_project("folio")
    _ensure_sandbox("folio")
