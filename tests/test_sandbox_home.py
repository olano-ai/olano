"""The decisions around a kept sandbox home that need no container.

What docker does with the copy itself is pinned for real in
``tests/integration/test_sandbox_home_live.py``.
"""

from __future__ import annotations

import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import olano.core.builder as builder
from olano.backends import lionclaw_docker as ld
from olano.backends import sandbox_home
from olano.backends.lionclaw_docker import OlanoDockerBackend
from olano.config.backend_config import OlanoDockerBackendConfig


def _backend(tmp_path: Path, monkeypatch, inspect_stderr: str) -> tuple[OlanoDockerBackend, list]:
    calls: list[list[str]] = []

    def run(cmd, timeout=30):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", inspect_stderr)

    monkeypatch.setattr(ld, "_run", run)
    backend = OlanoDockerBackend(OlanoDockerBackendConfig(persistent=True, network="bridge"))
    backend.keep_home_under(tmp_path / "homes")
    backend._agent_name = "alpha"
    backend._workspace_root = tmp_path
    return backend, calls


def test_a_docker_that_does_not_answer_is_not_read_as_no_container(tmp_path, monkeypatch):
    """Seeding a fresh home there would let the next start delete the real one."""
    backend, calls = _backend(tmp_path, monkeypatch, "Cannot connect to the Docker daemon")
    with pytest.raises(RuntimeError, match="could not inspect"):
        backend._start_persistent()
    assert len(calls) == 1
    assert not (tmp_path / "homes").exists()


def test_the_signature_moves_only_when_a_home_is_kept():
    base = {
        "image": "i",
        "network": "n",
        "workspace_root": Path("/w"),
        "extra_mounts": [],
        "memory": "1g",
        "cpus": 1.0,
    }
    assert ld._container_signature(**base) == ld._container_signature(**base, home=None)
    assert ld._container_signature(**base) != ld._container_signature(**base, home="/h")


def test_the_count_skips_the_cache_and_follows_hard_links():
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as archive:
        for name, body in (
            ("sandbox/a", b"12345"),
            ("sandbox/.cache/x", b"zzz"),
            ("sandbox/.cached", b"1"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
        for kind, name in ((tarfile.LNKTYPE, "sandbox/hard"), (tarfile.SYMTYPE, "sandbox/soft")):
            info = tarfile.TarInfo(name)
            info.type, info.linkname = kind, "sandbox/a"
            archive.addfile(info)
    sink = io.BytesIO()
    assert sandbox_home._count_archive(io.BytesIO(raw.getvalue()), sink) == (3, 11)
    assert sink.getvalue() == raw.getvalue()


class _Reporting:
    def __init__(self, **report):
        self.report = {"kept": False, "held": False, "detail": "", **report}

    def home_report(self):
        return self.report


def test_a_held_sandbox_is_announced_once_and_resolved_by_the_next_good_start():
    from olano.runtime import notifications

    def unresolved():
        return [
            n for n in notifications.list_notifications() if n.get("kind") == "sandbox_home_held"
        ]

    held = _Reporting(held=True, detail="No space left on device")
    for _ in range(2):
        reason = builder._report_sandbox_home("alpha", held)
        assert reason and "No space left on device" in reason
    assert len(unresolved()) == 1
    assert "restart the agent" in unresolved()[0]["body"]
    assert builder._report_sandbox_home("alpha", _Reporting(kept=True)) is None
    assert not [n for n in unresolved() if not n.get("resolved_at")]


def test_deleting_an_agent_removes_only_its_home(lionclaw_home, monkeypatch):
    from olano.config.home import get_olano_paths

    monkeypatch.setattr(
        sandbox_home.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")
    )
    homes = get_olano_paths().sandbox_homes_dir
    for agent in ("alpha", "alpha-2"):
        (homes / f"c-{agent}").mkdir(parents=True)
        (homes / f"c-{agent}.json").write_text(json.dumps({"agent": agent}))
    builder.forget_sandbox_home("alpha")
    assert sorted(p.name for p in homes.iterdir()) == ["c-alpha-2", "c-alpha-2.json"]


@pytest.fixture
def client(monkeypatch):
    from unittest.mock import MagicMock

    from olano.runtime.api import create_api

    return TestClient(create_api(MagicMock()))


class _Resettable:
    def __init__(self, live=True, error=None):
        self.live, self.error = live, error

    def reset_home(self):
        if self.error:
            raise sandbox_home.SandboxHomeError(self.error)
        return self.live


@pytest.mark.parametrize("live", [True, False])
def test_reset_restarts_the_agent_only_when_it_must(client, monkeypatch, live):
    from olano.runtime import agent_lifecycle

    restarted = []

    async def restart(_runtime, name):
        restarted.append(name)
        return {}

    monkeypatch.setattr(agent_lifecycle, "restart_agent", restart)
    monkeypatch.setitem(builder._SANDBOX_BACKENDS, "alpha", _Resettable(live))
    response = client.post("/api/agents/alpha/sandbox/home/reset")
    assert response.json() == {"ok": True, "restarted": not live}
    assert restarted == ([] if live else ["alpha"])


def test_reset_says_why_it_could_not(client, monkeypatch):
    assert client.post("/api/agents/alpha/sandbox/home/reset").status_code == 409
    monkeypatch.setitem(builder._SANDBOX_BACKENDS, "alpha", _Resettable(error="disk full"))
    response = client.post("/api/agents/alpha/sandbox/home/reset")
    assert response.status_code == 500 and "disk full" in response.json()["detail"]


def test_reset_is_for_admins_even_with_access_to_the_agent(client, monkeypatch):
    admin = TestClient(client.app)
    admin.post("/api/auth/bootstrap", json={"email": "a@x.com", "password": "pw", "name": "A"})
    uid = admin.post(
        "/api/admin/users", json={"email": "b@x.com", "password": "pw", "name": "B"}
    ).json()["user"]["id"]
    admin.post("/api/agents/alpha/access", json={"user_id": uid})
    member = TestClient(client.app)
    member.post("/api/auth/login", json={"email": "b@x.com", "password": "pw"})
    monkeypatch.setitem(builder._SANDBOX_BACKENDS, "alpha", _Resettable())
    assert member.post("/api/agents/alpha/sandbox/home/reset").status_code == 403
    assert admin.post("/api/agents/alpha/sandbox/home/reset").status_code == 200
