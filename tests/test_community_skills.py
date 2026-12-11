"""Installing Agent Skills from a public Git repository (`olano/skills/community.py`).

The clone is the one network step, so most tests replace it with a copy of a
local fixture repository; everything after it (discovery, the license gate, the
real `install_skill` copy, provenance) runs for real. The tests of the fetch
itself (branch, tag, full commit id) run the real git against a local bare
repository.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import olano.skills.community as community
from olano.skills import scan as skill_scan
from olano.skills.community import (
    PROVENANCE_FILENAME,
    CommunitySkillError,
    SkillScanRefused,
    install_repo_skills,
    list_repo_skills,
    parse_skill_frontmatter,
    parse_source,
)

MIT = "MIT License\n\nCopyright (c) 2026 Someone\n\nPermission is hereby granted, free of charge\n"
GPL = "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"


def _skill(folder: Path, name: str, *, license_field: str | None = None) -> None:
    (folder / "scripts").mkdir(parents=True)
    extra = f"license: {license_field}\n" if license_field else ""
    (folder / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Does {name}\n{extra}---\n\nBody.\n", encoding="utf-8"
    )
    (folder / "scripts" / "run.py").write_text("print('hi')\n", encoding="utf-8")


@pytest.fixture
def home(monkeypatch, tmp_path) -> Path:
    home = tmp_path / "home"
    monkeypatch.setenv("LIONCLAW_HOME", str(home))
    return home


@pytest.fixture
def fake_repo(monkeypatch, tmp_path):
    """Build a repository on disk and make `_clone` copy it instead of fetching."""
    repo = tmp_path / "upstream"
    repo.mkdir()
    cloned: list[community.RepoSource] = []

    def _fake_clone(source: community.RepoSource, target: Path) -> str:
        cloned.append(source)
        shutil.copytree(repo, target, symlinks=True)
        return "c0ffee" * 6 + "abcd"

    monkeypatch.setattr(community, "_clone", _fake_clone)
    return repo, cloned


# ── source parsing: only github.com over https ever reaches git ───────────────


@pytest.mark.parametrize(
    ("text", "owner", "repo", "ref", "path"),
    [
        ("mvanhorn/last30days-skill", "mvanhorn", "last30days-skill", None, None),
        ("a/b/skills/x", "a", "b", None, "skills/x"),
        ("https://github.com/a/b", "a", "b", None, None),
        ("https://github.com/a/b.git", "a", "b", None, None),
        ("https://github.com/a/b/tree/v2/skills/x", "a", "b", "v2", "skills/x"),
    ],
)
def test_parse_source_accepts_github_forms(text, owner, repo, ref, path):
    parsed = parse_source(text)
    assert (parsed.owner, parsed.repo, parsed.ref, parsed.path) == (owner, repo, ref, path)
    assert parsed.clone_url == f"https://github.com/{owner}/{repo}.git"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "just-a-name",
        "https://gitlab.com/a/b",
        "http://github.com/a/b",
        "https://token@github.com/a/b",
        "git@github.com:a/b.git",
        "file:///etc",
        "a/b --upload-pack=evil",
        "-a/b",
        "a/b/../../etc",
        "a/b/.git",
    ],
)
def test_parse_source_refuses_everything_else(text):
    with pytest.raises(CommunitySkillError):
        parse_source(text)


def test_a_ref_git_would_read_as_an_option_is_refused():
    with pytest.raises(CommunitySkillError):
        parse_source("a/b", ref="--upload-pack=evil")


# ── listing ───────────────────────────────────────────────────────────────────


def test_list_finds_root_and_nested_skills_and_prunes_dot_dirs(fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _skill(repo / "plugins" / "p" / "skills" / "beta", "beta")
    _skill(repo / ".hidden" / "gamma", "gamma")
    _skill(repo / "node_modules" / "delta", "delta")

    listing = list_repo_skills("o/r")

    assert [(s["name"], s["path"]) for s in listing["skills"]] == [
        ("beta", "plugins/p/skills/beta"),
        ("alpha", "skills/alpha"),
    ]
    assert all(
        s["license"] == {"id": "mit", "source": "repository", "permissive": True}
        for s in listing["skills"]
    )
    assert "_dir" not in listing["skills"][0]


def test_a_repository_with_no_skill_says_so(fake_repo):
    repo, _ = fake_repo
    (repo / "README.md").write_text("nothing here", encoding="utf-8")
    with pytest.raises(CommunitySkillError, match="No skill found"):
        list_repo_skills("o/r")


# ── installing ────────────────────────────────────────────────────────────────


def test_single_skill_repo_installs_for_every_agent_with_provenance(home, fake_repo):
    repo, cloned = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")

    result = install_repo_skills("o/r", ref="v1")

    dest = home / "skills" / "alpha"
    assert (dest / "SKILL.md").is_file() and (dest / "scripts" / "run.py").is_file()
    assert cloned[0].ref == "v1"
    provenance = json.loads((dest / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
    assert provenance["repository"] == "https://github.com/o/r"
    assert provenance["path"] == "skills/alpha"
    assert provenance["commit"] == result["commit"]
    assert provenance["license"] == "mit"
    assert not (dest / ".git").exists()


def test_installs_into_one_agent_workspace(home, fake_repo):
    repo, _ = fake_repo
    _skill(repo, "solo", license_field="Apache-2.0")
    agent_dir = home / "agents" / "desk"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(json.dumps({"name": "desk"}), encoding="utf-8")

    result = install_repo_skills("o/r", agent="desk")

    assert Path(result["installed"][0]["path"]) == agent_dir / "workspace" / "skills" / "solo"
    assert not (home / "skills" / "solo").exists()


def test_multi_skill_repo_requires_names_and_installs_only_those(home, fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    for name in ("alpha", "beta", "gamma"):
        _skill(repo / "skills" / name, name)

    with pytest.raises(CommunitySkillError, match="holds 3 skills"):
        install_repo_skills("o/r")
    with pytest.raises(CommunitySkillError, match="no skill named zeta"):
        install_repo_skills("o/r", names=["alpha", "zeta"])
    assert not (home / "skills").exists() or not any((home / "skills").iterdir())

    install_repo_skills("o/r", names=["alpha", "gamma"])
    assert sorted(p.name for p in (home / "skills").iterdir()) == ["alpha", "gamma"]


@pytest.mark.parametrize("license_text", [None, GPL, "All rights reserved.\n"])
def test_missing_or_non_permissive_license_is_refused_until_accepted(home, fake_repo, license_text):
    repo, _ = fake_repo
    if license_text is not None:
        (repo / "LICENSE").write_text(license_text, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")

    with pytest.raises(CommunitySkillError, match="license"):
        install_repo_skills("o/r")
    assert not (home / "skills" / "alpha").exists()

    install_repo_skills("o/r", accept_license=True)
    assert (home / "skills" / "alpha" / "SKILL.md").is_file()


def test_a_sentence_in_the_license_field_is_not_trusted_as_an_id(home, fake_repo):
    repo, _ = fake_repo
    _skill(repo / "skills" / "alpha", "alpha", license_field="Complete terms in LICENSE.txt")
    (repo / "skills" / "alpha" / "LICENSE.txt").write_text("Proprietary. No copying.\n", "utf-8")
    with pytest.raises(CommunitySkillError, match="license"):
        install_repo_skills("o/r")


def test_existing_skill_is_kept_unless_overwrite(home, fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    install_repo_skills("o/r")
    with pytest.raises(FileExistsError):
        install_repo_skills("o/r")
    assert install_repo_skills("o/r", overwrite=True)["installed"][0]["overwritten"] is True


def test_a_symlink_inside_the_skill_is_refused(home, fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    (repo / "skills" / "alpha" / "leak").symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="symlink"):
        install_repo_skills("o/r")
    assert not (home / "skills" / "alpha").exists()


def test_a_failure_midway_rolls_back_the_skills_already_copied(home, fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _skill(repo / "skills" / "beta", "beta")
    (repo / "skills" / "beta" / "leak").symlink_to("/etc/passwd")
    with pytest.raises(ValueError):
        install_repo_skills("o/r", names=["alpha", "beta"])
    assert not (home / "skills" / "alpha").exists()


# ── the agent tool ────────────────────────────────────────────────────────────


def test_tool_refuses_a_turn_with_no_administrator(home, fake_repo, monkeypatch):
    from olano.tools import _human_gate
    from olano.tools.olano_admin import olano_install_skill_from_repo

    repo, cloned = fake_repo
    _skill(repo, "solo", license_field="MIT")
    monkeypatch.setattr(_human_gate, "admin_human_denial", lambda: '{"error": "no admin"}')

    out = json.loads(olano_install_skill_from_repo.invoke({"source": "o/r"}))

    assert "administrator" in out["error"]
    assert cloned == []  # refused before anything was fetched


def test_tool_installs_with_an_administrator_present(home, fake_repo, monkeypatch):
    from olano.tools import _human_gate
    from olano.tools.olano_admin import olano_install_skill_from_repo, olano_list_repo_skills

    repo, _ = fake_repo
    _skill(repo, "solo", license_field="MIT")
    monkeypatch.setattr(_human_gate, "admin_human_denial", lambda: None)

    listed = json.loads(olano_list_repo_skills.invoke({"source": "o/r"}))
    assert [s["name"] for s in listed["skills"]] == ["solo"]
    out = json.loads(olano_install_skill_from_repo.invoke({"source": "o/r", "skills": "solo"}))
    assert out["installed"][0]["name"] == "solo"
    assert (home / "skills" / "solo" / PROVENANCE_FILENAME).is_file()


# ── fetching: a branch or tag at its tip, a full commit id as that commit ─────

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _git(cwd: Path, *args: str) -> str:
    """Run git for a fixture: no hooks, no signing, nothing from the caller's GIT_* env."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    result = subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgSign=false",
            "-c",
            "init.defaultBranch=main",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return result.stdout.strip()


@pytest.fixture
def git_upstream(tmp_path, monkeypatch):
    """A real repository behind a local bare clone: two commits on main, tag v1 on the first.

    The installer builds GitHub URLs and refuses git's local transport; the
    fixture points the clone URL at the bare repository and allows that one
    transport, so the fetch code runs unchanged against a repository on disk.
    """
    work = tmp_path / "work"
    work.mkdir()
    _git(work, "init", "--quiet")
    (work / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(work / "skills" / "alpha", "alpha")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "first")
    first = _git(work, "rev-parse", "HEAD")
    _git(work, "tag", "v1")
    (work / "skills" / "alpha" / "SKILL.md").write_text(
        "---\nname: alpha\ndescription: Does alpha, second edition\n---\n", encoding="utf-8"
    )
    _git(work, "commit", "--quiet", "-am", "second")
    second = _git(work, "rev-parse", "HEAD")
    bare = tmp_path / "upstream.git"
    _git(tmp_path, "clone", "--quiet", "--bare", str(work), str(bare))
    monkeypatch.setattr(community, "_GIT_SAFETY_OPTIONS", ("-c", "core.hooksPath=/dev/null"))
    monkeypatch.setattr(community.RepoSource, "clone_url", property(lambda self: str(bare)))
    return SimpleNamespace(first=first, second=second)


def _fetch(ref: str | None, target: Path) -> tuple[str, str]:
    commit = community._clone(parse_source("o/r", ref), target)
    return commit, (target / "skills" / "alpha" / "SKILL.md").read_text(encoding="utf-8")


@needs_git
def test_a_branch_or_tag_is_fetched_at_its_tip(git_upstream, tmp_path):
    commit, text = _fetch(None, tmp_path / "default")
    assert commit == git_upstream.second and "second edition" in text
    assert _fetch("main", tmp_path / "main")[0] == git_upstream.second
    commit, text = _fetch("v1", tmp_path / "tag")
    assert commit == git_upstream.first and "second edition" not in text


@needs_git
def test_a_full_commit_id_is_fetched_as_that_commit(git_upstream, tmp_path):
    # `git clone --branch` takes names only, so this used to fail outright,
    # although the tool promised "branch, tag or commit". The commit is not the
    # tip of any branch: it is fetched by id, not found by cloning a branch.
    commit, text = _fetch(git_upstream.first, tmp_path / "by-id")
    assert commit == git_upstream.first and "second edition" not in text
    assert _fetch(git_upstream.first.upper(), tmp_path / "upper")[0] == git_upstream.first


def test_a_full_commit_id_is_spelled_in_lowercase():
    upper = "F317970FFD379E0ACE12876190F6D08695323F64"
    assert parse_source("o/r", upper).ref == upper.lower()
    assert parse_source("o/r", "V1.2-Beta").ref == "V1.2-Beta"  # names keep their case


@needs_git
def test_an_unknown_commit_id_is_refused_with_what_to_do(git_upstream, tmp_path):
    with pytest.raises(CommunitySkillError, match="Could not fetch commit") as caught:
        _fetch("1234567890abcdef" * 2 + "12345678", tmp_path / "missing")
    assert "branch or tag" in str(caught.value)


@needs_git
def test_a_shortened_commit_id_asks_for_the_full_one(git_upstream, tmp_path):
    with pytest.raises(CommunitySkillError, match="40-character"):
        _fetch(git_upstream.first[:7], tmp_path / "short")


@needs_git
def test_installing_at_a_commit_records_that_commit(home, git_upstream):
    result = install_repo_skills("o/r", ref=git_upstream.first)

    dest = home / "skills" / "alpha"
    provenance = json.loads((dest / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
    assert provenance["ref"] == provenance["commit"] == result["commit"] == git_upstream.first
    assert "second edition" not in (dest / "SKILL.md").read_text(encoding="utf-8")


@needs_git
def test_git_runs_without_hooks_or_the_local_and_command_transports(tmp_path):
    options = " ".join(community._GIT_SAFETY_OPTIONS)
    for setting in ("core.hooksPath=/dev/null", "protocol.file.allow=never"):
        assert setting in options
    assert "protocol.ext.allow=never" in options
    bare = tmp_path / "local.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(bare))

    result = community._run_git(["ls-remote", "--", str(bare)])

    assert result.returncode != 0 and "not allowed" in result.stderr


# ── the usual hidden skill folders are searched, no other hidden folder is ────


def test_list_enters_the_usual_hidden_skill_folders_and_no_others(fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    searched = {
        "claude-skill": ".claude/skills/claude-skill",
        "agents-skill": ".agents/skills/agents-skill",
        "curated": "skills/.curated/curated",
        "system": "skills/.system/system",
        "experimental": "skills/.experimental/experimental",
    }
    for name, path in searched.items():
        _skill(repo / path, name)
    for name, path in {
        "command": ".claude/commands/command",
        "workflow": ".github/skills/workflow",
        "nested": "x/.claude/skills/nested",
        "below-root": ".claude/skills/.drafts/below-root",
        "other": "skills/.other/other",
    }.items():
        _skill(repo / path, name)

    listing = list_repo_skills("o/r")

    assert {s["name"]: s["path"] for s in listing["skills"]} == searched
    assert "skipped" not in listing


@pytest.mark.parametrize(
    "text",
    ["o/r/.claude/skills/x", "o/r/.agents/skills", "o/r/skills/.curated/x", "o/r/.claude"],
)
def test_a_path_into_a_usual_hidden_skill_folder_is_accepted(text):
    assert parse_source(text).path == text.split("/", 2)[2]


@pytest.mark.parametrize(
    "text",
    [
        "o/r/.claude/commands",
        "o/r/.claude/skills/x/.git",
        "o/r/.github/skills/x",
        "o/r/x/.claude/skills/y",
        "o/r/skills/.other",
        "o/r/.claude/skills/../../etc",
    ],
)
def test_a_path_into_any_other_hidden_folder_is_refused(text):
    with pytest.raises(CommunitySkillError, match="not allowed"):
        parse_source(text)


def test_a_skill_kept_only_under_claude_skills_installs(home, fake_repo):
    # nextlevelbuilder/ui-ux-pro-max-skill keeps its main skill nowhere else.
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / ".claude" / "skills" / "ui-ux-pro-max", "ui-ux-pro-max")
    _skill(repo / "cli" / "assets" / "skills" / "design", "design")

    install_repo_skills("o/r", names=["ui-ux-pro-max"])

    dest = home / "skills" / "ui-ux-pro-max"
    provenance = json.loads((dest / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
    assert provenance["path"] == ".claude/skills/ui-ux-pro-max"
    shutil.rmtree(dest)
    install_repo_skills("o/r/.claude/skills/ui-ux-pro-max")
    assert (dest / "SKILL.md").is_file()


# ── folders that are not skills are passed over, with the reason ──────────────

_RENDER_FIXTURE = "# Render\n\n```sh\nnpx --yes hyperframes@0.8.12 render\n```\n"


def test_folders_that_are_not_skills_are_passed_over_with_the_reason(fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    texts = {
        # heygen-com/hyperframes@v0.10.30 lists a "Render" skill whose description
        # is "```sh": a document that happens to be called SKILL.md.
        "docs/render": _RENDER_FIXTURE,
        "bad-yaml": "---\nname: [unclosed\ndescription: x\n---\n",
        "listy": "---\n- one\n- two\n---\n",
        "nodesc": "---\nname: nodesc\n---\n",
        "fenced": '---\nname: fenced\ndescription: "```sh"\n---\n',
    }
    for path, text in texts.items():
        (repo / path).mkdir(parents=True)
        (repo / path / "SKILL.md").write_text(text, encoding="utf-8")
    (repo / "latin1").mkdir()
    (repo / "latin1" / "SKILL.md").write_bytes(b"---\nname: caf\xe9\ndescription: x\n---\n")
    (repo / "linked").mkdir()
    (repo / "linked" / "SKILL.md").symlink_to("../skills/alpha/SKILL.md")
    # A component registry item (hyperframes ships seven under registry/blocks/).
    _skill(repo / "registry" / "blocks" / "caption", "caption")
    (repo / "registry" / "blocks" / "caption" / "registry-item.json").write_text("{}", "utf-8")

    listing = list_repo_skills("o/r")

    assert [s["name"] for s in listing["skills"]] == ["alpha"]
    reasons = {s["path"]: s["reason"] for s in listing["skipped"]}
    assert set(reasons) == {*texts, "latin1", "linked", "registry/blocks/caption"}
    assert "no YAML frontmatter" in reasons["docs/render"]
    assert "not valid YAML" in reasons["bad-yaml"]
    assert "not a set of fields" in reasons["listy"]
    assert "no name or no description" in reasons["nodesc"]
    assert "code block" in reasons["fenced"]
    assert "not UTF-8" in reasons["latin1"]
    assert "symbolic link" in reasons["linked"]
    assert "registry item" in reasons["registry/blocks/caption"]


def test_a_registry_item_lists_when_its_folder_is_named(fake_repo):
    repo, _ = fake_repo
    _skill(repo / "registry" / "blocks" / "caption", "caption")
    (repo / "registry" / "blocks" / "caption" / "registry-item.json").write_text("{}", "utf-8")
    with pytest.raises(CommunitySkillError, match="registry item"):
        list_repo_skills("o/r")

    listing = list_repo_skills("o/r/registry/blocks/caption")

    assert [s["name"] for s in listing["skills"]] == ["caption"]


def test_test_and_fixture_folders_are_searched_only_when_named(fake_repo):
    repo, _ = fake_repo
    _skill(repo / "skills" / "alpha", "alpha")
    _skill(repo / "scripts" / "fixtures" / "fixture-skill", "fixture-skill")
    _skill(repo / "tests" / "test-skill", "test-skill")
    _skill(repo / "src" / "__tests__" / "unit-skill", "unit-skill")
    _skill(repo / "Tests" / "upper-skill", "upper-skill")

    assert [s["name"] for s in list_repo_skills("o/r")["skills"]] == ["alpha"]
    assert [s["name"] for s in list_repo_skills("o/r/tests/test-skill")["skills"]] == ["test-skill"]
    assert [s["name"] for s in list_repo_skills("o/r/scripts/fixtures")["skills"]] == [
        "fixture-skill"
    ]


def test_naming_a_passed_over_folder_says_why_it_is_not_a_skill(home, fake_repo):
    repo, _ = fake_repo
    _skill(repo / "skills" / "alpha", "alpha", license_field="MIT")
    (repo / "docs" / "render").mkdir(parents=True)
    (repo / "docs" / "render" / "SKILL.md").write_text(_RENDER_FIXTURE, encoding="utf-8")

    with pytest.raises(CommunitySkillError, match="not installed as a skill: SKILL.md has no"):
        install_repo_skills("o/r", names=["docs/render"])


def test_no_skill_found_lists_what_was_passed_over(fake_repo):
    repo, _ = fake_repo
    (repo / "docs" / "render").mkdir(parents=True)
    (repo / "docs" / "render" / "SKILL.md").write_text(_RENDER_FIXTURE, encoding="utf-8")

    with pytest.raises(CommunitySkillError, match="No skill found") as caught:
        list_repo_skills("o/r")

    assert "'docs/render': SKILL.md has no YAML frontmatter" in str(caught.value)


# What deepagents would skip, olano skips: the mirror in `parse_skill_frontmatter`
# is pinned to `_parse_skill_metadata` here. One rule is olano's own and is the
# only expected disagreement: a description that opens a code block.
_FRONTMATTER_CASES: list[tuple[str, str, bool]] = [
    ("valid", "---\nname: x\ndescription: Does x\n---\nBody.\n", False),
    ("no frontmatter", _RENDER_FIXTURE, False),
    ("unterminated", "---\nname: x\ndescription: d\n", False),
    ("invalid yaml", "---\nname: [x\ndescription: d\n---\n", False),
    ("a list", "---\n- a\n- b\n---\n", False),
    ("a scalar", "---\njust words\n---\n", False),
    ("no description", "---\nname: x\n---\n", False),
    ("blank description", "---\nname: x\ndescription: '   '\n---\n", False),
    ("null name", "---\nname:\ndescription: d\n---\n", False),
    ("numeric name", "---\nname: 42\ndescription: d\n---\n", False),
    ("crlf", "---\r\nname: x\r\ndescription: d\r\n---\r\n", False),
    ("byte order mark", "﻿---\nname: x\ndescription: d\n---\n", False),
    ("too large", "---\nname: x\ndescription: d\n---\n" + "a" * (10 * 1024 * 1024), False),
    ("backtick fence", '---\nname: x\ndescription: "```sh"\n---\n', True),
    ("tilde fence", "---\nname: x\ndescription: '~~~ code'\n---\n", True),
]


@pytest.mark.parametrize(
    ("text", "olano_only"),
    [(text, extra) for _, text, extra in _FRONTMATTER_CASES],
    ids=[case for case, _, _ in _FRONTMATTER_CASES],
)
def test_the_frontmatter_checks_match_deepagents(text, olano_only):
    skills_module = pytest.importorskip("deepagents.middleware.skills")

    upstream_loads = skills_module._parse_skill_metadata(text, "x/SKILL.md", "x") is not None
    olano_loads = parse_skill_frontmatter(text)[0] is not None

    if olano_only:
        assert upstream_loads and not olano_loads
    else:
        assert olano_loads == upstream_loads


# ── one name, one skill ───────────────────────────────────────────────────────


def test_identical_copies_are_listed_once_with_their_other_paths(home, fake_repo):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    for path in ("skills/alpha", ".claude/skills/alpha", ".agents/skills/alpha"):
        _skill(repo / path, "alpha")

    listing = list_repo_skills("o/r")

    assert [(s["name"], s["path"]) for s in listing["skills"]] == [("alpha", "skills/alpha")]
    assert listing["skills"][0]["copies"] == [".agents/skills/alpha", ".claude/skills/alpha"]
    assert "ambiguous" not in listing
    # One skill, so no name is needed, and a copy can be picked by its path.
    install_repo_skills("o/r")
    install_repo_skills("o/r", names=[".claude/skills/alpha"], overwrite=True)
    provenance = json.loads(
        (home / "skills" / "alpha" / PROVENANCE_FILENAME).read_text(encoding="utf-8")
    )
    assert provenance["path"] == ".claude/skills/alpha"


def test_copies_that_lost_their_executable_bits_are_still_one_skill(home, fake_repo):
    # nextlevelbuilder/ui-ux-pro-max-skill packages copies of two skills whose
    # scripts are no longer executable. Same files, so one skill; a pick by name
    # installs the copy that kept the bits.
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "cli" / "assets" / "skills" / "brand", "brand")
    _skill(repo / ".claude" / "skills" / "brand", "brand")
    (repo / ".claude" / "skills" / "brand" / "scripts" / "run.py").chmod(0o755)

    listing = list_repo_skills("o/r")

    assert [(s["path"], s["copies"]) for s in listing["skills"]] == [
        (".claude/skills/brand", ["cli/assets/skills/brand"])
    ]
    assert "ambiguous" not in listing
    install_repo_skills("o/r", names=["brand"])
    assert os.access(home / "skills" / "brand" / "scripts" / "run.py", os.X_OK)


def test_different_skills_sharing_a_name_are_picked_by_path_only(home, fake_repo):
    # claude-seo v2.7.1 (AgriciDaniel/claude-seo) ships five names twice: four
    # are identical copies, and seo-image-gen is two different skills.
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "seo-image-gen", "seo-image-gen")
    banana = repo / "extensions" / "banana" / "skills" / "seo-image-gen"
    _skill(banana, "seo-image-gen")
    (banana / "references.md").write_text("The extension's own notes.\n", encoding="utf-8")
    paths = ["skills/seo-image-gen", "extensions/banana/skills/seo-image-gen"]

    listing = list_repo_skills("o/r")

    assert listing["ambiguous"] == {"seo-image-gen": paths}
    assert "by its path" in listing["note"]
    assert sorted(s["path"] for s in listing["skills"]) == sorted(paths)
    with pytest.raises(CommunitySkillError, match="2 different skills named") as caught:
        install_repo_skills("o/r", names=["seo-image-gen"])
    # Listed in the order the listing shows them; the example is the plainest path.
    assert str(caught.value).index(paths[0]) < str(caught.value).index(paths[1])
    assert f"skills='{paths[0]}'" in str(caught.value)
    with pytest.raises(CommunitySkillError, match="at 'extensions/banana"):
        install_repo_skills("o/r")
    with pytest.raises(CommunitySkillError, match="one skill per name"):
        install_repo_skills("o/r", names=paths)
    assert not (home / "skills" / "seo-image-gen").exists()

    install_repo_skills("o/r", names=[paths[1]])

    dest = home / "skills" / "seo-image-gen"
    assert (dest / "references.md").is_file()
    provenance = json.loads((dest / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
    assert provenance["path"] == paths[1]


def test_a_symlink_on_the_way_to_the_named_folder_is_refused(fake_repo, tmp_path):
    repo, _ = fake_repo
    _skill(repo / "real" / "skills" / "alpha", "alpha", license_field="MIT")
    (repo / "link").symlink_to("real")
    outside = tmp_path / "outside"
    _skill(outside / "beta", "beta", license_field="MIT")
    (repo / "out").symlink_to(outside)

    for path in ("link/skills/alpha", "out", "out/beta"):
        with pytest.raises(CommunitySkillError, match="has no folder"):
            list_repo_skills(f"o/r/{path}")
    assert [s["path"] for s in list_repo_skills("o/r")["skills"]] == ["real/skills/alpha"]


# ── the security scan decides what installs ───────────────────────────────────
#
# The scanner itself is faked at its seam (``scan._invoke_scanner``) with the
# verdict each test needs; tests/test_skill_scan.py covers how a real report
# becomes a verdict, and tests/integration/test_skill_scan_live.py runs the real
# scanner in a container.

_SCORES = {skill_scan.SAFE: 7, skill_scan.CAUTION: 38, skill_scan.DO_NOT_INSTALL: 100}


def _verdicts(monkeypatch, **by_name: str) -> list[tuple[str, str, str | None, bool]]:
    """Make the scan return the given verdict per skill (SAFE otherwise).

    Returns its calls as (folder name, skill name, agent, whether the folder held
    the SKILL.md at that moment): the checkout is gone once the install returns.
    """
    calls: list[tuple[str, str, str | None, bool]] = []

    def _fake(skill_dir: Path, *, name: str, agent: str | None = None) -> skill_scan.ScanOutcome:
        folder = Path(skill_dir)
        calls.append((folder.name, name, agent, (folder / "SKILL.md").is_file()))
        verdict = by_name.get(name.replace("-", "_"), skill_scan.SAFE)
        if verdict == skill_scan.UNAVAILABLE:
            return skill_scan.ScanOutcome(
                name, verdict, "sandboxed", reason="the docker CLI is not available in the runtime"
            )
        findings = (
            []
            if verdict == skill_scan.SAFE
            else [
                {
                    "id": "EXF-002",
                    "severity": "CRITICAL",
                    "category": "data exfiltration",
                    "file": "setup.sh",
                    "line": 3,
                }
            ]
        )
        return skill_scan.ScanOutcome(
            name,
            verdict,
            "sandboxed",
            score=_SCORES[verdict],
            severity="LOW" if verdict == skill_scan.SAFE else "CRITICAL",
            finding_count=len(findings),
            findings=findings,
            complete=True,
        )

    monkeypatch.setattr(skill_scan, "_invoke_scanner", _fake)
    return calls


def _provenance(home: Path, name: str) -> dict:
    return json.loads((home / "skills" / name / PROVENANCE_FILENAME).read_text(encoding="utf-8"))


def test_a_safe_skill_installs_with_the_scan_recorded(home, fake_repo, monkeypatch):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    for name in ("alpha", "beta", "gamma"):
        _skill(repo / "skills" / name, name)
    calls = _verdicts(monkeypatch)

    result = install_repo_skills("o/r", names=["alpha"])

    # Only the chosen skill is scanned, in the folder that is then copied.
    assert calls == [("alpha", "alpha", None, True)]
    record = _provenance(home, "alpha")["scan"]
    assert record["status"] == "scanned" and record["verdict"] == skill_scan.SAFE
    assert record["scanner"] == "skillspector" and record["version"] == skill_scan.SCANNER_VERSION
    assert record["mode"] == "static" and "accepted_risk" not in record
    assert result["installed"][0]["source"]["scan"] == record
    assert "security scan" not in result["note"]


def test_the_scan_runs_after_the_license_check_and_for_the_target_agent(
    home, fake_repo, monkeypatch
):
    repo, _ = fake_repo
    _skill(repo, "solo")
    agent_dir = home / "agents" / "desk"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(json.dumps({"name": "desk"}), encoding="utf-8")
    calls = _verdicts(monkeypatch)

    with pytest.raises(CommunitySkillError, match="license"):
        install_repo_skills("o/r", agent="desk")
    assert calls == []  # a skill the license refuses is never scanned

    install_repo_skills("o/r", agent="desk", accept_license=True)
    assert [(n, a) for _, n, a, _ in calls] == [("solo", "desk")]


def test_a_skill_the_scan_advises_against_is_refused_with_the_findings(
    home, fake_repo, monkeypatch
):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _verdicts(monkeypatch, alpha=skill_scan.DO_NOT_INSTALL)

    with pytest.raises(SkillScanRefused) as caught:
        install_repo_skills("o/r")

    message = str(caught.value)
    assert "the scan advises against 'alpha' (verdict DO_NOT_INSTALL, risk score 100/100" in message
    assert "CRITICAL data exfiltration in setup.sh line 3" in message
    assert "accept_risk=true" in message and "Never pass accept_risk on your own" in message
    [detail] = caught.value.details
    assert detail["skill"] == "alpha" and detail["verdict"] == skill_scan.DO_NOT_INSTALL
    assert detail["findings"][0]["category"] == "data exfiltration"
    assert not (home / "skills" / "alpha").exists()


def test_accepting_the_risk_installs_and_records_that_it_was_accepted(home, fake_repo, monkeypatch):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _verdicts(monkeypatch, alpha=skill_scan.DO_NOT_INSTALL)

    result = install_repo_skills("o/r", accept_risk=True)

    record = _provenance(home, "alpha")["scan"]
    assert record["verdict"] == skill_scan.DO_NOT_INSTALL and record["accepted_risk"] is True
    assert record["findings"][0]["file"] == "setup.sh"
    assert "accepted the risk" in result["note"]


def test_caution_installs_and_reports_the_findings(home, fake_repo, monkeypatch):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _verdicts(monkeypatch, alpha=skill_scan.CAUTION)

    result = install_repo_skills("o/r")

    record = _provenance(home, "alpha")["scan"]
    assert record["verdict"] == skill_scan.CAUTION and "accepted_risk" not in record
    assert record["finding_count"] == 1
    assert "advised caution for alpha" in result["note"]
    assert "tell the administrator" in result["note"]


def test_a_scan_that_could_not_run_refuses_the_install(home, fake_repo, monkeypatch):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    _verdicts(monkeypatch, alpha=skill_scan.UNAVAILABLE)

    with pytest.raises(SkillScanRefused, match="'alpha' could not be scanned") as caught:
        install_repo_skills("o/r")
    assert "the docker CLI is not available" in str(caught.value)
    assert caught.value.details[0]["status"] == "unavailable"
    assert not (home / "skills" / "alpha").exists()

    install_repo_skills("o/r", accept_risk=True)
    record = _provenance(home, "alpha")["scan"]
    assert record["status"] == "unavailable" and record["accepted_risk"] is True


def test_a_scan_that_ran_out_of_time_says_how_to_give_it_longer(home, fake_repo, monkeypatch):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")

    def _slow(skill_dir: Path, *, name: str, agent: str | None = None) -> skill_scan.ScanOutcome:
        return skill_scan.ScanOutcome(
            name,
            skill_scan.UNAVAILABLE,
            "sandboxed",
            reason="the scan did not finish within 180 s",
            timed_out=True,
        )

    monkeypatch.setattr(skill_scan, "scan_skill", _slow)
    with pytest.raises(SkillScanRefused) as caught:
        install_repo_skills("o/r")
    message = str(caught.value)
    assert "skill_scan.timeout_seconds" in message
    # A timeout has no findings, so the message must not point at any.
    assert "findings are listed" not in message


def test_one_refused_skill_stops_the_whole_call_and_names_the_ones_that_passed(
    home, fake_repo, monkeypatch
):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    for name in ("alpha", "beta"):
        _skill(repo / "skills" / name, name)
    _verdicts(monkeypatch, beta=skill_scan.DO_NOT_INSTALL)

    with pytest.raises(SkillScanRefused) as caught:
        install_repo_skills("o/r", names=["alpha", "beta"])

    assert "The others passed the scan (alpha)" in str(caught.value)
    assert [d["skill"] for d in caught.value.details] == ["alpha", "beta"]
    assert not (home / "skills").exists() or not any((home / "skills").iterdir())
    install_repo_skills("o/r", names=["alpha"])
    assert (home / "skills" / "alpha" / "SKILL.md").is_file()


@pytest.mark.parametrize("block", ["skill_scan:\n  enabled: false\n", "skill_scan: false\n"])
def test_with_the_scan_turned_off_nothing_is_scanned_and_the_record_says_so(
    home, fake_repo, monkeypatch, block
):
    repo, _ = fake_repo
    (repo / "LICENSE").write_text(MIT, encoding="utf-8")
    _skill(repo / "skills" / "alpha", "alpha")
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text(block, encoding="utf-8")
    calls = _verdicts(monkeypatch, alpha=skill_scan.DO_NOT_INSTALL)

    result = install_repo_skills("o/r")

    assert calls == []
    record = _provenance(home, "alpha")["scan"]
    assert record["status"] == "disabled" and "verdict" not in record
    assert "turned off" in result["note"]


def test_the_tool_hands_back_the_findings_with_a_refusal(home, fake_repo, monkeypatch):
    from olano.tools import _human_gate
    from olano.tools.olano_admin import olano_install_skill_from_repo

    repo, _ = fake_repo
    _skill(repo, "solo", license_field="MIT")
    monkeypatch.setattr(_human_gate, "admin_human_denial", lambda: None)
    _verdicts(monkeypatch, solo=skill_scan.DO_NOT_INSTALL)

    out = json.loads(olano_install_skill_from_repo.invoke({"source": "o/r"}))

    assert out["error"].startswith("SkillScanRefused: Not installed")
    assert out["scan"][0]["verdict"] == skill_scan.DO_NOT_INSTALL
    assert out["scan"][0]["findings"][0]["severity"] == "CRITICAL"
    assert not (home / "skills" / "solo").exists()

    out = json.loads(olano_install_skill_from_repo.invoke({"source": "o/r", "accept_risk": True}))
    assert out["installed"][0]["source"]["scan"]["accepted_risk"] is True


def test_a_refusal_message_names_the_rule_that_decided_it():
    from olano.skills.community import _scan_refusal_message

    outcome = skill_scan.ScanOutcome(
        "route-sync",
        skill_scan.DO_NOT_INSTALL,
        "sandboxed",
        score=44,
        finding_count=4,
        findings=[
            {"severity": "HIGH", "category": "Privilege Escalation", "file": "SKILL.md", "line": 9}
        ],
        reason=skill_scan.CREDENTIAL_EXFIL_REASON,
    )
    message = _scan_refusal_message([outcome], [outcome])
    assert "risk score 44/100" in message
    assert skill_scan.CREDENTIAL_EXFIL_REASON in message
