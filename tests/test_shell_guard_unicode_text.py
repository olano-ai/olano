"""A shell command runs exactly as written, on every lane.

`shell_guard.normalize_command` folds Unicode dashes to "-" and NFC-composes the
text so `rm \u2212rf /` cannot slip past a pattern written with an ASCII hyphen. The
host lane used to *execute* that folded spelling as well, so a heredoc that an
agent wrote prose with lost every dash: the U+2014 in `yourself<U+2014>and an
appetite` reached the disk as `yourself-and an appetite`. The sandbox lane was
always handed the text as written. These tests write real files through the
real host lane and compare the bytes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import olano.deployment.enforcement as enf
import olano.security.deepagents_middleware as mw
from olano.backends.lionclaw_docker import OlanoDockerBackend, SandboxRun
from olano.config.agent_config import AgentConfig
from olano.config.backend_config import OlanoDockerBackendConfig
from olano.security.shell_guard import run_local, validate_command

# Every character the guard folds, a decomposed letter (NFC would compose it),
# and the sentence the example builders lost.
PROSE = (
    "yourself\u2014and an appetite\n"
    "hyphen\u2010 nb\u2011hyphen figure\u2012dash en\u2013dash minus\u2212sign\n"
    "cafe\u0301 au lait\n"
)
HEREDOC = f"cat > out.txt <<'EOF'\n{PROSE}EOF"


def test_host_lane_writes_unicode_text_byte_for_byte(tmp_path: Path) -> None:
    result = run_local(HEREDOC, cwd=str(tmp_path))

    assert not result.blocked, result.block_reason
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out.txt").read_bytes() == PROSE.encode("utf-8")


def test_middleware_host_lane_writes_unicode_text_byte_for_byte(
    tmp_workspace: Path, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The route a model's `execute` call takes on an open-posture agent."""
    monkeypatch.setattr(enf, "require_sandboxed_exec", lambda: False)

    message = mw._run_shell_command(
        tool_name="execute",
        args={"command": HEREDOC},
        config=base_config,
        workspace_root=tmp_workspace,
        mounts=[],
        tool_call_id="call-1",
        backend=None,
    )

    assert message.status == "success", message.content
    assert (tmp_workspace / "out.txt").read_bytes() == PROSE.encode("utf-8")


def test_sandbox_lane_is_handed_the_text_as_written(
    tmp_workspace: Path, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It always was: the container gets the command itself, never the folded copy."""
    sandbox = OlanoDockerBackend(OlanoDockerBackendConfig(persistent=True))
    sandbox._container_name = "olano-test-container"  # liveness needs a bound container
    seen: dict[str, str] = {}

    def fake_run(command: str, **_kwargs: object) -> SandboxRun:
        seen["command"] = command
        return SandboxRun("", "", 0)

    monkeypatch.setattr(sandbox, "run", fake_run)

    message = mw._run_shell_command(
        tool_name="execute",
        args={"command": HEREDOC},
        config=base_config,
        workspace_root=tmp_workspace,
        mounts=[],
        tool_call_id="call-1",
        backend=sandbox,
    )

    assert message.status == "success", message.content
    assert seen["command"] == HEREDOC


def test_a_unicode_minus_still_cannot_slip_past_the_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_shell(*args: object, **kwargs: object) -> None:
        raise AssertionError("the guard let the command reach a shell")

    monkeypatch.setattr(subprocess, "run", no_shell)

    result = run_local("rm \u2212rf /")

    assert result.blocked
    assert "Blocked" in result.block_reason


def test_the_text_as_written_is_checked_too() -> None:
    """NFC composes `s` + U+0301 into one letter, so only the spelling as written
    matches here. That spelling is the one that runs, so the guard reads it too."""
    ok, reason = validate_command("mkfs\u0301 /dev/sda")

    assert not ok
    assert "mkfs" in reason
