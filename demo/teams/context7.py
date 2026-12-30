"""Fernwick Tools, a two-person software studio: the team in the Context7 video.

Context7 (upstash/context7, MIT, by Upstash; not made by Olano) is a hosted MCP server that returns
current library documentation. It is added from the MCP directory during the take, with no account,
and connects for real. The task is the one in the example ``mcp/context7`` (olano-ai/examples): a
small server on ``mcp`` 2.3.0, a release line that renamed the library's main class.

What is real in the take:

- **The lookups.** ``resolve-library-id`` and ``query-docs`` are real calls to Context7's server,
  made with the official ``mcp`` Python SDK. The take stops if the documentation that comes back
  does not name the class the script uses.
- **The script.** ``assets/context7/server.py`` and ``check.py`` are written to the workspace, then
  started and called through the product's own shell path, on ``mcp`` 2.3.0 from PyPI.
- **The reply** quotes the line the check printed.

Needs ``uv`` on the PATH and port 8977 free.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

URL = "https://mcp.context7.com/mcp"
AGENT = "fernwick"
ASSETS = Path(__file__).resolve().parent.parent / "assets" / "context7"
SERVER = (ASSETS / "server.py").read_text(encoding="utf-8")
CHECK = (ASSETS / "check.py").read_text(encoding="utf-8")
LIBRARY = "/modelcontextprotocol/python-sdk"
RESOLVE = {"libraryName": "mcp python sdk", "query": "Official MCP Python SDK"}
DOCS = {
    "libraryId": f"{LIBRARY}/v2.3.0",
    "query": "MCPServer with one tool, served over streamable HTTP",
}
UV = "uv run -q --no-project --with mcp==2.3.0"
RUN = f"{UV} server.py & sleep 4; {UV} check.py; kill $!"


def _lookup(tool: str, args: dict[str, Any], key: str, must_have: str):
    """One real call to Context7's MCP server; the text it returned."""

    def run(ctx: dict[str, Any]) -> str:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async def go() -> str:
            async with streamablehttp_client(URL) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    res = await session.call_tool(tool, args)
                    return "\n".join(str(getattr(c, "text", "")) for c in res.content).strip()

        ctx[key] = asyncio.run(asyncio.wait_for(go(), 60))
        if must_have not in ctx[key]:
            raise RuntimeError(f"{tool} did not return {must_have!r}:\n{ctx[key][:2000]}")
        return ctx[key]

    return run


def _shell(ctx: dict[str, Any]) -> str:
    """Run the command through the product's own shell path, in the agent's workspace."""
    from olano.config.loader import load_agent_config
    from olano.security.deepagents_middleware import _run_shell_command
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    workspace = Path(os.environ["LIONCLAW_HOME"]) / "agents" / AGENT / "workspace"
    with (
        agent_runtime_context(AGENT, {}),
        push_request_context(metadata={"workspace_root": str(workspace)}),
    ):
        msg = _run_shell_command(
            tool_name="execute",
            args=ctx["args"],
            config=load_agent_config(AGENT),
            workspace_root=workspace,
            mounts=[],
            tool_call_id="call_" + uuid.uuid4().hex[:10],
            backend=None,
        )
    ctx["run"] = str(msg.content)
    if "12 in = " not in ctx["run"]:
        raise RuntimeError(f"the check did not answer: {ctx['run']}")
    return ctx["run"]


def _reply(ctx: dict[str, Any]) -> str:
    line = re.search(r"12 in = \S+ cm", ctx["run"])
    assert line is not None
    code = SERVER.split("\n\n\n")[0].strip()
    return (
        "`server.py` is ready, and it runs on `mcp` 2.3.0. In this version the main class is "
        f"`MCPServer`:\n\n```python\n{code}\n```\n\n"
        f"I started it and called the tool once: **{line.group(0)}**.\n\n"
        f"Documentation used: `{LIBRARY}`, version 2.3.0, from Context7."
    )


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🌿",
            "description": "Writes small, complete Python scripts for the studio.",
            "title": "Developer",
            "manager": None,
        }
    ],
    "files": {AGENT: {"AGENTS.md": "# fernwick\n\nDeveloper assistant at Fernwick Tools.\n"}},
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "resolve-library-id",
                        "args": RESOLVE,
                        "result": _lookup("resolve-library-id", RESOLVE, "library", LIBRARY),
                        "took": 0.6,
                    },
                    {
                        "tool": "query-docs",
                        "args": DOCS,
                        "result": _lookup("query-docs", DOCS, "docs", "MCPServer"),
                        "took": 0.6,
                    },
                    {"wait": 2.0},
                    {
                        "tool": "write_file",
                        "args": {"file_path": "server.py", "content": SERVER},
                        "write": {"server.py": SERVER, "check.py": CHECK},
                        "result": "Updated file server.py",
                        "took": 0.6,
                    },
                    {"tool": "execute", "args": {"command": RUN}, "result": _shell, "took": 0.4},
                    {"text": _reply, "wps": 18},
                ]
            }
        ]
    },
}


def after_seed(**_: Any) -> None:
    if shutil.which("uv") is None:
        raise RuntimeError("uv is not on the PATH")
