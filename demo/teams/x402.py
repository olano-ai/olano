"""Saltmarsh Kayaks, a kayak school: the team in the x402 video.

The video is about x402 (x402-foundation/x402, Apache-2.0, an open standard for paying over plain
HTTP; not part of Olano) as the example ``demos/x402-paid-data`` in olano-ai/examples sets it up:
an agent finds that a free page is not enough, checks the price of the full report, and pays for
that one request after a person accepts it. The school, the seller (Brightwater Tides) and the bay
are that example's made-up names, so a viewer who runs the example sees the same screens.

What is real in the take:

- **The seller and the payment tool.** ``seller.py`` and ``x402_buyer.py`` from the example, run
  unchanged. The buyer is connected as the agent's stdio MCP server with the product's own connect
  step, and every ``check_price`` and ``buy_data`` is a real call to it with the ``mcp`` SDK.
- **The payment.** Test USDC on Base Sepolia, a public test network, settled by the x402.org test
  service. It has no real value, and the example has no setting for real money. Every take pays
  0.02 test USDC, and the reply holds the link to that take's own transaction.
- **The approval.** ``buy_data`` is set to always ask in the agent's ``agent.json5``, and the flow
  sets the chat to Manual on camera: in the chat's default Auto mode the runner approves the
  payment without a card. The take stops if the product would not show the card (``_ask``).
- **The answer.** The two-hour slot is worked out from the rows the paid report returned.

Needs ``X402_DEMO_DIR`` (the example's folder), ``X402_DEMO_WALLET`` (a JSON file outside any
repository with ``buyer``, a test wallet's key, and ``seller_addr``), network access to x402.org
and sepolia.base.org, and port 4021 free. The key goes into the take's throwaway vault only.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

AGENT = "saltmarsh"
SELLER = "http://localhost:4021"
REPORT = f"{SELLER}/reports/harwick-bay"
DEMO_DIR = Path(os.environ["X402_DEMO_DIR"])
WALLET = json.loads(Path(os.environ["X402_DEMO_WALLET"]).read_text(encoding="utf-8"))
LEDGER = Path(tempfile.mkdtemp(prefix="olano-x402-")) / "ledger.jsonl"
LIMITS = {
    "X402_ALLOWED_HOSTS": "localhost:4021",
    "X402_MAX_PER_PURCHASE": "0.05",
    "X402_MAX_TOTAL": "0.10",
    "X402_LEDGER": str(LEDGER),
}
COMMAND = ["run", "--quiet", str(DEMO_DIR / "x402_buyer.py")]
SECURITY = {"tools": {"buy_data": {"approval": "always"}}}


async def _call(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, **LIMITS, "X402_WALLET_KEY": WALLET["buyer"]}
    server = StdioServerParameters(command="uv", args=COMMAND, env=env)
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool(tool, args)
            text = "\n".join(str(getattr(c, "text", "")) for c in res.content).strip()
            if res.isError:
                raise RuntimeError(f"{tool} failed: {text}")
            return dict(json.loads(text))


def _catalog(ctx: dict[str, Any]) -> str:
    return json.dumps(asyncio.run(_call("check_price", ctx["args"])))


def _price(ctx: dict[str, Any]) -> str:
    ctx["offer"] = asyncio.run(_call("check_price", ctx["args"]))
    return json.dumps(ctx["offer"])


def _offer_text(ctx: dict[str, Any]) -> str:
    return (
        f"I'd like to buy Brightwater's hourly report for Harwick Bay. It costs "
        f"${ctx['offer']['price_usd']} in test money."
    )


def _buy_args(ctx: dict[str, Any]) -> dict[str, Any]:
    offer = ctx["offer"]
    return {"url": REPORT, "price_usd": offer["price_usd"], "pay_to": offer["pay_to"]}


def _ask(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The approval the runtime raises for this call; stops the take where it would not ask."""
    from olano.config.loader import load_agent_config
    from olano.core.runner import (
        _always_asks_human,
        _classify_interrupt_action_risk,
        _manual_action_indices,
    )
    from olano.security.hitl_policy import resolve_approval_set

    config = load_agent_config(ctx["agent"])
    if "buy_data" not in resolve_approval_set(config):
        raise RuntimeError("the agent's settings do not make buy_data ask for approval")
    action: dict[str, Any] = {"name": "buy_data", "args": dict(ctx["args"])}
    mode = str(ctx.get("session_mode") or "auto").lower()
    if mode in ("auto", "act"):
        shown = _always_asks_human(action)
    else:
        shown = bool(_manual_action_indices([action], config))
    if not shown:
        raise RuntimeError(f"in the chat's {mode!r} mode the product would show no card")
    action["risk"] = _classify_interrupt_action_risk(action)
    return [action]


def _buy(ctx: dict[str, Any]) -> str:
    decisions = ctx.get("decisions") or []
    if not decisions or str(decisions[0].get("type", "")).lower() not in ("approve", "accept"):
        raise RuntimeError(f"the payment was not accepted: {decisions!r}")
    ctx["bought"] = asyncio.run(_call("buy_data", ctx["args"]))
    return json.dumps(ctx["bought"])


def _answer(ctx: dict[str, Any]) -> str:
    """The best two hours: every reading from start to end has 2 m of tide and 10 knots or less."""
    bought = ctx["bought"]
    hours = bought["content"]["hours"]
    good = [
        (rows[0], rows[2])
        for rows in zip(hours, hours[1:], hours[2:], strict=False)
        if all(r["tide_m"] >= 2.0 and r["wind_knots"] <= 10 for r in rows)
    ]
    if not good:
        raise RuntimeError(f"no two-hour slot in the report: {hours!r}")
    start, end = good[0]
    after = hours[hours.index(end) + 1]
    return (
        f"Yes. **The best two-hour slot is {start['time']} to {end['time']} on Saturday.** The "
        f"tide is at least 2 m and the wind stays at 10 knots or less. By {after['time']} it is "
        f"up to {after['wind_knots']} knots, so I wouldn't run later.\n\n"
        f"I paid **${bought['paid_usd']}** in test money for the report. Transaction:\n"
        f"{bought['transaction']}"
    )


def after_seed(home: Path, gateway: Any, dash: Any, **_: object) -> None:
    """Start the seller and connect the payment tool, as the example's steps do."""
    seller = subprocess.Popen(
        ["uv", "run", "--quiet", str(DEMO_DIR / "seller.py")],
        env={**os.environ, "SELLER_ADDRESS": WALLET["seller_addr"]},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    atexit.register(seller.terminate)
    import httpx

    deadline = time.time() + 60
    with httpx.Client(trust_env=False) as web:
        while True:
            try:
                web.get(f"{SELLER}/catalog").raise_for_status()
                break
            except httpx.HTTPError:
                if time.time() > deadline or seller.poll() is not None:
                    raise RuntimeError("the example's seller did not start") from None
                time.sleep(0.5)

    path = home / "agents" / AGENT / "agent.json5"
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["mcp_servers"] = [
        {
            "url": "x402-buyer",
            "transport": "stdio",
            "command": "uv",
            "args": COMMAND,
            "env": {**LIMITS, "X402_WALLET_KEY": "${vault:X402_WALLET_KEY}"},
        }
    ]
    path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    reload = asyncio.run_coroutine_threadsafe(gateway.reload_agent_mcp(AGENT), dash._loop_box[0])
    servers = reload.result(timeout=120).get("servers") or []
    if not any(s.get("ok") for s in servers):
        raise RuntimeError(f"the payment tool did not connect: {servers!r}")


TEAM = {
    "default_agent": AGENT,
    "vault": [
        {
            "name": "X402_WALLET_KEY",
            "value": WALLET["buyer"],
            "description": "Test wallet, no real money",
        }
    ],
    "agents": [
        {
            "name": AGENT,
            "display_name": "Saltmarsh planner",
            "emoji": "🛶",
            "description": "Plans kayak lessons and buys the data it needs, with approval.",
            "title": "Lesson planner",
            "manager": None,
            "security": SECURITY,
        }
    ],
    "files": {AGENT: {"AGENTS.md": "# saltmarsh\n\nPlans lessons for Saltmarsh Kayaks.\n"}},
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "check_price",
                        "args": {"url": f"{SELLER}/catalog"},
                        "result": _catalog,
                        "took": 0.2,
                    },
                    {
                        "text": "The free page only says there is one high tide around midday. "
                        "I need the hourly report to pick a slot.",
                        "wps": 16,
                    },
                    {"wait": 3.0},
                    {
                        "tool": "check_price",
                        "args": {"url": REPORT},
                        "result": _price,
                        "took": 0.2,
                    },
                    {"text": _offer_text, "wps": 16},
                    {
                        "tool": "buy_data",
                        "args": _buy_args,
                        "ask": _ask,
                        "result": _buy,
                        "took": 0.1,
                    },
                    {"text": _answer, "wps": 18},
                ]
            }
        ]
    },
}
