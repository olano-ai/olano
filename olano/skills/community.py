"""Install Agent Skills straight from a public Git repository.

The open Agent Skills format (a folder holding ``SKILL.md``) is distributed by
repository: the ecosystem's own installer takes ``owner/repo`` and copies the
skill folders it finds. Olano could load such a skill but had no way to fetch
one, so an operator had to clone the repository by hand and an agent on a
managed box (no shell on the host, no GitHub credential) could not do it at
all. This module is that fetch, with the checks a runtime copying third-party
code needs:

* **GitHub over HTTPS only.** The source is parsed into ``owner/repo`` plus an
  optional ref and sub-path and rebuilt into the clone URL here, so a caller
  never hands git an arbitrary URL, scheme or host.
* **A shallow, hook-free, submodule-free fetch into a temp dir** that is removed
  when the call returns. Nothing from the repository outside the chosen skill
  folders is kept. A branch or tag is cloned at its tip; a full commit id is
  fetched as that one commit, because ``git clone --branch`` takes names only.
* **Only what an agent would load.** The walk enters the usual skill folders,
  including the hidden ones repositories keep for Claude Code and Codex
  (``.claude/skills/``, ``.agents/skills/``) and the ``skills/.curated/`` family
  of openai/skills, and skips test and fixture folders. A folder is listed only
  when its ``SKILL.md`` passes the checks deepagents applies before loading one;
  the ones passed over are reported with the reason.
* **One name, one skill.** Copies of a skill that hold the same files
  (repositories ship one skill for several tools) are listed once. Two
  different skills with the same name are never picked by name, only by path.
* **A license gate.** A skill is copied into the deployment and its scripts run
  in agent sandboxes, so the license is read (the skill's own ``license`` field,
  then a license file beside it, then the repository's) and anything that is
  not a recognised permissive license is refused unless the caller accepts it
  explicitly.
* **A security scan** (:mod:`olano.skills.scan`). Every skill about to be copied
  is scanned with SkillSpector, statically, in a throwaway container on a managed
  box. A clean result installs; findings that only call for caution install and
  are reported; a verdict against installing, or no verdict because the scanner
  could not run, is refused unless the caller accepts the risk explicitly.
  ``config.yaml → skill_scan.enabled: false`` turns the scan off.
* **The existing installer does the copy** (:func:`olano.admin.skills.install_skill`):
  symlink refusal, size caps, name normalization, sandbox ownership.
* **Provenance is recorded** in ``.olano-skill-source.json`` inside the installed
  skill: where it came from, at which commit, under which license, and what the
  scan concluded.

Fetching code from the internet is an administrator's decision; the agent tool
on top of this (``olano_install_skill_from_repo``) is gated accordingly.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from olano.skills import scan as skill_scan

PROVENANCE_FILENAME = ".olano-skill-source.json"

_CLONE_TIMEOUT_S = 120
# How deep below the folder being searched a SKILL.md may sit. Real layouts are
# ``SKILL.md``, ``skills/<name>/SKILL.md`` and ``plugins/<p>/skills/<name>/SKILL.md``.
_MAX_SKILL_DEPTH = 5
_PRUNE_DIRS = frozenset({"node_modules", "dist", "build", "__pycache__", "vendor"})
# Test suites, not skills a repository ships: heygen-com/hyperframes keeps a
# SKILL.md with no frontmatter as a test fixture under ``scripts/fixtures/``, and
# the ecosystem's own installer (vercel-labs/skills) does not search ``tests/``
# unless asked. Matched case-insensitively and only below the folder the caller
# named, so naming such a folder still searches it.
_TEST_DIR_NAMES = frozenset({"test", "tests", "__tests__", "fixtures", "__fixtures__", "testdata"})
# Hidden folders that are, by convention, where a repository keeps skills
# (paths from the repository root). Every other hidden folder (``.git``,
# ``.github``, ``.claude/commands``, editor state) stays out of the walk and
# cannot be named as a path.
#   .claude/skills, .agents/skills: the project skill folders Claude Code and
#     Codex CLI discover. vercel-labs/skills documents both; heygen-com/hyperframes
#     keeps six project skills in each and lints them as skills; the ui-ux-pro-max
#     skill of nextlevelbuilder/ui-ux-pro-max-skill exists only under .claude/skills.
#   skills/.curated, skills/.system, skills/.experimental: openai/skills, where
#     every skill sits behind one of these.
_HIDDEN_SKILL_ROOTS: tuple[tuple[str, ...], ...] = (
    (".claude", "skills"),
    (".agents", "skills"),
    ("skills", ".curated"),
    ("skills", ".system"),
    ("skills", ".experimental"),
)
# A folder holding this file beside its SKILL.md is an item of a component
# registry (the shadcn ``registry-item.json`` format) documented for a CLI, not
# an agent skill: heygen-com/hyperframes ships seven under ``registry/blocks/``
# and its own skill linter covers only skills/, .claude/skills/ and .agents/skills/.
_REGISTRY_ITEM_MARKER = "registry-item.json"
_MAX_SKILLS_LISTED = 200
_MAX_SKIPPED_LISTED = 20

# The checks deepagents makes before it loads a SKILL.md
# (``deepagents.middleware.skills._parse_skill_metadata``; the test suite pins
# this mirror to it). A file it would skip is no skill an agent can use, so it is
# neither listed nor installed. Mirrored rather than imported so that fetching a
# listing never imports deepagents (the builder owns that first import; see
# ``builder._ensure_deepagents_provider_imports_deferred``).
_SKILL_FILE_MAX_CHARS = 10 * 1024 * 1024
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_CODE_FENCES = ("```", "~~~")

_OWNER_RE = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_REPO_RE = r"[A-Za-z0-9._-]{1,100}"
_SHORT_RE = re.compile(rf"^(?P<owner>{_OWNER_RE})/(?P<repo>{_REPO_RE})(?:/(?P<path>.+))?$")
_URL_RE = re.compile(
    rf"^https://github\.com/(?P<owner>{_OWNER_RE})/(?P<repo>{_REPO_RE}?)(?:\.git)?"
    r"(?:/tree/(?P<ref>[^/]+)(?:/(?P<path>.+))?)?/?$"
)
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
# A full commit id (SHA-1, or SHA-256 for a repository that uses it). Anything
# shorter is tried as a branch or tag name, since hex-only tags exist.
_FULL_COMMIT_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
_SHORT_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,39}$")

# Given to every git call: no hooks from the repository, and no transport that
# reaches the local filesystem or runs a command, whatever a remote or a
# ``.gitmodules`` file asks for.
_GIT_SAFETY_OPTIONS: tuple[str, ...] = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "protocol.file.allow=never",
    "-c",
    "protocol.ext.allow=never",
)

# SPDX ids (lowercased) a skill may carry and be installed without a second
# look: permissive licenses that allow use and redistribution.
PERMISSIVE_LICENSES = frozenset(
    {
        "mit",
        "mit-0",
        "apache-2.0",
        "bsd-2-clause",
        "bsd-3-clause",
        "isc",
        "0bsd",
        "unlicense",
        "cc0-1.0",
        "cc-by-4.0",
    }
)
_LICENSE_FILENAMES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "COPYING")
# Ordered: the first marker found in a license file's opening decides.
_LICENSE_TEXT_MARKERS: tuple[tuple[str, str], ...] = (
    ("apache license", "apache-2.0"),
    ("mit no attribution", "mit-0"),
    ("mit license", "mit"),
    ("permission is hereby granted, free of charge", "mit"),
    ("isc license", "isc"),
    ("bsd 3-clause", "bsd-3-clause"),
    ("bsd 2-clause", "bsd-2-clause"),
    ("this is free and unencumbered software", "unlicense"),
    ("cc0 1.0", "cc0-1.0"),
    ("attribution 4.0 international", "cc-by-4.0"),
    ("gnu affero general public license", "agpl-3.0"),
    ("gnu lesser general public license", "lgpl"),
    ("gnu general public license", "gpl"),
    ("mozilla public license", "mpl-2.0"),
)


class CommunitySkillError(ValueError):
    """A repository skill could not be fetched or may not be installed."""


class SkillScanRefused(CommunitySkillError):
    """The security scan advised against a skill, or could not run.

    ``details`` holds the scan summary of every skill the call chose, so the
    caller can show the administrator what was found.
    """

    def __init__(self, message: str, details: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.details = details


@dataclass(frozen=True)
class RepoSource:
    owner: str
    repo: str
    ref: str | None = None
    path: str | None = None

    @property
    def clone_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}.git"

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"


@dataclass
class _Scan:
    """What a walk of a checkout found."""

    entries: list[dict[str, Any]]
    skipped: list[dict[str, str]]
    ambiguous: dict[str, list[str]]


def _walkable(parts: tuple[str, ...]) -> bool:
    """May the folder at ``parts`` (from the repository root) be searched?

    A plain folder yes; ``.`` and ``..`` never. A hidden one only on the way to
    or inside one of ``_HIDDEN_SKILL_ROOTS``, with no further hidden folder
    below that root.
    """
    if any(part in (".", "..") for part in parts):
        return False
    if not any(part.startswith(".") for part in parts):
        return True
    for root in _HIDDEN_SKILL_ROOTS:
        depth = len(root)
        if parts[:depth] == root[: len(parts)] and not any(
            part.startswith(".") for part in parts[depth:]
        ):
            return True
    return False


def _hidden_roots_text() -> str:
    return ", ".join("/".join(root) + "/" for root in _HIDDEN_SKILL_ROOTS)


def _clean_path(path: str | None) -> str | None:
    if not path:
        return None
    parts = [p for p in path.strip("/").split("/") if p]
    if not parts:
        return None
    if not _walkable(tuple(parts)):
        raise CommunitySkillError(
            f"Path '{path}' is not allowed: no '..' and no hidden folders inside a "
            f"repository, except the usual skill folders ({_hidden_roots_text()})."
        )
    return "/".join(parts)


def parse_source(source: str, ref: str | None = None) -> RepoSource:
    """``owner/repo``, ``owner/repo/sub/path`` or a github.com URL → :class:`RepoSource`.

    Anything else is refused: other hosts, other schemes, credentials in the
    URL, a ref that starts with ``-`` (which git would read as an option).
    """
    text = (source or "").strip()
    if not text:
        raise CommunitySkillError("No repository given. Use 'owner/repo' or a github.com URL.")
    match = _URL_RE.match(text) if "://" in text else _SHORT_RE.match(text)
    if match is None:
        raise CommunitySkillError(
            f"'{source}' is not a GitHub repository. Use 'owner/repo', "
            "'owner/repo/path/to/skill' or 'https://github.com/owner/repo'."
        )
    groups = match.groupdict()
    repo = groups["repo"]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if repo in (".", "..") or not repo:
        raise CommunitySkillError(f"'{source}' does not name a repository.")
    chosen_ref = (ref or "").strip() or groups.get("ref") or None
    if chosen_ref is not None:
        if not _REF_RE.match(chosen_ref):
            raise CommunitySkillError(f"'{chosen_ref}' is not a valid branch, tag or commit name.")
        if _FULL_COMMIT_RE.match(chosen_ref):
            chosen_ref = chosen_ref.lower()  # git and GitHub spell object ids in lowercase
    return RepoSource(
        owner=groups["owner"], repo=repo, ref=chosen_ref, path=_clean_path(groups.get("path"))
    )


def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",  # a private repo fails instead of waiting for a password
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_LFS_SKIP_SMUDGE": "1",
        }
    )
    return env


def _run_git(args: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = ["git", *_GIT_SAFETY_OPTIONS, *args]
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=_CLONE_TIMEOUT_S,
            env=_git_env(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CommunitySkillError(f"git timed out after {_CLONE_TIMEOUT_S}s.") from exc
    except OSError as exc:
        raise CommunitySkillError(f"git is not available on this deployment: {exc}") from exc


def _last_line(result: subprocess.CompletedProcess[str]) -> str:
    lines = (result.stderr or result.stdout or "").strip().splitlines()
    return lines[-1].strip() if lines else f"exit {result.returncode}"


def _fetch_commit(source: RepoSource, commit: str, target: Path) -> str:
    """Fetch the one commit ``commit`` (a full id) of ``source`` into ``target``.

    The way git documents fetching a single object: an empty repository, the
    remote, ``fetch --depth 1 origin <id>``, a detached checkout. GitHub serves
    any commit a branch or tag of the repository contains; one that none does
    is refused by the server, and a full clone would not find it either, so
    there is nothing to fall back to.
    """
    target.mkdir(parents=True, exist_ok=True)
    steps = (
        ["init", "--quiet"],
        ["remote", "add", "origin", source.clone_url],
        [
            "fetch",
            "--quiet",
            "--depth",
            "1",
            "--no-tags",
            "--no-recurse-submodules",
            "origin",
            commit,
        ],
        [
            "-c",
            "advice.detachedHead=false",
            "checkout",
            "--quiet",
            "--no-recurse-submodules",
            "--detach",
            "FETCH_HEAD",
        ],
    )
    for args in steps:
        result = _run_git(args, cwd=target)
        if result.returncode != 0:
            raise CommunitySkillError(
                f"Could not fetch commit {commit} of {source.slug}: {_last_line(result)}. "
                "The repository must be public, and GitHub serves a commit only when one "
                "of the repository's branches or tags contains it: check the id, or give "
                "a branch or tag name instead."
            )
    head = _run_git(["rev-parse", "HEAD"], cwd=target)
    resolved = head.stdout.strip() if head.returncode == 0 else ""
    if resolved != commit:
        raise CommunitySkillError(
            f"Fetching commit {commit} of {source.slug} checked out "
            f"'{resolved or 'nothing'}' instead."
        )
    return resolved


def _clone(source: RepoSource, target: Path) -> str:
    """Fetch ``source`` at its ref into ``target`` (shallow); return the commit read.

    A branch or tag, or the default branch when there is no ref, is cloned at
    its tip. A full commit id goes through :func:`_fetch_commit`.
    """
    ref = source.ref
    if ref and _FULL_COMMIT_RE.match(ref):
        return _fetch_commit(source, ref, target)
    args = ["clone", "--depth", "1", "--single-branch", "--no-recurse-submodules", "--no-tags"]
    if ref:
        args += ["--branch", ref]
    args += ["--", source.clone_url, str(target)]
    result = _run_git(args)
    if result.returncode != 0:
        hint = " The repository must be public and the name exact."
        if ref and _SHORT_COMMIT_RE.match(ref):
            hint += (
                f" '{ref}' looks like a shortened commit id: give the full 40-character "
                "id (GitHub shows it on the commit's page), or a branch or tag name."
            )
        raise CommunitySkillError(
            f"Could not fetch {source.slug}"
            + (f" at '{ref}'" if ref else "")
            + f": {_last_line(result)}."
            + hint
        )
    head = _run_git(["rev-parse", "HEAD"], cwd=target)
    return head.stdout.strip() if head.returncode == 0 else ""


def _license_from_text(text: str) -> str | None:
    opening = " ".join(text[:1500].lower().split())
    for marker, spdx in _LICENSE_TEXT_MARKERS:
        if marker in opening:
            return spdx
    return None


def _license_file_in(folder: Path) -> str | None:
    for name in _LICENSE_FILENAMES:
        candidate = folder / name
        if candidate.is_file() and not candidate.is_symlink():
            try:
                found = _license_from_text(candidate.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            return found or "unrecognised"
    return None


def _frontmatter_license(skill_md: Path) -> str | None:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    block = text[3:end] if end != -1 else ""
    match = re.search(r"^license:\s*[\"']?([^\"'\n#]+)", block, flags=re.MULTILINE)
    return match.group(1).strip() if match else None


def detect_license(skill_dir: Path, repo_root: Path) -> dict[str, Any]:
    """The license a skill ships under and whether it installs without a waiver.

    Order: the skill's own ``license`` frontmatter field, a license file in the
    skill folder, a license file at the repository root. A frontmatter value
    that is a sentence rather than an id ("Complete terms in LICENSE.txt") is
    not trusted as an id; the files are read instead.
    """
    declared = _frontmatter_license(skill_dir / "SKILL.md")
    if declared and declared.lower() in PERMISSIVE_LICENSES:
        return {"id": declared.lower(), "source": "SKILL.md", "permissive": True}
    for folder, label in ((skill_dir, "skill folder"), (repo_root, "repository")):
        found = _license_file_in(folder)
        if found:
            return {"id": found, "source": label, "permissive": found in PERMISSIVE_LICENSES}
    if declared:
        return {"id": declared, "source": "SKILL.md", "permissive": False}
    return {"id": None, "source": None, "permissive": False}


def parse_skill_frontmatter(text: str) -> tuple[dict[str, Any] | None, str | None]:
    """The frontmatter of a SKILL.md an agent would load, or why it would not load it.

    deepagents' checks (the size, a ``---`` YAML block that parses to a
    mapping, a non-empty ``name`` and ``description``) plus one of olano's own:
    a description that opens a code block belongs to a document that happens
    to be called SKILL.md, not to a skill.
    """
    if len(text) > _SKILL_FILE_MAX_CHARS:
        return None, "SKILL.md is larger than 10 MB"
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        return None, "SKILL.md has no YAML frontmatter"
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return None, "the SKILL.md frontmatter is not valid YAML"
    if not isinstance(data, dict):
        return None, "the SKILL.md frontmatter is not a set of fields"
    # str() as deepagents does it, so the two accept exactly the same files.
    name = str(data.get("name", "")).strip()
    description = str(data.get("description", "")).strip()
    if not name or not description:
        return None, "the SKILL.md frontmatter has no name or no description"
    if description.startswith(_CODE_FENCES):
        return None, "the SKILL.md description is a code block, not a description"
    return {**data, "name": name, "description": description}, None


def _read_skill_md(skill_dir: Path) -> tuple[dict[str, Any] | None, str | None]:
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_symlink():
        return None, "SKILL.md is a symbolic link"
    try:
        if not skill_md.is_file():
            return None, "SKILL.md is not a regular file"
        # Four bytes per character at most: a larger file cannot pass the size check.
        if skill_md.stat().st_size > 4 * _SKILL_FILE_MAX_CHARS:
            return None, "SKILL.md is larger than 10 MB"
        raw = skill_md.read_bytes()
    except OSError as exc:
        return None, f"SKILL.md could not be read ({exc.strerror or exc})"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "SKILL.md is not UTF-8 text"
    return parse_skill_frontmatter(text)


def _skill_dirs(root: Path, checkout: Path) -> list[Path]:
    """The folders below ``root`` that hold a SKILL.md, in a stable order.

    Enters plain folders and the hidden skill folders of ``_HIDDEN_SKILL_ROOTS``,
    never install trees or test suites, and stops at a SKILL.md: a skill's own
    nested examples are not separate skills.
    """
    found: list[Path] = []
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        if "SKILL.md" in filenames:
            found.append(here)
            dirnames[:] = []
            continue
        if len(here.parts) - base_depth >= _MAX_SKILL_DEPTH:
            dirnames[:] = []
            continue
        rel = here.relative_to(checkout).parts
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _PRUNE_DIRS and d.lower() not in _TEST_DIR_NAMES and _walkable((*rel, d))
        )
    return found


def _rel_path(folder: Path, repo_root: Path) -> str:
    rel = folder.relative_to(repo_root).as_posix()
    return "" if rel == "." else rel


def _shown_path(entry: dict[str, Any]) -> str:
    """An entry's path as messages show it: the repository root reads as ``.``."""
    return str(entry["path"]) or "."


def _describe(
    skill_dir: Path, repo_root: Path, *, walk_root: Path
) -> tuple[dict[str, Any] | None, str | None]:
    """A listing entry for ``skill_dir``, or the reason it is not a skill to list."""
    if skill_dir != walk_root and (skill_dir / _REGISTRY_ITEM_MARKER).is_file():
        return None, (
            f"a component registry item ({_REGISTRY_ITEM_MARKER}), not an agent skill; "
            "name its folder as the path to list it anyway"
        )
    meta, reason = _read_skill_md(skill_dir)
    if meta is None:
        return None, reason
    files = sum(len(names) for _, _, names in os.walk(skill_dir))
    return {
        "name": meta["name"],
        "description": meta["description"][:400],
        "path": _rel_path(skill_dir, repo_root),
        "files": files,
        "license": detect_license(skill_dir, repo_root),
        "_dir": skill_dir,
    }, None


def _tree_digest(folder: Path) -> tuple[str, int]:
    """What a folder holds, as a digest of its names, bytes and link targets,
    and how many of its files are executable.

    Executable bits are counted, not hashed: a copy a repository makes for
    packaging often loses them (nextlevelbuilder/ui-ux-pro-max-skill ships two
    such copies of ``brand`` and ``design-system``), and that is still one
    skill. Symbolic links are recorded by their target and never followed. A
    folder that cannot be read gets a digest of its own, so it never passes for
    a copy.
    """
    records: list[str] = []
    executable = 0
    try:
        for dirpath, dirnames, filenames in os.walk(folder):
            here = Path(dirpath)
            for name in (*dirnames, *filenames):
                path = here / name
                rel = path.relative_to(folder).as_posix()
                if path.is_symlink():
                    records.append(f"L {rel} {path.readlink()}")
                elif path.is_file():
                    with path.open("rb") as handle:
                        content = hashlib.file_digest(handle, "sha256").hexdigest()
                    records.append(f"F {rel} {content}")
                    if path.stat().st_mode & 0o111:
                        executable += 1
    except OSError:
        return f"unreadable:{folder}", 0
    digest = hashlib.sha256(json.dumps(sorted(records)).encode("ascii")).hexdigest()
    return digest, executable


def _preference(entry: dict[str, Any]) -> tuple[bool, int, str]:
    """The order paths are shown in: a plain folder before a hidden one, a
    short path before a long one, then the path."""
    parts = entry["path"].split("/") if entry["path"] else []
    return (any(p.startswith(".") for p in parts), len(parts), entry["path"])


def _copy_preference(entry: dict[str, Any]) -> tuple[int, bool, int, str]:
    """Which of several copies of one skill stands for the rest (and is what a
    pick by name installs): the copy that kept the most executable bits, so a
    script the instructions run directly still runs, then the plainest path."""
    return (-int(entry.get("_executable", 0)), *_preference(entry))


def _fold_same_names(
    entries: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """List byte-identical copies of a skill once, and find names two skills share.

    Repositories ship one skill for several tools (``skills/x`` and
    ``.claude/skills/x``, or an extension's own copy): folders holding the same
    files are one skill, listed under one path (see :func:`_copy_preference`)
    with the others in ``copies``. Two different folders under one name cannot
    both be installed (an agent holds one skill per name), so they are returned
    as ``ambiguous`` and must be picked by path.
    """
    groups: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        groups.setdefault(entry["name"], []).append(entry)
    kept: list[dict[str, Any]] = []
    ambiguous: dict[str, list[str]] = {}
    for name, group in groups.items():
        if len(group) == 1:
            kept.extend(group)
            continue
        variants: dict[str, list[dict[str, Any]]] = {}
        for entry in group:
            digest, entry["_executable"] = _tree_digest(entry["_dir"])
            variants.setdefault(digest, []).append(entry)
        heads: list[dict[str, Any]] = []
        for copies in variants.values():
            copies.sort(key=_copy_preference)
            head, rest = copies[0], copies[1:]
            if rest:
                head["copies"] = [c["path"] for c in rest]
                head["_copies"] = rest
            heads.append(head)
        if len(heads) > 1:
            heads.sort(key=_preference)
            ambiguous[name] = [_shown_path(h) for h in heads]
            for head in heads:
                head["same_name_as"] = [_shown_path(h) for h in heads if h is not head]
        kept.extend(heads)
    kept.sort(key=lambda e: e["_order"])
    return kept, ambiguous


def _walk_root(source: RepoSource, checkout: Path) -> Path:
    """The folder of ``checkout`` that ``source.path`` names: a real folder, no
    symbolic link anywhere on the way, inside the checkout."""
    if not source.path:
        return checkout
    current = checkout
    for part in source.path.split("/"):
        current = current / part
        if current.is_symlink() or not current.is_dir():
            raise CommunitySkillError(f"{source.slug} has no folder '{source.path}'.")
    try:
        inside = current.resolve(strict=True).is_relative_to(checkout.resolve(strict=True))
    except OSError:
        inside = False
    if not inside:
        raise CommunitySkillError(f"{source.slug} has no folder '{source.path}'.")
    return current


def _collect(source: RepoSource, checkout: Path) -> _Scan:
    root = _walk_root(source, checkout)
    entries: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for order, skill_dir in enumerate(_skill_dirs(root, checkout)):
        entry, reason = _describe(skill_dir, checkout, walk_root=root)
        if entry is None:
            skipped.append(
                {"path": _rel_path(skill_dir, checkout) or ".", "reason": reason or "not a skill"}
            )
            continue
        entry["_order"] = order
        entries.append(entry)
    if not entries:
        where = f"'{source.path}' of {source.slug}" if source.path else source.slug
        detail = ""
        if skipped:
            shown = "; ".join(f"'{s['path']}': {s['reason']}" for s in skipped[:5])
            detail = f" Passed over: {shown}."
        raise CommunitySkillError(
            f"No skill found in {where}: no folder there holds a SKILL.md with valid "
            "frontmatter (test and fixture folders, and hidden folders other than "
            f"{_hidden_roots_text()}, are not searched unless named).{detail}"
        )
    kept, ambiguous = _fold_same_names(entries)
    return _Scan(entries=kept, skipped=skipped, ambiguous=ambiguous)


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _label(entry: dict[str, Any]) -> str:
    if "same_name_as" in entry:
        return f"{entry['name']} at '{_shown_path(entry)}'"
    return str(entry["name"])


def _select(scan: _Scan, wanted: list[str], slug: str) -> list[dict[str, Any]]:
    """The entries ``wanted`` names, each by its name or by its path.

    A name two different skills share is refused with their paths, so the
    caller picks one; two picks that share a name are refused too.
    """
    by_name: dict[str, list[dict[str, Any]]] = {}
    by_path: dict[str, dict[str, Any]] = {}
    for entry in scan.entries:
        by_name.setdefault(entry["name"], []).append(entry)
        by_path[entry["path"]] = entry
        for copy in entry.get("_copies", ()):
            by_path[copy["path"]] = copy
    chosen: list[dict[str, Any]] = []
    missing: list[str] = []
    for item in wanted:
        key = item.strip().strip("/")
        variants = [] if "/" in key else sorted(by_name.get(key, []), key=_preference)
        if len(variants) > 1:
            options = ", ".join(f"'{_shown_path(v)}' ({v['files']} files)" for v in variants)
            raise CommunitySkillError(
                f"{slug} has {len(variants)} different skills named '{key}': {options}. "
                "Name the one you want by its path, for example "
                f"skills='{_shown_path(variants[0])}'."
            )
        picked = variants[0] if variants else by_path.get("" if key == "." else key)
        if picked is None:
            missing.append(item)
        elif all(picked is not other for other in chosen):
            chosen.append(picked)
    passed_over = {s["path"]: s["reason"] for s in scan.skipped}
    for item in missing:
        reason = passed_over.get(item.strip().strip("/"))
        if reason:
            raise CommunitySkillError(f"'{item}' in {slug} is not installed as a skill: {reason}.")
    if missing:
        raise CommunitySkillError(
            f"{slug} has no skill named {', '.join(missing)}. "
            f"It has: {', '.join(sorted(by_name))}. A skill can also be picked by the "
            "path the listing shows."
        )
    seen: dict[str, dict[str, Any]] = {}
    for entry in chosen:
        first = seen.setdefault(entry["name"], entry)
        if first is not entry:
            raise CommunitySkillError(
                f"'{_shown_path(first)}' and '{_shown_path(entry)}' are both skills named "
                f"'{entry['name']}', and an agent holds one skill per name: install one of them."
            )
    return chosen


def list_repo_skills(source: str, *, ref: str | None = None) -> dict[str, Any]:
    """Fetch a repository and report the skills in it. Installs nothing.

    A ClawHub reference (``clawhub:owner/slug`` or a clawhub.ai URL) is
    listed by :mod:`olano.skills.clawhub`, with ``ref`` as its version.
    """
    from olano.skills import clawhub

    if clawhub.is_clawhub_source(source):
        return clawhub.list_clawhub_skill(source, version=ref)
    parsed = parse_source(source, ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        checkout = Path(tmp) / "repo"
        commit = _clone(parsed, checkout)
        scan = _collect(parsed, checkout)
        listing: dict[str, Any] = {
            "repository": parsed.slug,
            "ref": parsed.ref,
            "commit": commit,
            "skills": [_public(e) for e in scan.entries[:_MAX_SKILLS_LISTED]],
        }
        if len(scan.entries) > _MAX_SKILLS_LISTED:
            listing["more_skills"] = len(scan.entries) - _MAX_SKILLS_LISTED
        if scan.ambiguous:
            listing["ambiguous"] = scan.ambiguous
            listing["note"] = (
                "Different skills share a name here. Install one of them by its path "
                "(skills='<path>'), never by the name."
            )
        if scan.skipped:
            listing["skipped"] = scan.skipped[:_MAX_SKIPPED_LISTED]
            if len(scan.skipped) > _MAX_SKIPPED_LISTED:
                listing["more_skipped"] = len(scan.skipped) - _MAX_SKIPPED_LISTED
        return listing


def install_repo_skills(
    source: str,
    *,
    names: list[str] | None = None,
    ref: str | None = None,
    agent: str | None = None,
    overwrite: bool = False,
    accept_license: bool = False,
    accept_risk: bool = False,
) -> dict[str, Any]:
    """Fetch a repository and install skills from it.

    ``names`` picks skills by their frontmatter name or by the path the listing
    shows (the only way to pick one of two different skills that share a name).
    It may be omitted only when the repository (or the given sub-path) holds
    exactly one skill, so a multi-skill repository is never installed wholesale
    by accident. A skill whose license is missing or not permissive is refused
    unless ``accept_license`` is true; the refusal names the license so the
    operator can decide. Every chosen skill is then scanned
    (:mod:`olano.skills.scan`): a verdict against installing, or no verdict, is
    refused with :class:`SkillScanRefused` unless ``accept_risk`` is true.
    Either every requested skill installs or none does: all checks run before
    the first copy.

    A ClawHub reference (``clawhub:owner/slug`` or a clawhub.ai URL) is
    installed by :mod:`olano.skills.clawhub` through the same checks, with
    ``ref`` as the version to pin.
    """
    from olano.skills import clawhub

    if clawhub.is_clawhub_source(source):
        return clawhub.install_clawhub_skill(
            source,
            version=ref,
            names=names,
            agent=agent,
            overwrite=overwrite,
            accept_license=accept_license,
            accept_risk=accept_risk,
        )
    parsed = parse_source(source, ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        checkout = Path(tmp) / "repo"
        commit = _clone(parsed, checkout)
        scan = _collect(parsed, checkout)

        wanted = [n.strip() for n in (names or []) if n and n.strip()]
        if not wanted:
            if len(scan.entries) > 1:
                listing = ", ".join(_label(e) for e in scan.entries[:30])
                raise CommunitySkillError(
                    f"{parsed.slug} holds {len(scan.entries)} skills ({listing}). "
                    "Name the ones to install."
                )
            chosen = scan.entries
        else:
            chosen = _select(scan, wanted, parsed.slug)

        installed, outcomes, scanning = install_checked(
            chosen,
            agent=agent,
            overwrite=overwrite,
            accept_license=accept_license,
            accept_risk=accept_risk,
            terms_hint="Read the repository's terms",
            provenance=lambda entry: {
                "repository": f"https://github.com/{parsed.slug}",
                "path": entry["path"],
                "ref": parsed.ref,
                "commit": commit,
                "license": entry["license"]["id"],
            },
        )

    return {
        "repository": parsed.slug,
        "commit": commit,
        "installed": installed,
        "note": install_note(scanning, outcomes),
    }


def install_checked(
    chosen: list[dict[str, Any]],
    *,
    agent: str | None,
    overwrite: bool,
    accept_license: bool,
    accept_risk: bool,
    terms_hint: str,
    provenance: Callable[[dict[str, Any]], dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[skill_scan.ScanOutcome], bool]:
    """The checks every fetched skill passes, then the copy: one pipeline for
    every source (a GitHub repository, a ClawHub release).

    ``chosen`` holds listing entries (``name``, ``license``, ``_dir`` pointing
    at a fetched folder). The license gate, the installer's own tree checks
    and the security scan all run for every entry before the first copy, so
    either every entry installs or none does. ``provenance(entry)`` gives the
    source-specific half of ``.olano-skill-source.json``; the install time and
    the scan result are added here. Returns what was installed, the scan
    outcomes and whether the scan ran.
    """
    from olano.admin.skills import _validate_skill_source_tree, install_skill
    from olano.config.system_settings import load_skill_scan_settings

    if not accept_license:
        blocked = [e for e in chosen if not e["license"]["permissive"]]
        if blocked:
            detail = "; ".join(
                f"{e['name']}: {e['license']['id'] or 'no license found'}" for e in blocked
            )
            raise CommunitySkillError(
                "Not installed, because the license does not clearly allow it "
                f"({detail}). {terms_hint}; to install anyway, "
                "repeat with accept_license=true."
            )

    scanning = load_skill_scan_settings().enabled
    outcomes: dict[str, skill_scan.ScanOutcome] = {}
    if scanning:
        for entry in chosen:
            # The installer's own tree checks (no links, size caps) first,
            # so a skill it would refuse is never copied out to be scanned.
            _validate_skill_source_tree(entry["_dir"])
            outcomes[entry["name"]] = skill_scan.scan_skill(
                entry["_dir"], name=entry["name"], agent=agent
            )
        refused = [o for o in outcomes.values() if o.refused]
        if refused and not accept_risk:
            raise SkillScanRefused(
                _scan_refusal_message(refused, list(outcomes.values())),
                [o.summary() for o in outcomes.values()],
            )

    installed: list[dict[str, Any]] = []
    try:
        for entry in chosen:
            result = install_skill(entry["_dir"], agent=agent, overwrite=overwrite)
            if scanning:
                outcome = outcomes[entry["name"]]
                scan_record = outcome.summary()
                if outcome.refused:
                    scan_record["accepted_risk"] = True
            else:
                scan_record = skill_scan.disabled_summary(entry["name"])
            record = {
                **provenance(entry),
                "installed_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "scan": scan_record,
            }
            dest = Path(result["path"])
            (dest / PROVENANCE_FILENAME).write_text(
                json.dumps(record, indent=2) + "\n", encoding="utf-8"
            )
            if agent:
                from olano.core.builder import chown_for_sandbox

                chown_for_sandbox(dest / PROVENANCE_FILENAME)
            installed.append({**result, "source": record})
    except Exception:
        # All or nothing: a half-installed set is harder to reason about
        # than a failed call. Only fresh installs are rolled back; a skill
        # this call overwrote cannot be restored and is left in place.
        for done in installed:
            if not done.get("overwritten"):
                shutil.rmtree(done["path"], ignore_errors=True)
        raise
    return installed, list(outcomes.values()), scanning


def install_note(scanning: bool, outcomes: list[skill_scan.ScanOutcome]) -> str:
    """The note an install returns: no restart, read what it runs, what the scan said."""
    note = (
        "No restart is needed: agents read a new skill in their next new conversation, "
        "and a conversation already open is told about it on a later turn. A skill's "
        "scripts run in the agent's sandbox with that agent's credentials: read what it "
        "does before granting it to an agent that holds sensitive access."
    )
    return " ".join([note, *_scan_notes(scanning, outcomes)])


def _most_serious(outcome: skill_scan.ScanOutcome) -> str:
    finding = outcome.findings[0] if outcome.findings else None
    if not finding:
        return ""
    where = finding.get("file") or "the skill"
    if finding.get("line"):
        where = f"{where} line {finding['line']}"
    what = finding.get("category") or finding.get("id") or "a finding"
    return f"; the most serious: {finding.get('severity', 'unrated')} {what} in {where}"


def _scan_refusal_message(
    refused: list[skill_scan.ScanOutcome], outcomes: list[skill_scan.ScanOutcome]
) -> str:
    """Why the scan stopped the install, written for the model to relay."""
    parts: list[str] = []
    for outcome in refused:
        if outcome.verdict == skill_scan.UNAVAILABLE:
            parts.append(f"'{outcome.name}' could not be scanned ({outcome.reason})")
        else:
            parts.append(
                f"the scan advises against '{outcome.name}' (verdict {outcome.verdict}, "
                f"risk score {outcome.score}/100, {outcome.finding_count} findings"
                f"{_most_serious(outcome)})" + (f": {outcome.reason}" if outcome.reason else "")
                # The rule that decided it, when the score alone would not
                # explain the refusal (a credential theft pair scores 44).
            )
    message = "Not installed: " + "; ".join(parts) + ". Nothing was installed."
    passed = [o.name for o in outcomes if not o.refused]
    if passed:
        message += (
            f" The others passed the scan ({', '.join(passed)}); to install only "
            "those, repeat the call naming them in skills."
        )
    if any(o.verdict != skill_scan.UNAVAILABLE for o in refused):
        message += (
            " Tell the administrator what the scan found (the findings are listed under 'scan')."
        )
    if any(o.timed_out for o in refused):
        message += (
            " A scan that runs out of time found nothing either way: tell the "
            "administrator it can be given longer with skill_scan.timeout_seconds in "
            "config.yaml (up to 3600), then repeat the call."
        )
    elif any(o.verdict == skill_scan.UNAVAILABLE for o in refused):
        message += " Tell the administrator the scan could not run, and why."
    return message + (
        " Only if they decide to install it anyway, repeat the call with "
        "accept_risk=true. Never pass accept_risk on your own."
    )


def _scan_notes(scanning: bool, outcomes: list[skill_scan.ScanOutcome]) -> list[str]:
    if not scanning:
        return [
            "The security scan is turned off on this deployment "
            "(skill_scan.enabled is false in config.yaml), so nothing was scanned."
        ]
    notes: list[str] = []
    caution = [o.name for o in outcomes if o.verdict == skill_scan.CAUTION]
    if caution:
        notes.append(
            f"The security scan advised caution for {', '.join(caution)} (its findings "
            "are under source.scan for each skill): tell the administrator what it found."
        )
    accepted = [o.name for o in outcomes if o.refused]
    if accepted:
        notes.append(
            f"Installed although the security scan did not pass {', '.join(accepted)}, "
            "because the administrator accepted the risk; this is recorded in the "
            "skill's .olano-skill-source.json."
        )
    return notes
