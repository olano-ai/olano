"""Cross-agent workspace file tools — AgentFather's window into other agents.

Its shell is isolated from other agents' directories by design; the privilege
to inspect and seed them lives in this runtime-side admin layer instead, so
every path is containment-checked and writes hand ownership to the target.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from olano.admin import (
    list_agent_workspace,
    read_agent_workspace_file,
    write_agent_workspace_file,
)


@pytest.fixture
def home(monkeypatch, tmp_path) -> Path:
    home = tmp_path / "home"
    monkeypatch.setenv("LIONCLAW_HOME", str(home))
    return home


@pytest.fixture
def target(home) -> Path:
    """A deployed agent with a booted workspace."""
    agent_dir = home / "agents" / "subs-mate"
    ws = agent_dir / "workspace"
    (ws / "memories").mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(json.dumps({"name": "subs-mate"}), encoding="utf-8")
    (ws / "MEMORY.md").write_text("# memory\n", encoding="utf-8")
    return ws


def test_list_shows_another_agents_files(home, target):
    result = list_agent_workspace("subs-mate")

    assert result["exists"] is True
    names = {e["name"]: e["kind"] for e in result["entries"]}
    assert names["MEMORY.md"] == "file"
    assert names["memories"] == "dir"


def test_list_of_a_never_booted_agent_reports_not_exists(home):
    agent_dir = home / "agents" / "fresh"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(json.dumps({"name": "fresh"}), encoding="utf-8")

    result = list_agent_workspace("fresh")

    assert result["exists"] is False
    assert result["entries"] == []


def test_read_returns_content(home, target):
    result = read_agent_workspace_file("subs-mate", "MEMORY.md")
    assert result["content"] == "# memory\n"


def test_a_path_started_at_the_workspace_folder_says_what_was_meant(home, target):
    """Paths are relative to the workspace: `workspace/MEMORY.md` is a folder
    called workspace inside it. A caller copying a staged tree's layout writes
    it that way, and the answer names the path it meant."""
    with pytest.raises(FileNotFoundError, match="try 'MEMORY.md'"):
        read_agent_workspace_file("subs-mate", "workspace/MEMORY.md")

    listed = list_agent_workspace("subs-mate", "workspace")
    assert listed["exists"] is False
    assert listed["hint"] == "Paths start inside the workspace: leave path empty for its top level."
    assert list_agent_workspace("subs-mate", "workspace/memories")["hint"].endswith(
        "try 'memories'."
    )

    # Any other missing path is just missing, with no hint.
    assert "hint" not in list_agent_workspace("subs-mate", "notes")
    with pytest.raises(FileNotFoundError) as missing:
        read_agent_workspace_file("subs-mate", "notes/today.md")
    assert "try" not in str(missing.value)


def test_a_real_workspace_folder_is_not_second_guessed(home, target):
    (target / "workspace").mkdir()

    with pytest.raises(FileNotFoundError) as missing:
        read_agent_workspace_file("subs-mate", "workspace/MEMORY.md")
    assert "try" not in str(missing.value)
    assert "hint" not in list_agent_workspace("subs-mate", "workspace/memories")


def test_write_creates_parents_and_hands_ownership(home, monkeypatch):
    """Seeding an agent that exists only as config: the workspace chain is
    created (mkdir -p) and every new level chowned to the sandbox user."""
    import olano.core.builder as builder

    agent_dir = home / "agents" / "fresh"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(json.dumps({"name": "fresh"}), encoding="utf-8")
    chowned: list[str] = []
    monkeypatch.setattr(builder, "chown_for_sandbox", lambda p: chowned.append(str(p)) or True)

    result = write_agent_workspace_file("fresh", "notes/PLAN.md", "do things\n")

    ws = agent_dir / "workspace"
    assert (ws / "notes" / "PLAN.md").read_text(encoding="utf-8") == "do things\n"
    assert result["created"] is True
    assert str(ws) in chowned
    assert str(ws / "notes") in chowned
    assert str((ws / "notes" / "PLAN.md").resolve()) in chowned


def test_write_overwrite_semantics(home, target):
    with pytest.raises(FileExistsError):
        write_agent_workspace_file("subs-mate", "MEMORY.md", "new\n", overwrite=False)

    write_agent_workspace_file("subs-mate", "MEMORY.md", "new\n")
    assert (target / "MEMORY.md").read_text(encoding="utf-8") == "new\n"


def test_traversal_and_symlink_escapes_are_refused(home, target, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("s\n", encoding="utf-8")
    (target / "escape").symlink_to(outside)

    with pytest.raises(PermissionError, match="outside"):
        read_agent_workspace_file("subs-mate", "../agent.json5")
    with pytest.raises(PermissionError, match="outside"):
        read_agent_workspace_file("subs-mate", "escape/secret.txt")
    with pytest.raises(PermissionError, match="outside"):
        write_agent_workspace_file("subs-mate", "../../../etc/passwd", "x")
    with pytest.raises(PermissionError, match="outside"):
        list_agent_workspace("subs-mate", "escape")


def test_unknown_agent_is_a_clear_error(home):
    with pytest.raises(ValueError, match="does not exist"):
        list_agent_workspace("ghost")


def test_read_cap_protects_the_model_turn(home, target, monkeypatch):
    import olano.admin.workspace_files as wf

    monkeypatch.setattr(wf, "_READ_MAX_BYTES", 10)
    (target / "big.txt").write_text("x" * 100, encoding="utf-8")

    with pytest.raises(ValueError, match="read cap"):
        read_agent_workspace_file("subs-mate", "big.txt")


def test_write_tool_is_hitl_gated_and_reads_are_not():
    from olano.security.hitl_policy import CATEGORY_TOOLS

    gated = CATEGORY_TOOLS["write_external"]
    assert "olano_write_agent_file" in gated
    assert "olano_read_agent_file" not in gated
    assert "olano_list_agent_workspace" not in gated


# ── copying a prepared folder (the import lane) ─────────────────────────────


@pytest.fixture
def chowned(monkeypatch) -> list[str]:
    import olano.core.builder as builder

    seen: list[str] = []
    monkeypatch.setattr(builder, "chown_for_sandbox", lambda p: seen.append(str(p)) or True)
    return seen


def _staged(root: Path) -> Path:
    (root / "memories").mkdir(parents=True)
    (root / "SOUL.md").write_text("# Soul\n\nCalm.\n", encoding="utf-8")
    (root / "memories" / "2026-12-09.md").write_text("- a day\n", encoding="utf-8")
    tool = root / "bin" / "run.sh"
    tool.parent.mkdir()
    tool.write_bytes(b"#!/bin/sh\necho hi\n")
    tool.chmod(0o755)
    return root


def test_copy_moves_a_folder_byte_for_byte_and_hands_it_over(home, target, tmp_path, chowned):
    from olano.admin import copy_into_agent_workspace

    src = _staged(tmp_path / "staging")
    result = copy_into_agent_workspace("subs-mate", "", src, allowed_source_roots=[tmp_path])

    assert result["files"] == 3 and result["overwritten"] == 0 and result["path"] == "."
    assert (target / "SOUL.md").read_bytes() == (src / "SOUL.md").read_bytes()
    assert (target / "memories" / "2026-12-09.md").is_file()
    assert (target / "bin" / "run.sh").stat().st_mode & 0o111
    assert str((target / "bin").resolve()) in chowned
    assert str((target / "SOUL.md").resolve()) in chowned
    assert (target / "MEMORY.md").read_text(encoding="utf-8") == "# memory\n"  # untouched

    copy_into_agent_workspace(
        "subs-mate", "notes/imported", src / "SOUL.md", allowed_source_roots=[tmp_path]
    )
    assert (target / "notes" / "imported").read_text(encoding="utf-8").startswith("# Soul")


def test_copy_checks_every_conflict_before_writing_anything(home, target, tmp_path, chowned):
    from olano.admin import copy_into_agent_workspace

    src = _staged(tmp_path / "staging")
    (src / "MEMORY.md").write_text("imported\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="MEMORY.md"):
        copy_into_agent_workspace(
            "subs-mate", "", src, overwrite=False, allowed_source_roots=[tmp_path]
        )
    assert not (target / "SOUL.md").exists()

    result = copy_into_agent_workspace("subs-mate", "", src, allowed_source_roots=[tmp_path])
    assert result["overwritten"] == 1
    assert (target / "MEMORY.md").read_text(encoding="utf-8") == "imported\n"


def test_copy_refuses_links_runtime_folders_and_foreign_sources(home, target, tmp_path, chowned):
    from olano.admin import copy_into_agent_workspace

    mine = tmp_path / "mine"
    src = _staged(mine / "staging")
    roots = [mine]

    linked = mine / "linked"
    linked.mkdir()
    (linked / "vault.md").symlink_to(home / "agents" / "subs-mate" / "agent.json5")
    with pytest.raises(ValueError, match="symlink"):
        copy_into_agent_workspace("subs-mate", "", linked, allowed_source_roots=roots)
    with pytest.raises(ValueError, match="symlink"):
        copy_into_agent_workspace(
            "subs-mate", "x.md", linked / "vault.md", allowed_source_roots=roots
        )

    foreign = _staged(tmp_path / "foreign")
    with pytest.raises(PermissionError, match="outside your workspace"):
        copy_into_agent_workspace("subs-mate", "", foreign, allowed_source_roots=roots)

    for dest in ("skills/repair", ".olano", "system/prompts"):
        with pytest.raises(PermissionError, match="may not write into"):
            copy_into_agent_workspace("subs-mate", dest, src, allowed_source_roots=roots)
    with pytest.raises(PermissionError, match="outside"):
        copy_into_agent_workspace("subs-mate", "../elsewhere", src, allowed_source_roots=roots)
    with pytest.raises(ValueError, match="absolute"):
        copy_into_agent_workspace("subs-mate", "", "staging", allowed_source_roots=roots)
    assert not (target / "SOUL.md").exists()


def test_write_tool_copies_from_the_callers_own_workspace(home, target, chowned):
    from olano.tools.olano_admin import olano_write_agent_file
    from olano.tools.talk_to import current_agent

    caller = home / "agents" / "agentfather"
    caller.mkdir(parents=True)
    (caller / "agent.json5").write_text(json.dumps({"name": "agentfather"}), encoding="utf-8")
    _staged(caller / "workspace" / "imports" / "ws")

    token = current_agent.set("agentfather")
    try:
        copied = json.loads(
            olano_write_agent_file.invoke(
                {"agent": "subs-mate", "path": "", "source": "imports/ws"}
            )
        )
        both = json.loads(
            olano_write_agent_file.invoke(
                {"agent": "subs-mate", "path": "a.md", "content": "x", "source": "imports/ws"}
            )
        )
        aliased = json.loads(
            olano_write_agent_file.invoke(
                {"agent": "subs-mate", "path": "again", "source": "/workspace/imports/ws"}
            )
        )
        neither = json.loads(olano_write_agent_file.invoke({"agent": "subs-mate", "path": "a.md"}))
        vault = json.loads(
            olano_write_agent_file.invoke(
                {"agent": "subs-mate", "path": "", "source": str(home / "agents" / "subs-mate")}
            )
        )
    finally:
        current_agent.reset(token)

    assert copied["files"] == 3
    assert (target / "SOUL.md").is_file()
    assert aliased["files"] == 3, aliased
    assert (target / "again" / "memories" / "2026-12-09.md").is_file()
    assert "not both" in both["error"]
    assert "content" in neither["error"]
    assert "outside your workspace" in vault["error"]
