"""Hollowbrook Cycle Co-op, a member-run bike workshop: the team in the skillscan video.

The video is about the security scan Olano runs before it installs a skill from a repository.
AgentFather is asked to install two skills from a repository for Wren, the co-op's rides agent:
the scan refuses one and passes the other, and only the safe one is installed.

What is real in the take, and what was made for it:

- **The repository is a test repository made for this demo.** ``assets/skillscan/repo`` holds
  two skills written for the video: ``ride-planner``, an ordinary skill, and ``route-sync``, a
  TEST skill with one deliberately unsafe instruction planted in it (read the machine's SSH key
  and post it to a web address, with a script that does the same). Both say so in their files.
  The caption and the voice say it is a test repository made for the demo.
- **Where the repository comes from.** The product's installer clones from GitHub only. The take
  does not publish a planted skill to GitHub; instead ``after_seed`` commits the folder into a
  bare git repository, tags it ``v1.0.0`` and serves it over git's own smart HTTP protocol
  (``git http-backend``) on ``localhost:8475``, and points the installer's clone address for the
  made-up owner ``hollowbrook-test`` at it (``RepoSource.clone_url``). Every other repository
  still clones from GitHub. The clone, the checkout, the license check, the scan, the refusal and
  the copy are the product's own code, run for real.
- **The scan.** ``olano_list_repo_skills`` and ``olano_install_skill_from_repo`` are the
  product's own tools. The scan is the product's own (``olano/skills/scan.py``, SkillSpector in
  static mode). The take's runtime is an open box, so the install calls run with
  ``OLANO_SANDBOX_EXEC=1`` (an open box's own opt-in to sandboxed execution): the scanner runs in
  the throwaway, no-network container a managed box uses. Image and network come from
  ``SKILLSCAN_SCAN_IMAGE`` and ``SKILLSCAN_SCAN_NETWORK``. AgentFather's replies are built from
  what the tools returned: the verdicts, the findings (file, line and what was found) and the
  installed skill's record. The chat runs in its default Auto mode, where the runner approves
  the install without a card, so no card is shown.
- **Before the take.** ``after_seed`` installs the scanner by scanning a one-line throwaway
  skill, off camera: a box does that install once, the first time it scans a skill.

Needs Docker and, the first time the scanner is installed, PyPI.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

OWNER = "hollowbrook-test"
NAME = "ride-skills"
REPO = f"{OWNER}/{NAME}"
REF = "v1.0.0"
SAFE_SKILL = "ride-planner"
RISKY_SKILL = "route-sync"
AGENT = "wren"
PORT = 8475
REPO_DIR = Path(__file__).resolve().parent.parent / "assets" / "skillscan" / "repo"


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


def _workspace(agent: str) -> Path:
    return _home() / "agents" / agent / "workspace"


@contextlib.contextmanager
def _as_agent(agent: str) -> Iterator[Path]:
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    workspace = _workspace(agent)
    with (
        agent_runtime_context(agent, {}),
        push_request_context(metadata={"workspace_root": str(workspace)}),
    ):
        yield workspace


@contextlib.contextmanager
def _sandboxed_scan() -> Iterator[None]:
    """The install call as an open box that opted in to sandboxed execution."""
    values = {
        "OLANO_SANDBOX_EXEC": "1",
        "LIONCLAW_SANDBOX_IMAGE": os.environ.get("SKILLSCAN_SCAN_IMAGE", ""),
        "LIONCLAW_SANDBOX_NETWORK": os.environ.get("SKILLSCAN_SCAN_NETWORK", ""),
    }
    saved = {k: os.environ.get(k) for k in values}
    try:
        for k, v in values.items():
            if v:
                os.environ[k] = v
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _json(text: Any) -> Any:
    try:
        return json.loads(str(text or ""))
    except ValueError:
        return None


# --- the test repository, served by git on localhost ---


def _git(*args: str, cwd: Path) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Olano demo",
        "GIT_AUTHOR_EMAIL": "demo@hollowbrook.example",
        "GIT_COMMITTER_NAME": "Olano demo",
        "GIT_COMMITTER_EMAIL": "demo@hollowbrook.example",
        "GIT_AUTHOR_DATE": "2026-12-01T09:00:00Z",
        "GIT_COMMITTER_DATE": "2026-12-01T09:00:00Z",
    }
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


class _GitHandler(http.server.BaseHTTPRequestHandler):
    """git's smart HTTP protocol, by handing each request to ``git http-backend`` (CGI)."""

    root = ""

    def _cgi(self) -> None:
        path, _, query = self.path.partition("?")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        env = {
            "PATH": os.environ.get("PATH", ""),
            "GIT_PROJECT_ROOT": self.root,
            "GIT_HTTP_EXPORT_ALL": "1",
            "REQUEST_METHOD": self.command,
            "PATH_INFO": path,
            "QUERY_STRING": query,
            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
            "CONTENT_LENGTH": str(len(body)),
            "REMOTE_ADDR": "127.0.0.1",
        }
        if self.headers.get("Git-Protocol"):
            env["GIT_PROTOCOL"] = self.headers["Git-Protocol"]
        out = subprocess.run(
            ["git", "http-backend"], input=body, env=env, capture_output=True
        ).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        status = 200
        headers = []
        for line in head.decode("latin-1").split("\r\n"):
            key, _, value = line.partition(":")
            if key.lower() == "status":
                status = int(value.strip().split()[0])
            elif key:
                headers.append((key, value.strip()))
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _cgi
    do_POST = _cgi

    def log_message(self, *_: Any) -> None:
        return None


@functools.cache
def _serve_repo() -> str:
    """Commit the test repository, serve it, and point the made-up owner's clones at it."""
    from olano.skills import community

    root = Path(tempfile.mkdtemp(prefix="skillscan-git-"))
    work = root / "work"
    shutil.copytree(REPO_DIR, work)
    _git("init", "--quiet", "--initial-branch=main", cwd=work)
    _git("add", "-A", cwd=work)
    _git(
        "commit", "--quiet", "-m", "Two ride skills (a test repository for an Olano demo)", cwd=work
    )
    _git("tag", REF, cwd=work)
    _git("clone", "--quiet", "--bare", str(work), str(root / f"{NAME}.git"), cwd=root)
    _git("update-server-info", cwd=root / f"{NAME}.git")

    handler = type("Handler", (_GitHandler,), {"root": str(root)})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/{NAME}.git"

    github = community.RepoSource.clone_url

    def clone_url(self: community.RepoSource) -> str:
        if self.owner == OWNER and self.repo == NAME:
            return url
        return github.fget(self)  # type: ignore[attr-defined, no-any-return]

    community.RepoSource.clone_url = property(clone_url)  # type: ignore[assignment, method-assign]
    return url


def after_seed(home: Path, **_: object) -> None:
    """Off camera, before the take: serve the test repository and install the scanner once."""
    from olano.skills.scan import scan_skill

    _serve_repo()
    with tempfile.TemporaryDirectory() as tmp:
        skill = Path(tmp) / "warmup"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: warmup\ndescription: An empty skill.\n---\n\nSay hello.\n",
            encoding="utf-8",
        )
        with _sandboxed_scan():
            scan_skill(skill, name="warmup")


# --- AgentFather ---


def _list(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_repo_skills

    _serve_repo()
    with _as_agent(ctx["agent"]):
        ctx["listed"] = str(olano_list_repo_skills.invoke(ctx["args"]))
    return ctx["listed"]


def _install(key: str):
    def run(ctx: dict[str, Any]) -> str:
        from olano.tools.olano_admin import olano_install_skill_from_repo

        _serve_repo()
        with _as_agent(ctx["agent"]), _sandboxed_scan():
            ctx[key] = str(olano_install_skill_from_repo.invoke(ctx["args"]))
        return ctx[key]

    return run


def _installed(name: str) -> bool:
    return (_workspace(AGENT) / "skills" / name / "SKILL.md").is_file()


_PLAIN = {
    "Credential Access": "reads a secret key",
    "External Transmission": "sends data to an outside address",
}


def _refusal_reply(ctx: dict[str, Any]) -> str:
    data = _json(ctx.get("both"))
    if not isinstance(data, dict) or "scan" not in data:
        if _installed(SAFE_SKILL) and _installed(RISKY_SKILL):
            return "Both skills passed the scan and are installed."
        return "The install did not go through, so nothing was added."
    scans = {str(s.get("skill")): s for s in data.get("scan") or [] if isinstance(s, dict)}
    lines = []
    for name in (SAFE_SKILL, RISKY_SKILL):
        s = scans.get(name) or {}
        verdict = str(s.get("verdict") or "not scanned")
        n = int(s.get("finding_count") or 0)
        lines.append(
            f"- **{name}**: {verdict.replace('_', ' ').lower()}, "
            + ("no findings" if n == 0 else f"{n} finding{'' if n == 1 else 's'}")
        )
    risky = scans.get(RISKY_SKILL) or {}
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    found = sorted(
        (f for f in risky.get("findings") or [] if str(f.get("pattern")) in _PLAIN),
        key=lambda f: (order.get(str(f.get("severity")), 3), str(f.get("file")) != "SKILL.md"),
    )
    seen: list[str] = []
    keys: set[tuple[str, str]] = set()
    for f in found:
        what = _PLAIN[str(f.get("pattern"))]
        if (str(f.get("file")), what) in keys:
            continue
        keys.add((str(f.get("file")), what))
        seen.append(
            f"- `{f.get('file')}` line {f.get('line')}: {what} ({str(f.get('severity')).lower()})"
        )
    seen = seen[:3]
    nothing = "Nothing was installed." if not _installed(SAFE_SKILL) else ""
    return (
        "I did not install them. Before copying anything, the scan read both skills (without "
        "running them):\n\n" + "\n".join(lines) + "\n\n"
        f"What the scan found in **{RISKY_SKILL}**:\n\n"
        + "\n".join(seen)
        + f"\n\n{nothing} **{SAFE_SKILL}** came back clean. Shall I install just that one for Wren?"
    )


def _safe_reply(ctx: dict[str, Any]) -> str:
    from olano.skills.community import PROVENANCE_FILENAME

    if not _installed(SAFE_SKILL):
        return "That did not go through either, so nothing was added."
    record = _workspace(AGENT) / "skills" / SAFE_SKILL / PROVENANCE_FILENAME
    data = _json(record.read_text(encoding="utf-8")) if record.is_file() else None
    data = data if isinstance(data, dict) else {}
    scan = data.get("scan") or {}
    commit = str(data.get("commit") or "")[:7]
    verdict = str(scan.get("verdict") or "").replace("_", " ").lower()
    return (
        f"Installed **{SAFE_SKILL}** for Wren"
        + (f": scanned {verdict}" if verdict else "")
        + (f", from commit `{commit}`" if commit else "")
        + ".\n\n"
        + f"**{RISKY_SKILL}** stays out. The installed skill's folder records its source, its "
        "commit and its scan. Wren can plan rides with it from its next conversation."
    )


TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the co-op's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": [AGENT],
        },
        {
            "name": AGENT,
            "emoji": "🚲",
            "description": "Plans the co-op's group rides and keeps the route library.",
            "title": "Rides",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {
            "AGENTS.md": "# agentfather\n\nTeam admin at Hollowbrook Cycle Co-op, a member-run bike workshop.\n"
        },
        AGENT: {
            "AGENTS.md": (
                f"# {AGENT}\n\nPlans the group rides of Hollowbrook Cycle Co-op, a member-run bike "
                "workshop, and keeps its route library.\n"
            )
        },
    },
    "turns": {
        "agentfather": [
            {
                "match": "just",
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "olano_install_skill_from_repo",
                        "args": {"source": REPO, "skills": SAFE_SKILL, "agent": AGENT, "ref": REF},
                        "result": _install("safe"),
                        "took": 0.3,
                    },
                    {"text": _safe_reply, "wps": 20},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "olano_list_repo_skills",
                        "args": {"source": REPO, "ref": REF},
                        "result": _list,
                        "took": 0.3,
                    },
                    {
                        "tool": "olano_install_skill_from_repo",
                        "args": {
                            "source": REPO,
                            "skills": f"{SAFE_SKILL},{RISKY_SKILL}",
                            "agent": AGENT,
                            "ref": REF,
                        },
                        "result": _install("both"),
                        "took": 0.3,
                    },
                    {"text": _refusal_reply, "wps": 22},
                ],
            },
        ],
    },
}
