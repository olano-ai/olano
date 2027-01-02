"""Each agent's sandbox home folder, kept on the host.

A persistent sandbox container is replaced whenever its recipe changes (a new
release, a memory limit, a share). The workspace and the tool layer are bind
mounts and survive that; ``/home/sandbox`` used to live in the container's own
layer and went with it, taking every setting and sign-in a command-line tool
had saved there (``~/.openjobs``, ``~/.config/gh``, ``~/.claude``).

Now it is a bind mount too: ``<home>/sandbox/homes/<container name>``, one per
agent, never shared. The layout under ``homes/`` is::

    <container name>/        the folder mounted at /home/sandbox
    <container name>.json    whose it is ({"agent": name})
    <container name>.tmp/    a copy in progress; never mounted

**The folder exists only once its content is complete.** It is filled as
``.tmp`` and renamed into place, so "the folder exists" is the whole state: no
container is ever replaced before it does. It is filled from the container being
replaced when there is one (:func:`adopt_from_container`, checked file by file
against what docker sent) and from the image otherwise (:func:`seed_from_image`,
because a bind mount hides what the image ships there).

Files are always written from INSIDE a throwaway container, as the image's own
user. That keeps ownership right when the runtime is not root, and it means an
archive whose content an agent controls is never unpacked by the runtime.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tarfile
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

logger = logging.getLogger(__name__)

CONTAINER_HOME = "/home/sandbox"
_TARGET = "/olano-home"
#: What docker calls the folder inside the archive it sends.
_TOP = CONTAINER_HOME.rsplit("/", 1)[-1]
#: Regenerable by definition and often the largest thing in a home, so a
#: first copy leaves it behind rather than making an upgrade wait for it.
_SKIP = ".cache"
#: A copy is bounded so a wedged docker cannot hold an agent's boot forever.
COPY_TIMEOUT = 900
_SEED_TIMEOUT = 120
#: The image has no /home/sandbox (an operator's own image on an open box).
_EXIT_NO_HOME = 3

_SEED_SCRIPT = (
    f"[ -d {CONTAINER_HOME} ] || exit {_EXIT_NO_HOME}; "
    f"find {CONTAINER_HOME}/ -mindepth 1 -maxdepth 1 -exec cp -a -t {_TARGET} {{}} +"
)
_COUNT_SCRIPT = (
    "import os\n"
    "n = s = 0\n"
    f"for d, _, fs in os.walk('{_TARGET}'):\n"
    "    for f in fs:\n"
    "        p = os.path.join(d, f)\n"
    "        if os.path.isfile(p) and not os.path.islink(p):\n"
    "            n += 1; s += os.lstat(p).st_size\n"
    "print('copied', n, s)\n"
)
# The archive's own top folder is stripped, not unpacked: the target may belong
# to the host user (a runtime that is not root), whose mode tar cannot set.
_UNPACK_SCRIPT = (
    f'tar -xpf - --strip-components=1 --exclude={_TOP}/{_SKIP} -C {_TARGET} && python3 -c "$COUNT"'
)


#: One copy at a time: a reset from the dashboard must not meet an agent's boot
#: in the same staging folder.
_LOCK = threading.RLock()


class SandboxHomeError(RuntimeError):
    """The home folder could not be filled; nothing was removed."""


class ImageHasNoHome(SandboxHomeError):
    """This image keeps no ``/home/sandbox``, so there is nothing to persist."""


def home_dir(homes: Path, container: str) -> Path:
    return homes / container


def exists(homes: Path, container: str) -> bool:
    return home_dir(homes, container).is_dir()


def _helper_args(name: str, target: Path, image: str, *, stdin: bool) -> list[str]:
    from olano.backends.lionclaw_docker import HARDENING_FLAGS, job_labels

    args = ["docker", "run", "--rm", "--name", name, "--network=none", *HARDENING_FLAGS]
    args += job_labels("sandbox-home", target.name)
    if stdin:
        args += ["-i", "-e", f"COUNT={_COUNT_SCRIPT}"]
    return [*args, "-v", f"{target}:{_TARGET}:rw", image, "sh", "-c"]


def _helper_name() -> str:
    return f"olano-home-{uuid.uuid4().hex[:12]}"


def _in_helper(target: Path, image: str, script: str) -> subprocess.CompletedProcess[str]:
    """Run ``script`` in a throwaway container with ``target`` mounted."""
    name = _helper_name()
    argv = [*_helper_args(name, target, image, stdin=False), script]
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=_SEED_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
        raise SandboxHomeError(f"timed out after {_SEED_TIMEOUT}s") from exc


def _discard(path: Path, image: str) -> None:
    """Delete a home folder, whoever owns what is in it."""
    if not path.exists():
        return
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():  # not root, and the files belong to the sandbox user
        try:
            _in_helper(path, image, f"find {_TARGET} -mindepth 1 -delete")
        except SandboxHomeError:
            logger.warning("sandbox home: could not empty %s", path)
        shutil.rmtree(path, ignore_errors=True)


def _staging(homes: Path, container: str, image: str) -> Path:
    from olano.core.builder import _ensure_sandbox_shared_dir

    homes.mkdir(parents=True, exist_ok=True)
    homes.chmod(0o700)  # sign-ins live here: nobody else on the host reads them
    tmp = homes / f"{container}.tmp"
    _discard(tmp, image)
    if tmp.exists():
        raise SandboxHomeError(f"a previous copy at {tmp} could not be removed")
    _ensure_sandbox_shared_dir(tmp)
    return tmp


def _publish(homes: Path, container: str, tmp: Path, agent: str) -> Path:
    (homes / f"{container}.json").write_text(json.dumps({"agent": agent}), encoding="utf-8")
    final = home_dir(homes, container)
    tmp.rename(final)
    return final


def seed_from_image(homes: Path, container: str, *, image: str, agent: str) -> Path:
    """Create the folder with what the image ships in its own home."""
    with _LOCK:
        return _fill(homes, container, image, agent, _copy_from_image)


def _copy_from_image(container: str, tmp: Path, image: str) -> None:
    result = _in_helper(tmp, image, _SEED_SCRIPT)
    if result.returncode == _EXIT_NO_HOME:
        raise ImageHasNoHome(f"{image} has no {CONTAINER_HOME}")
    if result.returncode != 0:
        raise SandboxHomeError((result.stderr or result.stdout).strip()[:300] or "seed failed")


def _fill(
    homes: Path,
    container: str,
    image: str,
    agent: str,
    copy: Callable[[str, Path, str], None],
) -> Path:
    """Run ``copy`` into a staging folder and rename it into place if it succeeds."""
    try:
        tmp = _staging(homes, container, image)
        try:
            copy(container, tmp, image)
            return _publish(homes, container, tmp, agent)
        finally:
            _discard(tmp, image)
    except OSError as exc:
        raise SandboxHomeError(str(exc)) from exc


class _Tee:
    """Hands docker's archive to the unpacker while ``tarfile`` counts it."""

    def __init__(self, source: IO[bytes], sink: IO[bytes]) -> None:
        self._source, self._sink = source, sink

    def read(self, size: int = -1) -> bytes:
        data = self._source.read(size)
        self._sink.write(data)
        return data


def _count_archive(source: IO[bytes], sink: IO[bytes]) -> tuple[int, int]:
    """(files, bytes) an unpack of ``source`` must produce, relaying it to ``sink``."""
    files = total = 0
    sizes: dict[str, int] = {}
    tee: Any = _Tee(source, sink)
    with tarfile.open(fileobj=tee, mode="r|") as archive:
        for member in archive:
            if member.name == _TOP and not member.isdir():
                raise OSError(f"{CONTAINER_HOME} is not a folder")
            name = member.name.removeprefix(f"{_TOP}/")
            if name == _SKIP or name.startswith(f"{_SKIP}/"):
                continue
            if member.isreg():
                sizes[name] = member.size
            elif member.islnk():
                sizes[name] = sizes.get(member.linkname.removeprefix(f"{_TOP}/"), 0)
            else:
                continue
            files += 1
            total += sizes[name]
    while tee.read(1 << 16):  # the padding after the last member
        pass
    return files, total


def _copy_out(container: str, tmp: Path, image: str) -> None:
    helper = _helper_name()
    with (
        subprocess.Popen(
            ["docker", "cp", f"{container}:{CONTAINER_HOME}", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as reader,
        subprocess.Popen(
            [*_helper_args(helper, tmp, image, stdin=True), _UNPACK_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as writer,
    ):
        assert reader.stdout and reader.stderr and writer.stdin and writer.stdout and writer.stderr
        timed_out = threading.Event()

        def _abort() -> None:
            timed_out.set()
            reader.kill()
            writer.kill()

        timer = threading.Timer(COPY_TIMEOUT, _abort)
        timer.start()
        failure = ""
        expected = (-1, -1)
        try:
            try:
                expected = _count_archive(reader.stdout, writer.stdin)
            except (OSError, tarfile.TarError) as exc:
                failure = str(exc)
                reader.kill()
            try:
                writer.stdin.close()
            except OSError:
                pass
            out = writer.stdout.read().decode(errors="replace")
            unpack_error = writer.stderr.read().decode(errors="replace").strip()
            read_error = reader.stderr.read().decode(errors="replace").strip()
            writer.wait()
            reader.wait()
        finally:
            timer.cancel()
            if writer.returncode != 0:
                subprocess.run(["docker", "rm", "-f", helper], capture_output=True, timeout=30)
    if timed_out.is_set():
        raise SandboxHomeError(f"the copy took longer than {COPY_TIMEOUT}s")
    if "could not find the file" in read_error.lower():
        raise ImageHasNoHome(f"{container} has no {CONTAINER_HOME}")
    if failure or reader.returncode != 0 or writer.returncode != 0:
        # The unpacker's own words first: a full disk shows up there, and as a
        # bare broken pipe everywhere else.
        raise SandboxHomeError((unpack_error or read_error or failure or "copy failed")[:300])
    if out.split() != ["copied", str(expected[0]), str(expected[1])]:
        raise SandboxHomeError(
            f"the copy does not match: expected {expected[0]} files / {expected[1]} bytes, "
            f"got {out.strip()[:80] or 'no count'}"
        )


def adopt_from_container(homes: Path, container: str, *, image: str, agent: str) -> Path:
    """Create the folder from ``container``'s own home, which is about to go.

    Raises :class:`SandboxHomeError` on anything short of a complete copy, and
    the caller must then leave the container alone: it holds the only copy.
    """
    with _LOCK:
        final = _fill(homes, container, image, agent, _copy_out)
    logger.info("sandbox home of %r moved to %s", agent, final)
    return final


def reset(homes: Path, container: str, *, image: str, agent: str) -> None:
    """Empty the folder and put back what the image ships.

    In place, never by replacing the directory: a running container's mount
    follows the directory it was started with.
    """
    with _LOCK:
        if not exists(homes, container):
            seed_from_image(homes, container, image=image, agent=agent)
            return
        result = _in_helper(
            home_dir(homes, container),
            image,
            f"find {_TARGET} -mindepth 1 -delete && {{ {_SEED_SCRIPT}; }}",
        )
    if result.returncode != 0:
        raise SandboxHomeError((result.stderr or result.stdout).strip()[:300] or "reset failed")


def forget_agent(homes: Path, agent: str, *, image: str) -> int:
    """Delete a deleted agent's home folder(s) and the containers using them.

    The container goes too: an agent created later under the same name would
    otherwise reattach to one whose home no longer exists on the host.
    """
    removed = 0
    for record in sorted(homes.glob("*.json")) if homes.is_dir() else []:
        try:
            if json.loads(record.read_text(encoding="utf-8")).get("agent") != agent:
                continue
            subprocess.run(["docker", "rm", "-f", record.stem], capture_output=True, timeout=60)
            _discard(home_dir(homes, record.stem), image)
            record.unlink()
            removed += 1
        except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
            logger.warning("sandbox home: could not remove %s", record, exc_info=True)
    return removed
