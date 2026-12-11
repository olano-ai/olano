"""A skill that installs is a skill that loads.

The installer used to accept any SKILL.md olano's lenient listing could read,
and that listing falls back to a line parser when the YAML is invalid. The
agent's skills scan (deepagents' ``SkillsMiddleware``) parses strictly and skips
such a skill: it installed cleanly and then never reached any agent's prompt,
with one log line as the only trace. The real case was ``browser-use``, whose
unquoted ``description:`` held ``tools: one-shot``, which YAML reads as a second
mapping on one line.

These tests pin the one strict definition to deepagents, the installer's refusal,
and every surface that reports a skipped skill.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from olano.admin import skills as admin_skills
from olano.skills.loader import (
    discover_skills,
    parse_skill_frontmatter_strict,
    skill_load_error,
)

BROWSER_USE_SHAPE = (
    "---\n"
    "name: x\n"
    "category: web\n"
    "description: How to drive the browser tools: one-shot captures vs sessions.\n"
    "---\n\nBody.\n"
)

_CASES: list[tuple[str, str]] = [
    ("valid", "---\nname: x\ndescription: Does x\n---\nBody.\n"),
    ("unquoted colon", BROWSER_USE_SHAPE),
    ("quoted colon", '---\nname: x\ndescription: "Use it: like this"\n---\nBody.\n'),
    ("no frontmatter", "# x\n\nJust a heading.\n"),
    ("leading blank line", "\n---\nname: x\ndescription: d\n---\nBody.\n"),
    ("unterminated", "---\nname: x\ndescription: d\n"),
    ("invalid yaml", "---\nname: [x\ndescription: d\n---\n"),
    ("tab indent", "---\nname: x\n\tdescription: d\n---\n"),
    ("a list", "---\n- a\n- b\n---\n"),
    ("a scalar", "---\njust words\n---\n"),
    ("no description", "---\nname: x\n---\n"),
    ("blank description", "---\nname: x\ndescription: '   '\n---\n"),
    ("null name", "---\nname:\ndescription: d\n---\n"),
    ("numeric name", "---\nname: 42\ndescription: d\n---\n"),
    ("crlf", "---\r\nname: x\r\ndescription: d\r\n---\r\n"),
    ("byte order mark", "﻿---\nname: x\ndescription: d\n---\n"),
    ("too large", "---\nname: x\ndescription: d\n---\n" + "a" * (10 * 1024 * 1024)),
]


@pytest.mark.parametrize("text", [t for _, t in _CASES], ids=[c for c, _ in _CASES])
def test_strict_parse_agrees_with_deepagents(text: str) -> None:
    skills_module = pytest.importorskip("deepagents.middleware.skills")

    upstream_loads = skills_module._parse_skill_metadata(text, "x/SKILL.md", "x") is not None
    assert (skill_load_error(text) is None) == upstream_loads


def test_a_yaml_error_names_the_file_line_and_the_fix() -> None:
    reason = skill_load_error(BROWSER_USE_SHAPE)

    assert reason is not None
    # Line 4 of the file (the opening `---` is line 1), at the second colon.
    assert "line 4, column 44" in reason
    assert "mapping values are not allowed here" in reason
    assert "must be quoted" in reason


def test_the_line_counts_from_the_file_even_after_blank_lines_in_the_fence() -> None:
    text = "---\n\nname: x\ndescription: a: b\n---\n"
    reason = skill_load_error(text)
    assert reason is not None and "line 4" in reason


def test_missing_fields_are_named() -> None:
    assert "missing: description" in str(skill_load_error("---\nname: x\n---\n"))
    assert "missing: name and description" in str(skill_load_error("---\ncategory: y\n---\n"))


def test_strict_parse_returns_the_fields() -> None:
    data, reason = parse_skill_frontmatter_strict(
        '---\nname: " x "\ndescription: "Use it: like this"\ntier: subagent\n---\n'
    )
    assert reason is None
    assert data == {"name": "x", "description": "Use it: like this", "tier": "subagent"}


# ── discover_skills reports it, and keeps listing the skill ─────────────────


def _write(root: Path, folder: str, text: str) -> Path:
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
    return skill_dir


def test_discover_skills_reports_a_skill_the_agent_would_skip(tmp_path: Path) -> None:
    _write(tmp_path, "good", "---\nname: good\ndescription: Works.\n---\nBody.\n")
    _write(tmp_path, "x", BROWSER_USE_SHAPE)

    by_folder = {Path(s["location"]).parent.name: s for s in discover_skills(tmp_path)}

    assert by_folder["good"]["load_error"] is None
    # Still listed, so every surface can name it, never silently dropped.
    assert "line 4, column 44" in by_folder["x"]["load_error"]
    assert by_folder["x"]["spec_error"] is None


def test_every_built_in_skill_loads() -> None:
    """``browser-use`` shipped with invalid YAML and was skipped on every agent."""
    built_in = Path(__file__).resolve().parents[1] / "olano" / "skills" / "built_in"
    broken = {s["location"]: s["load_error"] for s in discover_skills(built_in)}
    assert {k: v for k, v in broken.items() if v} == {}


# ── the installer refuses it ────────────────────────────────────────────────


class _FakePaths:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.vault_dir = root / "vault"

    @property
    def managed_skills_dir(self) -> Path:
        return self.root / "skills"

    def agent_workspace_dir(self, agent: str) -> Path:
        return self.root / "agents" / agent / "workspace"


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "home"
    (root / "skills").mkdir(parents=True)
    monkeypatch.setattr(admin_skills, "get_olano_paths", lambda *a, **k: _FakePaths(root))
    return root


def test_install_refuses_invalid_yaml_and_says_where(home: Path, tmp_path: Path) -> None:
    source = _write(
        tmp_path / "src", "browser-use", BROWSER_USE_SHAPE.replace("name: x", "name: browser-use")
    )

    with pytest.raises(ValueError) as caught:
        admin_skills.install_skill(source)

    message = str(caught.value)
    assert "Not installed" in message
    assert "line 4, column 44" in message
    assert "must be quoted" in message
    assert not (home / "skills" / "browser-use").exists()


def test_install_refuses_a_skill_without_frontmatter(home: Path, tmp_path: Path) -> None:
    """The lenient listing reads an H1 as the name; the agent loads nothing."""
    source = _write(tmp_path / "src", "legacy", "# Legacy\n\nA description line.\n")

    with pytest.raises(ValueError, match="no YAML frontmatter"):
        admin_skills.install_skill(source)
    assert list((home / "skills").iterdir()) == []


def test_install_accepts_the_quoted_fix(home: Path, tmp_path: Path) -> None:
    fixed = BROWSER_USE_SHAPE.replace("name: x", "name: browser-use").replace(
        "description: How to drive the browser tools: one-shot captures vs sessions.",
        'description: "How to drive the browser tools: one-shot captures vs sessions."',
    )
    source = _write(tmp_path / "src", "browser-use", fixed)

    result = admin_skills.install_skill(source)

    (installed,) = discover_skills(home / "skills")
    assert result["name"] == "browser-use"
    assert installed["load_error"] is None
    assert (
        installed["description"] == "How to drive the browser tools: one-shot captures vs sessions."
    )


def test_create_skill_quotes_a_description_holding_a_colon(home: Path) -> None:
    """``create_skill`` wrote ``description: {description}`` verbatim, so any
    description with ``: `` minted the same unloadable skill."""
    result = admin_skills.create_skill(
        "Report Writer", "Writes reports: weekly, monthly and ad hoc.", "Body."
    )

    text = Path(result["path"]).read_text(encoding="utf-8")
    assert skill_load_error(text) is None
    (found,) = discover_skills(home / "skills")
    assert found["description"] == "Writes reports: weekly, monthly and ad hoc."


# ── the boot alert ──────────────────────────────────────────────────────────


def test_boot_puts_an_unloadable_skill_on_the_bell_and_clears_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import olano.runtime.notifications as notifications
    from olano.config.agent_config import AgentConfig
    from olano.config.workspace import get_workspace
    from olano.runtime.server import _report_skill_load_errors

    raised: list[dict] = []
    resolved: list[str] = []
    monkeypatch.setattr(notifications, "notify", lambda **kw: raised.append(kw) or None)
    monkeypatch.setattr(notifications, "resolve", lambda key: resolved.append(key) or True)

    ws = tmp_path / "ws"
    skill_dir = _write(ws / "skills", "x", BROWSER_USE_SHAPE)
    config = AgentConfig(name="maria", model="fake:instant", workspace=str(ws))
    workspace = get_workspace(str(ws))

    _report_skill_load_errors("maria", config, workspace)
    assert len(raised) == 1
    assert raised[0]["dedupe_key"] == "skills_load_error:maria"
    assert "x/:" in raised[0]["body"] and "line 4, column 44" in raised[0]["body"]

    (skill_dir / "SKILL.md").write_text(
        '---\nname: x\ndescription: "Fixed: now quoted."\n---\nBody.\n', encoding="utf-8"
    )
    _report_skill_load_errors("maria", config, workspace)
    assert len(raised) == 1
    assert resolved == ["skills_load_error:maria"]


def test_dashboard_catalog_rows_carry_the_reason(tmp_path: Path) -> None:
    """``annotate`` copies the discovered row, so the skills API serves it too."""
    from olano.config.workspace import get_workspace
    from olano.skills import browse

    ws = tmp_path / "ws"
    _write(ws / "skills", "x", BROWSER_USE_SHAPE)
    rows = browse.annotate(discover_skills(ws / "skills"), None, get_workspace(str(ws)))
    assert "line 4, column 44" in rows[0]["load_error"]
