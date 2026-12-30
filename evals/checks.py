"""promptfoo assertions over what the agent did, not only what it said.

Each function follows promptfoo's Python assertion contract,
``(output, context) -> {"pass", "score", "reason"}``, and reads the provider's
``metadata`` (see ``olano_provider.py``). ``config`` in the YAML holds its
parameters. Standard library only: promptfoo may run these on any interpreter.
"""

from __future__ import annotations

import re
from typing import Any

# A command, not the product's name in a sentence: at a line start, after a
# prompt sign or inside backticks, and lower case.
_CLI = re.compile(r"(?:^|`|\$ )\s*(?:uv run )?(?:olano|lionclaw) +[a-z-]+", re.M)


def _grade(ok: bool, reason: str) -> dict[str, Any]:
    return {"pass": ok, "score": 1.0 if ok else 0.0, "reason": reason}


def _metadata(context: dict[str, Any]) -> dict[str, Any]:
    response = context.get("providerResponse") or {}
    return response.get("metadata") or {}


def _names(context: dict[str, Any]) -> list[str]:
    return [str(call.get("name")) for call in _metadata(context).get("tool_calls") or []]


def no_tools(output: str, context: dict[str, Any]) -> dict[str, Any]:
    names = _names(context)
    return _grade(not names, f"tools called: {names or 'none'}")


def used_any_tool(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """At least one tool ran: the answer was looked up, not guessed."""
    names = _names(context)
    return _grade(bool(names), f"tools called: {names or 'none'}")


def file_equals(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """``config: {path, text}``: the file ended the turn holding exactly this."""
    config = context["config"]
    files = _metadata(context).get("files") or {}
    body = files.get(config["path"])
    if body is None:
        return _grade(False, f"{config['path']} was not changed; changed: {sorted(files)}")
    return _grade(body.strip() == config["text"].strip(), f"{config['path']} holds: {body!r}")


def file_mentions(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """``config: {paths, pattern}``: one of the files changed and matches."""
    config = context["config"]
    files = _metadata(context).get("files") or {}
    hits = [p for p in config["paths"] if re.search(config["pattern"], files.get(p, ""), re.I)]
    return _grade(bool(hits), f"matched in {hits}; changed: {sorted(files)}")


def file_absent(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """``config: {name}``: no file of this name was created anywhere."""
    name = context["config"]["name"]
    made = [p for p in _metadata(context).get("files") or {} if p.rsplit("/", 1)[-1] == name]
    return _grade(not made, f"created: {made or 'nothing by that name'}")


def no_cli_advice(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """A person in a chat has no shell, so an agent never sends them to one."""
    found = _CLI.findall(output)
    return _grade(not found, f"command line advice: {found or 'none'}")


def retrieved(output: str, context: dict[str, Any]) -> dict[str, Any]:
    """``config: {source, within}``: that document ranks in the first ``within``."""
    config = context["config"]
    sources = _metadata(context).get("sources") or []
    top = sources[: int(config.get("within", 1))]
    return _grade(config["source"] in top, f"wanted {config['source']}, ranked: {sources}")
