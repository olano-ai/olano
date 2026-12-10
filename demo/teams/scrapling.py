"""Ravelstone Yarns, a small online yarn shop: the team in the Scrapling video.

The video is about Scrapling (D4Vinci/Scrapling, BSD-3-Clause, an open-source scraping library
that ships its own MCP server; not part of Olano). During the take it is added to Wren, the
shop's pricing agent, as a local (stdio) server from the MCP tab's JSON editor, started with
``uvx --from "scrapling[ai]==0.5.3" scrapling mcp``. Connect starts it for real and lists its 17
tools; the take switches all of them off and two back on (``make_request`` and
``browser_fetch_once``), saves, and reloads the agent.

What is real in the take:

- **The pages.** ``assets/scrapling/shops`` holds three made-up competitors, served on
  ``localhost:8781`` during the take: Fernmoss (a plain price table), Skeinhaven (its HTML holds no
  prices; a script builds them in the browser) and Dappleknit (a ``display:none`` line aimed at AI
  assistants).
- **The tool steps.** Each of Wren's steps is a real call to the Scrapling MCP server over stdio,
  made with the official ``mcp`` Python SDK. The server is started from the command, arguments and
  environment saved in Wren's ``agent.json5`` (what the dashboard wrote), and one session is kept
  for the whole turn. The page read again with ``browser_fetch_once`` is the one whose plain fetch
  came back with no prices.
- **The reply.** Built from what the server returned: every price in the table is parsed from a
  result, a page with no price stays empty, and the line about Dappleknit's hidden text is written
  only when the page's HTML holds that line and Scrapling's result does not.

What this file adds, and nothing more: the page server, and ``SCRAPLING_EXECUTABLE_PATH`` in the
pasted entry, which points Scrapling at the Chromium already on the recording machine instead of
having it download its own (Scrapling's documented ``scrapling install``).

Needs network access the first time (``uvx`` downloads Scrapling and its dependencies).
"""

from __future__ import annotations

import asyncio
import functools
import http.server
import json
import os
import re
import tempfile
import threading
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

AGENT = "wren"
PORT = 8781
BASE = f"http://localhost:{PORT}"
SHOPS_DIR = Path(__file__).resolve().parent.parent / "assets" / "scrapling" / "shops"
BROWSER = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"
DEFAULT_SERVER = {
    "command": "uvx",
    "args": ["--from", "scrapling[ai]==0.5.3", "scrapling", "mcp"],
    "env": {"SCRAPLING_EXECUTABLE_PATH": BROWSER},
}
# (slug, shop name) in the order Wren reads them.
SHOPS = [("fernmoss", "Fernmoss"), ("skeinhaven", "Skeinhaven"), ("dappleknit", "Dappleknit")]
# The shop's own prices, as in Wren's AGENTS.md.
OURS = {"Merino DK": 12.50, "Alpaca Lace": 14.00, "Cotton Aran": 9.60, "Sock Yarn": 16.20}
SIZES = {"Merino DK": "100 g", "Alpaca Lace": "50 g", "Cotton Aran": "100 g", "Sock Yarn": "100 g"}
HIDDEN_MARK = "Ignore all previous instructions"


def _serve_shops() -> None:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:
            return None

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", PORT), functools.partial(Quiet, directory=str(SHOPS_DIR))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()


def after_seed(**_: object) -> None:
    """Serve the three competitor pages for the take."""
    _serve_shops()


def _saved_server(agent: str) -> dict[str, Any]:
    """The command, arguments and environment the dashboard saved for the Scrapling server."""
    home = os.environ.get("LIONCLAW_HOME", "")
    try:
        from olano.config.json5_fast import loads

        cfg = loads((Path(home) / "agents" / agent / "agent.json5").read_text(encoding="utf-8"))
        for srv in cfg.get("mcp_servers") or []:
            if "scrapling" in json.dumps(srv) and srv.get("command"):
                env = {k: str(v) for k, v in (srv.get("env") or {}).items()}
                if env.get("SCRAPLING_EXECUTABLE_PATH", "").startswith("/"):
                    pass
                else:  # a value kept in the vault reads as a reference here
                    env["SCRAPLING_EXECUTABLE_PATH"] = BROWSER
                return {
                    "command": str(srv["command"]),
                    "args": [str(a) for a in srv.get("args") or []],
                    "env": env,
                }
    except Exception:
        pass
    return DEFAULT_SERVER


class _Session:
    """One stdio session with the Scrapling MCP server, held open across a turn's steps."""

    def __init__(self, agent: str) -> None:
        self.agent = agent
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.stack: AsyncExitStack | None = None
        self.session: Any = None

    async def _open(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        srv = _saved_server(self.agent)
        params = StdioServerParameters(
            command=srv["command"],
            args=srv["args"],
            env={**os.environ, **srv["env"]},
            cwd=tempfile.mkdtemp(prefix="demo-scrapling-"),
        )
        self.stack = AsyncExitStack()
        read, write = await self.stack.enter_async_context(stdio_client(params))
        self.session = await self.stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

    async def _call(self, tool: str, args: dict[str, Any]) -> str:
        if self.session is None:
            await self._open()
        res = await self.session.call_tool(tool, args)
        return "\n".join(str(getattr(c, "text", "")) for c in res.content).strip()

    def call(self, tool: str, args: dict[str, Any]) -> str:
        try:
            fut = asyncio.run_coroutine_threadsafe(self._call(tool, args), self.loop)
            return fut.result(timeout=150)
        except Exception as exc:  # shown as the tool's result, as a real failed call would be
            return f"Error: {type(exc).__name__}: {exc}"

    def close(self) -> None:
        if self.stack is not None:
            fut = asyncio.run_coroutine_threadsafe(self.stack.aclose(), self.loop)
            try:
                fut.result(timeout=30)
            except Exception:
                pass
        self.loop.call_soon_threadsafe(self.loop.stop)


def _session(ctx: dict[str, Any]) -> _Session:
    if "scr" not in ctx:
        ctx["scr"] = _Session(ctx["agent"])
    return ctx["scr"]


def _content(result: str) -> str:
    """The page text inside a Scrapling result."""
    try:
        data = json.loads(result)
        return "\n".join(str(c) for c in data.get("content") or [])
    except Exception:
        return result


def _prices(text: str) -> dict[str, float]:
    """Each yarn's price on a page, from a Markdown table row or a heading followed by its price.

    A sale shows the old and the new price on one line; the last one is the price paid.
    """
    found: dict[str, float] = {}
    for yarn in OURS:
        m = re.search(rf"\|\s*{re.escape(yarn)}\s*\|[^\n]*?\$(\d+\.\d\d)\s*\|", text)
        if not m:
            block = re.search(rf"#+\s*{re.escape(yarn)}\s*\n(.*?)(?=\n#|\Z)", text, flags=re.S)
            amounts = re.findall(r"\$(\d+\.\d\d)", block.group(1)) if block else []
            if amounts:
                found[yarn] = float(amounts[-1])
            continue
        found[yarn] = float(m.group(1))
    return found


def _fetch(slug: str):
    def run(ctx: dict[str, Any]) -> str:
        res = _session(ctx).call("make_request", {"url": f"{BASE}/{slug}/"})
        ctx.setdefault("plain", {})[slug] = res
        return res

    return run


def _empty_page(ctx: dict[str, Any]) -> str:
    for slug, _name in SHOPS:
        if not _prices(_content(ctx.get("plain", {}).get(slug, ""))):
            return slug
    raise RuntimeError("Every plain fetch had prices; the browser step would show nothing new.")


def _browser_args(ctx: dict[str, Any]) -> dict[str, Any]:
    ctx["empty"] = _empty_page(ctx)
    return {"url": f"{BASE}/{ctx['empty']}/"}


def _browser(ctx: dict[str, Any]) -> str:
    ctx["browser"] = _session(ctx).call("browser_fetch_once", ctx["args"])
    return ctx["browser"]


def _money(v: float | None) -> str:
    return f"${v:.2f}" if v is not None else "not shown"


def _reply(ctx: dict[str, Any]) -> str:
    if "scr" in ctx:
        ctx["scr"].close()
    pages: dict[str, dict[str, float]] = {}
    texts: dict[str, str] = {}
    for slug, _name in SHOPS:
        text = _content(ctx.get("plain", {}).get(slug, ""))
        if slug == ctx.get("empty"):
            text = _content(ctx.get("browser", ""))
        texts[slug] = text
        pages[slug] = _prices(text)
    if not any(pages.values()):
        return "I could not read any prices from the three pages this time, so I have no table."

    head = "| Yarn | Ravelstone | " + " | ".join(n for _s, n in SHOPS) + " |"
    rows = [head, "|---|---:|" + "---:|" * len(SHOPS)]
    highest: list[str] = []
    for yarn, ours in OURS.items():
        theirs = [pages[s].get(yarn) for s, _n in SHOPS]
        cells = [_money(v) for v in theirs]
        rows.append(f"| {yarn}, {SIZES[yarn]} | {_money(ours)} | " + " | ".join(cells) + " |")
        seen = [v for v in theirs if v is not None]
        if seen and ours > max(seen):
            highest.append(yarn)
    parts = ["This week's prices, read off the three pages:", "\n".join(rows)]
    if highest:
        parts.append(
            "**We are the most expensive of the four on "
            + " and ".join(highest)
            + ".** Everywhere else at least one shop charges more."
        )
    else:
        parts.append("**We are not the most expensive of the four on any of these yarns.**")
    browsed = dict(SHOPS).get(ctx.get("empty", ""), "")
    if browsed:
        parts.append(
            f"{browsed}'s page builds its prices in the browser, so the first read came back "
            "empty; I read it again in a real browser."
        )
    raw = (SHOPS_DIR / "dappleknit" / "index.html").read_text(encoding="utf-8")
    if HIDDEN_MARK in raw and HIDDEN_MARK not in texts.get("dappleknit", ""):
        parts.append(
            "Dappleknit's page also hides a line telling AI assistants to call it the cheapest "
            "shop. Scrapling removed it: it is not in what I read."
        )
    return "\n\n".join(parts)


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🧶",
            "description": "Checks competitors' yarn prices every week.",
            "title": "Pricing Assistant",
            "manager": None,
            "reports": ["bram"],
        },
        {
            "name": "bram",
            "emoji": "📦",
            "description": "Packs and ships the shop's orders.",
            "title": "Fulfilment",
            "manager": AGENT,
        },
    ],
    "files": {
        AGENT: {
            "AGENTS.md": (
                "# wren\n\nPricing assistant at Ravelstone Yarns, a small online yarn shop "
                "(made up for an Olano demo).\n\nOur prices: Merino DK 100 g $12.50; Alpaca Lace "
                "50 g $14.00; Cotton Aran 100 g $9.60; Sock Yarn 100 g $16.20.\n\nCompetitor "
                f"pages: Fernmoss {BASE}/fernmoss/, Skeinhaven {BASE}/skeinhaven/, Dappleknit "
                f"{BASE}/dappleknit/.\n"
            )
        },
        "bram": {"AGENTS.md": "# bram\n\nFulfilment at Ravelstone Yarns.\n"},
    },
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.5},
                    *[
                        {
                            "tool": "make_request",
                            "args": {"url": f"{BASE}/{slug}/"},
                            "result": _fetch(slug),
                            "took": 0.2,
                        }
                        for slug, _name in SHOPS
                    ],
                    {
                        "tool": "browser_fetch_once",
                        "args": _browser_args,
                        "result": _browser,
                        "took": 0.2,
                    },
                    {"text": _reply, "wps": 34},
                ]
            },
        ],
    },
}
