"""Installing Agent Skills from ClawHub (`olano/skills/clawhub.py`).

The HTTP seam (``clawhub._get``) is replaced by a table of responses recorded
from clawhub.ai on 2026-12-11 (``tests/fixtures/clawhub/``: the
``terrycarter1985/hello-world`` skill, its 1.0.0 release and archive, and the
409 an ambiguous slug gets). Everything after the fetch runs for real: the
archive checks, the frontmatter check, the license gate, the installer's
copy and the provenance record. The scanner is faked at its seam as in
``tests/test_community_skills.py``.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

import olano.skills.clawhub as clawhub
import olano.skills.community as community
from olano.skills import scan as skill_scan
from olano.skills.community import (
    PROVENANCE_FILENAME,
    CommunitySkillError,
    SkillScanRefused,
    install_repo_skills,
    list_repo_skills,
)

FIXTURES = Path(__file__).parent / "fixtures" / "clawhub"
OWNER = "terrycarter1985"
SLUG = "hello-world"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.fixture
def home(monkeypatch, tmp_path) -> Path:
    home = tmp_path / "home"
    monkeypatch.setenv("LIONCLAW_HOME", str(home))
    return home


class FakeHub:
    """The registry as recorded, editable per test."""

    def __init__(self) -> None:
        self.skill = json.loads(_fixture("skill.json"))
        self.version = json.loads(_fixture("version.json"))
        self.archive = _fixture("hello-world-1.0.0.zip")
        self.archive_type = "application/zip"
        self.requests: list[str] = []

    def get(self, url: str, *, max_bytes: int) -> tuple[int, str, bytes, dict[str, str]]:
        self.requests.append(url)
        parsed = urlparse(url)
        assert parsed.scheme == "https" and parsed.hostname == "clawhub.ai"
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        path = parsed.path
        if path == "/api/v1/skills/weather":
            return 409, "application/json", _fixture("ambiguous.json"), {}
        if path == f"/api/v1/skills/{SLUG}":
            return 200, "application/json", json.dumps(self.skill).encode(), {}
        if path == f"/api/v1/skills/{SLUG}/versions/1.0.0":
            return 200, "application/json", json.dumps(self.version).encode(), {}
        if path == "/api/v1/download" and query.get("slug") == SLUG:
            assert query.get("ownerHandle") == OWNER and query.get("version") == "1.0.0"
            return 200, self.archive_type, self.archive, {}
        return 404, "text/plain", b"Skill not found", {}


@pytest.fixture
def hub(monkeypatch) -> FakeHub:
    fake = FakeHub()
    monkeypatch.setattr(clawhub, "_get", fake.get)
    return fake


def _rezip(original: bytes, **changes: bytes | None) -> bytes:
    """``original`` with entries replaced (bytes), removed (None) or added."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            if info.filename in changes:
                continue
            dst.writestr(info, src.read(info))
        for name, data in changes.items():
            if data is not None:
                dst.writestr(name, data)
    return out.getvalue()


# ── references ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "owner", "slug", "version"),
    [
        ("clawhub:terrycarter1985/hello-world", OWNER, SLUG, None),
        ("clawhub:@terrycarter1985/hello-world@1.0.0", OWNER, SLUG, "1.0.0"),
        ("clawhub:hello-world", None, SLUG, None),
        ("https://clawhub.ai/terrycarter1985/skills/hello-world", OWNER, SLUG, None),
        ("https://clawhub.ai/terrycarter1985/hello-world", OWNER, SLUG, None),
        # The site itself reads the first segment as the owner here.
        ("https://clawhub.ai/skills/hello-world", "skills", SLUG, None),
        (
            "https://clawhub.ai/terrycarter1985/skills/hello-world?version=1.0.0",
            OWNER,
            SLUG,
            "1.0.0",
        ),
    ],
)
def test_parse_ref_accepts_clawhub_forms(text, owner, slug, version):
    assert clawhub.is_clawhub_source(text)
    ref = clawhub.parse_ref(text)
    assert (ref.owner, ref.slug, ref.version) == (owner, slug, version)


def test_a_version_argument_wins_over_the_reference():
    assert clawhub.parse_ref("clawhub:a/b@1.0.0", "2.0.0").version == "2.0.0"


@pytest.mark.parametrize(
    "text",
    [
        "clawhub:",
        "clawhub:a/b/c",
        "clawhub:../etc",
        "clawhub:a/b@--upload-pack",
        "http://clawhub.ai/a/skills/b",
        "https://user@clawhub.ai/a/skills/b",
        "https://clawhub.ai:8443/a/skills/b",
        "https://clawhub.ai/api/v1/download",
        "https://clawhub.ai/a/skills/b/../../c",
    ],
)
def test_parse_ref_refuses_everything_else(text):
    with pytest.raises(CommunitySkillError):
        clawhub.parse_ref(text)


@pytest.mark.parametrize(
    "text", ["owner/repo", "https://github.com/a/b", "https://evil.example/clawhub.ai"]
)
def test_github_and_other_sources_are_not_clawhub(text):
    assert not clawhub.is_clawhub_source(text)


# ── listing and installing ────────────────────────────────────────────────────


def test_list_reports_the_release_with_its_license_and_clawhub_scan(home, hub):
    listing = list_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    assert listing["reference"] == f"clawhub:{OWNER}/{SLUG}@1.0.0"
    (skill,) = listing["skills"]
    assert skill["name"] == SLUG
    assert skill["license"] == {"id": "mit-0", "source": "ClawHub release", "permissive": True}
    assert skill["clawhub_scan"]["skillspector"]["recommendation"] == "SAFE"
    assert not (home / "skills").exists()


def test_install_pins_the_version_and_records_the_source(home, hub):
    result = install_repo_skills(f"https://clawhub.ai/{OWNER}/skills/{SLUG}")
    assert result["reference"] == f"clawhub:{OWNER}/{SLUG}@1.0.0"
    dest = home / "skills" / SLUG
    assert sorted(p.name for p in dest.iterdir()) == sorted(
        ["SKILL.md", "skill-card.md", PROVENANCE_FILENAME]
    )  # ClawHub's _meta.json is not part of the skill
    record = json.loads((dest / PROVENANCE_FILENAME).read_text(encoding="utf-8"))
    assert record["registry"] == "clawhub"
    assert record["source"] == f"clawhub:{OWNER}/{SLUG}@1.0.0"
    assert (record["owner"], record["slug"], record["version"]) == (OWNER, SLUG, "1.0.0")
    assert record["url"] == f"https://clawhub.ai/{OWNER}/skills/{SLUG}"
    assert record["license"] == "mit-0"
    assert len(record["archive_sha256"]) == 64
    assert record["scan"]["status"] == "scanned" and record["scan"]["verdict"] == skill_scan.SAFE
    # Every request went to the fixed host, the download pinned to the version.
    assert all(url.startswith("https://clawhub.ai/api/v1/") for url in hub.requests)


def test_an_ambiguous_slug_names_the_publishers(home, hub):
    with pytest.raises(CommunitySkillError, match="clawhub:steipete/weather"):
        install_repo_skills("clawhub:weather")


def test_a_missing_skill_is_reported(home, hub):
    with pytest.raises(CommunitySkillError, match="has no skill"):
        install_repo_skills(f"clawhub:{OWNER}/no-such-skill")


def test_a_skill_without_a_license_needs_the_waiver(home, hub):
    hub.version["version"]["license"] = None
    with pytest.raises(CommunitySkillError, match="license does not clearly allow it"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    assert not (home / "skills" / SLUG).exists()
    result = install_repo_skills(f"clawhub:{OWNER}/{SLUG}", accept_license=True)
    assert result["installed"][0]["source"]["license"] is None


def test_the_scan_still_decides(home, hub, monkeypatch):
    def _refuse(skill_dir: Path, *, name: str, agent: str | None = None):
        return skill_scan.ScanOutcome(
            name, skill_scan.DO_NOT_INSTALL, "sandboxed", score=100, complete=True
        )

    monkeypatch.setattr(skill_scan, "_invoke_scanner", _refuse)
    with pytest.raises(SkillScanRefused):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    assert not (home / "skills" / SLUG).exists()


def test_clawhub_malware_block_is_final(home, hub):
    hub.skill["moderation"] = {"isMalwareBlocked": True, "verdict": "malicious", "summary": "x"}
    with pytest.raises(CommunitySkillError, match="blocked"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}", accept_risk=True, accept_license=True)


def test_a_file_that_does_not_match_its_checksum_is_refused(home, hub):
    hub.archive = _rezip(hub.archive, **{"SKILL.md": b"---\nname: x\ndescription: y\n---\n"})
    with pytest.raises(CommunitySkillError, match="checksum"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    assert not (home / "skills" / SLUG).exists()


@pytest.mark.parametrize("entry", ["extra.sh", "../escape.md", "/abs.md"])
def test_an_entry_the_release_does_not_list_is_refused(home, hub, entry):
    hub.archive = _rezip(hub.archive, **{entry: b"echo hi\n"})
    with pytest.raises(CommunitySkillError, match="nothing was installed"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")


def test_a_symbolic_link_in_the_archive_is_refused(home, hub):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(hub.archive)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            if info.filename == "skill-card.md":
                info.external_attr = 0o120777 << 16
            dst.writestr(info, src.read(info))
    hub.archive = out.getvalue()
    with pytest.raises(CommunitySkillError, match="symbolic link"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")


def test_a_missing_listed_file_is_refused(home, hub):
    hub.archive = _rezip(hub.archive, **{"skill-card.md": None})
    with pytest.raises(CommunitySkillError, match="lacks skill-card.md"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")


def test_a_release_over_the_size_cap_is_refused_before_download(home, hub):
    hub.version["version"]["files"][0]["size"] = 10**9
    with pytest.raises(CommunitySkillError, match="over the installer's limit"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    assert not any("download" in url for url in hub.requests)


def test_naming_a_different_skill_is_refused(home, hub):
    with pytest.raises(CommunitySkillError, match="names one skill"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}", names=["other"])


def test_a_github_handoff_is_fetched_through_the_github_path(home, hub, monkeypatch, tmp_path):
    commit = "a" * 40
    hub.archive_type = "application/json"
    hub.archive = json.dumps(
        {
            "sourceRef": "public-github",
            "repo": "someone/skills",
            "commit": commit,
            "path": "skills/hello-world",
            "contentHash": "x",
            "archiveUrl": "https://codeload.github.com/someone/skills/zip/" + commit,
        }
    ).encode()
    cloned: list[community.RepoSource] = []

    def _fake_clone(source: community.RepoSource, target: Path) -> str:
        cloned.append(source)
        skill = target / "skills" / "hello-world"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: hello-world\ndescription: Says hello\n---\n\nHi.\n", encoding="utf-8"
        )
        return commit

    monkeypatch.setattr(clawhub, "_clone", _fake_clone)
    result = install_repo_skills(f"clawhub:{OWNER}/{SLUG}")
    (source,) = cloned
    assert source.clone_url == "https://github.com/someone/skills.git" and source.ref == commit
    record = result["installed"][0]["source"]
    assert record["repository"] == "https://github.com/someone/skills"
    assert record["commit"] == commit and record["version"] == "1.0.0"


def test_a_handoff_that_is_not_a_pinned_github_commit_is_refused(home, hub):
    hub.archive_type = "application/json"
    hub.archive = json.dumps(
        {"sourceRef": "public-github", "repo": "someone/skills", "commit": "main", "path": ""}
    ).encode()
    with pytest.raises(CommunitySkillError, match="does not fetch"):
        install_repo_skills(f"clawhub:{OWNER}/{SLUG}")


def test_the_request_layer_refuses_a_redirect(monkeypatch):
    with pytest.raises(CommunitySkillError, match="redirected"):
        clawhub._raise_for(302, b"", {}, "x")
