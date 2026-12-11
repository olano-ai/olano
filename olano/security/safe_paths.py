"""Path containment for names that arrive from a request.

An agent handle, an upload's filename or an OAuth slug becomes a path
component in many places. ``contained_path`` is the one join that refuses a
component able to leave its root (``..``, an absolute path, a separator), so
a caller never has to trust that every route validated the name first.
"""

from __future__ import annotations

import os
from pathlib import Path


class UnsafePathError(ValueError):
    """A path component would resolve outside the directory it belongs in."""


def is_single_segment(name: object) -> bool:
    """True when *name* is usable as exactly one path component."""
    if not isinstance(name, str) or not name or name in (".", ".."):
        return False
    return not any(ch in name for ch in ("/", "\\", "\x00"))


def contained_path(root: str | os.PathLike[str], *parts: str) -> Path:
    """Join *parts* under *root*; raise ``UnsafePathError`` if the result leaves it.

    Lexical only (no symlink resolution), so a clean input comes back as the
    same path ``Path(root).joinpath(*parts)`` would have produced.
    """
    base = os.path.normpath(os.fspath(root))
    # os.path on purpose: the join and the prefix test must be purely lexical.
    full = os.path.normpath(os.path.join(base, *parts))  # noqa: PTH118
    prefix = base if base.endswith(os.sep) else base + os.sep
    if not full.startswith(prefix):
        raise UnsafePathError(f"path escapes {base!r}")
    return Path(full)
