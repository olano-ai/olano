"""Larkspur Bouldering, a small climbing gym: the team in the Hindsight video.

The video is about Hindsight (hindsightai/hindsight, MIT, an open-source memory server for AI
agents; not part of Olano). Each memory bank has its own MCP endpoint, and Kestrel, the gym's
front-desk agent, has the bank ``larkspur-front-desk`` as a remote (HTTP) MCP server with three of
its 36 tools switched on: ``retain``, ``recall`` and ``reflect``.

What is real in the take:

- **Hindsight.** ``after_seed`` starts the image ``ghcr.io/vectorize-io/hindsight:1.3.1`` in
  Docker on this machine (the full image: embedded Postgres, local embedding and reranking models)
  and removes it, with its data volume, when the take ends. Hindsight extracts facts with a
  language model of its own, so it is given the OpenAI key from the environment, by name; it uses
  its default model for OpenAI.
- **The MCP server entry.** Written into Kestrel's ``agent.json5`` the way the MCP tab's JSON
  editor saves it, then connected with the product's own connect step (the MCP tab's Reload
  agent), which records the live summary the tab shows.
- **The earlier conversation.** Played through Kestrel's runner before the take starts, so its
  transcript is the one the runner writes. Its ``recall`` and ``retain`` are real calls to the
  bank's MCP endpoint, made with the official ``mcp`` Python SDK; the take starts only once
  Hindsight has finished processing what was retained.
- **The new conversation.** Its ``recall`` is a real call, and the reply lists the observations
  Hindsight returned, word for word. With no memory of the member, the turn stops.
- **Kestrel's own memory.** The memory-writing tools are switched off in ``agent.json5``, as the
  example in olano-ai/examples does, so the member's details are only in Hindsight.

Needs Docker with the Hindsight image (about 7 GB), ``OPENAI_API_KEY`` in the environment, and
network access to OpenAI for Hindsight's own model calls. Ports 8888 and 9999 must be free.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

AGENT = "kestrel"
BANK = "larkspur-front-desk"
URL = f"http://localhost:8888/mcp/{BANK}/"
API = "http://localhost:8888"
IMAGE = "ghcr.io/vectorize-io/hindsight:1.3.1"
CONTAINER = "olano-demo-hindsight"
KEEP = ["retain", "recall", "reflect"]
# The tools a 1.3.1 bank endpoint lists besides KEEP (36 in all), switched off in the entry.
OFF = [
    "sync_retain",
    "list_mental_models",
    "get_mental_model",
    "create_mental_model",
    "update_mental_model",
    "delete_mental_model",
    "refresh_mental_model",
    "clear_mental_model",
    "list_directives",
    "create_directive",
    "delete_directive",
    "list_memories",
    "get_memory",
    "update_memory",
    "invalidate_memory",
    "list_documents",
    "get_document",
    "delete_document",
    "list_operations",
    "get_operation",
    "cancel_operation",
    "list_tags",
    "get_bank",
    "update_bank",
    "delete_bank",
    "clear_memories",
    "get_page_tree",
    "search_pages",
    "get_page",
    "create_page_folder",
    "create_page",
    "update_page_node",
    "delete_page_node",
]
MEMORY_WRITERS = [
    "memory_save",
    "memory_append_daily",
    "memory_compact",
    "graph_add_entity",
    "graph_add_relationship",
    "notes_add",
    "user_profile_save",
]
MEMBER = "Jonah Ashby"
FIRST_THREAD = "5d0c8e1a-7b42-4f19-a6e3-91c2d4f7b830"
FIRST = (
    "Hi, it's Jonah Ashby. I just finished the intro course with Mara and I'm cleared to belay. "
    "I can only come after 6 pm on weekdays, and I'm in rental shoes, size 43, until mine arrive. "
    "Can you put me down for Thursday's evening session?"
)
RETAIN = {
    "content": (
        "Jonah Ashby finished the intro course with Mara and is cleared to belay. He can only "
        "climb after 6 pm on weekdays. He uses rental shoes, size 43, until his own arrive."
    ),
    "context": "Larkspur Bouldering member details",
    "tags": [f"member:{MEMBER}", "front-desk"],
}
RECALL = {"query": MEMBER, "max_tokens": 1500}

_NO_PROXY = {"NO_PROXY": "localhost,127.0.0.1", "no_proxy": "localhost,127.0.0.1"}


async def _call(tool: str, args: dict[str, Any]) -> str:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool(tool, args)
            return "\n".join(str(getattr(c, "text", "")) for c in res.content).strip()


def _mcp(tool: str, args: dict[str, Any]) -> str:
    """One real call to the bank's MCP endpoint (run off the dashboard's loop)."""
    os.environ.update(_NO_PROXY)
    try:
        return asyncio.run(_call(tool, args))
    except Exception as exc:  # shown as the tool's result, as a real failed call would be
        return f"Error: {type(exc).__name__}: {exc}"


def _get(path: str) -> Any:
    import httpx

    with httpx.Client(base_url=API, timeout=10.0, trust_env=False) as api:
        resp = api.get(path)
        resp.raise_for_status()
        return resp.json()


# ---- the earlier conversation ---------------------------------------------------------------


def _first_recall(ctx: dict[str, Any]) -> str:
    ctx["first_recall"] = _mcp("recall", RECALL)
    return ctx["first_recall"]


def _retain(ctx: dict[str, Any]) -> str:
    ctx["retained"] = _mcp("retain", RETAIN)
    return ctx["retained"]


def _first_reply(ctx: dict[str, Any]) -> str:
    if '"accepted"' not in ctx.get("retained", ""):
        raise RuntimeError(f"retain was not accepted: {ctx.get('retained')!r}")
    new = "not found" in ctx.get("first_recall", "")
    opening = "Welcome to Larkspur, Jonah, and well done on the course." if new else "Hi Jonah."
    return (
        f"{opening} I've noted that you're cleared to belay, that weekdays after 6 pm suit you, "
        "and that you're in rental shoes, size 43, for now.\n\n"
        "I can't see the session calendar, so I've passed Thursday evening to the desk to "
        "confirm with you."
    )


# ---- the new conversation -------------------------------------------------------------------


def _recall(ctx: dict[str, Any]) -> str:
    ctx["recall"] = _mcp("recall", RECALL)
    return ctx["recall"]


def _observations(ctx: dict[str, Any]) -> list[str]:
    try:
        results = json.loads(ctx.get("recall", "")).get("results") or []
    except Exception:
        results = []
    seen: list[str] = []
    for r in results:
        text = str(r.get("text", "")).strip()
        if r.get("fact_type") == "observation" and MEMBER.split()[0] in text and text not in seen:
            seen.append(text)
    return seen


def _reply(ctx: dict[str, Any]) -> str:
    facts = _observations(ctx)
    if not facts:
        raise RuntimeError(f"Hindsight recalled nothing about {MEMBER}: {ctx.get('recall')!r}")
    lines = "\n".join(f"- {f}" for f in facts[:5])
    return (
        "Hi Jonah. Here's what I have from your last visit:\n\n"
        f"{lines}\n\n"
        "So I'll ask the desk for Saturday's technique clinic for you and keep a pair of size 43 "
        "rental shoes out, in case yours haven't arrived."
        if any("43" in f for f in facts)
        else "Hi Jonah. Here's what I have from your last visit:\n\n"
        f"{lines}\n\n"
        "I'll ask the desk for Saturday's technique clinic for you."
    )


# ---- Hindsight, started for the take ---------------------------------------------------------


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def _stop(volume: str) -> None:
    _docker("rm", "-f", CONTAINER, check=False)
    _docker("volume", "rm", "-f", volume, check=False)


def _start_hindsight() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("Hindsight needs OPENAI_API_KEY for its own model calls.")
    volume = f"{CONTAINER}-data-{uuid.uuid4().hex[:8]}"
    _docker("rm", "-f", CONTAINER, check=False)
    proxy = os.environ.get("HTTPS_PROXY", "")
    env = {**os.environ, "HINDSIGHT_API_LLM_API_KEY": os.environ["OPENAI_API_KEY"]}
    cmd = [
        "docker", "run", "-d", "--name", CONTAINER, "--network", "host",
        "--shm-size=1g", "--stop-timeout", "75",
        "-e", "HINDSIGHT_API_LLM_API_KEY", "-e", "HF_HUB_OFFLINE=1",
        "-v", f"{volume}:/home/hindsight/.pg0",
    ]  # fmt: skip
    if proxy:  # the recording machine reaches OpenAI through its proxy
        ca = "/root/.ccr/ca-bundle.crt"
        cmd += ["-e", f"HTTPS_PROXY={proxy}", "-e", f"HTTP_PROXY={proxy}"]
        cmd += ["-e", "NO_PROXY=localhost,127.0.0.1,::1"]
        if Path(ca).exists():
            cmd += ["-v", f"{ca}:/etc/ccr-ca.crt:ro"]
            for var in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"):
                cmd += ["-e", f"{var}=/etc/ccr-ca.crt"]
    subprocess.run([*cmd, IMAGE], env=env, capture_output=True, text=True, check=True)
    atexit.register(_stop, volume)
    deadline = time.time() + 240
    while time.time() < deadline:
        try:
            if _get("/health").get("status") == "healthy":
                return
        except Exception:
            pass
        time.sleep(3)
    raise RuntimeError("Hindsight did not become healthy within 4 minutes.")


def _wait_processed() -> None:
    deadline = time.time() + 180
    while time.time() < deadline:
        ops = _get(f"/v1/default/banks/{BANK}/operations")
        ops = ops.get("operations", ops) if isinstance(ops, dict) else ops
        kinds = {(o.get("operation_type"), o.get("status")) for o in ops}
        if ("consolidation", "completed") in kinds and not any(
            s in ("pending", "processing") for _k, s in kinds
        ):
            return
        time.sleep(3)
    raise RuntimeError("Hindsight did not finish processing the retained memory in 3 minutes.")


def after_seed(home: Path, gateway: Any, dash: Any, **_: object) -> None:
    """Start Hindsight, connect Kestrel to its bank, and play the earlier conversation."""
    _start_hindsight()

    cfg_path = home / "agents" / AGENT / "agent.json5"
    entry = json.loads(cfg_path.read_text(encoding="utf-8"))
    entry["mcp_servers"] = [{"transport": "http", "url": URL, "disabled_tools": list(OFF)}]
    entry["disabled_tools"] = list(MEMORY_WRITERS)
    cfg_path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")

    loop = dash._loop_box[0]
    reload = asyncio.run_coroutine_threadsafe(gateway.reload_agent_mcp(AGENT), loop)
    servers = reload.result(timeout=120).get("servers") or []
    if not any(s.get("ok") for s in servers):
        raise RuntimeError(f"Kestrel did not connect to the Hindsight bank: {servers!r}")

    runner = gateway._runners[AGENT]
    asyncio.run_coroutine_threadsafe(runner.ainvoke(FIRST, thread_id=FIRST_THREAD), loop).result(
        timeout=180
    )
    _wait_processed()


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🧗",
            "description": "Answers members at the front desk and remembers them between visits.",
            "title": "Front Desk",
            "manager": None,
            "reports": ["moss"],
        },
        {
            "name": "moss",
            "emoji": "🪨",
            "description": "Plans the route resets and the setting schedule.",
            "title": "Route Setting",
            "manager": AGENT,
        },
    ],
    "files": {
        AGENT: {
            "AGENTS.md": (
                "# kestrel\n\nFront desk at Larkspur Bouldering, a small climbing gym (made up "
                "for an Olano demo).\n\nBefore answering a member, `recall` from Hindsight by "
                "their full name. After a conversation, `retain` what matters next visit, with "
                "the member's full name in it. Never retain payment details.\n"
            )
        },
        "moss": {"AGENTS.md": "# moss\n\nRoute setting at Larkspur Bouldering.\n"},
    },
    "turns": {
        AGENT: [
            {
                "match": "just finished the intro course",
                "steps": [
                    {"wait": 0.4},
                    {"tool": "recall", "args": RECALL, "result": _first_recall, "took": 0.2},
                    {"tool": "retain", "args": RETAIN, "result": _retain, "took": 0.2},
                    {"text": _first_reply, "wps": 30},
                ],
            },
            {
                "steps": [
                    {"wait": 0.5},
                    {"tool": "recall", "args": RECALL, "result": _recall, "took": 0.4},
                    {"text": _reply, "wps": 26},
                ],
            },
        ],
    },
}
