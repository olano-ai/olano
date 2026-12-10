"""Cross-agent workspace file access for the admin (AgentFather) tool layer.

Agent shells are isolated from each other's workspaces by design — an agent's
sandbox cannot even see ``<home>/agents/<other>/...``. AgentFather's privilege
to inspect and modify other agents lives in THIS in-process layer instead, so
every operation is scoped, validated, and (for writes) HITL-gated at the tool
layer, rather than handed out as raw filesystem reach.

Every path is resolved and required to stay inside the target agent's
``workspace/`` — traversal (``..``) and symlink escapes land outside the root
after resolution and are rejected. Writes create missing parents (an agent that
exists only as config has no workspace yet) and hand ownership to the sandbox
uid so the target agent can edit what was written for it.
"""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path
from typing import Any

from olano.config.home import get_olano_paths

# A workspace file an admin tool reads back into a model turn, not a data lane.
_READ_MAX_BYTES = 256 * 1024
_WRITE_MAX_BYTES = 2 * 1024 * 1024
_LIST_MAX_ENTRIES = 500

# A copy is a data lane (an import moves a whole workspace in one approved
# call), so it gets its own, larger bounds. They are about stopping a mistaken
# source (a home directory, a disk image), not about policing content.
_COPY_MAX_FILES = 5_000
_COPY_MAX_BYTES = 300 * 1024 * 1024
_COPY_MAX_FILE_BYTES = 25 * 1024 * 1024

# Top-level workspace folders a copy may not write into, with the reason the
# caller is told. Skills have their own install path with its own checks
# (frontmatter, name, re-discovery), and the rest is the runtime's to manage.
_COPY_REFUSED_TOP = {
    "skills": "install skills with olano_install_skill, which checks them first",
    ".olano": "it holds the runtime's own state for that agent",
    ".lionclaw": "it holds the runtime's own state for that agent",
    "system": "the runtime keeps that folder in step with the installed version",
}


def _workspace_root(agent: str) -> Path:
    paths = get_olano_paths()
    if not (paths.agents_dir / agent / "agent.json5").is_file():
        raise ValueError(f"Agent '{agent}' does not exist. Create the agent first.")
    return paths.agent_workspace_dir(agent)


def _resolve_inside(root: Path, rel: str) -> Path:
    """Resolve ``rel`` against ``root`` and require the result stays inside it.

    ``resolve()`` follows symlinks and collapses ``..``, so a projection like
    ``shared/default`` (a symlink out of the workspace) or a crafted
    ``../../vault`` both resolve outside the root and are refused with the same
    message — the caller only ever learns "outside the workspace".
    """
    candidate = (root / rel.lstrip("/")) if rel else root
    resolved = candidate.resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise PermissionError(f"Path '{rel}' is outside agent workspace '{root}'.")
    return resolved


def _root_hint(root: Path, rel: str) -> str | None:
    """The path a caller meant when it started ``rel`` at the workspace folder itself.

    Every path here is already inside the workspace, so ``workspace/MEMORY.md``
    names a folder called ``workspace`` inside it. Callers that copy a staged
    tree's layout write it that way. Returns what they meant (``""`` for the
    top level), or None when ``rel`` does not start that way or the workspace
    really has a ``workspace/`` folder, which is never second-guessed.
    """
    first, _, rest = rel.strip().lstrip("/").partition("/")
    if first == "workspace" and not (root / "workspace").exists():
        return rest
    return None


def list_agent_workspace(agent: str, path: str = "") -> dict[str, Any]:
    """List a directory inside another agent's workspace (read-only).

    Returns name/kind/size per entry, capped at ``_LIST_MAX_ENTRIES``. A missing
    workspace (agent never booted) reports ``exists: False`` rather than
    erroring — that state is the answer, not a failure.
    """
    root = _workspace_root(agent)
    target = _resolve_inside(root, path)
    if not target.exists():
        missing: dict[str, Any] = {
            "agent": agent,
            "path": path or ".",
            "exists": False,
            "entries": [],
        }
        meant = _root_hint(root, path) if root.is_dir() else None
        if meant is not None:
            missing["hint"] = "Paths start inside the workspace: " + (
                f"try '{meant}'." if meant else "leave path empty for its top level."
            )
        return missing
    if not target.is_dir():
        raise NotADirectoryError(f"'{path}' is a file — use olano_read_agent_file.")
    entries: list[dict[str, Any]] = []
    truncated = False
    for child in sorted(target.iterdir()):
        if len(entries) >= _LIST_MAX_ENTRIES:
            truncated = True
            break
        try:
            stat = child.lstat()
            kind = "symlink" if child.is_symlink() else "dir" if child.is_dir() else "file"
            entries.append({"name": child.name, "kind": kind, "size": stat.st_size})
        except OSError:
            continue
    return {
        "agent": agent,
        "path": path or ".",
        "exists": True,
        "entries": entries,
        "truncated": truncated,
    }


def read_agent_workspace_file(agent: str, path: str) -> dict[str, Any]:
    """Read a text file inside another agent's workspace (read-only, capped)."""
    root = _workspace_root(agent)
    target = _resolve_inside(root, path)
    if not target.is_file():
        meant = _root_hint(root, path)
        hint = f" Paths start inside the workspace: try '{meant}'." if meant else ""
        raise FileNotFoundError(f"'{path}' does not exist in agent '{agent}''s workspace.{hint}")
    size = target.stat().st_size
    if size > _READ_MAX_BYTES:
        raise ValueError(
            f"'{path}' is {size} bytes — larger than the {_READ_MAX_BYTES}-byte admin "
            "read cap. Ask the target agent to summarize it, or read a narrower file."
        )
    return {
        "agent": agent,
        "path": path,
        "size": size,
        "content": target.read_text(encoding="utf-8", errors="replace"),
    }


def write_agent_workspace_file(
    agent: str, path: str, content: str, *, overwrite: bool = True
) -> dict[str, Any]:
    """Write a text file into another agent's workspace (HITL-gated at the tool).

    Creates missing parents — the workspace itself included, so seeding an agent
    that has never booted works. Ownership of the file and every freshly created
    directory level is handed to the sandbox uid, or the target agent could read
    but never edit what was written for it.
    """
    if len(content.encode("utf-8")) > _WRITE_MAX_BYTES:
        raise ValueError(f"Content exceeds the {_WRITE_MAX_BYTES}-byte admin write cap.")
    root = _workspace_root(agent)
    target = _resolve_inside(root, path)
    if target == root.resolve():
        raise IsADirectoryError("Path must name a file inside the workspace, not its root.")
    existed = target.exists()
    if existed and not overwrite:
        raise FileExistsError(f"'{path}' already exists. Pass overwrite=True to replace it.")
    if existed and target.is_dir():
        raise IsADirectoryError(f"'{path}' is a directory.")

    from olano.core.builder import chown_for_sandbox

    root_resolved = root.resolve()
    missing: list[Path] = []
    probe = target.parent
    while probe != root_resolved and not probe.exists():
        missing.append(probe)
        probe = probe.parent
    if not root_resolved.exists():
        missing.append(root_resolved)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    for created in (*missing, target):
        chown_for_sandbox(created)
    return {
        "agent": agent,
        "path": path,
        "bytes": len(content.encode("utf-8")),
        "created": not existed,
        "note": "A running agent sees the file immediately (same directory its tools use).",
    }


def _copy_source_root(source: str | Path, allowed_source_roots: list[Path] | None) -> Path:
    """Resolve and vet the source of a copy: it must be the caller's own data.

    Same rules as ``admin.install_skill``: never a secret or product tree, and,
    from the tool layer, only inside the calling agent's workspace or the shared
    folder. A relative path is refused rather than read against the runtime's
    working directory (the tool layer re-roots one on the caller's workspace).
    """
    raw = Path(source).expanduser()
    if not raw.is_absolute():
        raise ValueError(f"Source '{source}' must be an absolute path.")
    if raw.is_symlink():
        raise ValueError(f"Source '{source}' is a symlink, which a copy does not follow.")
    try:
        resolved = raw.resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError(f"Source '{source}' does not exist.") from exc

    paths = get_olano_paths()
    for tree in (paths.vault_dir, Path("/opt/olano"), Path("/app"), Path("/etc")):
        try:
            tree_resolved = tree.resolve() if tree.exists() else tree
        except OSError:
            tree_resolved = tree
        if resolved == tree_resolved or tree_resolved in resolved.parents:
            raise PermissionError(f"A copy may not read from '{tree}'.")
    if allowed_source_roots is not None:
        roots = [r.resolve() for r in allowed_source_roots]
        if not any(resolved == r or r in resolved.parents for r in roots):
            raise PermissionError(
                f"Source '{source}' is outside your workspace and the shared folder. "
                "Put the files in your workspace first, then copy them."
            )
    return resolved


def _copy_plan(source: Path) -> tuple[list[tuple[Path, str]], int]:
    """List what a copy of ``source`` would write: (file, relative path) pairs.

    Refuses symlinks and anything that is not a regular file or directory, for
    the reason ``admin.skills._validate_skill_source_tree`` gives: the copy runs
    as the runtime, and a followed link would launder whatever the runtime can
    read into the destination.
    """
    if source.is_file():
        size = source.stat().st_size
        if size > _COPY_MAX_FILE_BYTES:
            raise ValueError(
                f"'{source.name}' is {size} bytes, over the "
                f"{_COPY_MAX_FILE_BYTES // (1024 * 1024)} MB per-file copy limit."
            )
        return [(source, source.name)], size
    if not source.is_dir():
        raise ValueError(f"Source '{source}' is neither a file nor a folder.")
    files: list[tuple[Path, str]] = []
    total = 0
    for dirpath, dirnames, filenames in os.walk(source):
        dirnames.sort()
        for name in sorted((*dirnames, *filenames)):
            entry = Path(dirpath) / name
            mode = entry.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ValueError(
                    f"The source contains a symlink ('{entry}'); copy the real files instead."
                )
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f"The source contains a special file ('{entry}').")
        for name in sorted(filenames):
            entry = Path(dirpath) / name
            size = entry.stat().st_size
            if size > _COPY_MAX_FILE_BYTES:
                raise ValueError(
                    f"'{entry.relative_to(source)}' is {size} bytes, over the "
                    f"{_COPY_MAX_FILE_BYTES // (1024 * 1024)} MB per-file copy limit."
                )
            total += size
            files.append((entry, entry.relative_to(source).as_posix()))
            if len(files) > _COPY_MAX_FILES:
                raise ValueError(
                    f"The source holds more than {_COPY_MAX_FILES} files; "
                    "point at a smaller folder."
                )
            if total > _COPY_MAX_BYTES:
                raise ValueError(
                    f"The source exceeds {_COPY_MAX_BYTES // (1024 * 1024)} MB; "
                    "point at a smaller folder."
                )
    return files, total


def copy_into_agent_workspace(
    agent: str,
    path: str,
    source: str | Path,
    *,
    overwrite: bool = True,
    allowed_source_roots: list[Path] | None = None,
) -> dict[str, Any]:
    """Copy a file or a folder's contents into another agent's workspace.

    The byte-exact sibling of :func:`write_agent_workspace_file`, for moving a
    prepared tree (an import's persona, memory and notes) in one approved call
    instead of one call per file. A file source lands at ``path``; a folder
    source's *contents* land under the folder ``path`` (empty = the workspace
    root). Every destination is resolved inside the target workspace, nothing is
    written until every conflict has been checked, and every created file and
    folder is handed to the sandbox user like a single write is.
    """
    src = _copy_source_root(source, allowed_source_roots)
    plan, total = _copy_plan(src)
    root = _workspace_root(agent)
    root_resolved = root.resolve()
    rel_base = path.strip().strip("/")
    if src.is_file():
        if not rel_base:
            raise IsADirectoryError("Path must name the destination file when copying a file.")
        plan = [(src, rel_base)]
    else:
        plan = [(f, f"{rel_base}/{rel}" if rel_base else rel) for f, rel in plan]

    targets: list[tuple[Path, Path]] = []
    for file, rel in plan:
        top = rel.split("/", 1)[0]
        if top in _COPY_REFUSED_TOP:
            raise PermissionError(f"A copy may not write into '{top}/': {_COPY_REFUSED_TOP[top]}.")
        targets.append((file, _resolve_inside(root, rel)))

    conflicts: list[str] = []
    for _, target in targets:
        if target.is_dir():
            raise IsADirectoryError(f"'{target.relative_to(root_resolved)}' is a folder.")
        probe = target.parent
        while probe != root_resolved and probe not in root_resolved.parents:
            if probe.exists() and not probe.is_dir():
                raise NotADirectoryError(
                    f"'{probe.relative_to(root_resolved)}' is a file, so it cannot hold "
                    "the copied folder."
                )
            probe = probe.parent
        if target.exists():
            conflicts.append(target.relative_to(root_resolved).as_posix())
    if conflicts and not overwrite:
        shown = ", ".join(conflicts[:10]) + (" and more" if len(conflicts) > 10 else "")
        raise FileExistsError(
            f"{len(conflicts)} file(s) already exist ({shown}). "
            "Pass overwrite=True to replace them."
        )

    from olano.core.builder import chown_for_sandbox

    created: list[Path] = []
    if not root_resolved.exists():
        created.append(root_resolved)
    for _, target in targets:
        probe = target.parent
        pending: list[Path] = []
        while probe != root_resolved and not probe.exists():
            pending.append(probe)
            probe = probe.parent
        created.extend(reversed(pending))
        target.parent.mkdir(parents=True, exist_ok=True)
    for file, target in targets:
        shutil.copyfile(file, target)
        if file.stat().st_mode & stat.S_IXUSR:
            target.chmod(0o755)
    for entry in (*dict.fromkeys(created), *(t for _, t in targets)):
        chown_for_sandbox(entry)
    return {
        "agent": agent,
        "path": rel_base or ".",
        "source": str(src),
        "files": len(targets),
        "bytes": total,
        "overwritten": len(conflicts),
        "note": "A running agent sees the files immediately (same directory its tools use).",
    }
