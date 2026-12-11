"""Coding agents over ACP: hand a coding task to OpenCode inside the agent's sandbox.

Olano has always been an ACP *server* (editors drive Olano agents). This
toolkit is the client side: an Olano agent starts a coding agent that speaks
the Agent Client Protocol (https://agentclientprotocol.com), gives it a task
and a folder, and reads back what it did. One call is one ACP session:
``initialize`` → ``session/new`` (or ``session/load`` to continue) →
``session/prompt``, then the process ends.

Where it runs follows the same rule as every other command an agent starts
(``tools/_sandbox_exec``): inside the agent's live sandbox when it has one
(``docker exec -i`` through ``OlanoDockerBackend.exec_argv``, so the coding
agent sees the workspace at the same host paths the Olano agent does), on the
host only under the open posture, and nowhere on a managed box with no live
sandbox.

Oversight is deliberate and narrow:

* ``coding_agent_run`` is approved like a shell command: it sits in the
  ``shell`` category of ``security/hitl_policy.CATEGORY_TOOLS`` with
  ``execute`` and ``node_run``, so it asks under the ``safe`` and
  ``production`` profiles or with ``hitl_shell``, and the low-risk switch
  never approves it (``runner._classify_interrupt_action_risk``). The card
  shows the task, folder and model.
* Olano never answers the coding agent's own permission prompts on the
  person's behalf. Every ``session/request_permission`` is refused, and the
  result lists what was refused, so the person can decide what to do next.
  What the coding agent may do *without* asking is its own default, inside the
  sandbox and the folder it was given.

Credentials: only the provider key the chosen model needs is passed to the
coding agent (resolved per agent with ``get_credential``), under the name the
coding agent reads. The managed gateway key is never passed: it is a reserved
runtime secret and a coding agent outside the runtime would spend credits with
no metering (the same reason ``shell_guard`` strips it from agent shells).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, cast

from langchain_core.tools import tool

from olano.backends.interpreter_shims import CONTAINER_TOOL_LAYER_DIR, INSTALLER_SKELETONS
from olano.security.tool_metadata import tool_metadata
from olano.tools._toolkit import make_toolkit_api

logger = logging.getLogger(__name__)

#: Longest task text sent to a coding agent.
MAX_TASK_CHARS = 20_000
#: Longest reply quoted back to the model; the transcript keeps everything.
MAX_REPLY_CHARS = 6_000
#: Most steps listed in the result.
MAX_STEPS_LISTED = 40
#: Most events kept in the saved transcript.
MAX_EVENTS_SAVED = 4_000
#: How long starting the agent (initialize, new session, and the download when
#: it is started with npx) may take.
STARTUP_TIMEOUT_S = 180.0
#: How long installing the pinned release in the sandbox may take: the budget
#: the first run's download always had, when npx did it inside the startup.
INSTALL_TIMEOUT_S = int(STARTUP_TIMEOUT_S)
#: Where the pinned releases are installed in the sandbox, one folder per
#: agent and version (``opencode@1.19.6``). It is in the shared tool layer, a
#: host folder mounted into every sandbox, so one install outlives a rebuilt
#: container and serves every agent on the deployment.
SANDBOX_INSTALL_ROOT = f"{CONTAINER_TOOL_LAYER_DIR}/coding-agents"
#: A temporary install folder older than this is left over from an install
#: that was killed (its container stopped mid-download), and is removed.
_STALE_INSTALL_MINUTES = 60
#: Largest single protocol line accepted from the agent (a file read can be big).
STREAM_LIMIT = 16 * 1024 * 1024
#: File headers in an apply_patch style patch (OpenCode's edit tool).
_PATCH_FILE = re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", re.MULTILINE)
#: Environment the docker CLI itself needs on the host (never forwarded inward).
_DOCKER_CLI_ENV = (
    "DOCKER_HOST",
    "DOCKER_CONFIG",
    "DOCKER_CONTEXT",
    "DOCKER_CERT_PATH",
    "DOCKER_TLS_VERIFY",
)
#: The agent's own to-do list tools: bookkeeping, not work, so not listed as steps.
_PLANNING_TOOLS = frozenset({"todowrite", "todoread"})
#: Environment variable every process of one sandbox run inherits, so the run
#: can be found and stopped afterwards (see ``_reap_sandbox_run``).
_RUN_MARKER = "OLANO_CODING_RUN"


@dataclass(frozen=True)
class ProviderKey:
    """How a model provider's key reaches the coding agent.

    ``target`` is the variable the coding agent reads; ``sources`` are the
    names Olano looks the value up under (agent env, then vault, then the
    process environment), first hit wins.
    """

    target: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class CodingAgentSpec:
    """One ACP coding agent Olano knows how to start."""

    id: str
    name: str
    binary: str
    args: tuple[str, ...]
    npm_package: str
    version: str
    homepage: str
    #: ACP session config option that selects the model, if the agent has one.
    model_option: str | None = None
    #: ACP session config option that selects the mode, and Olano's two modes
    #: mapped onto the agent's own mode ids.
    mode_option: str | None = None
    modes: dict[str, str] = field(default_factory=dict)
    #: provider prefix of a ``provider/model`` id → where its key comes from.
    providers: dict[str, ProviderKey] = field(default_factory=dict)
    #: Olano provider id (``provider:model``) → this agent's provider prefix.
    olano_providers: dict[str, str] = field(default_factory=dict)
    #: Least sandbox memory, in MiB, the agent can work in (0 = no floor).
    #: Below it a run is refused up front rather than left to stall until its
    #: time limit (see ``memory_shortfall``).
    min_sandbox_memory_mib: int = 0

    @property
    def npx_args(self) -> tuple[str, ...]:
        """``npx`` arguments that run the pinned release without a global install."""
        return ("-y", f"{self.npm_package}@{self.version}", *self.args)


OPENCODE = CodingAgentSpec(
    id="opencode",
    name="OpenCode",
    binary="opencode",
    args=("acp",),
    npm_package="opencode-ai",
    version="1.19.6",
    homepage="https://opencode.ai",
    model_option="model",
    mode_option="mode",
    modes={"build": "build", "plan": "plan"},
    providers={
        "openai": ProviderKey("OPENAI_API_KEY", ("OPENAI_API_KEY",)),
        "anthropic": ProviderKey("ANTHROPIC_API_KEY", ("ANTHROPIC_API_KEY",)),
        "google": ProviderKey(
            "GOOGLE_GENERATIVE_AI_API_KEY",
            ("GOOGLE_GENERATIVE_AI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
        ),
        "openrouter": ProviderKey("OPENROUTER_API_KEY", ("OPENROUTER_API_KEY",)),
        "xai": ProviderKey("XAI_API_KEY", ("XAI_API_KEY",)),
        "mistral": ProviderKey("MISTRAL_API_KEY", ("MISTRAL_API_KEY",)),
        "groq": ProviderKey("GROQ_API_KEY", ("GROQ_API_KEY",)),
        "deepseek": ProviderKey("DEEPSEEK_API_KEY", ("DEEPSEEK_API_KEY",)),
    },
    olano_providers={
        "openai": "openai",
        "anthropic": "anthropic",
        "google_genai": "google",
        "openrouter": "openrouter",
        "xai": "xai",
        "mistralai": "mistral",
        "groq": "groq",
        "deepseek": "deepseek",
    },
    # The floor, from real sandboxes with half a core: a fix and its follow-up
    # both stalled until their time limit at 512 MB (the smallest automatic
    # limit) and both finished at 768 MB and at 1 GB. Above it OpenCode has no
    # fixed size: it is a Bun program, and Bun sizes its heap to the limit it
    # sees. With a session open and nothing to do it held about 310 to 335 MB;
    # on the same fix and follow-up it reached about 700 MB resident in a
    # 768 MB sandbox and 1.3 to 1.6 GB in a 2 GB one; in both the sandbox hit
    # its limit and the kernel reclaimed memory rather than killing it. It was
    # on the CPU nearly throughout in both sizes, and the fix took about twice
    # as long in 768 MB (223 to 230 s, against 107 to 111 s in 2 GB).
    # The project's own builds and tests run in the same sandbox and share
    # that limit; nothing here measured how much they need on top.
    min_sandbox_memory_mib=768,
)

CODING_AGENTS: dict[str, CodingAgentSpec] = {OPENCODE.id: OPENCODE}


# ── where the run happens ────────────────────────────────────────────────────


def _agent_name() -> str:
    from olano.tools.talk_to import current_agent

    return current_agent.get() or "agent"


def _workspace_root(agent: str) -> Path:
    from olano.core.mcp_setup import _agent_workspace_root

    return Path(_agent_workspace_root(agent))


@dataclass
class Lane:
    """Where the coding agent process runs: ``sandbox`` or ``host``."""

    kind: str
    backend: Any = None


def resolve_lane(agent: str) -> tuple[Lane | None, str]:
    """The lane for ``agent``'s coding runs, or ``(None, reason)`` when there is none."""
    from olano.tools import _sandbox_exec

    backend = _sandbox_exec._live_sandbox_for(agent)
    if backend is not None:
        if not callable(getattr(backend, "exec_argv", None)):
            return None, (
                "[refused] This agent's sandbox type cannot host a coding agent "
                "(it needs Olano's Docker sandbox)."
            )
        return Lane("sandbox", backend), ""
    if _sandbox_exec._host_execution_forbidden():
        return None, "[refused] " + _sandbox_exec.HOST_EXECUTION_REFUSED
    return Lane("host"), ""


#: Prints the memory ceiling the kernel enforces on the sandbox: cgroup v2's
#: file first, then v1's. Read from inside, so it is the limit the container
#: actually got, whatever configuration produced it.
_MEMORY_LIMIT_SCRIPT = (
    "cat /sys/fs/cgroup/memory.max 2>/dev/null"
    " || cat /sys/fs/cgroup/memory/memory.limit_in_bytes 2>/dev/null"
)
#: cgroup v1 reports "no limit" as a number near 2**63; v2 says ``max``.
_UNLIMITED_BYTES = 1 << 60


def sandbox_memory_bytes(lane: Lane) -> int | None:
    """The memory ceiling of ``lane``'s sandbox in bytes.

    ``None`` when there is none or it cannot be read: the host lane, a
    container without a limit, an unreadable cgroup. A check built on this
    lets the run go ahead in those cases rather than refuse on a guess.
    """
    if lane.kind != "sandbox":
        return None
    try:
        res = lane.backend.run(_MEMORY_LIMIT_SCRIPT, timeout=20)
        first = (str(getattr(res, "stdout", "") or "").strip().splitlines() or [""])[0]
    except Exception:
        return None
    if not first.strip().isdigit():
        return None
    limit = int(first.strip())
    return limit if 0 < limit < _UNLIMITED_BYTES else None


def _size(num_bytes: int) -> str:
    from olano.core.host_resources import describe_bytes

    return describe_bytes(num_bytes)


def memory_shortfall(spec: CodingAgentSpec, have: int | None) -> str:
    """Why ``spec`` cannot run in a sandbox of ``have`` bytes, or ``""``.

    Too little memory does not fail fast: the agent starts, the kernel
    reclaims under it, and the run sits there until its time limit. Saying so
    before starting saves the wait and names the fix.
    """
    need = spec.min_sandbox_memory_mib * 1024**2
    if not need or have is None or have >= need:
        return ""
    return (
        f"[refused] {spec.name} needs at least {_size(need)} of sandbox memory, and this "
        f"agent's sandbox has {_size(have)}. With less it runs out of memory and stalls "
        "until the time limit, so the run was not started. Ask the owner to raise the "
        "sandbox memory: Config → Sandbox resources sets it for every agent, or "
        'sandbox: { memory: "2g" } in this agent\'s agent.json5 sets it for this agent '
        "only. The project's own builds and tests run in the same sandbox and share "
        "that memory. The sandbox is rebuilt on the agent's next start; its workspace "
        "is kept."
    )


def sandbox_network(lane: Lane) -> str | None:
    """The network ``lane``'s sandbox was configured with, or ``None`` when unknown.

    Read from the backend's own report (``none``, ``bridge`` or ``host``), so
    it is the setting the container was started with. ``None`` for the host
    lane or a backend that does not say, which a check must not refuse on.
    """
    if lane.kind != "sandbox":
        return None
    report = getattr(lane.backend, "network_report", None)
    if not callable(report):
        return None
    try:
        value = report().get("network")
    except Exception:
        return None
    return str(value) if value else None


def network_shortfall(spec: CodingAgentSpec, network: str | None) -> str:
    """Why ``spec`` cannot run in a sandbox on ``network``, or ``""``.

    ``none`` comes only from an explicit ``lionclaw_docker`` backend block,
    which gets it when it names no network (the sandboxes the runtime creates
    itself, managed or sidecar, are always on a bridge). Every run there
    fails: the coding agent can reach neither its model provider nor npm to
    fetch itself, and the error it ends with (a refused connection from npm)
    never says why. Saying so before starting names the setting to change.
    """
    if network != "none":
        return ""
    return (
        "[refused] This agent's sandbox has no network: the backend block in its "
        'agent.json5 (type lionclaw_docker) runs it with network "none", which is also '
        f"what that block gets when it names no network. {spec.name} needs the network "
        "to reach the model provider, and to download itself on first use, so the run "
        'was not started. Ask the owner to set network: "bridge" in that backend block. '
        "The sandbox is rebuilt on the agent's next start; its workspace is kept."
    )


def _host_env() -> dict[str, str]:
    """The host-lane child environment: platform secrets stripped, shims on PATH."""
    from olano.backends.interpreter_shims import with_interpreter_shims
    from olano.security.shell_guard import sanitized_shell_env

    return dict(with_interpreter_shims(sanitized_shell_env()))


def _resolve_inside(root: Path, raw: str) -> Path | None:
    """Resolve ``raw`` against ``root`` and require it to stay inside."""
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve()
        root_resolved = root.resolve()
    except OSError:
        return None
    if resolved != root_resolved and root_resolved not in resolved.parents:
        return None
    return resolved


def resolve_workdir(root: Path, raw: str) -> tuple[Path | None, str]:
    """The folder a run works in, or ``(None, reason)``.

    It must exist, be a directory inside the workspace, and not be the
    workspace root or the workspace's own state folder: the root holds the
    agent's memory and identity files, which a coding agent has no business
    rewriting.
    """
    from olano.config.workspace import WORKSPACE_STATE_DIRNAME

    if not raw or not raw.strip():
        return None, "[refused] Give a folder to work in, for example projects/my-site."
    path = _resolve_inside(root, raw.strip())
    if path is None:
        return None, f"[refused] {raw!r} is outside this agent's workspace."
    root_resolved = root.resolve()
    if path == root_resolved:
        return None, (
            "[refused] Pick a project folder inside the workspace (for example "
            "projects/my-site). The workspace root holds the agent's own memory "
            "and configuration."
        )
    state = (root_resolved / WORKSPACE_STATE_DIRNAME).resolve()
    if path == state or state in path.parents:
        return None, "[refused] The workspace's internal state folder is not a project."
    if not path.is_dir():
        return None, f"[refused] {raw!r} is not a folder in the workspace. Create it first."
    return path, ""


# ── model and credentials ────────────────────────────────────────────────────


def default_model(spec: CodingAgentSpec, agent: str) -> str:
    """The Olano agent's own model in the coding agent's spelling, or ``""``.

    ``openai:gpt-6-luna`` becomes ``openai/gpt-6-luna``. Managed ``olano:*``
    tiers have no equivalent: the coding agent cannot use the managed gateway.
    """
    try:
        from olano.config.loader import load_agent_config

        model = str(load_agent_config(agent).model or "")
    except Exception:
        return ""
    provider, _, name = model.partition(":")
    mapped = spec.olano_providers.get(provider)
    if not mapped or not name:
        return ""
    return f"{mapped}/{name}"


def provider_env(spec: CodingAgentSpec, model: str) -> tuple[dict[str, str], str]:
    """The one key the chosen model needs, as ``{target_name: value}``.

    Returns ``({}, reason)`` when the provider is unknown to this coding agent
    or no key is set for it.
    """
    from olano.tools._credentials import get_credential

    provider = model.partition("/")[0]
    key = spec.providers.get(provider)
    if key is None:
        known = ", ".join(sorted(spec.providers))
        return {}, (
            f"[refused] {spec.name} through Olano supports these model providers: "
            f"{known}. {model!r} is not one of them."
        )
    for source in key.sources:
        value = get_credential(source)
        if value:
            return {key.target: str(value)}, ""
    return {}, (
        f"[missing-credentials] {model} needs {key.sources[0]} in this agent's "
        "variables or the vault. Ask the owner to add it (a magic link can collect it)."
    )


# ── the ACP client ───────────────────────────────────────────────────────────


@dataclass
class Step:
    """One tool call the coding agent made."""

    title: str = ""
    kind: str = ""
    status: str = ""
    paths: list[str] = field(default_factory=list)
    detail: str = ""


class RunRecorder:
    """The ACP ``Client`` side: records updates and refuses every permission prompt."""

    def __init__(self, workdir: Path) -> None:
        self.workdir = workdir
        self.events: list[dict[str, Any]] = []
        self.dropped_events = 0
        self.segments: list[str] = [""]
        self.steps: dict[str, Step] = {}
        self.order: list[str] = []
        self.refused: list[str] = []
        self.plan: list[dict[str, Any]] = []
        self.usage: dict[str, Any] = {}

    def reset(self) -> None:
        """Forget everything recorded so far (a loaded session replays its history)."""
        self.events = []
        self.dropped_events = 0
        self.segments = [""]
        self.steps = {}
        self.order = []
        self.refused = []
        self.plan = []
        self.usage = {}

    def _keep(self, record: dict[str, Any]) -> None:
        if len(self.events) < MAX_EVENTS_SAVED:
            self.events.append(record)
        else:
            self.dropped_events += 1

    def _rel(self, raw: str) -> str:
        """``raw`` relative to the project folder (a relative path is already from it)."""
        path = Path(raw)
        if not path.is_absolute():
            path = self.workdir / path
        try:
            return str(path.resolve().relative_to(self.workdir.resolve()))
        except (OSError, ValueError):
            return raw

    async def request_permission(
        self, session_id: str, tool_call: Any, options: list[Any], **kwargs: Any
    ) -> Any:
        from acp.schema import AllowedOutcome, DeniedOutcome, RequestPermissionResponse

        title = str(getattr(tool_call, "title", "") or "an action")
        self.refused.append(title)
        self._keep({"permissionRequest": title, "refused": True})
        reject = next(
            (o for o in options if str(getattr(o, "kind", "")).startswith("reject")), None
        )
        if reject is None:
            return RequestPermissionResponse(outcome=DeniedOutcome())
        return RequestPermissionResponse(outcome=AllowedOutcome(option_id=reject.option_id))

    async def session_update(self, session_id: str, update: Any, **kwargs: Any) -> None:
        data = update.model_dump(mode="json", exclude_none=True, by_alias=True)
        self._keep(data)
        kind = data.get("sessionUpdate")
        if kind == "agent_message_chunk":
            content = data.get("content") or {}
            if content.get("type") == "text":
                self.segments[-1] += str(content.get("text") or "")
        elif kind in ("tool_call", "tool_call_update"):
            self._on_tool(data, started=kind == "tool_call")
        elif kind == "plan":
            self.plan = list(data.get("entries") or [])
        elif kind == "usage_update":
            self.usage = {k: v for k, v in data.items() if k != "sessionUpdate"}

    def _on_tool(self, data: dict[str, Any], *, started: bool) -> None:
        call_id = str(data.get("toolCallId") or "")
        if not call_id:
            return
        step = self.steps.get(call_id)
        if step is None:
            step = Step()
            self.steps[call_id] = step
            self.order.append(call_id)
            if self.segments[-1].strip():
                self.segments.append("")
        if data.get("title") and not step.title:
            # Keep the first title (the tool's own name): agents overwrite it
            # with the step's result text once it completes.
            lines = str(data["title"]).strip().splitlines()
            step.title = lines[0][:80] if lines else ""
        if data.get("kind"):
            step.kind = str(data["kind"])
        if data.get("status"):
            step.status = str(data["status"])
        for loc in data.get("locations") or []:
            path = loc.get("path") if isinstance(loc, dict) else None
            if path:
                rel = self._rel(str(path))
                if rel not in step.paths:
                    step.paths.append(rel)
        raw = data.get("rawInput")
        if isinstance(raw, dict):
            detail = self._input_detail(raw)
            if detail:
                step.detail = detail

    def _input_detail(self, raw: dict[str, Any]) -> str:
        """The most telling part of a step's input: its command, files or query."""
        command = raw.get("command") or raw.get("cmd")
        if command:
            return str(command if isinstance(command, str) else shlex.join(command))
        files = _PATCH_FILE.findall(str(raw.get("patchText") or raw.get("patch") or ""))
        for key in ("filePath", "file_path"):
            if raw.get(key):
                files.append(str(raw[key]))
        if files:
            return ", ".join(dict.fromkeys(self._rel(f.strip()) for f in files))
        for key in ("pattern", "query", "url"):
            if raw.get(key):
                return str(raw[key])
        if raw.get("path"):  # a folder listing: the least telling input, so last
            folder = self._rel(str(raw["path"]).strip())
            return "the project folder" if folder in (".", "./", "") else folder
        return ""

    @property
    def reply(self) -> str:
        """What the coding agent said last (its answer after its final step)."""
        for segment in reversed(self.segments):
            if segment.strip():
                return segment.strip()
        return ""

    def step_lines(self) -> list[str]:
        lines = []
        for call_id in self.order:
            step = self.steps[call_id]
            if step.title.strip().lower() in _PLANNING_TOOLS:
                continue
            label = step.kind or "step"
            what = step.detail or (", ".join(step.paths) if step.paths else step.title)
            line = f"{label}: {what}" if what else label
            if step.status and step.status != "completed":
                line += f" ({step.status})"
            lines.append(line)
        return lines


@dataclass
class RunOutcome:
    """Everything a finished run reports."""

    stop_reason: str
    session_id: str
    elapsed_s: float
    recorder: RunRecorder
    model: str
    mode: str
    lane: str
    changes: str = ""
    error: str = ""
    stderr_tail: str = ""
    transcript: str = ""


def sandbox_install_prefix(spec: CodingAgentSpec, root: str = SANDBOX_INSTALL_ROOT) -> str:
    """The folder ``spec``'s pinned release is installed into in the sandbox."""
    return f"{root}/{spec.id}@{spec.version}"


def sandbox_install_binary(spec: CodingAgentSpec, root: str = SANDBOX_INSTALL_ROOT) -> str:
    """The path of ``spec``'s binary in that folder."""
    return f"{sandbox_install_prefix(spec, root)}/bin/{spec.binary}"


def sandbox_install_script(spec: CodingAgentSpec, root: str = SANDBOX_INSTALL_ROOT) -> str:
    """Shell that installs ``spec``'s pinned release under ``root``; exits 0 once it is there.

    The release goes into a temporary folder next to its final place and is
    renamed into place only when npm has finished, so a run never finds half
    an install. Two runs installing at once each use their own temporary
    folder: the first rename wins, the second fails because the folder now
    exists, and that run drops its copy and uses the winner's (npm's cache,
    shared by both, writes each download to a temporary file and moves it into
    place, so sharing it is safe). Nothing waits on a lock, so a stuck install
    never holds up the next run. Folders of other releases are removed once
    this one is in place, and temporary folders older than
    ``_STALE_INSTALL_MINUTES`` (left by an install whose container was stopped
    mid-download) before a new install starts.
    """
    q = shlex.quote
    prefix = sandbox_install_prefix(spec, root)
    binary = sandbox_install_binary(spec, root)
    temp_name = f".{spec.id}@{spec.version}"
    skeleton = " ".join(f'"$t"/{q(rel)}' for rel in INSTALLER_SKELETONS["npm_config_prefix"])
    return "\n".join(
        [
            f"[ -x {q(binary)} ] && exit 0",
            "set -e",
            # docker exec runs commands under umask 0; every agent on the
            # deployment runs this binary, so only its owner may change it.
            "umask 022",
            f"mkdir -p {q(root)}",
            f"find {q(root)} -maxdepth 1 -name {q('.' + spec.id + '@*')}"
            f" -mmin +{_STALE_INSTALL_MINUTES} -exec rm -rf {{}} + 2>/dev/null || true",
            f"t=$(mktemp -d {q(root + '/' + temp_name + '.XXXXXX')})",
            "trap 'rm -rf \"$t\"' EXIT",
            'chmod 755 "$t"',
            f"mkdir -p {skeleton}",
            'npm install --global --prefix "$t" --no-fund --no-audit --no-update-notifier'
            f" --loglevel=error {q(spec.npm_package + '@' + spec.version)}",
            f'mv -T "$t" {q(prefix)} 2>/dev/null || true',
            f"[ -x {q(binary)} ]",
            f"for old in {q(root)}/{q(spec.id + '@')}*; do"
            f' [ "$old" = {q(prefix)} ] || rm -rf "$old" || true; done',
        ]
    )


def _sandbox_binary(spec: CodingAgentSpec, lane: Lane) -> str:
    """The command that starts ``spec`` in the sandbox, or ``""`` when it is not there.

    One on PATH wins (the image's, or one a person installed), started by its
    name as it always was; then the pinned release Olano installed, by path.
    """
    own = sandbox_install_binary(spec)
    probe = lane.backend.run(
        f"command -v {shlex.quote(spec.binary)} || "
        f"{{ [ -x {shlex.quote(own)} ] && echo {shlex.quote(own)}; }}",
        timeout=20,
    )
    if int(getattr(probe, "returncode", 1)) != 0:
        return ""
    found = (str(getattr(probe, "stdout", "") or "").strip().splitlines() or [""])[-1].strip()
    return own if found == own else spec.binary


def _install_in_sandbox(spec: CodingAgentSpec, lane: Lane) -> str:
    """Install ``spec``'s pinned release in the sandbox; the path to start it, or ``""``.

    ``""`` (the run then starts it with npx, as before) when the install
    fails, times out or cannot run: installing is how a run avoids npx, never
    a reason for the run to fail.
    """
    try:
        res = lane.backend.run(sandbox_install_script(spec), timeout=INSTALL_TIMEOUT_S)
    except Exception:
        logger.warning("coding agent: could not install %s in the sandbox", spec.id, exc_info=True)
        return ""
    if int(getattr(res, "returncode", 1)) == 0:
        return sandbox_install_binary(spec)
    logger.warning(
        "coding agent: installing %s@%s in the sandbox failed (exit %s); starting it with npx: %s",
        spec.npm_package,
        spec.version,
        getattr(res, "returncode", "?"),
        str(getattr(res, "stderr", "") or "").strip()[-500:],
    )
    return ""


def _launch_argv(
    spec: CodingAgentSpec, lane: Lane, workdir: Path, env_names: list[str], marker: str = ""
) -> list[str]:
    """argv that starts ``spec`` in ``workdir`` on ``lane``.

    In the sandbox, ``marker`` is exported into the agent's environment so every
    process of the run inherits it and ``_reap_sandbox_run`` can find them.

    In the sandbox the agent is started directly, never through npx when that
    can be helped: npx's own process stays alive as the agent's parent for the
    whole run, and it held about 280 MB of the sandbox's memory next to
    OpenCode (measured in a 2 GB sandbox, where one run in three was killed by
    the memory limit). So a missing agent is installed first
    (``sandbox_install_script``) and npx is only the fallback when that fails.
    The host lane keeps npx: the host's memory is not a sandbox's.
    """
    if lane.kind == "sandbox":
        binary = _sandbox_binary(spec, lane) or _install_in_sandbox(spec, lane)
        inner = shlex.join([binary, *spec.args] if binary else ["npx", *spec.npx_args])
        tag = f"export {_RUN_MARKER}={shlex.quote(marker)} && " if marker else ""
        argv = list(
            lane.backend.exec_argv(
                f"cd {shlex.quote(str(workdir))} && {tag}exec {inner}", interactive=True
            )
        )
        # `-e NAME` (no value) makes the docker CLI copy NAME from its own
        # environment into the exec: the key never appears on a command line.
        for name in env_names:
            argv[2:2] = ["-e", name]
        return argv
    env_path = _host_env().get("PATH")
    found = shutil.which(spec.binary, path=env_path)
    if found:
        return [found, *spec.args]
    npx = shutil.which("npx", path=env_path)
    if not npx:
        raise FileNotFoundError(
            f"{spec.name} is not installed and npx is not available to fetch it. "
            f"Install Node.js, then npm install -g {spec.npm_package}@{spec.version}."
        )
    return [npx, *spec.npx_args]


def _child_env(lane: Lane, keys: dict[str, str]) -> dict[str, str]:
    if lane.kind == "sandbox":
        env = {k: os.environ[k] for k in _DOCKER_CLI_ENV if os.environ.get(k)}
        env.update(keys)
        return env
    env = _host_env()
    env.update(keys)
    return env


def _reap_sandbox_run(lane: Lane, marker: str) -> None:
    """Stop every process one sandbox run left behind.

    ``docker exec`` forwards no signal: when the exec's client on the host goes
    away, the process it started keeps running in the persistent sandbox, and
    an idle coding agent with its language servers holds hundreds of megabytes.
    Every process of the run (the agent, the shells and servers it started)
    inherits ``_RUN_MARKER``, so this finds them by their environment, asks
    them to stop, and kills whatever is still there a second later.
    """
    needle = shlex.quote(f"{_RUN_MARKER}={marker}")
    find = (
        "for p in /proc/[0-9]*; do "
        f"tr '\\000' '\\n' < \"$p/environ\" 2>/dev/null | grep -qx {needle} "
        '&& echo "${p#/proc/}"; done'
    )
    script = (
        f'pids=$({find}); [ -n "$pids" ] || exit 0; kill -TERM $pids 2>/dev/null; sleep 1; '
        f'pids=$({find}); [ -n "$pids" ] && kill -KILL $pids 2>/dev/null; exit 0'
    )
    try:
        lane.backend.run(script, timeout=30)
    except Exception:  # never fail a finished run over the clean-up
        logger.warning("coding agent: could not stop the run's processes", exc_info=True)


def _git_changes(lane: Lane, workdir: Path) -> str:
    """``git status --short`` and ``git diff --stat`` for a git folder, else ``""``."""
    script = (
        "git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 3; "
        "git status --short; echo ---; git diff --stat"
    )
    try:
        if lane.kind == "sandbox":
            res = lane.backend.run(f"cd {shlex.quote(str(workdir))} && {script}", timeout=30)
            out, rc = str(res.stdout), int(res.returncode)
        else:
            proc = subprocess.run(
                ["sh", "-c", script],
                cwd=str(workdir),
                capture_output=True,
                text=True,
                timeout=30,
                env=_host_env(),
            )
            out, rc = proc.stdout, proc.returncode
    except Exception:
        return ""
    if rc != 0:
        return ""
    # Split on the separator line and strip only line breaks: the first column
    # of `git status --short` carries meaning (" M" is a change not yet staged,
    # "M " a staged one) and every `git diff --stat` line is indented, so a
    # plain strip() turned the first file's unstaged change into a staged one.
    status, _, stat = ("\n" + out).partition("\n---\n")
    status, stat = status.strip("\r\n"), stat.strip("\r\n")
    if not status:
        return "No uncommitted changes in the folder."
    return (status + ("\n" + stat if stat else ""))[:3000]


async def run_coding_agent(
    spec: CodingAgentSpec,
    *,
    lane: Lane,
    workdir: Path,
    task: str,
    model: str,
    mode: str,
    keys: dict[str, str],
    timeout_s: float,
    resume_session_id: str = "",
    argv: list[str] | None = None,
) -> RunOutcome:
    """Run one ACP session to its end and return what happened.

    ``argv`` overrides the launch command (tests run a local fake agent).
    """
    from acp import spawn_agent_process
    from acp.schema import (
        ClientCapabilities,
        FileSystemCapabilities,
        Implementation,
        TextContentBlock,
    )

    recorder = RunRecorder(workdir)
    started = time.monotonic()
    session_id = resume_session_id
    stop_reason = ""
    error = ""
    stderr_tail = ""
    env = _child_env(lane, keys)
    marker = uuid.uuid4().hex if lane.kind == "sandbox" and not argv else ""
    with tempfile.TemporaryFile(mode="w+b") as errlog:
        try:
            command: list[str] = (
                argv
                if argv
                else await asyncio.to_thread(
                    _launch_argv, spec, lane, workdir, sorted(keys), marker
                )
            )
            async with spawn_agent_process(
                cast(Any, recorder),
                command[0],
                *command[1:],
                env=env,
                cwd=str(workdir) if lane.kind == "host" else None,
                transport_kwargs={"stderr": errlog.fileno(), "limit": STREAM_LIMIT},
            ) as (conn, _process):

                async def _start() -> str:
                    await conn.initialize(
                        protocol_version=1,
                        client_capabilities=ClientCapabilities(
                            fs=FileSystemCapabilities(read_text_file=False, write_text_file=False),
                            terminal=False,
                        ),
                        client_info=Implementation(name="olano", version=_olano_version()),
                    )
                    if resume_session_id:
                        await conn.load_session(
                            cwd=str(workdir), session_id=resume_session_id, mcp_servers=[]
                        )
                        recorder.reset()
                        return resume_session_id
                    session = await conn.new_session(cwd=str(workdir), mcp_servers=[])
                    return str(session.session_id)

                session_id = await asyncio.wait_for(_start(), timeout=STARTUP_TIMEOUT_S)
                if model and spec.model_option:
                    await asyncio.wait_for(
                        conn.set_config_option(
                            config_id=spec.model_option, session_id=session_id, value=model
                        ),
                        timeout=30,
                    )
                agent_mode = spec.modes.get(mode)
                if agent_mode and spec.mode_option:
                    await asyncio.wait_for(
                        conn.set_config_option(
                            config_id=spec.mode_option, session_id=session_id, value=agent_mode
                        ),
                        timeout=30,
                    )
                try:
                    response = await asyncio.wait_for(
                        conn.prompt(session_id=session_id, prompt=[TextContentBlock(text=task)]),
                        timeout=timeout_s,
                    )
                    stop_reason = str(response.stop_reason)
                except TimeoutError:
                    stop_reason = "timeout"
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(conn.cancel(session_id=session_id), timeout=5)
        except TimeoutError:
            error = "The coding agent did not start in time."
        except FileNotFoundError as exc:
            error = str(exc)
        except Exception as exc:  # protocol or process failure
            error = f"{type(exc).__name__}: {exc}"[:600]
        finally:
            if marker:
                await asyncio.to_thread(_reap_sandbox_run, lane, marker)
        if error or stop_reason in ("", "refusal"):
            errlog.seek(0)
            stderr_tail = errlog.read()[-2000:].decode("utf-8", errors="replace").strip()
    changes = await asyncio.to_thread(_git_changes, lane, workdir) if not error else ""
    return RunOutcome(
        stop_reason=stop_reason or ("error" if error else "unknown"),
        session_id=session_id,
        elapsed_s=time.monotonic() - started,
        recorder=recorder,
        model=model,
        mode=mode,
        lane=lane.kind,
        changes=changes,
        error=error,
        stderr_tail=stderr_tail,
    )


def _olano_version() -> str:
    try:
        from importlib.metadata import version

        return version("olano")
    except Exception:
        return "dev"


def save_transcript(
    root: Path, agent: str, spec: CodingAgentSpec, task: str, workdir: Path, outcome: RunOutcome
) -> str:
    """Write the run's full record under the workspace state folder; return its path."""
    from olano.config.workspace import WORKSPACE_STATE_DIRNAME
    from olano.tools._sandbox_exec import handoff_to_sandbox, missing_parents

    now = datetime.now(UTC)
    folder = root / WORKSPACE_STATE_DIRNAME / "coding-agents" / now.strftime("%Y-%m-%d")
    path = folder / f"{now.strftime('%H%M%S')}-{spec.id}.json"
    # Two runs finishing in the same second (parallel tool calls) get two
    # records: each one is what a later resume_session_id names.
    n = 2
    while path.exists():
        path = folder / f"{now.strftime('%H%M%S')}-{spec.id}-{n}.json"
        n += 1
    created = missing_parents(path)
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "agent": spec.id,
        "agent_version": spec.version,
        "model": outcome.model,
        "mode": outcome.mode,
        "lane": outcome.lane,
        "task": task,
        "workdir": str(workdir),
        "finished_at": now.isoformat(),
        "elapsed_s": round(outcome.elapsed_s, 1),
        "stop_reason": outcome.stop_reason,
        "session_id": outcome.session_id,
        "error": outcome.error,
        "refused_permission_requests": outcome.recorder.refused,
        "usage": outcome.recorder.usage,
        "plan": outcome.recorder.plan,
        "reply": outcome.recorder.reply,
        "steps": outcome.recorder.step_lines(),
        "changes": outcome.changes,
        "events": outcome.recorder.events,
        "events_dropped": outcome.recorder.dropped_events,
    }
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    with contextlib.suppress(Exception):
        handoff_to_sandbox(path, created=created, agent=agent)
    return str(path)


#: A run's place under ``.olano/coding-agents/``: ``2026-12-10/101224-opencode``,
#: with ``-2``, ``-3`` for runs that finished in the same second.
_SESSION_HANDLE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}/\d{6}-[a-z][a-z0-9_]*(?:-\d+)?\Z")


def session_handle(transcript: str) -> str:
    """The reference an agent passes back to continue a run's session, or ``""``.

    It is the run record's place under ``.olano/coding-agents/``, for example
    ``2026-12-10/101224-opencode``, never the coding agent's own session id.
    That id (``ses_`` and 26 random characters for OpenCode) is a long random
    token, and Olano's credential scrubber hides every such token in a tool
    result before the model reads it, so an agent shown the id could only ever
    pass back ``[REDACTED:high_entropy]``, and every resume failed. The
    reference has no run of 24 word characters, so the scrubber never touches
    it, and the record it names holds the id.
    """
    if not transcript:
        return ""
    path = Path(transcript)
    if path.suffix != ".json" or path.parent.parent.name != "coding-agents":
        return ""
    handle = f"{path.parent.name}/{path.stem}"
    return handle if _SESSION_HANDLE_RE.match(handle) else ""


def resolve_resume_session(
    root: Path, spec: CodingAgentSpec, value: str, workdir: Path
) -> tuple[str, str]:
    """The coding agent's session id for ``value``, or ``("", reason)``.

    ``value`` is the Session line of an earlier result (see
    :func:`session_handle`), looked up in the workspace's run records. Any
    other value is passed through as the coding agent's own session id, so a
    person who has one can still use it.
    """
    from olano.config.workspace import WORKSPACE_STATE_DIRNAME

    value = (value or "").strip()
    if not value:
        return "", ""
    if "[REDACTED" in value:
        return "", (
            "[refused] That session id was hidden as a secret before it reached you, so it "
            "cannot be continued. Pass the Session line of the earlier result exactly as it "
            "appears (it looks like 2026-12-10/101224-opencode), or start a new session."
        )
    if not _SESSION_HANDLE_RE.match(value):
        return value, ""
    record_path = root / WORKSPACE_STATE_DIRNAME / "coding-agents" / f"{value}.json"
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", (
            f"[refused] No earlier coding run is recorded as {value} in this workspace. "
            "Pass the Session line of a previous result, or start a new session."
        )
    if record.get("agent") != spec.id:
        return "", f"[refused] {value} was a {record.get('agent')} run, not {spec.name}."
    session = str(record.get("session_id") or "").strip()
    if not session or "[REDACTED" in session:
        return "", (
            f"[refused] The run recorded as {value} has no {spec.name} session to continue; "
            "start a new session."
        )
    recorded_dir = str(record.get("workdir") or "")
    if recorded_dir and recorded_dir != str(workdir):
        shown = recorded_dir
        with contextlib.suppress(ValueError):
            shown = str(Path(recorded_dir).relative_to(root))
        return "", (
            f"[refused] The session {value} worked in {shown}; pass that folder as workdir to "
            "continue it, or start a new session for this folder."
        )
    return session, ""


def format_outcome(spec: CodingAgentSpec, outcome: RunOutcome) -> str:
    """The tool result the Olano agent reads."""
    rec = outcome.recorder
    if outcome.error:
        lines = [f"[tool-error] {spec.name} did not finish: {outcome.error}"]
        if outcome.stderr_tail:
            lines += ["", "Its last output:", outcome.stderr_tail]
        return "\n".join(lines)
    head = (
        f"{spec.name} finished ({outcome.stop_reason}) in {outcome.elapsed_s:.0f}s"
        f" · model {outcome.model or 'its default'} · mode {outcome.mode}"
        f" · ran in the {'sandbox' if outcome.lane == 'sandbox' else 'host shell'}"
    )
    session = session_handle(outcome.transcript) or outcome.session_id
    lines = [head, f"Session: {session} (pass it as resume_session_id to continue)"]
    if outcome.stop_reason == "timeout":
        lines.append("It was stopped at the time limit; its work so far is kept in the folder.")
    reply = rec.reply
    if len(reply) > MAX_REPLY_CHARS:
        reply = reply[:MAX_REPLY_CHARS] + "\n[... reply truncated; the transcript has all of it]"
    lines += ["", "Its reply:", reply or "(no reply text)"]
    steps = rec.step_lines()
    if steps:
        shown = steps[:MAX_STEPS_LISTED]
        lines += ["", f"What it did ({len(steps)} steps):", *[f"- {s}" for s in shown]]
        if len(steps) > len(shown):
            lines.append(f"- ... and {len(steps) - len(shown)} more")
    if outcome.changes:
        lines += ["", "Changes in the folder (git):", outcome.changes]
    if rec.refused:
        lines += [
            "",
            "It asked for permission and Olano refused (Olano never approves on the owner's behalf):",
            *[f"- {t}" for t in rec.refused],
        ]
    if rec.usage:
        lines += ["", f"Usage: {json.dumps(rec.usage, ensure_ascii=False)[:300]}"]
    if outcome.transcript:
        lines += ["", f"Full transcript: {outcome.transcript}"]
    return "\n".join(lines)


# ── tools ────────────────────────────────────────────────────────────────────


@tool_metadata(capability="read_only", risk="low", requires_hitl=False)
@tool
def coding_agent_list() -> str:
    """List the coding agents this agent can hand work to, and what each needs.

    Shows where they would run (this agent's sandbox or the host shell), whether
    each is already installed there (otherwise the first run installs it), the
    model it would use by default and which provider key that needs. Never
    shows key values.
    """
    agent = _agent_name()
    lane, reason = resolve_lane(agent)
    lines = []
    memory: int | None = None
    network: str | None = None
    if lane is None:
        lines.append(reason)
    else:
        where = (
            "this agent's sandbox" if lane.kind == "sandbox" else "the host shell (open posture)"
        )
        lines.append(f"Coding agents run in {where}.")
        memory = sandbox_memory_bytes(lane)
        if memory is not None:
            lines.append(f"Sandbox memory: {_size(memory)}.")
        network = sandbox_network(lane)
        if network == "none":
            lines.append("Sandbox network: none.")
    for spec in CODING_AGENTS.values():
        lines.append("")
        lines.append(f"{spec.id}: {spec.name} {spec.version} ({spec.homepage})")
        for short in (memory_shortfall(spec, memory), network_shortfall(spec, network)):
            if short:
                lines.append("  cannot run here: " + short.removeprefix("[refused] "))
        if lane is not None:
            installed = False
            try:
                if lane.kind == "sandbox":
                    installed = bool(_sandbox_binary(spec, lane))
                else:
                    installed = bool(shutil.which(spec.binary, path=_host_env().get("PATH")))
            except Exception:
                installed = False
            release = f"{spec.npm_package}@{spec.version}"
            if installed:
                lines.append("  installed")
            elif lane.kind == "sandbox":
                lines.append(
                    f"  not installed yet: the first run installs it in the sandbox ({release} "
                    "from npm) and later runs reuse it"
                )
            else:
                lines.append(f"  not installed: fetched with npx ({release}) on first use")
        model = default_model(spec, agent)
        if model:
            _keys, missing = provider_env(spec, model)
            lines.append(f"  default model: {model} (your own model)")
            lines.append("  key: available" if not missing else f"  key: {missing}")
        else:
            lines.append(
                "  default model: none. Your model has no direct equivalent, so pass model "
                "as provider/model (for example openai/gpt-6-luna) with that provider's key set."
            )
        lines.append(f"  model providers: {', '.join(sorted(spec.providers))}")
        lines.append("  modes: build (edits files, runs commands in the folder), plan (read-only)")
    return "\n".join(lines)


@tool_metadata(capability="mutating", risk="high", requires_hitl=True)
@tool
async def coding_agent_run(
    task: Annotated[
        str,
        "The coding task in plain words. Say how to check the work, e.g. 'then run the tests'.",
    ],
    workdir: Annotated[
        str,
        "Project folder inside your workspace to work in, e.g. 'projects/shop' (absolute or relative).",
    ],
    agent: Annotated[str, "Which coding agent. 'opencode' is the one available now."] = "opencode",
    model: Annotated[
        str,
        "Model as provider/model, e.g. 'openai/gpt-6-luna'. Empty = your own model when its provider is supported.",
    ] = "",
    mode: Annotated[
        str, "'build' lets it edit files and run commands in the folder; 'plan' is read-only."
    ] = "build",
    timeout_minutes: Annotated[int, "Stop the run after this many minutes (1 to 60)."] = 20,
    resume_session_id: Annotated[
        str, "Continue an earlier session (the Session line of a previous result)."
    ] = "",
) -> str:
    """Hand a coding task to a coding agent (OpenCode) working on a folder in your workspace.

    It runs in your sandbox, does the task with its own tools (read, edit, run
    commands, run tests), and returns its reply, the steps it took, the files it
    changed (when the folder is a git repository) and a transcript path. Any
    permission it asks for is refused and listed: tell the owner, never decide
    for them. Use mode='plan' for questions and reviews that must not change
    files. Continue a conversation with resume_session_id.
    """
    spec = CODING_AGENTS.get((agent or "opencode").strip().lower())
    if spec is None:
        return f"[refused] Unknown coding agent {agent!r}. Available: {', '.join(CODING_AGENTS)}."
    if mode not in ("build", "plan"):
        return "[refused] mode must be 'build' or 'plan'."
    task = (task or "").strip()
    if not task:
        return "[refused] Give the coding agent a task."
    if len(task) > MAX_TASK_CHARS:
        return f"[refused] The task is longer than {MAX_TASK_CHARS} characters; shorten it."
    name = _agent_name()
    lane, reason = resolve_lane(name)
    if lane is None:
        return reason
    reason = network_shortfall(
        spec, await asyncio.to_thread(sandbox_network, lane)
    ) or memory_shortfall(spec, await asyncio.to_thread(sandbox_memory_bytes, lane))
    if reason:
        return reason
    root = _workspace_root(name)
    folder, reason = resolve_workdir(root, workdir)
    if folder is None:
        return reason
    resume, reason = resolve_resume_session(root, spec, resume_session_id, folder)
    if reason:
        return reason
    chosen = (model or "").strip() or default_model(spec, name)
    if not chosen:
        return (
            "[refused] Pass model as provider/model (for example openai/gpt-6-luna). This "
            f"agent's own model has no direct {spec.name} equivalent."
        )
    keys, reason = provider_env(spec, chosen)
    if reason:
        return reason
    minutes = max(1, min(int(timeout_minutes or 20), 60))
    outcome = await run_coding_agent(
        spec,
        lane=lane,
        workdir=folder,
        task=task,
        model=chosen,
        mode=mode,
        keys=keys,
        timeout_s=minutes * 60.0,
        resume_session_id=resume,
    )
    try:
        outcome.transcript = await asyncio.to_thread(
            save_transcript, root, name, spec, task, folder, outcome
        )
    except Exception:
        logger.warning("coding_agent_run: could not save the transcript", exc_info=True)
    return format_outcome(spec, outcome)


get_tools, get_tool = make_toolkit_api(globals())
