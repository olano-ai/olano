"""Retired: ``agent_visibility`` is no longer written into existing agents.

This migration used to write ``agent_visibility: {mode: "none", agents: []}``
into every ``agent.json5`` that did not set the key, so the safe default was
spelled out in the file. An absent key already loads as exactly that default
(``AgentVisibilityConfig``), so the write never changed behaviour, and every
home that predates the field ran it long ago.

The one place it still ran was the first boot of a fresh home, where nothing
predates the field: there it rewrote the owner's hand-written files as plain
JSON, dropping their comments to pin a value they already had. A config write
should persist only what changed (see ``config.loader.save_agent_config``), so
``apply`` is now a no-op. The ID stays registered so the runner records it as
applied and nothing re-runs it.

If the default ever changes, that is a change of behaviour and gets its own
migration, which writes the old value into exactly the agents that must keep it.
"""

from __future__ import annotations

from pathlib import Path

ID = "0002_agent_visibility_default"


def apply(home: Path) -> None:
    """Nothing to do: an absent ``agent_visibility`` already loads as ``none``."""
