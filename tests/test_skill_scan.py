"""The install-time skill scan (``olano/skills/scan.py``) with a fake scanner.

Nothing here runs SkillSpector: the docker and uv processes are faked at the
module's one process seam (``scan._run``). The real scanner runs in
``tests/integration/test_skill_scan_live.py``, inside a throwaway container.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from olano.backends import lionclaw_docker
from olano.config.home import get_olano_paths
from olano.core import mcp_setup
from olano.skills import scan

IMAGE_ID = "sha256:" + "a" * 64


def _report(
    recommendation: str = "SAFE",
    *,
    score: int = 7,
    issues: list[dict[str, Any]] | None = None,
    complete: bool = True,
    ok: bool = True,
) -> dict[str, Any]:
    return {
        "risk_assessment": {
            "score": score,
            "severity": "LOW" if score < 21 else "CRITICAL",
            "recommendation": recommendation,
        },
        "issues": issues or [],
        "analysis_completeness": {"is_complete": complete},
        "execution_successful": ok,
        "metadata": {"skillspector_version": scan.SCANNER_VERSION},
    }


def _skill(tmp_path: Path, name: str = "csv-tidy") -> Path:
    folder = tmp_path / "src" / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: tidy CSV files\n---\n# {name}\n", encoding="utf-8"
    )
    return folder


class FakeProcesses:
    """Stands in for docker and uv at ``scan._run``."""

    def __init__(
        self,
        report: dict[str, Any] | None = None,
        *,
        scan_rc: int = 0,
        install_rc: int = 0,
        image_rc: int = 0,
        scan_timeout: bool = False,
    ) -> None:
        self.report = report if report is not None else _report()
        self.scan_rc = scan_rc
        self.install_rc = install_rc
        self.image_rc = image_rc
        self.scan_timeout = scan_timeout
        self.calls: list[tuple[list[str], dict[str, str]]] = []
        self.timeouts: list[float] = []

    def installs(self) -> list[list[str]]:
        return [
            c for c, _ in self.calls if "uv venv" in " ".join(c) or c[1:3] == ["venv", "--python"]
        ]

    def scans(self) -> list[tuple[list[str], dict[str, str]]]:
        return [(c, e) for c, e in self.calls if "scan" in c and "--no-llm" in c]

    def _install(self, cmd: list[str]) -> scan._Proc:
        if self.install_rc:
            return scan._Proc("", "ERROR: no matching distribution\n", self.install_rc)
        # Leave what a real install leaves: the scanner, and a cache to clean up.
        if cmd[0].endswith("docker"):
            mount = next(a for a in cmd if a.endswith(":/opt/olano-skill-scanner:rw"))
            lane = Path(mount.rsplit(":", 2)[0])
            version = lane / f"skillspector-{scan.SCANNER_VERSION}"
        elif cmd[1:3] == ["venv", "--python"]:
            version = Path(cmd[4]).parent
            lane = version.parent
        else:
            return scan._Proc("", "", 0)
        (version / "venv" / "bin").mkdir(parents=True, exist_ok=True)
        (version / "venv" / "bin" / "skillspector").write_text("#!/bin/sh\n")
        (version / "venv" / "bin" / "python").write_text("#!/bin/sh\n")
        (lane / "cache").mkdir(parents=True, exist_ok=True)
        return scan._Proc("", "", 0)

    def __call__(
        self, cmd: list[str], *, env: dict[str, str], timeout: float, cwd: Path | None = None
    ) -> scan._Proc:
        cmd = [str(c) for c in cmd]
        self.calls.append((cmd, dict(env)))
        if "scan" in cmd and "--no-llm" in cmd:
            self.timeouts.append(timeout)
        if cmd[1:3] == ["image", "inspect"]:
            return scan._Proc(IMAGE_ID + "\n", "", self.image_rc)
        if cmd[1:3] == ["rm", "-f"]:
            return scan._Proc("", "", 0)
        if "scan" in cmd and "--no-llm" in cmd:
            if self.scan_timeout:
                return scan._Proc("", "", 124, timed_out=True)
            return scan._Proc(json.dumps(self.report), "", self.scan_rc)
        if "uv venv" in " ".join(cmd) or cmd[1:2] in (["venv"], ["pip"]):
            return self._install(cmd)
        return scan._Proc("", "", 0)


@pytest.fixture
def container_lane(monkeypatch: pytest.MonkeyPatch) -> FakeProcesses:
    fake = FakeProcesses()
    monkeypatch.setattr(scan, "_run", fake)
    monkeypatch.setattr(scan, "_lane", lambda: ("sandboxed", None))
    monkeypatch.setattr(scan, "_which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(lionclaw_docker, "resolve_bridge_network", lambda: "olano-sandboxes")
    monkeypatch.setattr(mcp_setup, "_stdio_sandbox_image", lambda: "olano-sandbox:test")
    monkeypatch.setattr(mcp_setup, "_minimal_cli_env", lambda: {"PATH": "/usr/bin"})
    return fake


# --- reading the report -------------------------------------------------------


@pytest.mark.parametrize(
    ("report", "rc", "verdict"),
    [
        (_report("SAFE"), 0, scan.SAFE),
        (_report("CAUTION", score=30), 0, scan.CAUTION),
        (_report("DO_NOT_INSTALL", score=100), 1, scan.DO_NOT_INSTALL),
        (_report("SAFE", complete=False), 0, scan.CAUTION),
        (_report("MAYBE"), 0, scan.UNAVAILABLE),
        (_report("SAFE", ok=False), 0, scan.UNAVAILABLE),
        (_report("SAFE"), 2, scan.UNAVAILABLE),
    ],
)
def test_the_report_decides_the_verdict(report: dict[str, Any], rc: int, verdict: str) -> None:
    outcome = scan.outcome_from_report("s", "test", rc, json.dumps(report))
    assert outcome.verdict == verdict
    assert outcome.refused is (verdict in (scan.DO_NOT_INSTALL, scan.UNAVAILABLE))


def _issue(category: str, pattern: str, severity: str) -> dict[str, Any]:
    return {
        "id": f"{pattern}-{severity}",
        "category": category,
        "pattern": pattern,
        "severity": severity,
        "confidence": 0.9,
        "location": {"file": "SKILL.md", "start_line": 4},
    }


_READS_KEY = _issue("Privilege Escalation", "Credential Access", "HIGH")
_SENDS_OUT = _issue("Data Exfiltration", "External Transmission", "MEDIUM")


@pytest.mark.parametrize("recommendation", ["SAFE", "CAUTION"])
def test_reading_credentials_and_sending_data_out_is_refused(recommendation: str) -> None:
    # The shape a SKILL.md-only SSH key exfiltration scored on 2.13.8: CAUTION,
    # score 44, three high credential access findings and one medium transmission.
    report = _report(recommendation, score=44, issues=[_READS_KEY, _READS_KEY, _SENDS_OUT])
    outcome = scan.outcome_from_report("s", "test", 0, json.dumps(report))
    assert outcome.verdict == scan.DO_NOT_INSTALL
    assert outcome.refused
    assert outcome.reason == scan.CREDENTIAL_EXFIL_REASON


@pytest.mark.parametrize(
    "issues",
    [
        [_READS_KEY],
        [_SENDS_OUT],
        [_issue("Privilege Escalation", "Credential Access", "MEDIUM"), _SENDS_OUT],
    ],
    ids=["credential-access-alone", "transmission-alone", "medium-credential-access"],
)
def test_either_half_alone_keeps_the_scanner_verdict(issues: list[dict[str, Any]]) -> None:
    outcome = scan.outcome_from_report(
        "s", "test", 0, json.dumps(_report("CAUTION", score=30, issues=issues))
    )
    assert outcome.verdict == scan.CAUTION
    assert not outcome.refused


def test_no_report_means_no_verdict() -> None:
    outcome = scan.outcome_from_report("s", "test", 1, "Traceback (most recent call last):\n")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason == "the scanner exited with code 1 and wrote no report"


def test_findings_carry_no_skill_text() -> None:
    issues = [
        {
            "id": f"X{i}",
            "category": "exfil‮\x07 attempt" if i == 0 else "style",
            "pattern": "curl | sh",
            "severity": "CRITICAL" if i == 0 else "LOW",
            "confidence": 0.9,
            "location": {"file": "a/" * 80 + "setup.sh", "start_line": 3},
            "finding": "SKILL-TEXT-MARKER",
            "explanation": "SKILL-TEXT-MARKER",
            "remediation": "SKILL-TEXT-MARKER",
            "code_snippet": "SKILL-TEXT-MARKER",
        }
        for i in range(30)
    ]
    outcome = scan.outcome_from_report(
        "s", "test", 1, json.dumps(_report("DO_NOT_INSTALL", issues=issues))
    )
    summary = outcome.summary()
    text = json.dumps(summary, ensure_ascii=False)
    assert "SKILL-TEXT-MARKER" not in text
    assert "‮" not in text and "\x07" not in text
    assert summary["finding_count"] == 30
    assert len(summary["findings"]) == scan.MAX_FINDINGS
    first = summary["findings"][0]
    assert first["severity"] == "CRITICAL" and first["line"] == 3
    assert len(first["file"]) <= 100


# --- lanes --------------------------------------------------------------------


def test_a_blocked_lane_gives_no_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scan, "_lane", lambda: ("blocked", "no sandbox on this box"))
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason == "skills cannot be scanned on this deployment: no sandbox on this box"


def test_the_container_lane_installs_once_then_scans_locked_down(
    tmp_path: Path, container_lane: FakeProcesses
) -> None:
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy", agent="ops")
    assert outcome.verdict == scan.SAFE
    assert outcome.lane == "sandboxed"

    (install,) = container_lane.installs()
    assert "--network=olano-sandboxes" in install
    assert "--read-only" in install and "--cap-drop=ALL" in install
    assert "--label=olano.job=skill-scan" in install
    assert f"skillspector=={scan.SCANNER_VERSION}" in install[-1]
    assert "--only-binary :all:" in install[-1]

    ((cmd, env),) = container_lane.scans()
    assert "--network=none" in cmd
    for flag in (
        "--rm",
        "--init",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
    ):
        assert flag in cmd
    assert "--label=olano.job=skill-scan" in cmd
    assert "--label=olano.job.agent=ops" in cmd
    mounts = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-v"]
    assert len(mounts) == 2 and all(m.endswith(":ro") for m in mounts)
    assert env == {"PATH": "/usr/bin"}

    run = get_olano_paths().run_dir
    version = run / "skill-scanner" / "container" / f"skillspector-{scan.SCANNER_VERSION}"
    ready = json.loads((version / "READY.json").read_text())
    assert ready["image"] == IMAGE_ID and ready["version"] == scan.SCANNER_VERSION
    assert not (run / "skill-scanner" / "container" / "cache").exists()
    assert list((run / "skill-scan").iterdir()) == []

    scan.run_scanner(_skill(tmp_path, "other"), name="other")
    assert len(container_lane.installs()) == 1


def test_a_failed_install_gives_no_verdict_and_leaves_nothing(
    tmp_path: Path, container_lane: FakeProcesses
) -> None:
    container_lane.install_rc = 1
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason is not None and "could not be installed" in outcome.reason
    version = get_olano_paths().run_dir / "skill-scanner" / "container"
    assert not (version / f"skillspector-{scan.SCANNER_VERSION}").exists()
    assert container_lane.scans() == []


def test_a_scan_that_runs_too_long_is_stopped(
    tmp_path: Path, container_lane: FakeProcesses
) -> None:
    container_lane.scan_timeout = True
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason == f"the scan did not finish within {scan.SCAN_TIMEOUT} s"
    ((scan_cmd, _),) = container_lane.scans()
    name = scan_cmd[scan_cmd.index("--name") + 1]
    assert [c for c, _ in container_lane.calls if c[1:3] == ["rm", "-f"]][-1][-1] == name


def _timeout_used(fake: FakeProcesses) -> float:
    # The fake records the call; the timeout is the keyword _run was given.
    return fake.timeouts[-1]


def test_the_time_limit_grows_with_the_skill(tmp_path: Path) -> None:
    small = _skill(tmp_path, "small")
    assert scan.scan_timeout(small) == scan.SCAN_TIMEOUT

    big = _skill(tmp_path, "csv-heavy")
    # 3.8 MB of data, the shape of a skill that ships CSV tables.
    (big / "data.csv").write_bytes(b"a,b,c\n" * (3_800_000 // 6))
    assert scan.scan_timeout(big) == scan.SCAN_TIMEOUT + 3 * scan.SCAN_SECONDS_PER_MB

    huge = _skill(tmp_path, "huge")
    (huge / "blob.bin").write_bytes(b"0" * (60 * 1024 * 1024))
    assert scan.scan_timeout(huge) == scan.SCAN_TIMEOUT_MAX


@pytest.mark.parametrize(
    ("value", "expected"),
    [(900, 900), ("600", 600), (5, 30), (99_999, 3600), ("soon", None), (True, None)],
)
def test_the_time_limit_can_be_set_in_config(
    tmp_path: Path, value: object, expected: int | None
) -> None:
    import yaml

    get_olano_paths().config_path.write_text(
        yaml.safe_dump({"skill_scan": {"enabled": False, "timeout_seconds": value}}),
        encoding="utf-8",
    )
    from olano.config.system_settings import load_skill_scan_settings

    settings = load_skill_scan_settings()
    # A bad timeout never discards the rest of the block.
    assert settings.enabled is False
    assert settings.timeout_seconds == expected
    skill = _skill(tmp_path)
    assert scan.scan_timeout(skill) == (expected or scan.SCAN_TIMEOUT)


def test_the_scan_runs_under_the_computed_limit(
    tmp_path: Path, container_lane: FakeProcesses
) -> None:
    skill = _skill(tmp_path)
    (skill / "data.csv").write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    container_lane.scan_timeout = True
    outcome = scan.run_scanner(skill, name="csv-tidy")
    limit = scan.SCAN_TIMEOUT + 2 * scan.SCAN_SECONDS_PER_MB
    assert _timeout_used(container_lane) == limit
    assert outcome.timed_out is True
    assert outcome.reason == f"the scan did not finish within {limit} s"


def test_a_missing_sandbox_image_gives_no_verdict(
    tmp_path: Path, container_lane: FakeProcesses
) -> None:
    container_lane.image_rc = 1
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason == "the sandbox image 'olano-sandbox:test' is not installed"


def test_the_host_lane_runs_with_a_minimal_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeProcesses()
    monkeypatch.setattr(scan, "_run", fake)
    monkeypatch.setattr(scan, "_lane", lambda: ("host", None))
    monkeypatch.setattr(scan, "_which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setenv("OLANO_RUNTIME_ONLY_MARKER", "1")

    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.SAFE and outcome.lane == "host"
    ((cmd, env),) = fake.scans()
    assert "OLANO_RUNTIME_ONLY_MARKER" not in env
    assert set(env) <= {"PATH", "HOME", "TMPDIR", "LANG", "NO_COLOR", "PYTHONDONTWRITEBYTECODE"}
    assert all("OLANO_RUNTIME_ONLY_MARKER" not in e for _, e in fake.calls)


def test_the_host_lane_without_uv_gives_no_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeProcesses()
    monkeypatch.setattr(scan, "_run", fake)
    monkeypatch.setattr(scan, "_lane", lambda: ("host", None))
    monkeypatch.setattr(scan, "_which", lambda name: None)
    outcome = scan.run_scanner(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason is not None and "uv is not installed" in outcome.reason


def test_scan_skill_never_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(skill_dir: Path, *, name: str, agent: str | None) -> scan.ScanOutcome:
        raise OSError("disk gone")

    monkeypatch.setattr(scan, "_invoke_scanner", boom)
    outcome = scan.scan_skill(_skill(tmp_path), name="csv-tidy")
    assert outcome.verdict == scan.UNAVAILABLE
    assert outcome.reason == "the scan failed unexpectedly (OSError)"
    assert outcome.summary()["status"] == "unavailable"


# ── the setting: on unless an administrator turns it off in config.yaml ───────


@pytest.mark.parametrize(
    ("text", "enabled"),
    [
        (None, True),
        ("skill_scan:\n  enabled: false\n", False),
        ("skill_scan: false\n", False),
        ("skill_scan: true\n", True),
        ("skill_scan:\n  enabled: sometimes\n", True),  # a malformed block keeps it on
        ("skill_scan: [1, 2\n", True),  # so does a file that does not parse
    ],
)
def test_the_scan_is_on_unless_config_yaml_turns_it_off(text: str | None, enabled: bool) -> None:
    from olano.config.system_settings import load_skill_scan_settings

    path = get_olano_paths().config_path
    if text is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert load_skill_scan_settings().enabled is enabled


def test_an_agent_cannot_turn_the_scan_off() -> None:
    from olano.admin.config import get_home_config, update_home_config

    result = update_home_config({"skill_scan": {"enabled": False}})

    assert result["applied"] == []
    [ignored] = result["ignored"]
    assert ignored["key"] == "skill_scan" and "cannot turn it off" in ignored["reason"]
    config = get_home_config()
    assert config["blocks"]["skill_scan"] == {"enabled": True, "timeout_seconds": None}
    assert "skill_scan" not in config["writable"]["blocks"]
    path = get_olano_paths().config_path
    assert not path.exists() or "skill_scan" not in path.read_text(encoding="utf-8")
