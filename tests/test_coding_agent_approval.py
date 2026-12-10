"""Shell-strength tools go through shell approval, under the name the model calls.

Two gaps this pins shut:

* ``coding_agent_run`` hands a task to a coding agent that runs commands of its
  own choosing in the agent's sandbox, so it is at least as strong as
  ``execute``. It sat in no approval category, so no profile, toggle or Mode
  ever made it wait, while the user guide promised an approval card.
* The approval map is matched against the runtime tool name. ``node_run``
  resolves to a tool named ``node_run_tool``, and with only the registry key
  listed, its calls never paused under Supervised or Locked-down.
"""

from __future__ import annotations

from typing import Any

import pytest

from olano.config.agent_config import AgentConfig
from olano.core.builder import _build_interrupt_on
from olano.core.runner import _classify_interrupt_action_risk, _is_action_auto_approved
from olano.security.hitl_policy import CATEGORY_TOOLS, resolve_approval_set, tool_category


def _config(**security: Any) -> AgentConfig:
    return AgentConfig(name="folio", model="fake:instant", security=security)


def test_coding_agent_run_is_a_shell_tool() -> None:
    assert tool_category("coding_agent_run") == "shell"


def test_node_run_is_gated_under_its_runtime_name() -> None:
    from olano.tools.registry import resolve_tools

    (tool,) = resolve_tools(["node_run"])
    assert tool.name == "node_run_tool"
    assert tool_category("node_run_tool") == "shell"
    assert "node_run_tool" in resolve_approval_set(_config(profile="safe"))


@pytest.mark.parametrize(
    ("security", "asks"),
    [
        ({"profile": "developer"}, False),
        ({"profile": "safe"}, True),
        ({"profile": "production"}, True),
        ({"profile": "developer", "hitl_shell": True}, True),
        ({"profile": "developer", "tools": {"coding_agent_run": {"approval": "always"}}}, True),
        ({"profile": "safe", "tools": {"coding_agent_run": {"approval": "never"}}}, False),
        ({"profile": "safe", "hitl_enabled": False}, False),
    ],
    ids=[
        "trusted",
        "supervised",
        "locked-down",
        "trusted-ask-before-shell",
        "trusted-always",
        "supervised-never",
        "approvals-off",
    ],
)
def test_coding_agent_run_asks_like_a_shell_command(security: dict[str, Any], asks: bool) -> None:
    config = _config(**security)

    assert ("coding_agent_run" in resolve_approval_set(config)) is asks
    interrupt_on = _build_interrupt_on(config) or {}
    assert ("coding_agent_run" in interrupt_on) is asks


@pytest.mark.parametrize(
    "args",
    [
        {"task": "Fix the failing test in shop/", "workdir": "shop"},
        # A command-shaped argument must not let it grade as a harmless `ls`.
        {"task": "List the files", "workdir": "shop", "command": "ls"},
    ],
    ids=["task", "command-shaped"],
)
def test_coding_agent_run_is_never_low_risk(args: dict[str, Any]) -> None:
    action = {"name": "coding_agent_run", "args": args}

    assert _classify_interrupt_action_risk(action) == "high"
    config = _config(profile="safe", hitl_auto_approve_low_risk=True)
    assert _is_action_auto_approved(action, config) is False


def test_low_risk_shell_command_still_auto_approves() -> None:
    # The control for the test above: the switch keeps working for a real
    # read-only command, so the refusal really is about coding_agent_run.
    action = {"name": "execute", "args": {"command": "ls"}}
    config = _config(profile="safe", hitl_auto_approve_low_risk=True)

    assert _classify_interrupt_action_risk(action) == "low"
    assert _is_action_auto_approved(action, config) is True


def test_every_listed_tool_is_gated_under_the_name_it_runs_as() -> None:
    """A registry key and the tool it resolves to belong to the same category.

    deepagents matches the approval map against the name the model calls, so a
    key whose tool runs under another name is gated only on paper. Names that
    do not resolve here (deepagents' own ``execute``, ``write_file``,
    ``edit_file`` and ``task``, and listed runtime names) are skipped.
    """
    from olano.tools import registry

    mismatches: list[tuple[str, str, str]] = []
    for category, names in CATEGORY_TOOLS.items():
        for key in sorted(names):
            resolved = registry._resolve_name(key)
            if resolved is None:
                continue
            for tool in resolved if isinstance(resolved, list) else [resolved]:
                runtime_name = str(getattr(tool, "name", ""))
                if runtime_name not in names:
                    mismatches.append((category, key, runtime_name))

    assert mismatches == [], (
        "List the runtime name next to the registry key in hitl_policy.CATEGORY_TOOLS: "
        f"{mismatches}"
    )
