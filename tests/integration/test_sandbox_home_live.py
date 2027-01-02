"""Live: an agent's sandbox home survives its container being replaced.

Real containers from ``OlanoDockerBackend``, because everything that matters is
decided by docker: what ``docker cp`` sends, who owns what the unpacker writes,
and what a bind mount hides.

Needs a docker daemon and a base image with ``python3`` and GNU tar:
``LIONCLAW_HOME_TEST_IMAGE``, default ``python:3.12-slim`` (``docker pull
mirror.gcr.io/library/python:3.12-slim`` and retag where Docker Hub's CDN is
blocked), from which an image shaped like the sandbox's is built locally.
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from olano.backends import lionclaw_docker as ld
from olano.backends import sandbox_home
from olano.backends.lionclaw_docker import OlanoDockerBackend
from olano.config.backend_config import OlanoDockerBackendConfig

BASE = os.environ.get("LIONCLAW_HOME_TEST_IMAGE", "python:3.12-slim")
IMAGE = "olano-home-test:latest"
NO_HOME_IMAGE = "olano-home-test:none"
AGENT = "home-live"
DOCKERFILE = f"""FROM {BASE}
USER 0
RUN id sandbox 2>/dev/null || useradd -m -u 1000 sandbox
RUN echo shipped > /home/sandbox/.shipped && chown 1000:1000 /home/sandbox/.shipped
USER 1000:1000
ENV HOME=/home/sandbox
"""
NO_HOME_DOCKERFILE = (
    f"FROM {BASE}\nUSER 0\nRUN rm -rf /home/sandbox\nUSER 1000:1000\nENV HOME=/tmp\n"
)


def _docker_ready() -> tuple[bool, str]:
    if shutil.which("docker") is None:
        return False, "docker CLI not installed"
    try:
        for cmd in (["docker", "info"], ["docker", "image", "inspect", BASE]):
            if subprocess.run(cmd, capture_output=True, timeout=20).returncode != 0:
                return False, f"{' '.join(cmd)} failed"
        for tag, dockerfile in ((IMAGE, DOCKERFILE), (NO_HOME_IMAGE, NO_HOME_DOCKERFILE)):
            built = subprocess.run(
                ["docker", "build", "-q", "-t", tag, "-"],
                input=dockerfile.encode(),
                capture_output=True,
                timeout=120,
            )
            if built.returncode != 0:
                return False, built.stderr.decode()[-300:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return True, ""


_READY, _WHY = _docker_ready()
pytestmark = pytest.mark.skipif(not _READY, reason=f"live sandbox home unavailable: {_WHY}")


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("LIONCLAW_SANDBOX_NETWORK", "bridge")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    workspace.chmod(0o777)
    homes = tmp_path / "homes"
    name = ld._persistent_container_name(AGENT, workspace)

    def start(*, kept: bool = True, memory: str = "256m", image: str = IMAGE, mounts=None):
        backend = OlanoDockerBackend(
            OlanoDockerBackendConfig(image=image, memory=memory, cpus=0.5, persistent=True)
        )
        if kept:
            backend.keep_home_under(homes)
        backend.start(agent_name=AGENT, workspace_root=workspace, shared_mounts=mounts)
        return backend

    start.homes, start.name = homes, name
    yield start
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def _sh(backend: OlanoDockerBackend, script: str) -> str:
    result = backend.run(script)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _container_id(name: str) -> str:
    out = subprocess.run(
        ["docker", "inspect", "-f", "{{.Id}}", name], capture_output=True, text=True
    )
    return out.stdout.strip()


FILL = (
    "mkdir -p ~/.openjobs ~/.cache/big ~/'odd dir' && echo key > ~/.openjobs/config.json"
    " && chmod 600 ~/.openjobs/config.json && ln -s .openjobs/config.json ~/link"
    " && ln ~/.openjobs/config.json ~/hard && echo x > ~/.cache/big/x"
    " && echo ñ > ~/'odd dir/ñ' && head -c 3000000 /dev/urandom > ~/blob && md5sum < ~/blob"
)


def test_a_home_from_before_is_copied_then_outlives_every_replacement(box):
    old = box(kept=False)
    digest = _sh(old, FILL)
    first = _container_id(box.name)

    new = box()
    assert _container_id(box.name) != first
    assert new.home_report() == {"kept": True, "held": False, "detail": ""}
    check = (
        "cat ~/.openjobs/config.json ~/link ~/.shipped ~/'odd dir/ñ'"
        " && stat -c '%a %u %h' ~/.openjobs/config.json && md5sum < ~/blob"
        " && test ! -e ~/.cache/big/x && echo more >> ~/added && cat ~/added | wc -l"
    )
    expected = ["key", "key", "shipped", "ñ", "600 1000 2", digest]
    assert _sh(new, check).splitlines() == [*expected, "1"]
    assert not list(box.homes.glob("*.tmp"))
    assert box.homes.stat().st_mode & 0o777 == 0o700

    second = _container_id(box.name)
    assert _sh(box(), "cat ~/link") == "key"
    assert _container_id(box.name) == second, "an unchanged recipe must reuse the container"
    assert _sh(box(memory="300m"), check).splitlines() == [*expected, "2"]
    assert _container_id(box.name) != second


def test_a_failed_copy_keeps_the_old_container_running(box, monkeypatch):
    _sh(box(kept=False), FILL)
    first = _container_id(box.name)
    with monkeypatch.context() as m:
        m.setattr(sandbox_home, "_COUNT_SCRIPT", "print('copied', 1, 1)")
        held = box()
    assert _container_id(box.name) == first
    assert held.home_report()["held"] and "does not match" in held.home_report()["detail"]
    assert _sh(held, "cat ~/.openjobs/config.json") == "key"
    assert not sandbox_home.exists(box.homes, box.name)

    assert _sh(box(), "cat ~/.openjobs/config.json") == "key"  # the next start tries again
    assert _container_id(box.name) != first


def test_a_failed_copy_never_revives_access_that_was_removed(box, monkeypatch, tmp_path):
    share = tmp_path / "share"
    share.mkdir()
    _sh(box(kept=False, mounts=[(str(share), "/share", "rw")]), FILL)
    first = _container_id(box.name)
    monkeypatch.setattr(sandbox_home, "_COUNT_SCRIPT", "print('copied', 1, 1)")
    with pytest.raises(RuntimeError, match="access that was since removed"):
        box()
    assert _container_id(box.name) == first
    state = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", box.name], capture_output=True, text=True
    )
    assert state.stdout.strip() == "false"


def test_reset_empties_the_home_without_replacing_the_container(box):
    backend = box()
    _sh(backend, FILL + " && rm ~/.shipped && echo keep > /workspace/note")
    first = _container_id(box.name)
    assert backend.reset_home() is True
    assert _sh(backend, "ls -A ~; cat ~/.shipped /workspace/note").splitlines()[-2:] == [
        "shipped",
        "keep",
    ]
    assert "blob" not in _sh(backend, "ls -A ~")
    assert _container_id(box.name) == first


def test_a_deleted_folder_starts_over_instead_of_wedging(box):
    _sh(box(), "echo gone > ~/f")
    shutil.rmtree(sandbox_home.home_dir(box.homes, box.name))
    assert _sh(box(), "cat ~/.shipped; ls -A ~").splitlines()[0] == "shipped"


def test_an_image_without_that_home_runs_as_before(box):
    for memory in ("256m", "256m", "300m"):  # created, reused, replaced
        backend = box(image=NO_HOME_IMAGE, memory=memory)
        assert backend.home_report()["kept"] is False
        assert backend.home_report()["held"] is False
        assert _sh(backend, "echo up") == "up"


def test_deleting_an_agent_deletes_its_home_and_container(box):
    _sh(box(), FILL)
    assert sandbox_home.forget_agent(box.homes, "someone-else", image=IMAGE) == 0
    assert sandbox_home.exists(box.homes, box.name)
    assert sandbox_home.forget_agent(box.homes, AGENT, image=IMAGE) == 1
    assert list(box.homes.iterdir()) == []
    assert _container_id(box.name) == ""
