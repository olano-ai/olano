"""A programmatic config edit writes back only what it changed.

``save_agent_config`` used to serialize the whole validated model, so one
``self_add_toolkit("pages")`` on a hand-written ``agent.json5`` with no
``tools`` key rewrote it as a 65-key dump whose ``tools`` held the validator's
merged list: every default the agent is granted implicitly plus the 7 pages
tools. That pinned the agent to the defaults of the release that wrote it.

Every test here starts from a hand-written, commented file. Comments cannot
survive (there is no comment-preserving JSON5 writer, so a save is plain JSON);
everything else the edit did not touch must.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from olano import admin
from olano.admin.integrations import expand_toolkit
from olano.config import loader
from olano.config.home import get_olano_paths
from olano.config.loader import load_agent_config
from olano.config.minimal_write import minimal_update
from olano.tools import self_config_tools
from olano.tools.talk_to import current_agent

HAND_WRITTEN = """{
  // Scout: written by hand, deliberately without a tools key.
  name: "scout",
  "model": "fake:instant",
  "description": "Finds things",
  "system_prompt": "You scout things.", // keep it short
  "env": {"API_BASE": "${SCOUT_API_BASE}"},
}
"""


def _path(name: str = "scout") -> Path:
    return get_olano_paths().agents_dir / name / "agent.json5"


def _seed(text: str = HAND_WRITTEN, name: str = "scout") -> Path:
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _raw(name: str = "scout") -> dict:
    return json.loads(_path(name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOUT_API_BASE", "https://api.scout.test")
    # The toolkit report reads credentials; keep the developer's own out of it.
    monkeypatch.setattr("olano.tools._credentials.get_credential", lambda name, default="": default)


@pytest.fixture
def as_scout():
    token = current_agent.set("scout")
    yield "scout"
    current_agent.reset(token)


def test_self_add_toolkit_writes_only_the_added_tool_names(as_scout: str) -> None:
    """The builders' report, through the agent's own tool."""
    _seed()
    defaults = list(load_agent_config("scout", source="home").tools)
    pages = expand_toolkit("pages")

    out = json.loads(self_config_tools.self_add_toolkit.invoke({"name": "pages"}))

    assert out["added"] == pages
    raw = _raw()
    assert list(raw) == ["name", "model", "description", "system_prompt", "env", "tools"]
    # Only the names the edit added: none of the implicit defaults.
    assert raw["tools"] == pages
    # What the edit did not touch keeps its spelling, placeholders included.
    assert raw["system_prompt"] == "You scout things."
    assert raw["env"] == {"API_BASE": "${SCOUT_API_BASE}"}
    # And the agent still runs with every default plus the new toolkit.
    loaded = load_agent_config("scout", source="home")
    assert set(loaded.tools) == set(defaults) | set(pages)
    assert loaded.env["API_BASE"] == "https://api.scout.test"


def test_removing_the_toolkit_takes_back_exactly_its_names(as_scout: str) -> None:
    _seed(HAND_WRITTEN.replace('"description"', '"tools": ["web_search"],\n  "description"'))
    self_config_tools.self_add_toolkit.invoke({"name": "pages"})
    assert _raw()["tools"] == ["web_search", *expand_toolkit("pages")]

    out = json.loads(self_config_tools.self_remove_toolkit.invoke({"name": "pages"}))

    assert out["requires_restart"] is True
    assert _raw()["tools"] == ["web_search"]


def test_an_unrelated_edit_writes_one_key() -> None:
    _seed()
    admin.update_agent("scout", {"description": "Finds more things"})

    raw = _raw()
    assert list(raw) == ["name", "model", "description", "system_prompt", "env"]
    assert raw["description"] == "Finds more things"
    # Fields the validator fills at load are not frozen into the file.
    assert "display_name" not in raw and "agent_visibility" not in raw


def test_values_the_validator_derives_stay_derived() -> None:
    """Customer-service mode fills prompt_extension and mirrors per_customer, and
    a security profile fills its own defaults: none of that is an edit."""
    _seed(
        '{\n  // a support desk\n  "name": "desk", "model": "fake:instant",\n'
        '  "customer_service": {"enabled": true},\n'
        '  "security": {"profile": "production"},\n}\n',
        name="desk",
    )
    admin.update_agent("desk", {"description": "Answers customers"})

    raw = _raw("desk")
    assert raw["customer_service"] == {"enabled": True}
    assert raw["security"] == {"profile": "production"}
    assert "memory" not in raw
    loaded = load_agent_config("desk", source="home")
    assert loaded.memory.per_customer is True
    assert loaded.customer_service.prompt_extension  # still filled at load


def test_builtin_subagents_stay_implicit() -> None:
    from olano.admin.subagents import add_subagent

    _seed(
        '{\n  "name": "lead", "model": "fake:instant",\n'
        '  "builtin_subagents": ["ops"], // injected at load\n'
        '  "subagents": [{"name": "helper", "description": "helps", "system_prompt": "help"}],\n'
        "}\n",
        name="lead",
    )
    builtin = [s.name for s in load_agent_config("lead", source="home").subagents][1:]
    assert builtin  # the validator appends the built-in subagent

    add_subagent("lead", name="writer", description="writes", system_prompt="write")

    assert [s["name"] for s in _raw("lead")["subagents"]] == ["helper", "writer"]
    names = [s.name for s in load_agent_config("lead", source="home").subagents]
    assert set(names) == {"helper", "writer", *builtin}


def test_a_minimal_document_that_would_load_differently_is_repaired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The safety net: whatever the diff computes, the file must load as the
    full document would. A diff that drops the edit gets the edited key back."""
    _seed()
    monkeypatch.setattr(loader, "minimal_update", lambda old_raw, *a, **k: dict(old_raw))

    admin.add_toolkit("scout", "pages")

    raw = _raw()
    assert raw["system_prompt"] == "You scout things."  # still the file's own document
    assert "agent_visibility" not in raw  # not the full dump
    assert set(expand_toolkit("pages")) <= set(load_agent_config("scout", source="home").tools)


def test_a_failing_diff_falls_back_to_the_full_document(monkeypatch: pytest.MonkeyPatch) -> None:
    _seed()

    def _boom(*_a: object, **_k: object) -> dict:
        raise RuntimeError("diff failed")

    monkeypatch.setattr(loader, "minimal_update", _boom)
    admin.add_toolkit("scout", "pages")

    raw = _raw()
    assert len(raw) > 20  # the old writer's full dump: behaviour can only stay the same
    assert set(expand_toolkit("pages")) <= set(load_agent_config("scout", source="home").tools)


# ── the diff itself ──────────────────────────────────────────────────────────


def test_scalar_lists_change_by_the_entries_the_edit_touched() -> None:
    old_raw = {"tools": ["${MY_TOOL}", "b"]}
    old_eff = {"tools": ["a", "b", "default_1"]}  # ${MY_TOOL} loads as "a"
    new_eff = {"tools": ["b", "default_1", "c"]}

    out = minimal_update(
        old_raw, old_eff, new_eff, resolve=lambda v: "a" if v == "${MY_TOOL}" else v
    )

    assert out == {"tools": ["b", "c"]}  # "a" removed by its raw spelling, no default written


def test_entries_keep_their_spelling_and_validator_added_ones_stay_out() -> None:
    old_raw = {"mcp_servers": [{"url": "https://a.test", "headers": {"K": "${KEY}"}}]}
    old_eff = {
        "mcp_servers": [{"url": "https://a.test", "headers": {"K": "secret"}, "auth": "none"}]
    }
    new_eff = {
        "mcp_servers": [
            {"url": "https://b.test", "headers": {}, "auth": "none"},
            {"url": "https://a.test", "headers": {"K": "secret"}, "auth": "oauth"},
        ]
    }

    out = minimal_update(old_raw, old_eff, new_eff)

    assert out["mcp_servers"] == [
        {"url": "https://b.test", "headers": {}, "auth": "none"},
        {"url": "https://a.test", "headers": {"K": "${KEY}"}, "auth": "oauth"},
    ]


def test_a_removed_mapping_key_leaves_the_file() -> None:
    old_raw = {"env": {"A": "1", "B": "${B}"}, "note": "kept: unknown to the model"}
    old_eff = {"env": {"A": "1", "B": "two"}}
    new_eff = {"env": {"B": "two"}}

    assert minimal_update(old_raw, old_eff, new_eff) == {
        "env": {"B": "${B}"},
        "note": "kept: unknown to the model",
    }
