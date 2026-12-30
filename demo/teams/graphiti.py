"""Rowan Street Coffee, a coffee supplier for offices: the team in the graphiti video.

The video is about Graphiti (getzep/graphiti, Apache-2.0, by Zep; not made by Olano), a knowledge
graph that keeps dates on every fact. Rowan files a contract amendment, then, in a new chat, answers
which fee and payment deadline applied to two disputed invoices. The customer, the contract and its
amendments are the ones in the example ``mcp/graphiti`` (olano-ai/examples); all are made up.

What is real in the take:

- **The graph.** Every Graphiti step is a real call to a Graphiti MCP server on this machine. The
  contract and Amendment 1 are filed the same way before the take, and Amendment 2 during it.
- **The dates.** Graphiti's own model decides when each old term stopped. The reply is built only
  from the facts and dates that came back; the take stops if a term is missing.

Start Graphiti first (README of the example; it needs an OpenAI key and has no password, so keep it
on this machine). The group ``fennimore-studio`` in it is EMPTIED before every take.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

URL = os.environ.get("GRAPHITI_URL", "http://localhost:8000/mcp/")
GROUP = "fennimore-studio"
AGENT = "rowan"
RULES = (
    "Make one fact per sentence and keep both company names in it. Copy the words 'replacing the "
    "previous ...' with the old value into the fact. Such a sentence states the new value: set "
    "valid_at to its start date and leave invalid_at null."
)
F, R = "Fennimore Studio", "Rowan Street Coffee"


def _memory(name: str, body: str, source: str, date: str) -> dict[str, Any]:
    return {
        "name": name,
        "episode_body": body,
        "group_id": GROUP,
        "source": "text",
        "source_description": source,
        "reference_time": f"{date}T00:00:00Z",
        "custom_extraction_instructions": RULES,
    }


CONTRACT = _memory(
    "Fennimore Studio service agreement",
    f"From 1 March 2025, {F} pays {R} a monthly fee of $1,200 for two machines and beans. "
    f"From 1 March 2025, {F} pays {R} invoices within 30 days. "
    f"From 1 March 2025, {F} and {R} can each end the agreement with 60 days' written notice. "
    f"From 1 March 2025, {R} repairs a broken machine within 2 working days for {F}.",
    "Service Agreement signed 18 February 2025",
    "2025-03-01",
)
AMENDMENT_1 = _memory(
    "Amendment 1 to Service Agreement: Fennimore Studio",
    f"From 1 October 2025, {F} pays {R} a monthly fee of $1,650 for three machines and beans, "
    "replacing the previous monthly fee of $1,200 for two machines and beans. "
    f"From 1 October 2025, {F} pays {R} invoices within 45 days, replacing the previous invoice "
    "payment term of 30 days.",
    "Amendment 1, signed 12 September 2025 and effective 1 October 2025",
    "2025-10-01",
)
AMENDMENT_2 = _memory(
    "Amendment 2 to Service Agreement: Fennimore Studio",
    f"From 1 July 2026, {F} pays {R} a monthly fee of $1,540 in return for a 12-month commitment, "
    "replacing the previous monthly fee of $1,650 for three machines and beans.",
    "Amendment 2, signed 5 June 2026 and effective 1 July 2026",
    "2026-07-01",
)


def _call(tool: str, args: dict[str, Any]) -> str:
    """One real call to the Graphiti MCP server; the text it returned."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async def go() -> str:
        async with streamablehttp_client(URL) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                res = await session.call_tool(tool, args)
                text = "\n".join(str(getattr(c, "text", "")) for c in res.content).strip()
                if res.isError:
                    raise RuntimeError(f"{tool}: {text}")
                return text

    return asyncio.run(asyncio.wait_for(go(), 60))


def _facts(text: str) -> list[dict[str, str]]:
    return [
        {"fact": f["fact"], "from": (f["valid_at"] or "")[:10], "to": (f["invalid_at"] or "")[:10]}
        for f in json.loads(text).get("facts", [])
    ]


def _search(query: str) -> dict[str, Any]:
    return {"query": query, "group_ids": GROUP, "max_facts": 10}


def _at(facts: list[dict[str, str]], word: str, day: str) -> dict[str, str]:
    """The one fact about ``word`` that applied on ``day``."""
    hits = [
        f
        for f in facts
        if word in f["fact"] and f["from"] and f["from"] <= day and (not f["to"] or day < f["to"])
    ]
    if len(hits) != 1:
        raise RuntimeError(f"expected one fact about {word!r} on {day}, got {hits} of {facts}")
    return hits[0]


def _value(fact: dict[str, str], *values: str) -> str:
    text = fact["fact"].split("replacing")[0]
    hit = [v for v in values if v in text]
    if len(hit) != 1:
        raise RuntimeError(f"cannot read a value from {fact}")
    return hit[0]


FEES = ("$1,200", "$1,650", "$1,540")
DAYS = ("30 days", "45 days")
WHEN = {
    "2025-03-01": "1 March 2025",
    "2025-10-01": "1 October 2025",
    "2026-07-01": "1 July 2026",
}


def _tool(tool: str, args: dict[str, Any], key: str) -> dict[str, Any]:
    def run(ctx: dict[str, Any]) -> str:
        ctx[key] = _call(tool, args)
        return ctx[key]

    return {"tool": tool, "args": args, "result": run, "took": 0.4}


def _wait(word: str, day: str, value: str, choices: tuple[str, ...], query: str) -> None:
    """Graphiti files in the background: wait until the new value applies on ``day``."""
    last: Exception | None = None
    for _ in range(40):
        try:
            if (
                _value(
                    _at(_facts(_call("search_memory_facts", _search(query))), word, day), *choices
                )
                == value
            ):
                return
        except (RuntimeError, ValueError) as exc:
            last = exc
        time.sleep(1.5)
    raise RuntimeError(f"Graphiti did not settle on {value}: {last}")


def _filed(ctx: dict[str, Any]) -> str:
    old = _value(_at(_facts(ctx["before"]), "monthly fee", "2026-06-30"), *FEES)
    if old != "$1,650":
        raise RuntimeError(f"unexpected fee before the amendment: {old}")
    return (
        f"Filed for **{F}**. From **1 July 2026** the monthly fee is **$1,540**. "
        f"It replaces the earlier {old}."
    )


def _answer(ctx: dict[str, Any]) -> str:
    fees, pay = _facts(ctx["fees"]), _facts(ctx["pay"])
    rows = []
    for month, day in (("August 2025", "2025-08-15"), ("January 2026", "2026-01-15")):
        fee, due = _at(fees, "monthly fee", day), _at(pay, "invoices", day)
        rows.append(
            f"| {month} | **{_value(fee, *FEES)}** | **{_value(due, *DAYS)}** | "
            f"{WHEN[fee['from']]} to {WHEN[fee['to']]} |"
        )
    today = time.strftime("%Y-%m-%d")
    fee, due = _at(fees, "monthly fee", today), _at(pay, "invoices", today)
    rows.append(
        f"| Today | **{_value(fee, *FEES)}** | **{_value(due, *DAYS)}** | "
        f"since {WHEN[fee['from']]} |"
    )
    return (
        "The two invoices fall under different terms:\n\n"
        "| Invoice | Monthly fee | Pay within | This fee applied |\n|---|---|---|---|\n"
        + "\n".join(rows)
        + "\n\nEach date comes from the contract and amendments on file."
    )


def _settled(ctx: dict[str, Any]) -> str:
    _wait("monthly fee", "2026-12-01", "$1,540", FEES, "Fennimore Studio monthly fee")
    ctx["fees"] = _call("search_memory_facts", _search("Fennimore Studio monthly fee"))
    return ctx["fees"]


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "☕",
            "description": "Keeps the terms agreed with every customer.",
            "title": "Accounts",
            "manager": None,
        }
    ],
    "files": {AGENT: {"AGENTS.md": "# rowan\n\nAccount agent at Rowan Street Coffee.\n"}},
    "turns": {
        AGENT: [
            {
                "match": "disputing",
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "search_memory_facts",
                        "args": _search("Fennimore Studio monthly fee"),
                        "result": _settled,
                        "took": 0.4,
                    },
                    _tool(
                        "search_memory_facts",
                        _search("Fennimore Studio pays invoices within days"),
                        "pay",
                    ),
                    {"text": _answer, "wps": 20},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    _tool("search_memory_facts", _search("Fennimore Studio monthly fee"), "before"),
                    _tool("add_memory", AMENDMENT_2, "saved"),
                    {"text": _filed, "wps": 14},
                ],
            },
        ]
    },
}


def after_seed(**_: Any) -> None:
    """The contract and Amendment 1, filed through Graphiti before the take."""
    _call("clear_graph", {"group_ids": GROUP})
    pays = "Fennimore Studio pays invoices within days"
    fee = "Fennimore Studio monthly fee"
    _call("add_memory", CONTRACT)
    _wait("monthly fee", "2025-08-15", "$1,200", FEES, fee)
    _wait("invoices", "2025-08-15", "30 days", DAYS, pays)
    _call("add_memory", AMENDMENT_1)
    _wait("monthly fee", "2026-01-15", "$1,650", FEES, fee)
    _wait("invoices", "2026-01-15", "45 days", DAYS, pays)
    _wait("monthly fee", "2025-08-15", "$1,200", FEES, fee)
    _wait("invoices", "2025-08-15", "30 days", DAYS, pays)
