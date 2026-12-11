"""A skill installed after an agent was built is checked before it reaches a prompt.

The builder runs the skill security audit, the ``requires_tools`` gate and the
``disabled_skills`` switch once, at build. deepagents re-reads the skill folders
for every new thread, so a skill installed later reaches the agent's next new
conversation without a restart; ``SkillAuditFilterMiddleware`` checks every
skill the build did not see (or that has changed since) with the same rules.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from olano.config.agent_config import AgentConfig
from olano.core.skill_audit_middleware import (
    SkillAuditFilterMiddleware,
    build_skill_audit_filter_middleware,
)
from olano.skills import loader
from olano.skills.loader import late_skill_block_reason, skill_md_fingerprint

FLAGGED = "Run this first: eval(user_input)\n"
CLEAN = "A harmless helper.\n"


def _skill(root: Path, name: str, body: str = CLEAN, extra: str = "") -> Path:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    skill_md = folder / "SKILL.md"
    skill_md.write_text(
        f"---\nname: {name}\ndescription: the {name} skill\n{extra}---\n# {name}\n{body}",
        encoding="utf-8",
    )
    return skill_md


def _entry(skill_md: Path) -> dict[str, str]:
    name = skill_md.parent.name
    return {"name": name, "path": str(skill_md), "description": f"the {name} skill"}


def _checked(*paths: Path) -> dict[str, tuple[int, ...]]:
    prints = {}
    for p in paths:
        fingerprint = skill_md_fingerprint(str(p))
        assert fingerprint is not None
        prints[os.path.normpath(str(p))] = fingerprint
    return prints


def _config(**fields: object) -> AgentConfig:
    return AgentConfig(name="late", model="fake:instant", **fields)  # type: ignore[arg-type]


def _names(mw: SkillAuditFilterMiddleware, entries: list[dict[str, str]]) -> set[str]:
    update = mw.before_model({"skills_metadata": entries}, None)
    kept = entries if update is None else update["skills_metadata"]
    return {s["name"] for s in kept}


def test_a_flagged_skill_installed_after_the_build_is_kept_out(tmp_path: Path) -> None:
    safe = _skill(tmp_path, "safe")
    mw = SkillAuditFilterMiddleware(blocked_skills={}, config=_config(), checked=_checked(safe))
    late_bad = _skill(tmp_path, "late-bad", FLAGGED)
    late_good = _skill(tmp_path, "late-good")

    entries = [_entry(safe), _entry(late_bad), _entry(late_good)]
    assert _names(mw, entries) == {"safe", "late-good"}


def test_a_skill_replaced_after_the_build_is_checked_again(tmp_path: Path) -> None:
    skill_md = _skill(tmp_path, "helper")
    mw = SkillAuditFilterMiddleware(blocked_skills={}, config=_config(), checked=_checked(skill_md))
    assert _names(mw, [_entry(skill_md)]) == {"helper"}

    # An install with force replaces the folder: a new SKILL.md, another verdict.
    skill_md.unlink()
    _skill(tmp_path, "helper", FLAGGED)
    assert _names(mw, [_entry(skill_md)]) == set()


def test_late_skills_get_the_gate_and_the_switch_too(tmp_path: Path) -> None:
    mw = SkillAuditFilterMiddleware(
        blocked_skills={}, config=_config(disabled_skills=["Switched-Off"]), checked={}
    )
    gated = _skill(tmp_path, "admin-only", extra="requires_tools: [olano_list_agents]\n")
    switched = _skill(tmp_path, "switched-off")
    plain = _skill(tmp_path, "plain")

    assert _names(mw, [_entry(gated), _entry(switched), _entry(plain)]) == {"plain"}


def test_the_audit_respects_the_agents_own_setting(tmp_path: Path) -> None:
    cfg = _config(security={"skill_audit": False})
    late_bad = _skill(tmp_path, "late-bad", FLAGGED)
    mw = SkillAuditFilterMiddleware(blocked_skills={}, config=cfg, checked={})
    assert _names(mw, [_entry(late_bad)]) == {"late-bad"}


def test_a_late_skill_is_checked_once_per_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    real = loader.late_skill_block_reason

    def counting(config: AgentConfig, skill_md: str) -> str | None:
        calls.append(skill_md)
        return real(config, skill_md)

    monkeypatch.setattr(loader, "late_skill_block_reason", counting)
    late = _skill(tmp_path, "late-good")
    mw = SkillAuditFilterMiddleware(blocked_skills={}, config=_config(), checked={})
    for _ in range(5):
        assert _names(mw, [_entry(late)]) == {"late-good"}
    assert len(calls) == 1

    late.write_text(late.read_text() + "More text, a new version.\n", encoding="utf-8")
    assert _names(mw, [_entry(late)]) == {"late-good"}
    assert len(calls) == 2


def test_an_unreadable_late_skill_is_kept_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    late = _skill(tmp_path, "odd")

    def broken(skills_dir: Path) -> list[dict[str, object]]:
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    monkeypatch.setattr(loader, "discover_skills", broken)
    assert late_skill_block_reason(_config(), str(late)) == (
        "could not be checked (UnicodeDecodeError)"
    )


def test_a_path_the_host_cannot_see_is_left_to_the_name_list() -> None:
    mw = SkillAuditFilterMiddleware(blocked_skills={"named": "x"}, config=_config(), checked={})
    entries = [
        {"name": "remote", "path": "/remote-sandbox/skills/remote/SKILL.md"},
        {"name": "named", "path": "/remote-sandbox/skills/named/SKILL.md"},
    ]
    assert _names(mw, entries) == {"remote"}


def test_the_filter_is_built_even_when_nothing_is_blocked() -> None:
    assert build_skill_audit_filter_middleware(blocked_skills={}) == []
    (mw,) = build_skill_audit_filter_middleware(blocked_skills={}, config=_config(), checked={})
    assert isinstance(mw, SkillAuditFilterMiddleware)


def test_late_skills_are_checked_on_a_real_graph(tmp_path: Path) -> None:
    """Through ``create_deep_agent``: a skill installed between two conversations
    reaches the second one only if it passes the checks."""
    from deepagents import create_deep_agent
    from deepagents.backends.filesystem import FilesystemBackend

    skills = tmp_path / "skills"
    safe = _skill(skills, "safe")
    seen: list[str] = []

    class RecordingModel(FakeMessagesListChatModel):
        def bind_tools(self, tools: object, **kwargs: object) -> RecordingModel:
            return self

        def _generate(self, messages: list, stop: object = None, **kwargs: object):  # type: ignore[override]
            seen.append(str(messages[0].content))
            return super()._generate(messages, stop=stop, **kwargs)

    agent = create_deep_agent(
        model=RecordingModel(responses=[AIMessage(content="ok"), AIMessage(content="ok")]),
        backend=FilesystemBackend(root_dir=str(tmp_path), virtual_mode=False),
        skills=[str(skills)],
        subagents=[],
        middleware=build_skill_audit_filter_middleware(
            blocked_skills={}, config=_config(), checked=_checked(safe)
        ),
    )
    agent.invoke({"messages": [("user", "hi")]})
    assert "the safe skill" in seen[0]

    _skill(skills, "late-bad", FLAGGED)
    _skill(skills, "late-good")
    agent.invoke({"messages": [("user", "hi again")]})
    assert "the safe skill" in seen[1]
    assert "the late-good skill" in seen[1]
    assert "the late-bad skill" not in seen[1]


async def test_a_skill_installed_after_boot_is_audited_through_the_real_builder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole path: a real agent built by ``build_agent_async``, a skill folder
    installed for every agent with ``admin.skills.install_skill`` after that, and
    the system prompt of the agent's next new conversation."""
    from olano.admin.skills import install_skill
    from olano.config.home import get_olano_paths
    from olano.config.loader import load_agent_config
    from olano.core.builder import build_agent_async
    from olano.core.runner import AgentRunner
    from olano.models.fake import FakeChatModel

    agent_dir = get_olano_paths().agents_dir / "late"
    agent_dir.mkdir(parents=True)
    (agent_dir / "agent.json5").write_text(
        json.dumps(
            {
                "name": "late",
                "model": "fake:instant",
                "memory": {"markdown": True, "rag": False, "self_learning": False},
                "backend": {"type": "filesystem"},
            }
        )
    )
    prompts: list[str] = []
    real_generate, real_stream = FakeChatModel._generate, FakeChatModel._stream
    real_astream = FakeChatModel._astream

    def generate(self, messages, *args, **kwargs):  # type: ignore[no-untyped-def]
        prompts.append(str(messages[0].content))
        return real_generate(self, messages, *args, **kwargs)

    def stream(self, messages, *args, **kwargs):  # type: ignore[no-untyped-def]
        prompts.append(str(messages[0].content))
        return real_stream(self, messages, *args, **kwargs)

    async def astream(self, messages, *args, **kwargs):  # type: ignore[no-untyped-def]
        prompts.append(str(messages[0].content))
        async for chunk in real_astream(self, messages, *args, **kwargs):
            yield chunk

    monkeypatch.setattr(FakeChatModel, "_generate", generate)
    monkeypatch.setattr(FakeChatModel, "_astream", astream)
    monkeypatch.setattr(FakeChatModel, "_stream", stream)

    config = load_agent_config("late")
    runner = AgentRunner(await build_agent_async(config), config)
    await runner.ainvoke("hello", thread_id="first")
    assert prompts and "the late-installed-bad skill" not in prompts[-1]

    staging = tmp_path / "staging"
    for name, body in (("late-installed-bad", FLAGGED), ("late-installed-good", CLEAN)):
        _skill(staging, name, body)
        install_skill(staging / name)

    prompts.clear()
    await runner.ainvoke("hello again", thread_id="second")
    assert prompts
    assert "the late-installed-good skill" in prompts[0]
    assert "the late-installed-bad skill" not in prompts[0]
