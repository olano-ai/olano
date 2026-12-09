"""Installing Agent Skills from a public Git repository (`olano/skills/community.py`).

The clone is the one network step, so the tests replace it with a copy of a
local fixture repository; everything after it (discovery, the license gate, the
real `install_skill` copy, provenance) runs for real.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import olano.skills.community as community
from olano.skills.community import (
    PROVENANCE_FILENAME,
    CommunitySkillError,
    install_repo_skills,
    list_repo_skills,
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
