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
* **A shallow, hook-free, submodule-free clone into a temp dir** that is removed
  when the call returns. Nothing from the repository outside the chosen skill
  folders is kept.
* **A license gate.** A skill is copied into the deployment and its scripts run
  in agent sandboxes, so the license is read (the skill's own ``license`` field,
  then a license file beside it, then the repository's) and anything that is
  not a recognised permissive license is refused unless the caller accepts it
  explicitly.
* **The existing installer does the copy** (:func:`olano.admin.skills.install_skill`):
  symlink refusal, size caps, name normalization, sandbox ownership.
* **Provenance is recorded** in ``.olano-skill-source.json`` inside the installed
  skill: where it came from, at which commit, under which license.

Fetching code from the internet is an administrator's decision; the agent tool
on top of this (``olano_install_skill_from_repo``) is gated accordingly.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from olano.skills.loader import discover_skills

PROVENANCE_FILENAME = ".olano-skill-source.json"

_CLONE_TIMEOUT_S = 120
# How deep below the repository root a SKILL.md may sit. Real layouts are
# ``SKILL.md``, ``skills/<name>/SKILL.md`` and ``plugins/<p>/skills/<name>/SKILL.md``.
_MAX_SKILL_DEPTH = 5
_PRUNE_DIRS = frozenset({"node_modules", "dist", "build", "__pycache__", "vendor"})
_MAX_SKILLS_LISTED = 200

_OWNER_RE = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_REPO_RE = r"[A-Za-z0-9._-]{1,100}"
_SHORT_RE = re.compile(rf"^(?P<owner>{_OWNER_RE})/(?P<repo>{_REPO_RE})(?:/(?P<path>.+))?$")
_URL_RE = re.compile(
    rf"^https://github\.com/(?P<owner>{_OWNER_RE})/(?P<repo>{_REPO_RE}?)(?:\.git)?"
    r"(?:/tree/(?P<ref>[^/]+)(?:/(?P<path>.+))?)?/?$"
)
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")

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


def _clean_path(path: str | None) -> str | None:
    if not path:
        return None
    parts = [p for p in path.strip("/").split("/") if p]
    if not parts:
        return None
    if any(p in (".", "..") or p.startswith(".") for p in parts):
        raise CommunitySkillError(
            f"Path '{path}' is not allowed: no '..' and no hidden folders inside a repository."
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
    if chosen_ref is not None and not _REF_RE.match(chosen_ref):
        raise CommunitySkillError(f"'{chosen_ref}' is not a valid branch, tag or commit name.")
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
    cmd = [
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "protocol.file.allow=never",
        "-c",
        "protocol.ext.allow=never",
        *args,
    ]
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


def _clone(source: RepoSource, target: Path) -> str:
    """Shallow-clone ``source`` into ``target``; return the commit it resolved to."""
    args = ["clone", "--depth", "1", "--single-branch", "--no-recurse-submodules", "--no-tags"]
    if source.ref:
        args += ["--branch", source.ref]
    args += ["--", source.clone_url, str(target)]
    result = _run_git(args)
    if result.returncode != 0:
        lines = (result.stderr or result.stdout or "").strip().splitlines()
        last = lines[-1] if lines else f"exit {result.returncode}"
        raise CommunitySkillError(
            f"Could not fetch {source.slug}"
            + (f" at '{source.ref}'" if source.ref else "")
            + f": {last}. The repository must be public and the name exact."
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


def _skill_dirs(root: Path) -> list[Path]:
    found: list[Path] = []
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in _PRUNE_DIRS)
        if "SKILL.md" in filenames:
            found.append(here)
            dirnames[:] = []  # a skill's own nested examples are not separate skills
            continue
        if len(here.parts) - base_depth >= _MAX_SKILL_DEPTH:
            dirnames[:] = []
    return found


def _describe(skill_dir: Path, repo_root: Path) -> dict[str, Any] | None:
    parsed = discover_skills(skill_dir)
    if not parsed:
        return None
    meta = parsed[0]
    files = sum(len(names) for _, _, names in os.walk(skill_dir))
    rel = skill_dir.relative_to(repo_root).as_posix()
    return {
        "name": meta["name"],
        "description": (meta.get("description") or "")[:400],
        "path": "" if rel == "." else rel,
        "files": files,
        "license": detect_license(skill_dir, repo_root),
        "_dir": skill_dir,
    }


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _collect(source: RepoSource, checkout: Path) -> list[dict[str, Any]]:
    root = checkout
    if source.path:
        root = checkout / source.path
        if not root.is_dir() or root.is_symlink():
            raise CommunitySkillError(f"{source.slug} has no folder '{source.path}'.")
    entries = [e for d in _skill_dirs(root) if (e := _describe(d, checkout)) is not None]
    if not entries:
        where = f"'{source.path}' of {source.slug}" if source.path else source.slug
        raise CommunitySkillError(
            f"No skill found in {where}: no folder there holds a SKILL.md with valid frontmatter."
        )
    return entries[:_MAX_SKILLS_LISTED]


def list_repo_skills(source: str, *, ref: str | None = None) -> dict[str, Any]:
    """Fetch a repository and report the skills in it. Installs nothing."""
    parsed = parse_source(source, ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        checkout = Path(tmp) / "repo"
        commit = _clone(parsed, checkout)
        entries = _collect(parsed, checkout)
        return {
            "repository": parsed.slug,
            "ref": parsed.ref,
            "commit": commit,
            "skills": [_public(e) for e in entries],
        }


def install_repo_skills(
    source: str,
    *,
    names: list[str] | None = None,
    ref: str | None = None,
    agent: str | None = None,
    overwrite: bool = False,
    accept_license: bool = False,
) -> dict[str, Any]:
    """Fetch a repository and install skills from it.

    ``names`` picks skills by their frontmatter name; it may be omitted only
    when the repository (or the given sub-path) holds exactly one skill, so a
    multi-skill repository is never installed wholesale by accident. A skill
    whose license is missing or not permissive is refused unless
    ``accept_license`` is true; the refusal names the license so the operator
    can decide. Either every requested skill installs or none does: all checks
    run before the first copy.
    """
    from olano.admin.skills import install_skill

    parsed = parse_source(source, ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        checkout = Path(tmp) / "repo"
        commit = _clone(parsed, checkout)
        entries = _collect(parsed, checkout)

        wanted = [n.strip() for n in (names or []) if n and n.strip()]
        if not wanted:
            if len(entries) > 1:
                listing = ", ".join(e["name"] for e in entries[:30])
                raise CommunitySkillError(
                    f"{parsed.slug} holds {len(entries)} skills ({listing}). "
                    "Name the ones to install."
                )
            chosen = entries
        else:
            by_name = {e["name"]: e for e in entries}
            missing = [n for n in wanted if n not in by_name]
            if missing:
                raise CommunitySkillError(
                    f"{parsed.slug} has no skill named {', '.join(missing)}. "
                    f"It has: {', '.join(sorted(by_name))}."
                )
            chosen = [by_name[n] for n in wanted]

        if not accept_license:
            blocked = [e for e in chosen if not e["license"]["permissive"]]
            if blocked:
                detail = "; ".join(
                    f"{e['name']}: {e['license']['id'] or 'no license found'}" for e in blocked
                )
                raise CommunitySkillError(
                    "Not installed, because the license does not clearly allow it "
                    f"({detail}). Read the repository's terms; to install anyway, "
                    "repeat with accept_license=true."
                )

        installed: list[dict[str, Any]] = []
        try:
            for entry in chosen:
                result = install_skill(entry["_dir"], agent=agent, overwrite=overwrite)
                provenance = {
                    "repository": f"https://github.com/{parsed.slug}",
                    "path": entry["path"],
                    "ref": parsed.ref,
                    "commit": commit,
                    "license": entry["license"]["id"],
                    "installed_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
                dest = Path(result["path"])
                (dest / PROVENANCE_FILENAME).write_text(
                    json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
                )
                if agent:
                    from olano.core.builder import chown_for_sandbox

                    chown_for_sandbox(dest / PROVENANCE_FILENAME)
                installed.append({**result, "source": provenance})
        except Exception:
            # All or nothing: a half-installed set is harder to reason about
            # than a failed call. Only fresh installs are rolled back; a skill
            # this call overwrote cannot be restored and is left in place.
            for done in installed:
                if not done.get("overwritten"):
                    shutil.rmtree(done["path"], ignore_errors=True)
            raise

    return {
        "repository": parsed.slug,
        "commit": commit,
        "installed": installed,
        "note": (
            "Agents discover a new skill on their next restart or build. A skill's scripts "
            "run in the agent's sandbox with that agent's credentials: read what it does "
            "before granting it to an agent that holds sensitive access."
        ),
    }
