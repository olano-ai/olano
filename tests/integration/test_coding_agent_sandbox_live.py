"""Live: a coding agent over ACP runs inside the agent's own sandbox.

Companion to ``test_sandbox_live.py`` (same prerequisites, same skip wording
so the sandbox-live workflow treats a missing Docker/image as a failure).
``tests/test_coding_agent_tools.py`` proves the protocol half against a local
process; this module proves the container-boundary half, which the unit suite
cannot see because it never crosses ``docker exec``:

* the run starts with ``docker exec -i`` in the sandbox, in the project folder
  at its host path (one path namespace), and speaks ACP over the exec's stdio;
* its edits land in the workspace owned by the sandbox user, and the git
  summary is read inside the container;
* the provider key reaches the agent by name (``-e NAME``);
* nothing of the run keeps running in the persistent sandbox afterwards, not
  even after a time-limit stop: ``docker exec`` forwards no signal, so this is
  the reaper's job (``_reap_sandbox_run``).

The agent is ``tests/fixtures/fake_acp_agent.py`` (needs ``python3`` in the
image, which the sandbox image has), started through the real
``_launch_argv`` sandbox branch rather than an argv override.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import olano.core.builder as builder
from olano.backends.lionclaw_docker import _TOOL_LAYER_DIR, OlanoDockerBackend
from olano.config.backend_config import OlanoDockerBackendConfig
from olano.tools import coding_agent_tools as cat

SANDBOX_IMAGE = os.environ.get("LIONCLAW_SANDBOX_IMAGE", "olano-sandbox:latest")
AGENT = "pytest-coding-agent"
FAKE_AGENT = Path(__file__).resolve().parents[1] / "fixtures" / "fake_acp_agent.py"
KEY = "sk-test-key"  # the value tests/fixtures/fake_acp_agent.py checks for


def _docker_ready() -> tuple[bool, str]:
    if shutil.which("docker") is None:
        return False, "docker CLI not on PATH"
    try:
        if subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode != 0:
            return False, "no Docker daemon"
        probe = subprocess.run(
            ["docker", "image", "inspect", SANDBOX_IMAGE], capture_output=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"docker unavailable: {exc}"
    if probe.returncode != 0:
        return False, f"sandbox image {SANDBOX_IMAGE!r} not present locally"
    return True, ""


_READY, _WHY = _docker_ready()
pytestmark = pytest.mark.skipif(not _READY, reason=f"live sandbox unavailable: {_WHY}")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    """A started sandbox over a workspace holding a small git project and the fake agent."""
    root = tmp_path_factory.mktemp("live-coding")
    ws, tools = root / "workspace", root / "tools"
    proj = ws / "projects" / "shop"
    proj.mkdir(parents=True)
    (proj / "shop.py").write_text("THRESHOLD = 30\n", encoding="utf-8")
    _git(proj, "init", "-q")
    _git(proj, "add", "shop.py")
    _git(proj, "commit", "-q", "-m", "start")

    agent_dir = ws / ".agent-bin"
    agent_dir.mkdir()
    shutil.copy(FAKE_AGENT, agent_dir / "fake_acp_agent.py")
    launcher = agent_dir / "fake-acp"
    launcher.write_text(
        f'#!/bin/sh\nexec python3 {agent_dir / "fake_acp_agent.py"} "$@"\n', encoding="utf-8"
    )
    launcher.chmod(0o755)

    builder._ensure_sandbox_shared_dir(ws, recursive=True)
    builder.ensure_tool_layer_layout(tools)
    backend = OlanoDockerBackend(
        OlanoDockerBackendConfig(persistent=True, network="bridge", image=SANDBOX_IMAGE)
    )
    backend.start(
        agent_name=AGENT,
        workspace_root=ws,
        shared_mounts=[(str(tools), _TOOL_LAYER_DIR, "rw")],
    )
    spec = cat.CodingAgentSpec(
        id="fake",
        name="Fake agent",
        binary=str(launcher),
        args=(),
        npm_package="not-used",
        version="0",
        homepage="",
        model_option="model",
        mode_option="mode",
        modes={"build": "build", "plan": "plan"},
        providers={},
        olano_providers={},
    )
    yield backend, ws, proj, spec
    subprocess.run(
        ["docker", "rm", "-f", backend.container_ref() or ""], capture_output=True, timeout=60
    )


def _running(backend: OlanoDockerBackend, needle: str) -> list[str]:
    """Command lines of processes in the sandbox that mention ``needle``."""
    res = backend.run(
        "for p in /proc/[0-9]*; do tr '\\000' ' ' < \"$p/cmdline\" 2>/dev/null; echo; done",
        timeout=30,
    )
    return [line for line in str(res.stdout).splitlines() if needle in line]


def _run(backend, proj, spec, task: str, answers: Path, timeout_s: float):
    lane = cat.Lane(kind="sandbox", backend=backend)
    keys = {"OPENAI_API_KEY": KEY, "FAKE_ACP_ANSWERS": str(answers)}
    return asyncio.run(
        cat.run_coding_agent(
            spec,
            lane=lane,
            workdir=proj,
            task=task,
            model="openai/test-model",
            mode="build",
            keys=keys,
            timeout_s=timeout_s,
        )
    )


def test_run_happens_in_the_sandbox_and_leaves_nothing_behind(live):
    backend, ws, proj, spec = live
    answers = ws / "answers-edit.jsonl"
    outcome = _run(backend, proj, spec, "edit the threshold", answers, timeout_s=60)

    assert outcome.error == "", outcome.stderr_tail
    assert outcome.stop_reason == "end_turn"
    assert outcome.lane == "sandbox"
    assert outcome.recorder.reply.endswith("and left the other command alone.")

    # The edit landed in the workspace, written by the sandbox user.
    fixed = proj / "fixed.txt"
    assert fixed.read_text(encoding="utf-8") == "fixed\n"
    assert fixed.stat().st_uid == 1000

    # Same path inside and outside: the agent's cwd is the host path, and the
    # key arrived by name.
    rows = [json.loads(line) for line in answers.read_text(encoding="utf-8").splitlines()]
    prompt_row = next(r for r in rows if "prompt" in r)
    assert prompt_row["cwd"] == str(proj)
    assert prompt_row["test_key_arrived"] is True
    config_rows = [r["config"] for r in rows if "config" in r]
    assert {"configId": "model", "sessionId": "fake-session-1", "value": "openai/test-model"} in [
        {k: c[k] for k in ("configId", "sessionId", "value")} for c in config_rows
    ]

    # The permission request was refused, never approved.
    answer = next(r["permission_answer"] for r in rows if "permission_answer" in r)
    assert answer["outcome"]["optionId"] == "reject"
    assert len(outcome.recorder.refused) == 1

    # git ran inside the container, on the same folder.
    assert "?? fixed.txt" in outcome.changes

    assert _running(backend, "fake_acp_agent.py") == []


def test_time_limit_stop_kills_the_run_in_the_sandbox(live):
    """The fake agent sleeps for a minute after a ``sleep`` prompt. Without the
    reaper it would outlive the run inside the persistent sandbox."""
    backend, ws, proj, spec = live
    answers = ws / "answers-sleep.jsonl"
    outcome = _run(backend, proj, spec, "sleep on it", answers, timeout_s=3)

    assert outcome.stop_reason == "timeout"
    assert outcome.error == ""
    assert _running(backend, "fake_acp_agent.py") == []


def test_reaper_only_stops_its_own_run(live):
    """A process carrying another run's marker is left alone."""
    backend, _ws, _proj, _spec = live
    backend.run(
        f"export {cat._RUN_MARKER}=someone-else; nohup sleep 300 >/dev/null 2>&1 &", timeout=30
    )
    try:
        cat._reap_sandbox_run(cat.Lane(kind="sandbox", backend=backend), "this-run-only")
        assert _running(backend, "sleep 300")
    finally:
        cat._reap_sandbox_run(cat.Lane(kind="sandbox", backend=backend), "someone-else")
    assert _running(backend, "sleep 300") == []
