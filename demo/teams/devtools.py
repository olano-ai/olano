"""Wrenfield Kayaks, a small kayak rental site: the team in the devtools video.

The video is about Chrome DevTools MCP (ChromeDevTools/chrome-devtools-mcp, by Google's Chrome
DevTools team; not made by Olano): an agent opens a slow page in a real Chrome, records a performance
trace, reads the console, edits two files and measures again. The site and its two faults are the
ones in the example ``mcp/chrome-devtools`` (olano-ai/examples); the faults were put there on purpose.

What is real in the take:

- **The site.** ``assets/devtools/shop`` is copied into the agent's workspace and served from there,
  so an edit shows on the next load. Every response waits 0.15 s, to stand in for a network.
- **The browser.** Every DevTools step is a real call to the server on 127.0.0.1:8931.
- **The numbers.** The table is built from the two traces and the two page snapshots of this take.
  The take stops if the page is not slower before, or if a trip is still missing after.
- **The edits** are written to the site's files, and are the only change between the traces.

Start Chrome DevTools MCP first, as an ordinary user, and leave it running (README of the example):

    uvx mcp-proxy==0.15.4 --port 8931 -- npx -y chrome-devtools-mcp@1.17.0 --headless --isolated \\
      --no-usage-statistics --no-performance-crux
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

URL = "http://127.0.0.1:8931/mcp"
SITE = "http://localhost:8790/"
AGENT = "wrenfield"
SHOP = Path(__file__).resolve().parent.parent / "assets" / "devtools" / "shop"
SHOT = "reports/home-page.png"

LOOP = """  const trips = [];
  for (const { id } of all) {
    trips.push(await getJson(`/api/trips/${id}`));
  }

  showHero();
"""
TOGETHER = """  const trips = await Promise.all(all.map(({ id }) => getJson(`/api/trips/${id}`)));
"""
OFFER = "trip.offer.percent"
OFFER_OK = "trip.offer?.percent ?? 0"
EMPTY = '<div id="hero"></div>'
IMAGE = '<div id="hero"><img src="hero.webp" alt="Two kayaks on a lake at dawn" fetchpriority="high"></div>'


def _workspace() -> Path:
    return Path(os.environ["LIONCLAW_HOME"]) / "agents" / AGENT / "workspace"


def _call(tool: str, args: dict[str, Any]) -> list[Any]:
    """One real call to Chrome DevTools MCP; the content it returned."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async def go() -> list[Any]:
        async with streamablehttp_client(URL) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                res = await session.call_tool(tool, args)
                if res.isError:
                    raise RuntimeError(f"{tool}: {res.content}")
                return list(res.content)

    return asyncio.run(asyncio.wait_for(go(), 60))


def _tool(tool: str, args: dict[str, Any], key: str) -> dict[str, Any]:
    def run(ctx: dict[str, Any]) -> str:
        content = _call(tool, args)
        for part in content:
            if getattr(part, "type", "") == "image":
                path = _workspace() / SHOT
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(base64.b64decode(part.data))
        ctx[key] = "\n".join(str(getattr(c, "text", "")) for c in content).strip()
        return ctx[key]

    return {"tool": tool, "args": args, "result": run, "took": 0.3}


def _edit(rel: str, pairs: list[tuple[str, str]]) -> dict[str, Any]:
    def run(_: dict[str, Any]) -> str:
        path = _workspace() / rel
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            if text.count(old) != 1:
                raise RuntimeError(f"{rel}: expected one {old!r}")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
        return f"Updated file {rel}"

    args = {"file_path": rel, "old_string": pairs[0][0], "new_string": pairs[0][1]}
    return {"tool": "edit_file", "args": args, "result": run, "took": 0.5}


def _lcp(trace: str) -> int:
    m = re.search(r"LCP: ([\d,]+) ms", trace)
    if m is None:
        raise RuntimeError(f"no LCP in the trace:\n{trace[:1500]}")
    return int(m.group(1).replace(",", ""))


def _trips(snapshot: str) -> int:
    return len(re.findall(r'heading ".*?" level="2"', snapshot))


def _found(ctx: dict[str, Any]) -> str:
    if "reading 'percent'" not in ctx["console1"]:
        raise RuntimeError(f"unexpected console:\n{ctx['console1']}")
    return (
        f"The main image takes **{_lcp(ctx['trace1']):,} ms** to appear, because the page asks for "
        "it last. The console shows an error too: one trip has no offer, and the list stops "
        f"there, after {_trips(ctx['page1'])} trips. I'll fix both."
    )


def _result(ctx: dict[str, Any]) -> str:
    before, after = _lcp(ctx["trace1"]), _lcp(ctx["trace2"])
    trips1, trips2 = _trips(ctx["page1"]), _trips(ctx["page2"])
    if not (after < before and trips1 < trips2 == 12):
        raise RuntimeError(f"unexpected result: {before} {after} ms, {trips1} {trips2} trips")
    if "no console messages" not in ctx["console2"]:
        raise RuntimeError(f"the console is not clean:\n{ctx['console2']}")
    return (
        "Both are fixed.\n\n"
        "| | Before | After |\n|---|---:|---:|\n"
        f"| Main image shown | {before:,} ms | **{after:,} ms** |\n"
        f"| Trips listed | {trips1} | **{trips2}** |\n"
        "| Console errors | 1 | **0** |\n\n"
        "I changed `index.html` and `app.js`. This is the page now:\n\n"
        f"Saved: {SHOT}"
    )


PAGE = {"pageId": 1}
TRACE = {"pageId": 1, "reload": True, "autoStop": True}

TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🛶",
            "description": "Looks after the Wrenfield Kayaks website.",
            "title": "Website",
            "manager": None,
        }
    ],
    "files": {
        AGENT: {
            "AGENTS.md": "# wrenfield\n\nLooks after the website at Wrenfield Kayaks.\n",
            **{f"shop/{p.name}": p.read_bytes() for p in sorted(SHOP.iterdir()) if p.is_file()},
        }
    },
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.4},
                    _tool("navigate_page", {"pageId": 1, "url": SITE}, "open"),
                    _tool("performance_start_trace", TRACE, "trace1"),
                    _tool("list_console_messages", PAGE, "console1"),
                    _tool("take_snapshot", PAGE, "page1"),
                    {"text": _found, "wps": 14},
                    {"wait": 7.0},
                    _edit("shop/index.html", [(EMPTY, IMAGE)]),
                    _edit("shop/app.js", [(LOOP, TOGETHER), (OFFER, OFFER_OK)]),
                    {"wait": 1.0},
                    _tool("performance_start_trace", TRACE, "trace2"),
                    _tool("list_console_messages", PAGE, "console2"),
                    _tool("take_snapshot", PAGE, "page2"),
                    _tool("take_screenshot", PAGE, "shot"),
                    {"text": _result, "wps": 20},
                ]
            }
        ]
    },
}


def after_seed(**_: Any) -> None:
    """Serve the agent's copy of the site, and size the browser's page before the take."""
    server = subprocess.Popen(
        [sys.executable, "server.py"], cwd=_workspace() / "shop", stdout=subprocess.DEVNULL
    )
    atexit.register(server.terminate)
    _call("navigate_page", {"pageId": 1, "url": "about:blank"})
    _call("resize_page", {"pageId": 1, "width": 1000, "height": 640})
