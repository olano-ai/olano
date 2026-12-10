"""Security scan of a community skill before it installs.

A skill from the internet is instructions an agent will follow and scripts it
will run with that agent's credentials, so the community installer
(:mod:`olano.skills.community`) scans every skill it is about to copy with
SkillSpector, statically (``--no-llm``: no model is called and nothing about
the skill leaves the box), and decides from the verdict:

* ``SAFE`` installs.
* ``CAUTION`` installs and reports the findings, except when a high-severity
  credential access finding comes with a data exfiltration finding: that
  pair is refused like ``DO_NOT_INSTALL`` (:func:`reads_and_sends_credentials`).
* ``DO_NOT_INSTALL``, or no verdict at all (``UNAVAILABLE``: the scanner could
  not run), is refused unless the administrator, told what was found, decides
  to install anyway (``accept_risk``).

The scanner is third-party code reading attacker-controlled files, so it never
runs in the runtime's own process or environment. Where it runs is the lane
:func:`olano.core.mcp_setup.ephemeral_launch_mode` picks for every one-shot
child, so a scan can never disagree with a stdio MCP server about the posture:

* **sandboxed** (managed posture): a throwaway hardened container from the
  sandbox image with ``--network=none``, a read-only root filesystem, no
  secrets in its environment, and only two mounts, both read-only: a copy of
  the skill (``<home>/run/skill-scan/<id>``) and the scanner itself. The
  scanner is installed once per version into ``<home>/run/skill-scanner`` by a
  second throwaway container, the only one with network (for PyPI). Both carry
  ``olano.job=skill-scan``, so the ephemeral-container reaper removes one that
  outlived its call.
* **host** (open posture only: the operator's own machine): the same two
  phases with the host's ``uv``, a minimal environment and a temporary HOME.
* **blocked** (a managed box that cannot run containers): no verdict.

The version is pinned and its dependencies are resolved as they stood on
:data:`SCANNER_EXCLUDE_NEWER`, from wheels only, so what scans a skill is the
same code on every box and no install script ever runs.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SCANNER = "skillspector"
SCANNER_VERSION = "2.13.8"
SCANNER_PYTHON = "3.12"
# The scanner's dependencies resolve as they stood on this date, so a release
# published after the pin cannot ride in under the pinned scanner.
SCANNER_EXCLUDE_NEWER = "2026-12-03T00:00:00Z"

SAFE = "SAFE"
CAUTION = "CAUTION"
DO_NOT_INSTALL = "DO_NOT_INSTALL"
UNAVAILABLE = "UNAVAILABLE"
_VERDICTS = frozenset({SAFE, CAUTION, DO_NOT_INSTALL})

# A real skill scans in 6 to 7 s in a one-CPU container and peaks near 170 MB;
# the one-off install takes about 20 s plus the downloads. The scanner's time
# grows with what it reads, so the limit is SCAN_TIMEOUT plus a margin for
# every megabyte past the first (scan_timeout), up to SCAN_TIMEOUT_MAX;
# config.yaml -> skill_scan.timeout_seconds replaces the computed value.
SCAN_TIMEOUT = 180
SCAN_SECONDS_PER_MB = 120
SCAN_TIMEOUT_MAX = 1800
INSTALL_TIMEOUT = 600
_RM_TIMEOUT = 30
_LOCK_WAIT = INSTALL_TIMEOUT + 60
_MEMORY = "1g"
_CPUS = "1"

# What a finding may carry into a tool result or the provenance file:
# identifiers and a location, never the text the scanner matched or its code
# snippet. Those are the skill's own content, so they are attacker-controlled
# and would otherwise reach the model verbatim.
MAX_FINDINGS = 20
_MAX_TEXT = 120
_MAX_PATH = 100
_SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}

_LANE_MOUNT = "/opt/olano-skill-scanner"
_SCAN_MOUNT = "/scan"
_JOB_LABEL = "skill-scan"
_READY = "READY.json"
_SLUG_RE = re.compile(r"[^a-z0-9_.-]+")

_PIP_FLAGS = (
    "--only-binary",
    ":all:",
    "--exclude-newer",
    SCANNER_EXCLUDE_NEWER,
    "--compile-bytecode",
)

# What the host-lane install may inherit: how this machine reaches a package
# index. Nothing else from the runtime's environment reaches the scanner.
_INSTALL_ENV_PASSTHROUGH = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "all_proxy",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "UV_DEFAULT_INDEX",
    "UV_INDEX",
    "UV_INDEX_URL",
    "UV_EXTRA_INDEX_URL",
    "UV_NATIVE_TLS",
    "UV_SYSTEM_CERTS",
    "UV_PYTHON_INSTALL_MIRROR",
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class ScanOutcome:
    """What the scan of one skill concluded."""

    name: str
    verdict: str
    lane: str
    score: int | None = None
    severity: str | None = None
    finding_count: int = 0
    findings: list[dict[str, Any]] = field(default_factory=list)
    complete: bool | None = None
    reason: str | None = None
    scanned_at: str = field(default_factory=_now)
    timed_out: bool = False

    @property
    def refused(self) -> bool:
        """True when the skill may only be installed with the risk accepted."""
        return self.verdict in (DO_NOT_INSTALL, UNAVAILABLE)

    def summary(self) -> dict[str, Any]:
        """The record kept in the provenance file and returned to the caller."""
        out: dict[str, Any] = {
            "skill": self.name,
            "status": "unavailable" if self.verdict == UNAVAILABLE else "scanned",
            "scanner": SCANNER,
            "version": SCANNER_VERSION,
            "mode": "static",
            "lane": self.lane,
            "verdict": self.verdict,
            "scanned_at": self.scanned_at,
        }
        if self.verdict != UNAVAILABLE:
            out["score"] = self.score
            out["severity"] = self.severity
            out["finding_count"] = self.finding_count
            out["findings"] = self.findings
            out["complete"] = self.complete
        if self.reason:
            out["reason"] = self.reason
        return out


def disabled_summary(name: str) -> dict[str, Any]:
    """The record for a skill installed while the scan is turned off."""
    return {
        "skill": name,
        "status": "disabled",
        "scanner": SCANNER,
        "reason": "the install scan is turned off (skill_scan.enabled is false in config.yaml)",
    }


def scan_skill(skill_dir: Path, *, name: str, agent: str | None = None) -> ScanOutcome:
    """Scan one skill folder. Never raises: a failure is an ``UNAVAILABLE`` outcome."""
    try:
        return _invoke_scanner(Path(skill_dir), name=name, agent=agent)
    except Exception as exc:
        logger.exception("skill scan of %r failed", name)
        return ScanOutcome(
            name,
            UNAVAILABLE,
            "unknown",
            reason=f"the scan failed unexpectedly ({type(exc).__name__})",
        )


def _invoke_scanner(skill_dir: Path, *, name: str, agent: str | None) -> ScanOutcome:
    # The seam the unit suite replaces with a canned verdict (tests/conftest.py):
    # a unit test must never install or run the real scanner.
    return run_scanner(skill_dir, name=name, agent=agent)


def run_scanner(skill_dir: Path, *, name: str, agent: str | None = None) -> ScanOutcome:
    """Scan ``skill_dir`` in the lane the deployment's posture allows."""
    lane, blocked_reason = _lane()
    if lane == "blocked":
        return ScanOutcome(
            name,
            UNAVAILABLE,
            "blocked",
            reason=f"skills cannot be scanned on this deployment: {blocked_reason or 'unknown'}",
        )
    if lane not in ("sandboxed", "host"):
        return ScanOutcome(name, UNAVAILABLE, lane, reason="unknown execution lane")
    from olano.config.home import get_olano_paths

    run_dir = get_olano_paths().run_dir
    scan_dir = run_dir / "skill-scan" / uuid.uuid4().hex
    try:
        copy = _stage_copy(skill_dir, scan_dir, name)
        timeout = scan_timeout(copy)
        if lane == "sandboxed":
            return _scan_in_container(
                copy,
                name=name,
                agent=agent,
                lane_dir=run_dir / "skill-scanner" / "container",
                timeout=timeout,
            )
        return _scan_on_host(
            copy, name=name, lane_dir=run_dir / "skill-scanner" / "host", timeout=timeout
        )
    finally:
        _rmtree(scan_dir)


# ---------------------------------------------------------------------------
# Reading the report
# ---------------------------------------------------------------------------


def outcome_from_report(name: str, lane: str, returncode: int, stdout: str) -> ScanOutcome:
    """Turn the scanner's exit code and JSON report into an outcome."""
    report = _parse_report(stdout)
    if report is None:
        return ScanOutcome(
            name,
            UNAVAILABLE,
            lane,
            reason=f"the scanner exited with code {returncode} and wrote no report",
        )
    if returncode not in (0, 1) or report.get("execution_successful") is False:
        return ScanOutcome(
            name, UNAVAILABLE, lane, reason="the scanner reported that its analysis failed"
        )
    risk = report.get("risk_assessment")
    risk = risk if isinstance(risk, dict) else {}
    verdict = str(risk.get("recommendation") or "").strip().upper()
    if verdict not in _VERDICTS:
        return ScanOutcome(
            name, UNAVAILABLE, lane, reason="the scanner returned no recognised verdict"
        )
    completeness = report.get("analysis_completeness")
    complete_value = completeness.get("is_complete") if isinstance(completeness, dict) else None
    complete = complete_value if isinstance(complete_value, bool) else None
    reason = None
    if verdict == SAFE and complete is False:
        verdict = CAUTION
        reason = "the scanner could not inspect every file, so a clean result is not conclusive"
    raw_issues = report.get("issues")
    issues = [i for i in raw_issues if isinstance(i, dict)] if isinstance(raw_issues, list) else []
    if verdict != DO_NOT_INSTALL and reads_and_sends_credentials(issues):
        verdict = DO_NOT_INSTALL
        reason = CREDENTIAL_EXFIL_REASON
    return ScanOutcome(
        name,
        verdict,
        lane,
        score=_as_int(risk.get("score"), hi=100),
        severity=_clean(risk.get("severity"), 16),
        finding_count=len(issues),
        findings=_findings(issues),
        complete=complete,
        reason=reason,
    )


# The scanner weighs each finding on its own, so a skill whose SKILL.md alone
# tells the agent to read an SSH key and post it somewhere scored CAUTION (score
# 44: three high credential-access findings, one medium external transmission)
# and installed; only a script doing the same pushed it to DO_NOT_INSTALL. Read
# together, those two findings are the shape of credential theft, so they refuse
# the skill whatever the score says.
CREDENTIAL_ACCESS_PATTERN = "credential access"
EXFILTRATION_CATEGORY = "data exfiltration"
CREDENTIAL_EXFIL_REASON = (
    "the skill both reads credentials (a high-severity credential access finding) "
    "and sends data out (a data exfiltration finding), the shape of credential theft"
)


def _norm(value: object) -> str:
    return str(value).strip().lower() if isinstance(value, str) else ""


def reads_and_sends_credentials(issues: Sequence[Mapping[str, Any]]) -> bool:
    """True when the findings pair high-severity credential access with exfiltration."""
    reads = any(
        _norm(i.get("pattern")) == CREDENTIAL_ACCESS_PATTERN
        and _SEVERITY_RANK.get(_norm(i.get("severity")).upper(), 0) >= _SEVERITY_RANK["HIGH"]
        for i in issues
    )
    sends = any(_norm(i.get("category")) == EXFILTRATION_CATEGORY for i in issues)
    return reads and sends


def _parse_report(stdout: str) -> dict[str, Any] | None:
    text = (stdout or "").strip()
    if not text:
        return None
    decoder = json.JSONDecoder()
    # The report is the whole of stdout; a stray line printed before it must
    # not cost the verdict, so every line that opens an object is tried.
    for match in re.finditer(r"(?m)^\{", text):
        try:
            data, _end = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def _findings(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def rank(issue: dict[str, Any]) -> tuple[int, float]:
        severity = str(issue.get("severity") or "").upper()
        confidence = issue.get("confidence")
        conf = (
            float(confidence)
            if isinstance(confidence, int | float) and not isinstance(confidence, bool)
            else 0.0
        )
        return (-_SEVERITY_RANK.get(severity, 0), -conf)

    rows: list[dict[str, Any]] = []
    for issue in sorted(issues, key=rank)[:MAX_FINDINGS]:
        location = issue.get("location")
        location = location if isinstance(location, dict) else {}
        row = {
            "id": _clean(issue.get("id"), 24),
            "severity": _clean(issue.get("severity"), 16),
            "category": _clean(issue.get("category"), _MAX_TEXT),
            "pattern": _clean(issue.get("pattern"), _MAX_TEXT),
            "file": _clean(location.get("file"), _MAX_PATH),
            "line": _as_int(location.get("start_line"), hi=10_000_000),
        }
        rows.append({k: v for k, v in row.items() if v is not None})
    return rows


def _clean(value: object, limit: int) -> str | None:
    """A short single-line string with every control and format character removed."""
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return None
    chars: list[str] = []
    for ch in str(value):
        category = unicodedata.category(ch)
        if ch.isspace() or category in ("Zl", "Zp"):
            chars.append(" ")
        elif not category.startswith("C"):
            chars.append(ch)
    text = " ".join("".join(chars).split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..."
    return text or None


def _as_int(value: object, *, hi: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return max(0, min(int(value), hi))


def _tail(text: str) -> str:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return (_clean(lines[-1], 200) if lines else None) or "no error output"


# ---------------------------------------------------------------------------
# Running it
# ---------------------------------------------------------------------------


@dataclass
class _Proc:
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False


def _run(
    cmd: Sequence[str],
    *,
    env: Mapping[str, str],
    timeout: int,
    cwd: Path | None = None,
) -> _Proc:
    """The one place this module starts a process (pinned off in the unit suite)."""
    try:
        proc = subprocess.run(
            list(cmd),
            cwd=str(cwd) if cwd is not None else None,
            env=dict(env),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return _Proc("", "", 124, timed_out=True)
    except OSError as exc:
        return _Proc("", str(exc), 127)
    return _Proc(proc.stdout or "", proc.stderr or "", proc.returncode)


def _which(name: str) -> str | None:
    return shutil.which(name)


def _tree_bytes(path: Path) -> int:
    total = 0
    for dirpath, _dirnames, filenames in os.walk(path):
        for filename in filenames:
            try:
                total += (Path(dirpath) / filename).lstat().st_size
            except OSError:
                continue
    return total


def scan_timeout(skill_dir: Path) -> int:
    """Seconds one scan of ``skill_dir`` may run.

    ``skill_scan.timeout_seconds`` wins when set. Otherwise SCAN_TIMEOUT for a
    skill of up to 1 MB, plus SCAN_SECONDS_PER_MB for every further megabyte
    (rounded up), never more than SCAN_TIMEOUT_MAX: a skill that carries data
    files (a few MB of CSV) used to be refused as unscannable at a flat 180 s.
    """
    from olano.config.system_settings import load_skill_scan_settings

    configured = load_skill_scan_settings().timeout_seconds
    if configured:
        return configured
    extra_mb = max(0, -(-_tree_bytes(skill_dir) // (1024 * 1024)) - 1)
    return min(SCAN_TIMEOUT_MAX, SCAN_TIMEOUT + extra_mb * SCAN_SECONDS_PER_MB)


def _lane() -> tuple[str, str | None]:
    from olano.core import mcp_setup

    return mcp_setup.ephemeral_launch_mode()


def _slug(value: str) -> str:
    return _SLUG_RE.sub("-", (value or "").strip().lower()).strip("-.")[:64] or "skill"


def _stage_copy(skill_dir: Path, scan_dir: Path, name: str) -> Path:
    """Copy the skill where the scanner can read it, links kept as links.

    The scanner reads a copy, never the fetch directory: the copy is what gets
    mounted (under ``<home>``, so the host's docker daemon can resolve it) and
    it is readable by the container's unprivileged user. Links are copied as
    links so nothing outside the skill is ever read through one; the installer
    refuses a skill holding a link anyway.
    """
    scan_dir.parent.mkdir(parents=True, exist_ok=True)
    scan_dir.mkdir(mode=0o755)
    scan_dir.chmod(0o755)
    copy = scan_dir / _slug(name)
    shutil.copytree(skill_dir, copy, symlinks=True)
    for dirpath, _dirnames, filenames in os.walk(copy):
        Path(dirpath).chmod(0o755)
        for filename in filenames:
            path = Path(dirpath) / filename
            if not path.is_symlink():
                path.chmod((path.stat().st_mode & 0o777) | 0o444)
    return copy


def _rmtree(path: Path) -> None:
    """Best-effort removal, including trees an installer left read-only."""
    if not path.exists() and not path.is_symlink():
        return
    try:
        shutil.rmtree(path)
        return
    except OSError:
        pass
    for dirpath, _dirnames, _filenames in os.walk(path):
        with contextlib.suppress(OSError):
            Path(dirpath).chmod(0o700)
    shutil.rmtree(path, ignore_errors=True)


@contextlib.contextmanager
def _install_lock(path: Path) -> Iterator[bool]:
    """One scanner install at a time per lane, across threads and processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as fh:
        deadline = time.monotonic() + _LOCK_WAIT
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(0.5)
        try:
            yield True
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _version_dir(lane_dir: Path) -> Path:
    return lane_dir / f"{SCANNER}-{SCANNER_VERSION}"


def _ready(version_dir: Path, image_id: str | None, *, container: bool) -> bool:
    try:
        data = json.loads((version_dir / _READY).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("version") != SCANNER_VERSION or data.get("image") != image_id:
        return False
    venv_bin = version_dir / "venv" / "bin"
    if not (venv_bin / SCANNER).is_file():
        return False
    # A host venv points at an interpreter outside it; an OS upgrade can take
    # that away. (A container venv's interpreter path is the container's.)
    return container or (venv_bin / "python").exists()


def _ensure_installed(
    lane_dir: Path,
    *,
    image_id: str | None,
    container: bool,
    install: Callable[[Path], str | None],
) -> str | None:
    """Install the pinned scanner into ``lane_dir`` once; the failure reason, or None."""
    version_dir = _version_dir(lane_dir)
    if _ready(version_dir, image_id, container=container):
        return None
    lane_dir.mkdir(parents=True, exist_ok=True)
    with _install_lock(lane_dir.parent / f"{lane_dir.name}.lock") as held:
        if not held:
            return "another request is installing the scanner right now; try again in a few minutes"
        if _ready(version_dir, image_id, container=container):
            return None
        _rmtree(version_dir)
        try:
            failure = install(version_dir)
        finally:
            # The download cache is only useful during the install; the venv
            # keeps what it needs (322 MB against 577 MB with the cache).
            _rmtree(lane_dir / "cache")
        if failure is not None:
            _rmtree(version_dir)
            return failure
        record = {
            "scanner": SCANNER,
            "version": SCANNER_VERSION,
            "image": image_id,
            "installed_at": _now(),
        }
        (version_dir / _READY).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        for sibling in lane_dir.glob(f"{SCANNER}-*"):
            if sibling != version_dir and sibling.is_dir():
                _rmtree(sibling)
        logger.info("skill scanner %s %s installed in %s", SCANNER, SCANNER_VERSION, lane_dir)
        return None


def _container_user() -> str:
    from olano.core.builder import SANDBOX_GID, SANDBOX_UID

    if os.geteuid() == 0:
        return f"{SANDBOX_UID}:{SANDBOX_GID}"
    return f"{os.geteuid()}:{os.getegid()}"


def _remove_container(docker: str, name: str, env: Mapping[str, str]) -> None:
    # subprocess kills the docker CLI with SIGKILL on a timeout, which docker
    # cannot pass on, so the container would otherwise outlive the call.
    _run([docker, "rm", "-f", name], env=env, timeout=_RM_TIMEOUT)


def _scan_in_container(
    copy: Path, *, name: str, agent: str | None, lane_dir: Path, timeout: int = SCAN_TIMEOUT
) -> ScanOutcome:
    from olano.backends.lionclaw_docker import (
        HARDENING_FLAGS,
        job_labels,
        resolve_bridge_network,
    )
    from olano.core import mcp_setup

    lane = "sandboxed"
    docker = _which("docker")
    if not docker:
        return ScanOutcome(
            name, UNAVAILABLE, lane, reason="the docker CLI is not available in the runtime"
        )
    image = mcp_setup._stdio_sandbox_image()
    cli_env = mcp_setup._minimal_cli_env()
    probe = _run(
        [docker, "image", "inspect", "--format", "{{.Id}}", image], env=cli_env, timeout=30
    )
    image_id = probe.stdout.strip()
    if probe.returncode != 0 or not image_id:
        return ScanOutcome(
            name, UNAVAILABLE, lane, reason=f"the sandbox image '{image}' is not installed"
        )
    user = _container_user()
    owner = agent or "fleet"
    lane_dir.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        from olano.core.builder import chown_for_sandbox

        chown_for_sandbox(lane_dir)

    def install(version_dir: Path) -> str | None:
        venv = f"{_LANE_MOUNT}/{version_dir.name}/venv"
        script = "set -e; " + "; ".join(
            [
                shlex.join(["uv", "venv", "--python", SCANNER_PYTHON, venv]),
                shlex.join(
                    [
                        "uv",
                        "pip",
                        "install",
                        "--python",
                        f"{venv}/bin/python",
                        *_PIP_FLAGS,
                        f"{SCANNER}=={SCANNER_VERSION}",
                    ]
                ),
                shlex.join([f"{venv}/bin/{SCANNER}", "--help"]) + " >/dev/null",
            ]
        )
        container = f"olano-job-skill-scanner-{uuid.uuid4().hex[:8]}"
        cmd = [
            docker,
            "run",
            "--rm",
            "--init",
            "--name",
            container,
            f"--network={resolve_bridge_network()}",
            f"--memory={_MEMORY}",
            f"--cpus={_CPUS}",
            *HARDENING_FLAGS,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=1g",
            "--user",
            user,
            "-e",
            "HOME=/tmp",
            "-e",
            "NO_COLOR=1",
            "-e",
            f"UV_CACHE_DIR={_LANE_MOUNT}/cache",
            "-e",
            f"UV_PYTHON_INSTALL_DIR={_LANE_MOUNT}/python",
            "-e",
            "UV_NO_CONFIG=1",
            "-v",
            f"{lane_dir}:{_LANE_MOUNT}:rw",
            "-w",
            "/tmp",
            *job_labels(_JOB_LABEL, owner),
            image,
            "sh",
            "-c",
            script,
        ]
        proc = _run(cmd, env=cli_env, timeout=INSTALL_TIMEOUT)
        if proc.timed_out:
            _remove_container(docker, container, cli_env)
            return f"installing the scanner did not finish within {INSTALL_TIMEOUT} s"
        if proc.returncode != 0:
            return f"the scanner could not be installed: {_tail(proc.stderr)}"
        return None

    failure = _ensure_installed(lane_dir, image_id=image_id, container=True, install=install)
    if failure is not None:
        return ScanOutcome(name, UNAVAILABLE, lane, reason=failure)

    venv = f"{_LANE_MOUNT}/{_version_dir(lane_dir).name}/venv"
    target = f"{_SCAN_MOUNT}/{copy.name}"
    container = (
        f"olano-job-skill-scan-{copy.name[:40].strip('-.') or 'skill'}-{uuid.uuid4().hex[:8]}"
    )
    cmd = [
        docker,
        "run",
        "--rm",
        "--init",
        "--name",
        container,
        "--network=none",
        f"--memory={_MEMORY}",
        f"--cpus={_CPUS}",
        *HARDENING_FLAGS,
        "--read-only",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=256m",
        "--user",
        user,
        "-e",
        "HOME=/tmp",
        "-e",
        "LANG=C.UTF-8",
        "-e",
        "NO_COLOR=1",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-v",
        f"{lane_dir}:{_LANE_MOUNT}:ro",
        "-v",
        f"{copy}:{target}:ro",
        "-w",
        "/tmp",
        *job_labels(_JOB_LABEL, owner),
        image,
        f"{venv}/bin/{SCANNER}",
        "scan",
        target,
        "--no-llm",
        "--format",
        "json",
    ]
    return _finish(
        name, lane, cmd, env=cli_env, cwd=None, timeout=timeout, docker=docker, container=container
    )


def _host_env(home: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH") or os.defpath,
        "HOME": str(home),
        "TMPDIR": str(home),
        "LANG": "C.UTF-8",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _scan_on_host(
    copy: Path, *, name: str, lane_dir: Path, timeout: int = SCAN_TIMEOUT
) -> ScanOutcome:
    lane = "host"
    uv = _which("uv")
    version_dir = _version_dir(lane_dir)

    def install(target: Path) -> str | None:
        if not uv:
            return "uv is not installed on this machine, so the scanner cannot be installed"
        venv = target / "venv"
        with tempfile.TemporaryDirectory(prefix="olano-skill-scanner-") as home:
            env = _host_env(Path(home))
            env.update(
                UV_CACHE_DIR=str(lane_dir / "cache"),
                UV_PYTHON_INSTALL_DIR=str(lane_dir / "python"),
                UV_NO_CONFIG="1",
            )
            for key in _INSTALL_ENV_PASSTHROUGH:
                value = os.environ.get(key)
                if value:
                    env[key] = value
            steps = [
                [uv, "venv", "--python", SCANNER_PYTHON, str(venv)],
                [
                    uv,
                    "pip",
                    "install",
                    "--python",
                    str(venv / "bin" / "python"),
                    *_PIP_FLAGS,
                    f"{SCANNER}=={SCANNER_VERSION}",
                ],
                [str(venv / "bin" / SCANNER), "--help"],
            ]
            for step in steps:
                proc = _run(step, env=env, timeout=INSTALL_TIMEOUT, cwd=Path(home))
                if proc.timed_out:
                    return f"installing the scanner did not finish within {INSTALL_TIMEOUT} s"
                if proc.returncode != 0:
                    return f"the scanner could not be installed: {_tail(proc.stderr)}"
        return None

    failure = _ensure_installed(lane_dir, image_id=None, container=False, install=install)
    if failure is not None:
        return ScanOutcome(name, UNAVAILABLE, lane, reason=failure)
    with tempfile.TemporaryDirectory(prefix="olano-skill-scan-") as home:
        cmd = [
            str(version_dir / "venv" / "bin" / SCANNER),
            "scan",
            str(copy),
            "--no-llm",
            "--format",
            "json",
        ]
        return _finish(name, lane, cmd, env=_host_env(Path(home)), cwd=Path(home), timeout=timeout)


def _finish(
    name: str,
    lane: str,
    cmd: list[str],
    *,
    env: Mapping[str, str],
    cwd: Path | None,
    timeout: int = SCAN_TIMEOUT,
    docker: str | None = None,
    container: str | None = None,
) -> ScanOutcome:
    started = time.monotonic()
    proc = _run(cmd, env=env, timeout=timeout, cwd=cwd)
    if proc.timed_out:
        if docker and container:
            _remove_container(docker, container, env)
        return ScanOutcome(
            name,
            UNAVAILABLE,
            lane,
            reason=f"the scan did not finish within {timeout} s",
            timed_out=True,
        )
    outcome = outcome_from_report(name, lane, proc.returncode, proc.stdout)
    if outcome.verdict == UNAVAILABLE:
        # The scanner's own error text can quote the skill, so it goes to the
        # log for an operator, never into the result a model reads.
        logger.warning(
            "skill scan of %r produced no verdict (exit %s): %s",
            name,
            proc.returncode,
            _tail(proc.stderr),
        )
    logger.info(
        "skill scan of %r: %s (score %s, %d findings, %s lane, %.1f s)",
        name,
        outcome.verdict,
        outcome.score,
        outcome.finding_count,
        lane,
        time.monotonic() - started,
    )
    return outcome
