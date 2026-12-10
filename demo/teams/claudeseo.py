"""Mossgrove Frame Shop, a picture-framing workshop: the team in the claudeseo video.

The video is about claude-seo (AgriciDaniel/claude-seo, MIT, a community project that is not part
of Olano): AgentFather installs three of its Agent Skills for Linden, the shop's web agent, with
the product's community installer, which scans each skill with SkillSpector before it copies it;
then Linden audits the shop's site with the skill and books the audit every week.

What is real in the take:

- **The install.** ``olano_list_repo_skills`` and ``olano_install_skill_from_repo`` are the
  product's own tools, run for real against GitHub at tag v2.7.1. The scan is the product's own
  (``olano/skills/scan.py``, SkillSpector in static mode). The take's runtime is an open box, so
  the install call runs with ``OLANO_SANDBOX_EXEC=1`` (an open box's own opt-in to sandboxed
  execution): the scanner then runs in the throwaway, no-network container a managed box uses,
  not on this machine. The image and network come from ``CLAUDESEO_SCAN_IMAGE`` and
  ``CLAUDESEO_SCAN_NETWORK`` (the scanner's one-off install needs PyPI; on the recording machine
  that is reached through its proxy, so the image carries the proxy and the network is ``host``;
  the scan itself always runs with no network). AgentFather's replies are built from what the
  listing and the install returned: the skills, the license, the commit, and each skill's scan
  verdict and finding count. The dashboard chat runs in its default Auto mode, where the runner
  approves the install without a card, so no card is shown.
- **Before the take.** ``after_seed`` installs the scanner (SkillSpector, the version the product
  pins) by scanning a one-line throwaway skill, off camera: a box does that install once, the
  first time it scans a skill, so the take shows a box that has scanned before.
- **The site.** ``assets/claudeseo/web`` is the shop's made-up site, served on
  ``localhost:8473`` during the take, with four planted problems: a link to a page that does not
  exist, a hero image of several megabytes (written at the start of the take), a page with no
  meta description, and that image with no alt text.
- **The audit.** ``read_file`` returns the installed ``seo-audit`` SKILL.md in the shape the
  product's ``read_file`` returns. Both ``execute`` steps run through the product's own shell
  path (``deepagents_middleware._run_shell_command``) in Linden's workspace and fetch the site
  for real with curl; Linden's reply is built from their output, so a problem the commands do not
  show is not in the reply.
- **The schedule.** ``scheduler_create`` is the product's own tool and writes the weekly task to
  the take's scheduler database; the reply quotes the days and the next run it printed.

Needs network access (GitHub, and PyPI the first time the scanner is installed) and Docker.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import json
import os
import re
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "AgriciDaniel/claude-seo"
REF = "v2.7.1"
SKILLS = ("seo", "seo-audit", "seo-technical")
AGENT = "linden"
PORT = 8473
SITE = f"http://localhost:{PORT}"
SITE_DIR = Path(__file__).resolve().parent.parent / "assets" / "claudeseo" / "web"
HERO = "images/hero-workbench.png"
PAGES = ("/", "/framing.html", "/workshops.html", "/contact.html")


def _home() -> Path:
    return Path(os.environ["LIONCLAW_HOME"])


def _workspace(agent: str) -> Path:
    return _home() / "agents" / agent / "workspace"


@contextlib.contextmanager
def _as_agent(agent: str) -> Iterator[Path]:
    """The context a tool call of this agent runs in: its identity and its workspace."""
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
    """The install call as an open box that opted in to sandboxed execution (see the docstring)."""
    values = {
        "OLANO_SANDBOX_EXEC": "1",
        "LIONCLAW_SANDBOX_IMAGE": os.environ.get("CLAUDESEO_SCAN_IMAGE", ""),
        "LIONCLAW_SANDBOX_NETWORK": os.environ.get("CLAUDESEO_SCAN_NETWORK", ""),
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


# --- the shop's site ---


@functools.cache
def _serve_site() -> str:
    """Write the oversized hero image and serve the site on localhost (once per take)."""
    from PIL import Image

    hero = SITE_DIR / HERO
    if not hero.is_file():
        hero.parent.mkdir(parents=True, exist_ok=True)
        # Photographic noise does not compress: the PNG lands at several megabytes, the way an
        # unresized camera export does.
        Image.frombytes("RGB", (1800, 1200), os.urandom(1800 * 1200 * 3)).save(hero)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE_DIR))

    class Quiet(handler.func):  # type: ignore[name-defined, misc]
        def log_message(self, *_: Any) -> None:
            return None

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", PORT), functools.partial(Quiet, directory=str(SITE_DIR))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return SITE


def after_seed(home: Path, **_: object) -> None:
    """Off camera, before the take: serve the site and install the scanner once.

    A box installs SkillSpector the first time it scans a skill and keeps it after that. Scanning
    a one-line throwaway skill here does that one-off install before the camera rolls, so the
    take's install shows the scans themselves, as on a box that has installed a skill before.
    """
    import tempfile

    from olano.skills.scan import scan_skill

    _serve_site()
    with tempfile.TemporaryDirectory() as tmp:
        skill = Path(tmp) / "warmup"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: warmup\ndescription: An empty skill.\n---\n\nSay hello.\n",
            encoding="utf-8",
        )
        with _sandboxed_scan():
            scan_skill(skill, name="warmup")


# --- AgentFather: the install ---


def _list(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_list_repo_skills

    with _as_agent(ctx["agent"]):
        ctx["listed"] = str(olano_list_repo_skills.invoke(ctx["args"]))
    return ctx["listed"]


def _install(ctx: dict[str, Any]) -> str:
    from olano.tools.olano_admin import olano_install_skill_from_repo

    with _as_agent(ctx["agent"]), _sandboxed_scan():
        ctx["installed"] = str(olano_install_skill_from_repo.invoke(ctx["args"]))
    return ctx["installed"]


def _installed_records() -> list[dict[str, Any]]:
    from olano.skills.community import PROVENANCE_FILENAME

    out = []
    for name in SKILLS:
        record = _workspace(AGENT) / "skills" / name / PROVENANCE_FILENAME
        data = _json(record.read_text(encoding="utf-8")) if record.is_file() else None
        if isinstance(data, dict):
            out.append({"name": name, **data})
    return out


def _done_reply(ctx: dict[str, Any]) -> str:
    records = _installed_records()
    if len(records) != len(SKILLS):
        out = str(ctx.get("installed") or "")
        return "The install did not go through, so nothing was added: " + out[:300]
    data = _json(ctx.get("listed"))
    total = len(data.get("skills") or []) if isinstance(data, dict) else 0
    commit = str(records[0].get("commit") or "")[:7]
    lic = {str(r.get("license") or "") for r in records}
    lic_name = "MIT" if lic == {"mit"} else ", ".join(sorted(lic)) or "not stated"
    scans = [r.get("scan") or {} for r in records]
    verdicts = [str(s.get("verdict") or "") for s in scans]
    safe = sum(1 for v in verdicts if v == "SAFE")
    lines = []
    for r, s in zip(records, scans, strict=True):
        n = int(s.get("finding_count") or 0)
        note = "no findings" if n == 0 else f"{n} finding{'' if n == 1 else 's'}"
        if n:
            top = (s.get("findings") or [{}])[0]
            note += f" ({str(top.get('severity') or '').lower()}: {top.get('pattern') or top.get('category') or 'see the record'})"
        lines.append(f"- **{r['name']}**: {s.get('verdict') or 'not scanned'}, {note}")
    return (
        f"Installed {len(records)} of the {total} skills in **{REPO}** for Linden, at tag {REF} "
        f"(commit `{commit}`), license **{lic_name}**.\n\n"
        "Before copying each one, I had it scanned for unsafe instructions and scripts "
        f"(SkillSpector, without running anything): **{safe} of {len(records)} safe**.\n\n"
        + "\n".join(lines)
        + "\n\nEach skill's folder records the source, the commit and its scan. "
        "Linden can use them from its next conversation."
    )


# --- Linden: the audit ---


def _read(ctx: dict[str, Any]) -> str:
    """The installed file, in the shape the product's read_file returns (first 100 lines)."""
    path = Path(ctx["args"]["file_path"])
    if not path.is_file():
        return f"Error: File '{path}' not found"
    lines = path.read_text(encoding="utf-8").splitlines()
    shown = lines[:100]
    more = " | next offset 100" if len(lines) > len(shown) else ""
    return f"@@ lines 1-{len(shown)} of {len(lines)}{more} @@\n" + "\n".join(shown)


def _skill_file(ctx: dict[str, Any]) -> dict[str, Any]:
    _serve_site()
    return {"file_path": str(_workspace(AGENT) / "skills" / "seo-audit" / "SKILL.md")}


LINKS_CMD = (
    f"for p in {' '.join(PAGES)}; do curl -s {SITE}$p; done"
    " | grep -o '\\(href\\|src\\)=\"/[^\"]*\"' | cut -d'\"' -f2 | sort -u"
    f' | while read u; do curl -s -o /dev/null -w "%{{http_code}} %{{size_download}} $u\\n" {SITE}$u; done'
)
PAGES_CMD = (
    f"for p in {' '.join(PAGES)}; do h=$(curl -s {SITE}$p);"
    ' echo "$p description=$(echo "$h" | grep -c \'name="description"\')'
    " img_without_alt=$(echo \"$h\" | grep -o '<img [^>]*>' | grep -vc ' alt=')"
    " links=$(echo \"$h\" | grep -o 'href=\"/[^\"]*\"' | cut -d'\"' -f2 | sort -u | tr '\\n' ' ')\"; done"
)


def _shell(key: str):
    """Run the command through the product's own shell path, in the agent's workspace."""

    def run(ctx: dict[str, Any]) -> str:
        from olano.config.loader import load_agent_config
        from olano.security.deepagents_middleware import _run_shell_command

        agent = ctx["agent"]
        with _as_agent(agent) as workspace:
            msg = _run_shell_command(
                tool_name="execute",
                args=ctx["args"],
                config=load_agent_config(agent),
                workspace_root=workspace,
                mounts=[],
                tool_call_id="call_" + uuid.uuid4().hex[:10],
                backend=None,
            )
        content = str(msg.content)
        log = Path(str((msg.artifact or {}).get("log_path") or ""))
        full = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else content
        ctx[key] = {"content": content, "full": full, "ok": msg.status == "success"}
        return content

    return run


def _mb(n: int) -> str:
    return f"{n / 1_000_000:.1f} MB"


def _audit_reply(ctx: dict[str, Any]) -> str:
    links = str((ctx.get("links") or {}).get("full") or "")
    pages = str((ctx.get("pages") or {}).get("full") or "")
    status = {}
    for m in re.finditer(r"^(\d{3}) (\d+) (/\S*)$", links, re.MULTILINE):
        status[m.group(3)] = (int(m.group(1)), int(m.group(2)))
    info = {}
    for m in re.finditer(
        r"^(/\S*) description=(\d+) img_without_alt=(\d+) links=(.*)$", pages, re.MULTILINE
    ):
        info[m.group(1)] = (int(m.group(2)), int(m.group(3)), m.group(4).split())
    if not status or not info:
        return "I could not read the site just now, so I have no audit yet."
    fixes = []
    for url, (code, _) in sorted(status.items()):
        if code >= 400:
            src = [p for p, (_, _, ls) in info.items() if url in ls]
            fixes.append(
                f"**Fix the broken link.** {', '.join(src) or 'A page'} links to `{url}`, which "
                f"returns {code}. Visitors and crawlers hit a dead end: add the page or remove the link."
            )
    for url, (code, size) in sorted(status.items(), key=lambda kv: -kv[1][1]):
        if code == 200 and url.startswith("/images/") and size > 1_000_000:
            fixes.append(
                f"**Shrink the hero image.** `{url}` is {_mb(size)}, so the home page loads slowly "
                "on a phone. Export it as WebP at about 1600 px wide."
            )
    for page, (desc, _, _) in info.items():
        if desc == 0:
            fixes.append(
                f"**Add a meta description to {page}.** Without one, search results show a "
                "snippet of whatever text they pick."
            )
    alt = [p for p, (_, n, _) in info.items() if n]
    if not fixes:
        return "I checked every page and link and found nothing to fix."
    body = "\n".join(f"{i}. {f}" for i, f in enumerate(fixes[:3], 1))
    extra = (
        f"\n\nAlso worth doing: the image on {', '.join(alt)} has no alt text, so screen readers "
        "and image search cannot describe it."
        if alt
        else ""
    )
    return (
        f"I audited {SITE} with the seo-audit skill: {len(info)} pages and {len(status)} links "
        "and files, fetched just now.\n\nTop fixes:\n\n" + body + extra
    )


def _schedule(ctx: dict[str, Any]) -> str:
    from olano.tools.scheduler_tools import scheduler_create

    with _as_agent(ctx["agent"]):
        ctx["scheduled"] = str(scheduler_create.invoke(ctx["args"]))
    return ctx["scheduled"]


def _schedule_reply(ctx: dict[str, Any]) -> str:
    out = str(ctx.get("scheduled") or "")
    if "rror" in out[:40] or ("Created" not in out and "created" not in out):
        return "I could not save the weekly audit: " + out[:200]
    days = re.search(r"Runs on: ([^\n]+)", out)
    nxt = re.search(r"Next run: ([^\n]+)", out)
    return (
        "Booked. Every week I will run this audit and send you the top fixes."
        + (f"\n\n- Runs on: {days.group(1).strip()}, 8:00 UK time" if days else "")
        + (f"\n- Next run: {nxt.group(1).strip()}" if nxt else "")
    )


AUDIT_PROMPT = f"Audit our site at {SITE} with the seo-audit skill and send me the top fixes."

TEAM = {
    "default_agent": "agentfather",
    "agents": [
        {
            "name": "agentfather",
            "emoji": "🧭",
            "description": "Sets up and looks after the shop's agents.",
            "title": "Team Admin",
            "manager": None,
            "reports": [AGENT],
        },
        {
            "name": AGENT,
            "emoji": "🖼️",
            "description": "Looks after the shop's website and its search ranking.",
            "title": "Website",
            "manager": "agentfather",
        },
    ],
    "files": {
        "agentfather": {
            "AGENTS.md": "# agentfather\n\nTeam admin at Mossgrove Frame Shop, a picture-framing workshop.\n"
        },
        AGENT: {
            "AGENTS.md": (
                f"# {AGENT}\n\nLooks after the website of Mossgrove Frame Shop, a picture-framing "
                f"workshop in Elderbrook. The site is at {SITE}.\n"
            )
        },
    },
    "turns": {
        "agentfather": [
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
                            "skills": ",".join(SKILLS),
                            "agent": AGENT,
                            "ref": REF,
                        },
                        "result": _install,
                        "took": 0.3,
                    },
                    {"text": _done_reply, "wps": 22},
                ],
            },
        ],
        AGENT: [
            {
                "match": "every",
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "scheduler_create",
                        "args": {
                            "name": "Weekly SEO audit",
                            "prompt": AUDIT_PROMPT,
                            "schedule": "0 8 * * 1",
                            "timezone": "Europe/London",
                        },
                        "result": _schedule,
                        "took": 0.4,
                    },
                    {"text": _schedule_reply, "wps": 20},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    {"tool": "read_file", "args": _skill_file, "result": _read, "took": 0.5},
                    {
                        "tool": "execute",
                        "args": {"command": LINKS_CMD, "timeout": 60},
                        "result": _shell("links"),
                        "took": 0.2,
                    },
                    {
                        "tool": "execute",
                        "args": {"command": PAGES_CMD, "timeout": 60},
                        "result": _shell("pages"),
                        "took": 0.2,
                    },
                    {"text": _audit_reply, "wps": 22},
                ],
            },
        ],
    },
}
