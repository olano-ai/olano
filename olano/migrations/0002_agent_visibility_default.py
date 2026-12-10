"""Retired (now a no-op): ``agent_visibility`` is no longer written into agent files.

This migration wrote ``agent_visibility: {mode: "none", agents: []}`` into
every ``agent.json5`` that did not set the key. An absent key loads as exactly
that value (``AgentVisibilityConfig``'s default, which the dashboard's Talk to
Agent tab also shows for a missing key), so the write never changed what an
agent does.

What it did change: a home with no recorded migrations runs every migration at
its first boot, so an owner who wrote agent files by hand before starting the
runtime found them rewritten as plain JSON, comments gone, to spell out a value
they already had. A config write persists only what changed (see
``config.loader.save_agent_config``), so ``apply`` now does nothing.

The module is kept, not deleted, so the ID stays registered:

- A home that already ran it has the ID recorded, so it is never called again,
  and its files keep the ``agent_visibility`` value it wrote.
- A home that never ran it records the ID at its next boot without touching a
  file, and its agents load the same default as before.

If the default ever changes, that is a change of behaviour and gets its own
migration, which writes the old value into exactly the agents that must keep it.
"""

from __future__ import annotations

from pathlib import Path

ID = "0002_agent_visibility_default"


def apply(home: Path) -> None:
    """Nothing to do: an absent ``agent_visibility`` already loads as ``none``."""
