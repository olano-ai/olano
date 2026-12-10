"""Write back only what an ``agent.json5`` edit changed.

Every model-based config writer (``mutate_agent_config``, ``admin.update_agent``,
``self_add_toolkit`` and the rest of the self-configuration tools, the MCP OAuth
back-fill) ends in ``save_agent_config``, which used to serialize the whole
validated model. One programmatic edit of a hand-written file therefore wrote
every default in as an explicit key, and ``tools`` came back as the list the
validator merges for the running agent: the explicit names plus every tool the
agent is granted implicitly. Persisting that merged list pins the agent to the
defaults of whichever release wrote it: a default retired or made opt-in later
stays granted, and ``default_internal_tools: false`` or customer-service mode
can no longer take it away.

:func:`minimal_update` computes the document to write instead: the file as it is
on disk, with only the values the edit changed written into it. A key the file
never set stays unset, a value the edit did not touch keeps its spelling
(``${VAR}`` placeholders included), and a list the validator extends (``tools``,
``subagents``) gains or loses only the entries the edit added or removed.

Comments cannot be kept: there is no comment-preserving JSON5 writer in the
tree, so a programmatic save is plain JSON.

The module is pure (no I/O, no model import) so the loader can call it on the
earliest import path; ``save_agent_config`` validates the result and falls back
to the full dump whenever it would load differently (``comparable`` is the
yardstick).
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

# A key that is absent from a document (distinct from a ``null`` value).
_MISSING: Any = object()

# Keys that identify "the same entry" in a list of objects across an edit, most
# specific first. Mirrors ``loader._IDENTITY_KEYS``.
_IDENTITY_KEYS = ("url", "id", "name", "type")

# Lists the validator extends with entries the file never named: ``tools`` gets
# the implicit defaults appended, ``subagents`` the built-in subagents. Where an
# entry lands relative to the explicit ones carries no meaning, so the
# comparison ignores order for these two.
_ORDER_FREE_LISTS = ("tools", "subagents")


def _identity(value: Any) -> Any:
    return value


def minimal_update(
    old_raw: dict[str, Any],
    old_eff: dict[str, Any],
    new_eff: dict[str, Any],
    *,
    resolve: Callable[[Any], Any] = _identity,
) -> dict[str, Any]:
    """The on-disk document ``old_raw`` with the edit ``old_eff`` -> ``new_eff`` applied.

    ``old_eff`` is what ``old_raw`` loads into and ``new_eff`` what the caller
    wants saved, both as ``model_dump`` output. ``resolve`` maps a raw value to
    what it loads as (``${VAR}`` interpolation), so a list entry spelled as a
    placeholder still matches the value the edit removed.
    """
    patched = _patch(old_raw, old_eff, new_eff, resolve)
    if isinstance(patched, dict):
        return patched
    return copy.deepcopy(new_eff)  # pragma: no cover - a config is always a dict


def comparable(effective: dict[str, Any]) -> dict[str, Any]:
    """A loaded config, normalized for "does this load the same?" checks."""
    out = dict(effective)
    tools = out.get("tools")
    if isinstance(tools, list):
        out["tools"] = sorted(tools, key=repr)
    subagents = out.get("subagents")
    if isinstance(subagents, list):
        out["subagents"] = sorted(
            subagents,
            key=lambda s: str(s.get("name") or "").lower() if isinstance(s, dict) else repr(s),
        )
    return out


def _patch(raw: Any, old: Any, new: Any, resolve: Callable[[Any], Any]) -> Any:
    """Apply one value's edit to its raw spelling (``_MISSING`` = absent)."""
    if old == new:
        return raw  # untouched: keep the file's spelling, or keep it absent
    if isinstance(new, dict) and isinstance(old, dict):
        if raw is _MISSING:
            base: dict[str, Any] = {}
        elif isinstance(raw, dict):
            base = dict(raw)
        else:
            return copy.deepcopy(new)  # some other spelling: replace it
        for key, value in new.items():
            patched = _patch(base.get(key, _MISSING), old.get(key, _MISSING), value, resolve)
            if patched is _MISSING:
                base.pop(key, None)
            else:
                base[key] = patched
        for key in old:
            if key not in new:
                base.pop(key, None)  # the edit removed it (a free-form mapping)
        return base
    if isinstance(new, list) and isinstance(old, list):
        return _patch_list(raw, old, new, resolve)
    return copy.deepcopy(new)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, str | int | float | bool)


def _patch_list(raw: Any, old: list[Any], new: list[Any], resolve: Callable[[Any], Any]) -> Any:
    if raw is _MISSING:
        base: list[Any] = []
    elif isinstance(raw, list):
        if raw == old:
            return copy.deepcopy(new)  # the file spells the list exactly as it loads
        base = raw
    else:
        return copy.deepcopy(new)
    if all(_is_scalar(x) for x in (*base, *old, *new)):
        return _patch_scalars(base, old, new, resolve)
    return _patch_entries(base, old, new, resolve)


def _patch_scalars(
    base: list[Any], old: list[Any], new: list[Any], resolve: Callable[[Any], Any]
) -> list[Any]:
    """Set-style edit of a list the validator extends or normalizes.

    The file's own entries keep their order and spelling; entries the edit
    removed go, entries it added are appended. An entry the validator added
    (an implicit default tool) is never written in.
    """
    old_set = set(old)
    removed = old_set - set(new)
    out = [x for x in base if resolve(x) not in removed]
    present = {resolve(x) for x in out}
    for item in new:
        if item not in old_set and item not in present:
            out.append(item)
            present.add(item)
    return out


def _pair(new: list[Any], old: list[Any]) -> list[int | None]:
    """For each new entry, the index of the old entry it is (or None).

    Identical entries pair first, so an untouched entry keeps its raw spelling
    wherever it moved; an edited one then finds its original by identity key.
    An entry that matches neither is new.
    """
    taken: set[int] = set()
    result: list[int | None] = [None] * len(new)
    for i, item in enumerate(new):
        for j, candidate in enumerate(old):
            if j not in taken and candidate == item:
                result[i] = j
                taken.add(j)
                break
    for key in _IDENTITY_KEYS:
        for i, item in enumerate(new):
            if result[i] is not None or not isinstance(item, dict):
                continue
            ident = item.get(key)
            if not isinstance(ident, str) or not ident:
                continue
            for j, candidate in enumerate(old):
                if j not in taken and isinstance(candidate, dict) and candidate.get(key) == ident:
                    result[i] = j
                    taken.add(j)
                    break
    return result


def _patch_entries(
    base: list[Any], old: list[Any], new: list[Any], resolve: Callable[[Any], Any]
) -> list[Any]:
    """Edit a list of objects entry by entry.

    The validator maps the file's entries onto the first ``len(base)`` loaded
    entries in order and only ever appends (``subagents`` gains the built-in
    subagents), so ``base[j]`` is how ``old[j]`` is spelled for ``j <
    len(base)``, and the rest were added by the validator: those stay out of
    the file unless the edit changed them.
    """
    if len(base) > len(old):
        return copy.deepcopy(new)  # cannot tell which entry loaded as which
    out: list[Any] = []
    for item, j in zip(new, _pair(new, old), strict=True):
        if j is None:
            out.append(copy.deepcopy(item))
        elif j < len(base):
            out.append(_patch(base[j], old[j], item, resolve))
        elif item != old[j]:
            out.append(copy.deepcopy(item))  # a validator-added entry, now edited
    return out
