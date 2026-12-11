"""Install Agent Skills from ClawHub (clawhub.ai), OpenClaw's public skill registry.

ClawHub publishes skills in the same format Olano loads (a folder holding a
``SKILL.md`` with YAML frontmatter), versioned per release, under an owner
handle and a slug. This module is the ClawHub half of the community installer:
it fetches one release and hands it to the same checks a GitHub skill goes
through (:func:`olano.skills.community.install_checked`): the frontmatter check
an agent applies before loading a skill, the license gate, the installer's
tree checks (no links, the file and size caps), the SkillSpector scan, then
the copy and the provenance record. Nothing here skips or weakens any of them.

What the registry exposes (its public REST API, documented at
``https://clawhub.ai/api/v1/openapi.json``, read 2026-12-11):

* ``GET /api/v1/skills/{slug}?ownerHandle=`` the skill, its owner, its latest
  version and ClawHub's own moderation verdict. A slug several publishers use
  answers ``409`` with code ``AMBIGUOUS_SKILL_SLUG`` and the candidates.
* ``GET /api/v1/skills/{slug}/versions/{version}?ownerHandle=`` one release:
  its license (``MIT-0`` on recent releases, ``null`` on older ones), the
  files it holds with their size and SHA-256, and ClawHub's security summary.
* ``GET /api/v1/download?slug=&ownerHandle=&version=`` the release as a ZIP,
  or a JSON hand-off to a public GitHub commit for skills ClawHub mirrors.

The checks this module adds for a source that is an HTTP API:

* **One host, over HTTPS, no redirects.** A reference is parsed into owner,
  slug and version and every URL is built here against ``https://clawhub.ai``;
  the request is checked by :mod:`olano.security.ssrf` before it is sent (the
  host must be ``clawhub.ai`` and must not resolve to a private address), and
  a redirect is an error, never followed.
* **Bounded reads.** JSON answers are capped at 2 MB and the archive at the
  installer's own size cap, read in chunks so a lying ``Content-Length`` costs
  nothing.
* **The archive must be the release.** Every file the release lists must be in
  the ZIP with the listed SHA-256, nothing else may be (ClawHub's own
  ``_meta.json`` bookkeeping file aside, which is dropped), and no entry may
  be a link, an absolute path or climb out with ``..``.
* **A GitHub hand-off goes through the GitHub fetch** (:func:`olano.skills.community._clone`)
  at the full commit id ClawHub names, so it is pinned and reaches git only as
  a github.com URL.
* **ClawHub's own malware block is final.** A release ClawHub has blocked as
  malware is refused, and no flag installs it.

The installed skill records where it came from (``registry``, ``owner``,
``slug``, ``version``, the ``clawhub:owner/slug@version`` reference, the
archive's SHA-256) in ``.olano-skill-source.json``, so a later update or
re-install knows exactly which release is on the box.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlparse

from olano.skills.community import (
    PERMISSIVE_LICENSES,
    CommunitySkillError,
    RepoSource,
    _clone,
    _read_skill_md,
    _walk_root,
    detect_license,
    install_checked,
    install_note,
)

REGISTRY = "clawhub"
HOST = "clawhub.ai"
BASE_URL = f"https://{HOST}"
PREFIX = "clawhub:"

_TIMEOUT_S = 30.0
_JSON_MAX_BYTES = 2 * 1024 * 1024
_USER_AGENT = "olano-skill-installer"
# ClawHub's own bookkeeping file in every archive (owner id, slug, version,
# publish time). It is not part of the release's file list and not part of
# the skill, so it is dropped rather than installed.
_REGISTRY_META = "_meta.json"

_OWNER_RE = r"[A-Za-z0-9](?:[A-Za-z0-9_-]{0,63})"
_SLUG_RE = r"[A-Za-z0-9](?:[A-Za-z0-9_-]{0,127})"
_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$")
_REF_RE = re.compile(
    rf"^@?(?:(?P<owner>{_OWNER_RE})/)?(?P<slug>{_SLUG_RE})(?:@(?P<version>[^@/]+))?$"
)
# Page URLs: /<owner>/skills/<slug> (canonical) and /<owner>/<slug>, which the
# site redirects to it. The site reads every first segment as an owner (it
# sends /skills/<slug> to /skills/skills/<slug>), and so does this.
_PAGE_RE = re.compile(rf"^/(?P<owner>{_OWNER_RE})/(?:skills/)?(?P<slug>{_SLUG_RE})/?$")
_GITHUB_REPO_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9][A-Za-z0-9-]{0,38})/(?P<repo>[A-Za-z0-9._-]{1,100})$"
)
_FULL_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ClawHubRef:
    slug: str
    owner: str | None = None
    version: str | None = None

    @property
    def label(self) -> str:
        who = f"{self.owner}/" if self.owner else ""
        at = f"@{self.version}" if self.version else ""
        return f"{PREFIX}{who}{self.slug}{at}"


def is_clawhub_source(source: str) -> bool:
    """Does ``source`` name a ClawHub skill (``clawhub:...`` or a clawhub.ai URL)?"""
    text = (source or "").strip()
    if text.lower().startswith(PREFIX):
        return True
    if "://" not in text:
        return False
    host = (urlparse(text).hostname or "").lower()
    return host in (HOST, f"www.{HOST}")


def _check_version(version: str) -> str:
    if not _VERSION_RE.match(version):
        raise CommunitySkillError(f"'{version}' is not a valid ClawHub version.")
    return version


def parse_ref(source: str, version: str | None = None) -> ClawHubRef:
    """``clawhub:owner/slug[@version]``, ``clawhub:slug`` or a clawhub.ai page URL.

    ``version`` (when given) wins over one in the reference. Anything else is
    refused: other hosts, plain HTTP, credentials or a port in the URL.
    """
    text = (source or "").strip()
    found_version: str | None = None
    if text.lower().startswith(PREFIX):
        match = _REF_RE.match(text[len(PREFIX) :].strip())
        if match is None:
            raise CommunitySkillError(
                f"'{source}' is not a ClawHub skill reference. Use 'clawhub:owner/slug', "
                "'clawhub:owner/slug@version' or a https://clawhub.ai/<owner>/skills/<slug> URL."
            )
        owner, slug, found_version = match["owner"], match["slug"], match["version"]
    else:
        parsed = urlparse(text)
        if (
            parsed.scheme != "https"
            or (parsed.hostname or "").lower() not in (HOST, f"www.{HOST}")
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            raise CommunitySkillError(
                f"'{source}' is not a ClawHub skill URL. Use https://clawhub.ai/<owner>/skills/<slug>."
            )
        match = _PAGE_RE.match(parsed.path)
        if match is None:
            raise CommunitySkillError(
                f"'{source}' is not a ClawHub skill page. Use https://clawhub.ai/<owner>/skills/<slug>."
            )
        owner, slug = match["owner"], match["slug"]
        versions = parse_qs(parsed.query).get("version") or []
        found_version = versions[0] if versions else None
    chosen = (version or "").strip() or found_version
    return ClawHubRef(
        slug=slug.lower(),
        owner=owner,
        version=_check_version(chosen) if chosen else None,
    )


# ── HTTP ──────────────────────────────────────────────────────────────────────


def _url(path: str, **params: str | None) -> str:
    query = urlencode({k: v for k, v in params.items() if v})
    return f"{BASE_URL}{path}" + (f"?{query}" if query else "")


def _get(url: str, *, max_bytes: int) -> tuple[int, str, bytes, dict[str, str]]:
    """GET ``url`` (always on clawhub.ai), never following a redirect, reading
    at most ``max_bytes``. Returns status, content type, body and headers."""
    import httpx

    from olano.security.ssrf import SSRFBlockedError, assert_safe_outbound_url

    try:
        assert_safe_outbound_url(url, allowlist=[HOST])
    except SSRFBlockedError as exc:
        raise CommunitySkillError(f"ClawHub request refused: {exc}") from exc
    try:
        with (
            httpx.Client(
                timeout=_TIMEOUT_S,
                follow_redirects=False,
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json, application/zip"},
            ) as client,
            client.stream("GET", url) as response,
        ):
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise CommunitySkillError(
                        f"ClawHub sent more than {max_bytes // (1024 * 1024)} MB for {url}; "
                        "that is not a skill."
                    )
            return (
                response.status_code,
                response.headers.get("content-type", "").split(";")[0].strip().lower(),
                bytes(body),
                dict(response.headers),
            )
    except httpx.HTTPError as exc:
        raise CommunitySkillError(
            f"Could not reach ClawHub ({type(exc).__name__}: {exc})."
        ) from exc


def _first_line(body: bytes) -> str:
    text = body[:400].decode("utf-8", errors="replace").strip()
    return text.splitlines()[0] if text else "no detail"


def _json(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise CommunitySkillError("ClawHub answered with something that is not JSON.") from exc
    if not isinstance(data, dict):
        raise CommunitySkillError("ClawHub answered with an unexpected JSON shape.")
    return data


def _raise_for(status: int, body: bytes, headers: dict[str, str], what: str) -> None:
    if status == 200:
        return
    if status in (301, 302, 303, 307, 308):
        raise CommunitySkillError(f"ClawHub redirected the request for {what}; not followed.")
    if status == 404:
        raise CommunitySkillError(f"ClawHub has no {what}. Check the owner, slug and version.")
    if status == 409:
        try:
            data = json.loads(body)
        except ValueError:
            data = {}
        matches = data.get("matches") if isinstance(data, dict) else None
        if matches:
            refs = ", ".join(
                f"clawhub:{m.get('ownerHandle')}/{m.get('slug')}"
                for m in matches[:10]
                if isinstance(m, dict)
            )
            raise CommunitySkillError(
                f"Several ClawHub publishers have a skill with this slug ({refs}). "
                "Name the owner: 'clawhub:owner/slug'."
            )
        raise CommunitySkillError(f"ClawHub refused the request for {what}: {_first_line(body)}")
    if status == 429:
        wait = headers.get("retry-after") or headers.get("Retry-After") or "a minute"
        raise CommunitySkillError(f"ClawHub is rate limiting requests; try again in {wait} s.")
    raise CommunitySkillError(f"ClawHub answered {status} for {what}: {_first_line(body)}")


def _get_json(path: str, what: str, **params: str | None) -> dict[str, Any]:
    status, _, body, headers = _get(_url(path, **params), max_bytes=_JSON_MAX_BYTES)
    _raise_for(status, body, headers, what)
    return _json(body)


# ── the release ───────────────────────────────────────────────────────────────


@dataclass
class _Release:
    ref: ClawHubRef  # owner and version filled in
    display_name: str
    license: str | None
    files: list[dict[str, Any]]
    moderation: dict[str, Any] | None
    security: dict[str, Any] | None

    @property
    def page(self) -> str:
        return f"{BASE_URL}/{self.ref.owner}/skills/{self.ref.slug}"


def _resolve(ref: ClawHubRef) -> _Release:
    """Which release ``ref`` names, and what ClawHub says about it."""
    from olano.admin.skills import _INSTALL_MAX_BYTES, _INSTALL_MAX_FILES

    what = f"skill '{ref.label}'"
    detail = _get_json(f"/api/v1/skills/{quote(ref.slug, safe='')}", what, ownerHandle=ref.owner)
    owner = (detail.get("owner") or {}).get("handle") or ref.owner
    if not owner or not re.fullmatch(_OWNER_RE, str(owner)):
        raise CommunitySkillError(f"ClawHub did not say who publishes {what}.")
    moderation = detail.get("moderation") or None
    if isinstance(moderation, dict) and (
        moderation.get("isMalwareBlocked") or moderation.get("verdict") == "malicious"
    ):
        raise CommunitySkillError(
            f"ClawHub has blocked {what} as malicious ({moderation.get('summary') or 'no detail'}). "
            "It cannot be installed."
        )
    version = ref.version or (detail.get("latestVersion") or {}).get("version")
    if not version:
        raise CommunitySkillError(f"ClawHub lists no published version of {what}.")
    version = _check_version(str(version))
    pinned = ClawHubRef(slug=ref.slug, owner=str(owner), version=version)
    release = _get_json(
        f"/api/v1/skills/{quote(ref.slug, safe='')}/versions/{quote(version, safe='')}",
        f"version {version} of {what}",
        ownerHandle=pinned.owner,
    ).get("version")
    if not isinstance(release, dict):
        raise CommunitySkillError(f"ClawHub has no version {version} of {what}.")
    files = [f for f in release.get("files") or [] if isinstance(f, dict)]
    if not files:
        raise CommunitySkillError(f"ClawHub lists no files in version {version} of {what}.")
    total = sum(int(f.get("size") or 0) for f in files)
    if len(files) > _INSTALL_MAX_FILES or total > _INSTALL_MAX_BYTES:
        raise CommunitySkillError(
            f"Version {version} of {what} holds {len(files)} files ({total} bytes), over the "
            f"installer's limit of {_INSTALL_MAX_FILES} files or "
            f"{_INSTALL_MAX_BYTES // (1024 * 1024)} MB."
        )
    return _Release(
        ref=pinned,
        display_name=str((detail.get("skill") or {}).get("displayName") or ref.slug),
        license=release.get("license") or None,
        files=files,
        moderation=moderation if isinstance(moderation, dict) else None,
        security=release.get("security") if isinstance(release.get("security"), dict) else None,
    )


def _safe_member(name: str) -> str | None:
    """The relative path a ZIP entry names, or ``None`` when it must not be written."""
    if not name or "\\" in name or "\x00" in name:
        return None
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        return None
    return path.as_posix()


def _extract(archive: bytes, release: _Release, target: Path) -> None:
    """Write the release's files from ``archive`` into ``target``, checking each
    against the release's file list (path and SHA-256)."""
    from olano.admin.skills import _INSTALL_MAX_BYTES

    expected: dict[str, str] = {}
    for item in release.files:
        rel = _safe_member(str(item.get("path") or ""))
        digest = str(item.get("sha256") or "").lower()
        if rel is None or not _SHA256_RE.match(digest):
            raise CommunitySkillError(
                f"ClawHub lists a file of {release.ref.label} that cannot be installed "
                f"('{item.get('path')}')."
            )
        expected[rel] = digest
    try:
        bundle = zipfile.ZipFile(BytesIO(archive))
    except zipfile.BadZipFile as exc:
        raise CommunitySkillError(
            f"ClawHub's archive of {release.ref.label} is not a ZIP."
        ) from exc
    written: set[str] = set()
    total = 0
    with bundle:
        for info in bundle.infolist():
            if info.is_dir():
                continue
            rel = _safe_member(info.filename)
            if rel is None:
                raise CommunitySkillError(
                    f"ClawHub's archive of {release.ref.label} holds an entry that would "
                    f"write outside the skill ('{info.filename}'); nothing was installed."
                )
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise CommunitySkillError(
                    f"ClawHub's archive of {release.ref.label} holds a symbolic link "
                    f"('{rel}'); nothing was installed."
                )
            if rel == _REGISTRY_META:
                continue
            if rel not in expected:
                raise CommunitySkillError(
                    f"ClawHub's archive of {release.ref.label} holds '{rel}', which the "
                    "release does not list; nothing was installed."
                )
            total += info.file_size
            if total > _INSTALL_MAX_BYTES:
                raise CommunitySkillError(
                    f"ClawHub's archive of {release.ref.label} unpacks to more than "
                    f"{_INSTALL_MAX_BYTES // (1024 * 1024)} MB; nothing was installed."
                )
            with bundle.open(info) as handle:
                data = handle.read(info.file_size + 1)
            if len(data) != info.file_size or hashlib.sha256(data).hexdigest() != expected[rel]:
                raise CommunitySkillError(
                    f"'{rel}' in ClawHub's archive of {release.ref.label} does not match the "
                    "release's checksum; nothing was installed."
                )
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            dest.chmod(0o755 if mode & 0o111 else 0o644)
            written.add(rel)
    missing = sorted(set(expected) - written)
    if missing:
        raise CommunitySkillError(
            f"ClawHub's archive of {release.ref.label} lacks {', '.join(missing[:5])}; "
            "nothing was installed."
        )


@dataclass
class _Fetched:
    release: _Release
    skill_dir: Path
    root: Path  # where a license file beside the skill would be looked for
    archive_sha256: str | None = None
    github: dict[str, str] | None = None


def _fetch(release: _Release, workdir: Path) -> _Fetched:
    """Download ``release`` into ``workdir``: the ZIP, or the GitHub commit ClawHub hands off to."""
    from olano.admin.skills import _INSTALL_MAX_BYTES

    ref = release.ref
    status, ctype, body, headers = _get(
        _url("/api/v1/download", slug=ref.slug, ownerHandle=ref.owner, version=ref.version),
        max_bytes=_INSTALL_MAX_BYTES,
    )
    _raise_for(status, body, headers, f"download of {ref.label}")
    if ctype == "application/json":
        return _fetch_github_handoff(release, _json(body), workdir)
    skill_dir = workdir / ref.slug
    skill_dir.mkdir(parents=True)
    _extract(body, release, skill_dir)
    return _Fetched(
        release=release,
        skill_dir=skill_dir,
        root=skill_dir,
        archive_sha256=hashlib.sha256(body).hexdigest(),
    )


def _fetch_github_handoff(release: _Release, handoff: dict[str, Any], workdir: Path) -> _Fetched:
    """A ClawHub skill served from a public GitHub commit: fetch that commit
    the way the GitHub installer does (pinned to the full id, github.com only)."""
    label = release.ref.label
    repo = _GITHUB_REPO_RE.match(str(handoff.get("repo") or ""))
    commit = str(handoff.get("commit") or "").lower()
    if (
        handoff.get("sourceRef") != "public-github"
        or repo is None
        or not _FULL_COMMIT_RE.match(commit)
    ):
        raise CommunitySkillError(
            f"ClawHub hands {label} off to a source this installer does not fetch."
        )
    from olano.skills.community import _clean_path

    source = RepoSource(
        owner=repo["owner"],
        repo=repo["repo"].removesuffix(".git"),
        ref=commit,
        path=_clean_path(str(handoff.get("path") or "")),
    )
    checkout = workdir / "repo"
    _clone(source, checkout)
    skill_dir = _walk_root(source, checkout)
    if not (skill_dir / "SKILL.md").is_file():
        raise CommunitySkillError(
            f"ClawHub hands {label} off to {source.slug} at '{source.path or '.'}', "
            "which holds no SKILL.md."
        )
    return _Fetched(
        release=release,
        skill_dir=skill_dir,
        root=checkout,
        github={
            "repository": f"https://github.com/{source.slug}",
            "path": source.path or "",
            "commit": commit,
        },
    )


def _license(fetched: _Fetched) -> dict[str, Any]:
    """The license the release ships under: ClawHub's own per-release field
    first, then what :func:`olano.skills.community.detect_license` reads from
    the files (frontmatter, a license file)."""
    declared = fetched.release.license
    if declared and declared.lower() in PERMISSIVE_LICENSES:
        return {"id": declared.lower(), "source": "ClawHub release", "permissive": True}
    found = detect_license(fetched.skill_dir, fetched.root)
    if found["id"] is None and declared:
        return {"id": declared, "source": "ClawHub release", "permissive": False}
    return found


def _registry_scan(release: _Release) -> dict[str, Any] | None:
    """ClawHub's own view of the release, kept short. Shown and recorded,
    never used in place of Olano's scan."""
    security = release.security or {}
    if not security and not release.moderation:
        return None
    spector = (security.get("scanners") or {}).get("skillspector") or {}
    summary: dict[str, Any] = {"status": security.get("status")}
    if spector:
        summary["skillspector"] = {
            k: spector.get(k) for k in ("recommendation", "score", "issueCount")
        }
    if release.moderation:
        summary["moderation"] = {
            k: release.moderation.get(k) for k in ("verdict", "isSuspicious", "summary")
        }
    return summary


def _entry(fetched: _Fetched) -> dict[str, Any]:
    meta, reason = _read_skill_md(fetched.skill_dir)
    if meta is None:
        raise CommunitySkillError(
            f"{fetched.release.ref.label} is not a skill an agent can load: {reason}."
        )
    release = fetched.release
    entry: dict[str, Any] = {
        "name": meta["name"],
        "description": meta["description"][:400],
        "path": "",
        "files": sum(1 for p in fetched.skill_dir.rglob("*") if p.is_file()),
        "license": _license(fetched),
        "_dir": fetched.skill_dir,
    }
    registry_scan = _registry_scan(release)
    if registry_scan:
        entry["clawhub_scan"] = registry_scan
    return entry


def _provenance(fetched: _Fetched, entry: dict[str, Any]) -> dict[str, Any]:
    ref = fetched.release.ref
    record: dict[str, Any] = {
        "registry": REGISTRY,
        "source": ref.label,
        "url": fetched.release.page,
        "owner": ref.owner,
        "slug": ref.slug,
        "version": ref.version,
        "license": entry["license"]["id"],
    }
    if fetched.archive_sha256:
        record["archive_sha256"] = fetched.archive_sha256
    if fetched.github:
        record.update(fetched.github)
    if entry.get("clawhub_scan"):
        record["clawhub_scan"] = entry["clawhub_scan"]
    return record


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def list_clawhub_skill(source: str, *, version: str | None = None) -> dict[str, Any]:
    """Fetch one ClawHub release and report it the way a repository listing
    reports a skill (name, description, files, license), plus ClawHub's own
    scan summary. Installs nothing."""
    ref = parse_ref(source, version)
    release = _resolve(ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        fetched = _fetch(release, Path(tmp))
        entry = _entry(fetched)
    return {
        "registry": REGISTRY,
        "reference": release.ref.label,
        "url": release.page,
        "version": release.ref.version,
        "skills": [_public(entry)],
        "note": (
            "ClawHub's scan summary is shown for information only; Olano scans the "
            "skill itself before installing it."
        ),
    }


def install_clawhub_skill(
    source: str,
    *,
    version: str | None = None,
    names: list[str] | None = None,
    agent: str | None = None,
    overwrite: bool = False,
    accept_license: bool = False,
    accept_risk: bool = False,
) -> dict[str, Any]:
    """Install one ClawHub release through the community installer's checks.

    The version is pinned: the one given, else the latest at the time of the
    call, and the installed skill records which. ``names``, when given, must
    name this skill (a ClawHub reference holds exactly one).
    """
    ref = parse_ref(source, version)
    release = _resolve(ref)
    with tempfile.TemporaryDirectory(prefix="olano-skill-fetch-") as tmp:
        fetched = _fetch(release, Path(tmp))
        entry = _entry(fetched)
        wanted = [n.strip() for n in (names or []) if n and n.strip()]
        unknown = [n for n in wanted if n not in (entry["name"], release.ref.slug)]
        if unknown:
            raise CommunitySkillError(
                f"{release.ref.label} is the skill '{entry['name']}', not "
                f"{', '.join(unknown)}. A ClawHub reference names one skill."
            )
        installed, outcomes, scanning = install_checked(
            [entry],
            agent=agent,
            overwrite=overwrite,
            accept_license=accept_license,
            accept_risk=accept_risk,
            terms_hint=f"Read the skill's terms on its ClawHub page ({release.page})",
            provenance=lambda e: _provenance(fetched, e),
        )
    return {
        "registry": REGISTRY,
        "reference": release.ref.label,
        "version": release.ref.version,
        "installed": installed,
        "note": install_note(scanning, outcomes),
    }
