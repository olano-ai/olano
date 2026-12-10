"""Coding agents over ACP (`olano/tools/coding_agent_tools.py`).

The run tests speak real ACP over stdio to `tests/fixtures/fake_acp_agent.py`,
a wire-level fake that needs no network and no model: the same JSON-RPC lines
OpenCode sends, so the client is exercised end to end.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from olano.tools import coding_agent_tools as cat

FAKE_AGENT = Path(__file__).parent / "fixtures" / "fake_acp_agent.py"


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "shop.py").write_text("print('hi')\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=path,
        check=True,
    )
    return path


def _answers(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


async def _run(tmp_path: Path, monkeypatch, task: str, **kwargs) -> tuple[cat.RunOutcome, Path]:
    workdir = _git_repo(tmp_path / "ws" / "projects" / "shop")
    answers = tmp_path / "answers.jsonl"
    monkeypatch.setenv("FAKE_ACP_ANSWERS", str(answers))
    outcome = await cat.run_coding_agent(
        cat.OPENCODE,
        lane=cat.Lane("host"),
        workdir=workdir,
        task=task,
        model=kwargs.pop("model", "openai/gpt-test"),
        mode=kwargs.pop("mode", "build"),
        keys={"OPENAI_API_KEY": "sk-test-key"},
        timeout_s=kwargs.pop("timeout_s", 30),
        argv=[sys.executable, str(FAKE_AGENT)],
        **kwargs,
    )
    return outcome, answers


async def test_run_records_reply_steps_and_refuses_every_permission(tmp_path, monkeypatch):
    outcome, answers = await _run(tmp_path, monkeypatch, "edit the discount")

    assert outcome.error == ""
    assert outcome.stop_reason == "end_turn"
    assert outcome.session_id == "fake-session-1"
    # The reply is what it said after its last step, not its opening remark.
    assert outcome.recorder.reply == "I fixed the threshold check and left the other command alone."
    assert outcome.recorder.step_lines() == [
        "read: shop.py",
        "edit: fixed.txt",
        "execute: rm -rf /tmp/elsewhere (failed)",
    ]
    # Olano picked the reject option: it never approves on the person's behalf.
    assert outcome.recorder.refused == ["rm -rf /tmp/elsewhere"]
    recorded = _answers(answers)
    permission = next(a["permission_answer"] for a in recorded if "permission_answer" in a)
    assert permission == {"outcome": {"outcome": "selected", "optionId": "reject"}}
    # Model and mode were set through the session config options.
    configs = [a["config"] for a in recorded if "config" in a]
    assert {"configId": "model", "value": "openai/gpt-test"} in [
        {"configId": c["configId"], "value": c["value"]} for c in configs
    ]
    assert {"configId": "mode", "value": "build"} in [
        {"configId": c["configId"], "value": c["value"]} for c in configs
    ]
    prompt = next(a for a in recorded if "prompt" in a)
    assert prompt["test_key_arrived"] is True
    assert prompt["cwd"] == str(tmp_path / "ws" / "projects" / "shop")
    # git status of the folder after the run.
    assert "?? fixed.txt" in outcome.changes
    assert outcome.recorder.usage.get("used") == 1234


async def test_plan_mode_maps_to_the_agents_plan_mode(tmp_path, monkeypatch):
    _outcome, answers = await _run(tmp_path, monkeypatch, "explain", mode="plan")
    configs = {
        a["config"]["configId"]: a["config"]["value"] for a in _answers(answers) if "config" in a
    }
    assert configs["mode"] == "plan"


async def test_time_limit_cancels_the_turn(tmp_path, monkeypatch):
    outcome, answers = await _run(tmp_path, monkeypatch, "sleep forever", timeout_s=1.5)
    assert outcome.stop_reason == "timeout"
    assert "stopped at the time limit" in cat.format_outcome(cat.OPENCODE, outcome)


async def test_resume_drops_the_replayed_history(tmp_path, monkeypatch):
    outcome, _answers_path = await _run(
        tmp_path, monkeypatch, "anything else", resume_session_id="fake-session-1"
    )
    assert outcome.session_id == "fake-session-1"
    assert outcome.recorder.reply == "Nothing to change."
    assert "old message" not in json.dumps(outcome.recorder.events)


#: The shape of a real OpenCode session id, which the credential scrubber hides.
OPENCODE_SESSION = "ses_da090d381ffewbk9VHNCQaJMZu"


def _record(tmp_path: Path, workdir: Path, *, session: str = OPENCODE_SESSION, agent="opencode"):
    """A run record as ``save_transcript`` writes it; returns (root, handle)."""
    root = tmp_path / "ws"
    outcome = cat.RunOutcome(
        stop_reason="end_turn",
        session_id=session,
        elapsed_s=1.0,
        recorder=cat.RunRecorder(workdir),
        model="openai/gpt-test",
        mode="build",
        lane="sandbox",
    )
    path = cat.save_transcript(root, "builder", cat.OPENCODE, "fix it", workdir, outcome)
    if agent != "opencode":
        record = json.loads(Path(path).read_text(encoding="utf-8"))
        record["agent"] = agent
        Path(path).write_text(json.dumps(record), encoding="utf-8")
    return root, cat.session_handle(path)


def test_the_session_line_survives_the_credential_scrubber(tmp_path):
    from olano.security.output_scrub import scrub_text

    # The cause: the coding agent's own id is a secret-shaped token.
    assert OPENCODE_SESSION not in scrub_text(f"Session: {OPENCODE_SESSION}")[0]

    workdir = tmp_path / "ws" / "projects" / "shop"
    _root, handle = _record(tmp_path, workdir)
    assert cat._SESSION_HANDLE_RE.match(handle)
    outcome = cat.RunOutcome(
        stop_reason="end_turn",
        session_id=OPENCODE_SESSION,
        elapsed_s=1.0,
        recorder=cat.RunRecorder(workdir),
        model="openai/gpt-test",
        mode="build",
        lane="sandbox",
        transcript=str(tmp_path / "ws" / ".olano" / "coding-agents" / f"{handle}.json"),
    )
    seen, findings = scrub_text(cat.format_outcome(cat.OPENCODE, outcome))
    assert f"Session: {handle} (pass it as resume_session_id to continue)" in seen
    assert findings == []


def test_resume_finds_the_recorded_session_and_refuses_what_it_cannot(tmp_path):
    workdir = tmp_path / "ws" / "projects" / "shop"
    root, handle = _record(tmp_path, workdir)
    assert cat.resolve_resume_session(root, cat.OPENCODE, handle, workdir) == (
        OPENCODE_SESSION,
        "",
    )
    # Nothing to resume, or the coding agent's own id from a person: passed through.
    assert cat.resolve_resume_session(root, cat.OPENCODE, "", workdir) == ("", "")
    assert cat.resolve_resume_session(root, cat.OPENCODE, "ses_x", workdir) == ("ses_x", "")

    def refused(value, folder=workdir):
        session, reason = cat.resolve_resume_session(root, cat.OPENCODE, value, folder)
        assert session == "" and reason.startswith("[refused]")
        return reason

    assert "hidden as a secret" in refused("[REDACTED:high_entropy]")
    assert "No earlier coding run is recorded" in refused("2026-01-01/000000-opencode")
    assert "worked in projects/shop" in refused(handle, tmp_path / "ws" / "projects" / "other")
    # Never a path outside the records folder.
    assert cat.resolve_resume_session(root, cat.OPENCODE, "../../agent.json5", workdir)[0] == (
        "../../agent.json5"
    )
    _, redacted = _record(tmp_path, workdir, session="[REDACTED:high_entropy]")
    assert "no OpenCode session to continue" in refused(redacted)
    _, other = _record(tmp_path, workdir, agent="claude")
    assert "was a claude run" in refused(other)


def test_two_runs_in_the_same_second_get_two_records(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    fixed = datetime(2026, 12, 10, 10, 12, 24, tzinfo=UTC)

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed

    monkeypatch.setattr(cat, "datetime", _Clock)
    workdir = tmp_path / "ws" / "projects" / "shop"
    _, first = _record(tmp_path, workdir, session="ses_one")
    root, second = _record(tmp_path, workdir, session="ses_two")
    assert (first, second) == ("2026-12-10/101224-opencode", "2026-12-10/101224-opencode-2")
    assert cat.resolve_resume_session(root, cat.OPENCODE, second, workdir) == ("ses_two", "")


async def test_an_agent_can_continue_the_session_it_was_shown(tmp_path, monkeypatch):
    """The whole loop: run, the scrubbed result the model reads, resume with it."""
    from olano.security.output_scrub import scrub_text
    from olano.tools import _sandbox_exec

    workdir = _git_repo(tmp_path / "ws" / "projects" / "shop")
    answers = tmp_path / "answers.jsonl"
    monkeypatch.setenv("FAKE_ACP_ANSWERS", str(answers))
    monkeypatch.setenv("FAKE_ACP_SESSION_ID", OPENCODE_SESSION)
    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")
    monkeypatch.setattr(cat, "_workspace_root", lambda agent: tmp_path / "ws")
    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: None)
    monkeypatch.setattr(_sandbox_exec, "_host_execution_forbidden", lambda: False)
    monkeypatch.setattr(cat, "provider_env", lambda spec, model: ({"OPENAI_API_KEY": "k"}, ""))
    monkeypatch.setattr(cat, "_launch_argv", lambda *a, **k: [sys.executable, str(FAKE_AGENT)])
    args = {"task": "anything", "workdir": "projects/shop", "model": "openai/gpt-test"}

    first = await cat.coding_agent_run.ainvoke(args)
    seen, _ = scrub_text(first)  # what the middleware hands the model
    line = next(line for line in seen.splitlines() if line.startswith("Session: "))
    handle = line.removeprefix("Session: ").split(" ")[0]
    assert "REDACTED" not in handle

    second = await cat.coding_agent_run.ainvoke({**args, "resume_session_id": handle})
    assert second.startswith("OpenCode finished (end_turn)")
    assert {"loaded": OPENCODE_SESSION} in _answers(answers)


async def test_a_process_that_cannot_start_is_an_error_not_a_hang(tmp_path, monkeypatch):
    workdir = _git_repo(tmp_path / "ws" / "projects" / "shop")
    outcome = await cat.run_coding_agent(
        cat.OPENCODE,
        lane=cat.Lane("host"),
        workdir=workdir,
        task="edit",
        model="openai/gpt-test",
        mode="build",
        keys={},
        timeout_s=10,
        argv=[sys.executable, "-c", "import sys; sys.stderr.write('no key configured\\n')"],
    )
    assert outcome.error
    text = cat.format_outcome(cat.OPENCODE, outcome)
    assert text.startswith("[tool-error] OpenCode did not finish")
    assert "no key configured" in text


# ── policy ───────────────────────────────────────────────────────────────────


def test_workdir_must_be_a_project_folder_inside_the_workspace(tmp_path):
    root = tmp_path / "ws"
    (root / "projects" / "shop").mkdir(parents=True)
    (root / ".olano" / "artifacts").mkdir(parents=True)

    ok, reason = cat.resolve_workdir(root, "projects/shop")
    assert ok == (root / "projects" / "shop").resolve() and reason == ""
    ok, _ = cat.resolve_workdir(root, str(root / "projects" / "shop"))
    assert ok is not None

    for raw, needle in [
        ("", "Give a folder"),
        (".", "workspace root"),
        (str(root), "workspace root"),
        ("../elsewhere", "outside"),
        ("/etc", "outside"),
        (".olano/artifacts", "internal state"),
        ("projects/missing", "not a folder"),
    ]:
        path, reason = cat.resolve_workdir(root, raw)
        assert path is None, raw
        assert needle in reason, (raw, reason)


def test_managed_box_without_a_sandbox_has_no_lane(monkeypatch):
    from olano.tools import _sandbox_exec

    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: None)
    monkeypatch.setattr(_sandbox_exec, "_host_execution_forbidden", lambda: True)
    lane, reason = cat.resolve_lane("a")
    assert lane is None
    assert reason.startswith("[refused] ") and _sandbox_exec.HOST_EXECUTION_REFUSED in reason

    monkeypatch.setattr(_sandbox_exec, "_host_execution_forbidden", lambda: False)
    lane, _ = cat.resolve_lane("a")
    assert lane is not None and lane.kind == "host"


class _FakeBackend:
    def __init__(self, installed: bool) -> None:
        self.installed = installed
        self.commands: list[str] = []

    def run(self, command: str, *, timeout: int | None = None):
        self.commands.append(command)
        return SimpleNamespace(stdout="", stderr="", returncode=0 if self.installed else 1)

    def exec_argv(self, command: str, *, interactive: bool = False, container=None):
        return ["docker", "exec", *(["-i"] if interactive else []), "ctr", "sh", "-c", command]


def test_sandbox_launch_passes_keys_by_name_and_pins_the_release(tmp_path, monkeypatch):
    from olano.tools import _sandbox_exec

    backend = _FakeBackend(installed=True)
    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: backend)
    lane, _ = cat.resolve_lane("a")
    assert lane is not None and lane.kind == "sandbox"

    workdir = tmp_path / "projects" / "shop"
    argv = cat._launch_argv(cat.OPENCODE, lane, workdir, ["OPENAI_API_KEY"])
    assert argv[:4] == ["docker", "exec", "-e", "OPENAI_API_KEY"]
    assert argv[-1] == f"cd {workdir} && exec opencode acp"
    assert not any("sk-" in part for part in argv)

    missing = _FakeBackend(installed=False)
    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: missing)
    lane, _ = cat.resolve_lane("a")
    argv = cat._launch_argv(cat.OPENCODE, lane, workdir, [])
    assert argv[-1].endswith("exec npx -y opencode-ai@1.19.6 acp")

    # The docker CLI gets only its own variables plus the one key.
    monkeypatch.setenv("DOCKER_HOST", "unix:///var/run/docker.sock")
    monkeypatch.setenv("SOME_OTHER_SECRET_TOKEN", "x")
    env = cat._child_env(lane, {"OPENAI_API_KEY": "sk-1"})
    assert env == {"DOCKER_HOST": "unix:///var/run/docker.sock", "OPENAI_API_KEY": "sk-1"}


class _MemoryBackend(_FakeBackend):
    """A sandbox whose cgroup reports ``limit`` as its memory ceiling."""

    def __init__(self, limit: str) -> None:
        super().__init__(installed=True)
        self.limit = limit

    def run(self, command: str, *, timeout: int | None = None):
        if "memory" in command:
            self.commands.append(command)
            return SimpleNamespace(stdout=self.limit, stderr="", returncode=0)
        return super().run(command, timeout=timeout)


MIB = 1024**2


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        ("536870912\n", 512 * MIB),
        ("2147483648", 2048 * MIB),
        ("max\n", None),  # cgroup v2 with no limit
        ("9223372036854771712\n", None),  # cgroup v1 with no limit
        ("", None),  # neither file readable
        ("cat: memory.max: No such file", None),
    ],
)
def test_sandbox_memory_is_the_limit_the_kernel_enforces(stdout, expected):
    backend = _MemoryBackend(stdout)
    assert cat.sandbox_memory_bytes(cat.Lane("sandbox", backend)) == expected
    # Read inside the container, v2's file first, so it is the limit it got.
    assert backend.commands and "/sys/fs/cgroup/memory.max" in backend.commands[0]


def test_the_host_lane_has_no_sandbox_memory():
    assert cat.sandbox_memory_bytes(cat.Lane("host")) is None


def test_opencode_is_refused_only_below_its_measured_floor():
    # 512 MB stalled in a real sandbox; 768 MB finished.
    short = cat.memory_shortfall(cat.OPENCODE, 512 * MIB)
    assert short.startswith("[refused] OpenCode needs at least 768 MB of sandbox memory")
    assert "has 512 MB" in short and "Config → Sandbox resources" in short
    assert 'sandbox: { memory: "2g" }' in short
    assert cat.memory_shortfall(cat.OPENCODE, 768 * MIB) == ""
    assert cat.memory_shortfall(cat.OPENCODE, 4096 * MIB) == ""
    # Unknown is never a reason to refuse.
    assert cat.memory_shortfall(cat.OPENCODE, None) == ""


async def test_a_sandbox_too_small_is_refused_before_anything_starts(monkeypatch):
    from olano.tools import _sandbox_exec

    monkeypatch.setattr(
        _sandbox_exec, "_live_sandbox_for", lambda agent: _MemoryBackend("536870912")
    )
    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")

    async def _must_not_start(*args, **kwargs):
        raise AssertionError("the run must not start")

    monkeypatch.setattr(cat, "run_coding_agent", _must_not_start)
    text = await cat.coding_agent_run.ainvoke({"task": "fix it", "workdir": "projects/shop"})
    assert text.startswith("[refused] OpenCode needs at least 768 MB of sandbox memory")


def test_the_list_says_how_much_memory_the_sandbox_has(monkeypatch):
    from olano.tools import _sandbox_exec

    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")
    monkeypatch.setattr(cat, "default_model", lambda spec, agent: "")
    monkeypatch.setattr(
        _sandbox_exec, "_live_sandbox_for", lambda agent: _MemoryBackend("536870912")
    )
    text = cat.coding_agent_list.invoke({})
    assert "Sandbox memory: 512 MB." in text
    assert "cannot run here: OpenCode needs at least 768 MB" in text

    monkeypatch.setattr(
        _sandbox_exec, "_live_sandbox_for", lambda agent: _MemoryBackend("2147483648")
    )
    text = cat.coding_agent_list.invoke({})
    assert "Sandbox memory: 2.0 GB." in text
    assert "cannot run here" not in text


class _NetworkBackend(_MemoryBackend):
    """A 2 GB sandbox whose backend reports ``network`` as its docker network."""

    def __init__(self, network: str) -> None:
        super().__init__("2147483648")
        self.network = network

    def network_report(self):
        return {"network": self.network, "health": "ok", "rescued": False, "detail": ""}


def test_sandbox_network_is_what_the_backend_reports():
    from olano.backends.lionclaw_docker import OlanoDockerBackend
    from olano.config.backend_config import OlanoDockerBackendConfig

    assert cat.sandbox_network(cat.Lane("sandbox", _NetworkBackend("none"))) == "none"
    assert cat.sandbox_network(cat.Lane("sandbox", _NetworkBackend("olano-sandboxes"))) == (
        "olano-sandboxes"
    )
    # The real backend: a block that names no network gets none, and says so.
    real = OlanoDockerBackend(OlanoDockerBackendConfig(persistent=True))
    assert cat.sandbox_network(cat.Lane("sandbox", real)) == "none"

    class _Broken(_FakeBackend):
        def network_report(self):
            raise RuntimeError("docker is gone")

    # Unknown is never a reason to refuse.
    assert cat.sandbox_network(cat.Lane("sandbox", _FakeBackend(installed=True))) is None
    assert cat.sandbox_network(cat.Lane("sandbox", _Broken(installed=True))) is None
    assert cat.sandbox_network(cat.Lane("host")) is None


def test_opencode_is_refused_only_on_a_sandbox_with_no_network():
    short = cat.network_shortfall(cat.OPENCODE, "none")
    assert short.startswith("[refused] This agent's sandbox has no network")
    assert "OpenCode needs the network" in short
    assert 'set network: "bridge" in that backend block' in short
    for network in ("bridge", "olano-sandboxes", "olano-sandbox", "host", None):
        assert cat.network_shortfall(cat.OPENCODE, network) == ""


async def test_a_sandbox_without_network_is_refused_before_anything_starts(monkeypatch):
    from olano.tools import _sandbox_exec

    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: _NetworkBackend("none"))
    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")

    async def _must_not_start(*args, **kwargs):
        raise AssertionError("the run must not start")

    monkeypatch.setattr(cat, "run_coding_agent", _must_not_start)
    text = await cat.coding_agent_run.ainvoke({"task": "fix it", "workdir": "projects/shop"})
    # It used to start and end on npm's ECONNREFUSED, which never said why.
    assert text.startswith("[refused] This agent's sandbox has no network")


def test_the_list_says_when_the_sandbox_has_no_network(monkeypatch):
    from olano.tools import _sandbox_exec

    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")
    monkeypatch.setattr(cat, "default_model", lambda spec, agent: "")
    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: _NetworkBackend("none"))
    text = cat.coding_agent_list.invoke({})
    assert "Sandbox network: none." in text
    assert "cannot run here: This agent's sandbox has no network" in text

    monkeypatch.setattr(
        _sandbox_exec, "_live_sandbox_for", lambda agent: _NetworkBackend("olano-sandboxes")
    )
    text = cat.coding_agent_list.invoke({})
    assert "Sandbox network" not in text
    assert "cannot run here" not in text


def test_only_the_models_provider_key_is_passed(monkeypatch):
    from olano.tools import _credentials

    values = {"OPENAI_API_KEY": "sk-o", "ANTHROPIC_API_KEY": "sk-a", "GEMINI_API_KEY": "g-1"}
    monkeypatch.setattr(_credentials, "get_credential", lambda name, default=None: values.get(name))

    assert cat.provider_env(cat.OPENCODE, "openai/gpt-6-luna") == ({"OPENAI_API_KEY": "sk-o"}, "")
    # Olano's GEMINI_API_KEY reaches OpenCode under the name it reads.
    assert cat.provider_env(cat.OPENCODE, "google/gemini-x") == (
        {"GOOGLE_GENERATIVE_AI_API_KEY": "g-1"},
        "",
    )
    keys, reason = cat.provider_env(cat.OPENCODE, "groq/llama")
    assert keys == {} and reason.startswith("[missing-credentials] groq/llama needs GROQ_API_KEY")
    keys, reason = cat.provider_env(cat.OPENCODE, "olano/pro")
    assert keys == {} and "is not one of them" in reason


def test_the_managed_gateway_key_is_never_a_source():
    for spec in cat.CODING_AGENTS.values():
        for key in spec.providers.values():
            for name in (key.target, *key.sources):
                assert "GATEWAY" not in name


def test_default_model_is_the_agents_own_when_the_provider_maps(monkeypatch):
    import olano.config.loader as loader

    monkeypatch.setattr(
        loader, "load_agent_config", lambda name: SimpleNamespace(model="openai:gpt-6-luna")
    )
    assert cat.default_model(cat.OPENCODE, "a") == "openai/gpt-6-luna"
    monkeypatch.setattr(
        loader, "load_agent_config", lambda name: SimpleNamespace(model="olano:pro")
    )
    assert cat.default_model(cat.OPENCODE, "a") == ""


# ── the tool itself ──────────────────────────────────────────────────────────


async def test_tool_runs_saves_a_transcript_and_reports(tmp_path, monkeypatch):
    from olano.tools import _credentials, _sandbox_exec

    root = tmp_path / "ws"
    _git_repo(root / "projects" / "shop")
    monkeypatch.setattr(cat, "_agent_name", lambda: "builder")
    monkeypatch.setattr(cat, "_workspace_root", lambda agent: root)
    monkeypatch.setattr(_sandbox_exec, "_live_sandbox_for", lambda agent: None)
    monkeypatch.setattr(_sandbox_exec, "_host_execution_forbidden", lambda: False)
    monkeypatch.setattr(cat, "default_model", lambda spec, agent: "openai/gpt-test")
    monkeypatch.setattr(
        _credentials,
        "get_credential",
        lambda name, default=None: "sk-t" if name == "OPENAI_API_KEY" else None,
    )
    monkeypatch.setattr(cat, "_launch_argv", lambda *a, **k: [sys.executable, str(FAKE_AGENT)])
    monkeypatch.setenv("FAKE_ACP_ANSWERS", str(tmp_path / "answers.jsonl"))

    text = await cat.coding_agent_run.ainvoke(
        {"task": "edit the discount", "workdir": "projects/shop"}
    )

    assert text.startswith("OpenCode finished (end_turn)")
    assert "model openai/gpt-test · mode build · ran in the host shell" in text
    assert "I fixed the threshold check" in text
    assert "- edit: fixed.txt" in text
    assert "Olano refused" in text and "- rm -rf /tmp/elsewhere" in text
    transcript = Path(text.split("Full transcript: ", 1)[1].strip())
    assert transcript.is_relative_to(root / ".olano" / "coding-agents")
    # The Session line names the run's record, which holds the coding agent's own id.
    assert f"Session: {transcript.parent.name}/{transcript.stem} (pass it" in text
    saved = json.loads(transcript.read_text(encoding="utf-8"))
    assert saved["session_id"] == "fake-session-1"
    assert saved["refused_permission_requests"] == ["rm -rf /tmp/elsewhere"]
    assert saved["task"] == "edit the discount"
    assert "sk-t" not in transcript.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("args", "needle"),
    [
        ({"task": "x", "workdir": "projects/shop", "agent": "nope"}, "Unknown coding agent"),
        ({"task": "x", "workdir": "projects/shop", "mode": "yolo"}, "mode must be"),
        ({"task": "  ", "workdir": "projects/shop"}, "Give the coding agent a task"),
        ({"task": "x" * (cat.MAX_TASK_CHARS + 1), "workdir": "projects/shop"}, "longer than"),
    ],
)
async def test_tool_refuses_bad_arguments(args, needle):
    assert needle in await cat.coding_agent_run.ainvoke(args)


def test_the_run_tool_asks_a_human_and_the_list_tool_does_not():
    run_meta = cat.coding_agent_run.metadata["lionclaw_tool_metadata"]
    assert run_meta["requires_hitl"] is True and run_meta["risk"] == "high"
    list_meta = cat.coding_agent_list.metadata["lionclaw_tool_metadata"]
    assert list_meta["requires_hitl"] is False and list_meta["capability"] == "read_only"


class _Update:
    def __init__(self, data: dict) -> None:
        self.data = data

    def model_dump(self, **kwargs) -> dict:
        return dict(self.data)


async def test_steps_read_like_what_opencode_did(tmp_path):
    """Event shapes recorded from OpenCode 1.19.6 fixing a one-line bug."""
    rec = cat.RunRecorder(tmp_path)
    base = str(tmp_path)
    events = [
        {
            "sessionUpdate": "tool_call",
            "toolCallId": "g",
            "title": "glob",
            "kind": "search",
            "status": "pending",
            "rawInput": {},
        },
        {
            "sessionUpdate": "tool_call_update",
            "toolCallId": "g",
            "rawInput": {"pattern": "**/pricing.py"},
        },
        {"sessionUpdate": "tool_call_update", "toolCallId": "g", "status": "completed"},
        {
            "sessionUpdate": "tool_call",
            "toolCallId": "e",
            "title": "apply_patch",
            "kind": "edit",
            "status": "pending",
            "rawInput": {},
        },
        {
            "sessionUpdate": "tool_call_update",
            "toolCallId": "e",
            "rawInput": {
                "patchText": "*** Begin Patch\n*** Update File: pricing.py\n@@\n-a\n+b\n*** End Patch"
            },
        },
        {
            "sessionUpdate": "tool_call_update",
            "toolCallId": "e",
            "status": "completed",
            "title": "Success. Updated the following files:\nM pricing.py",
        },
        {
            "sessionUpdate": "tool_call",
            "toolCallId": "b",
            "title": "bash",
            "kind": "execute",
            "status": "pending",
            "locations": [{"path": base}],
            "rawInput": {"cwd": base},
        },
        {
            "sessionUpdate": "tool_call_update",
            "toolCallId": "b",
            "title": "python3 -m pytest -q",
            "rawInput": {"command": "python3 -m pytest -q", "workdir": base},
        },
        {"sessionUpdate": "tool_call_update", "toolCallId": "b", "status": "completed"},
    ]
    for event in events:
        await rec.session_update("s", _Update(event))
    assert rec.step_lines() == [
        "search: **/pricing.py",
        "edit: pricing.py",
        "execute: python3 -m pytest -q",
    ]


async def test_planning_steps_are_dropped_and_folder_listings_read_plainly(tmp_path):
    """Shapes from a real OpenCode run in the sandbox: its to-do list tool is
    bookkeeping, and a listing of the project folder arrives as ``path: "."``."""
    rec = cat.RunRecorder(tmp_path)
    calls = [
        ("a", "todowrite", "other", {"todos": [{"content": "Fix it"}]}),
        ("b", "list", "search", {"path": "."}),
        ("c", "glob", "search", {"path": str(tmp_path), "pattern": "**/*.py"}),
        ("d", "list", "search", {"path": "src"}),
    ]
    for call_id, title, kind, raw in calls:
        event = {
            "sessionUpdate": "tool_call",
            "toolCallId": call_id,
            "title": title,
            "kind": kind,
            "status": "completed",
            "rawInput": raw,
        }
        await rec.session_update("s", _Update(event))
    assert rec.step_lines() == [
        "search: the project folder",
        "search: **/*.py",
        "search: src",
    ]


def _commit_all(repo: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", message],
        cwd=repo,
        check=True,
    )


def test_git_changes_keep_the_status_column_of_the_first_file(tmp_path):
    """The first column of `git status --short` is the meaning: ` M` is a change
    not yet staged, `M ` a staged one. The report used to strip the whole block,
    so the first file's unstaged change read as staged, and the first
    `git diff --stat` line lost its indent."""
    repo = _git_repo(tmp_path / "shop")
    (repo / "README.md").write_text("# Shop\n", encoding="utf-8")
    _commit_all(repo, "readme")
    (repo / "README.md").write_text("# The shop\n", encoding="utf-8")
    (repo / "shop.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "shop.py"], cwd=repo, check=True)

    lines = cat._git_changes(cat.Lane("host"), repo).splitlines()

    assert lines[:2] == [" M README.md", "M  shop.py"]
    stat = lines[2:]
    assert stat[0].startswith(" README.md ")
    assert stat[-1].startswith(" 1 file changed")


class _GitOutputBackend:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout
        self.commands: list[str] = []

    def run(self, command: str, *, timeout: int | None = None):
        self.commands.append(command)
        return SimpleNamespace(stdout=self.stdout, stderr="", returncode=0)


def test_git_changes_split_on_the_separator_line_only(tmp_path):
    """A file name holding three dashes is not the separator between the two
    blocks (the report used to cut the status line in half at it)."""
    backend = _GitOutputBackend(
        " M notes---draft.md\n---\n notes---draft.md | 2 +-\n"
        " 1 file changed, 1 insertion(+), 1 deletion(-)\n"
    )

    out = cat._git_changes(cat.Lane("sandbox", backend), tmp_path)

    assert out.splitlines() == [
        " M notes---draft.md",
        " notes---draft.md | 2 +-",
        " 1 file changed, 1 insertion(+), 1 deletion(-)",
    ]
    assert backend.commands[0].startswith(f"cd {tmp_path} && ")


def test_git_changes_report_a_clean_folder(tmp_path):
    backend = _GitOutputBackend("---\n")
    out = cat._git_changes(cat.Lane("sandbox", backend), tmp_path)
    assert out == "No uncommitted changes in the folder."
