"""Tansy Lane Candles, a small candle maker's web shop: the team in the astgrep video.

The video is about ast-grep (ast-grep/ast-grep, MIT, an open source tool that searches and rewrites
parsed code; not made by Olano) as an agent's shell command: the checkout sometimes hangs, a text
search lists every mention of a call, and ast-grep finds the two calls that have no timeout, shows
the fix and, after a yes, applies it.

What is real in the take:

- **The code.** ``assets/astgrep/shop`` is a small made-up shop with two payment or courier calls
  that have no timeout, two that do, and the same words in a comment and in a help text. The take
  copies it into Wick's workspace.
- **The commands.** Every ``execute`` step runs through the product's own shell path in Wick's
  workspace: ``grep``, ``ast-grep`` 0.51.4 and ``ruff``. The rule Wick writes is
  ``assets/astgrep/no-timeout.yml``.
- **The replies.** Built from what the commands printed: the number of lines and matches, the
  preview's removed and added lines, and the second scan. The take stops if they do not fit.
- **No approval card.** Wick runs on the default Trusted profile, where shell commands do not ask.
  Wick waits because the owner asked for a look first; the preview is a habit the
  ``codebase-inspection`` skill teaches, not something Olano enforces.

Needs ``ast-grep`` and ``ruff`` on the PATH (``uv tool install ast-grep-cli==0.51.4 ruff``).
"""

from __future__ import annotations

import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "astgrep"
AGENT = "wick"
RULE = (ASSETS / "no-timeout.yml").read_text(encoding="utf-8")
GREP = "grep -rn 'requests.post' shop"
SCAN = "ast-grep scan -r no-timeout.yml shop"
APPLY = "ast-grep scan -r no-timeout.yml -U shop && ruff format shop"
RESCAN = "ast-grep scan --report-style short -r no-timeout.yml shop && echo 'scan finished'"


def _shell(key: str):
    """Run the command through the product's own shell path, in the agent's workspace."""

    def run(ctx: dict[str, Any]) -> str:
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
        if msg.status != "success":
            raise RuntimeError(f"{ctx['args']['command']} failed: {msg.content}")
        ctx[key] = str(msg.content)
        return ctx[key]

    return run


def _need(ok: bool, what: str, out: str) -> None:
    if not ok:
        raise RuntimeError(f"unexpected result, {what}:\n{out}")


def _grep_text(ctx: dict[str, Any]) -> str:
    out = ctx["grep"]
    lines = re.findall(r"^shop/\S+?:\d+:.*$", out, re.MULTILINE)
    _need(any("# requests.post" in x for x in lines), "no comment line", out)
    _need(any("HELP" in x for x in lines), "no help text line", out)
    return (
        f"Text search gives {len(lines)} lines, and two of them are only a comment and a help "
        "text. It can't show which calls have no timeout, so I'll search the code's structure."
    )


def _preview(ctx: dict[str, Any]) -> str:
    out = ctx["scan"]
    blocks: list[tuple[str, list[str]]] = []
    name = ""
    for line in out.splitlines():
        if re.fullmatch(r"shop/\S+\.py", line.strip()):
            name = line.strip()
        elif "no-timeout]" in line:
            blocks.append((name, []))
        elif blocks and (m := re.search(r"│\s?([-+])(.*)$", line)):
            blocks[-1][1].append(f"{m.group(1)} {m.group(2).strip()}")
    _need(len(blocks) == 2 and all(b[1] for b in blocks), "expected two previews", out)
    diffs = "\n".join(f"**{f}**\n```diff\n" + "\n".join(d) + "\n```" for f, d in blocks)
    return (
        f"**{len(blocks)} calls have no timeout.** This is the fix for each:\n\n{diffs}\n\n"
        "No file has changed yet. Shall I apply it?"
    )


def _applied(ctx: dict[str, Any]) -> str:
    done = re.search(r"Applied (\d+) changes", ctx["apply"])
    _need(done is not None, "nothing applied", ctx["apply"])
    _need("no-timeout" not in ctx["rescan"], "the second scan found more", ctx["rescan"])
    assert done is not None
    return (
        f"Done. **{done.group(1)} calls fixed**, in `shop/payments.py` and `shop/shipping.py`, and "
        "the code is formatted. A second scan finds no call without a timeout."
    )


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🕯️",
            "description": "Looks after the web shop's code.",
            "title": "Web shop",
            "manager": None,
        }
    ],
    "files": {
        AGENT: {
            "AGENTS.md": "# wick\n\nLooks after the web shop at Tansy Lane Candles.\n",
            **{
                f"shop/{p.name}": p.read_text(encoding="utf-8")
                for p in sorted((ASSETS / "shop").glob("*.py"))
            },
        }
    },
    "turns": {
        AGENT: [
            {
                "match": "apply it",
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "execute",
                        "args": {"command": APPLY},
                        "result": _shell("apply"),
                        "took": 0.4,
                    },
                    {
                        "tool": "execute",
                        "args": {"command": RESCAN},
                        "result": _shell("rescan"),
                        "took": 0.4,
                    },
                    {"text": _applied, "wps": 18},
                ],
            },
            {
                "steps": [
                    {"wait": 0.4},
                    {
                        "tool": "execute",
                        "args": {"command": GREP},
                        "result": _shell("grep"),
                        "took": 0.4,
                    },
                    {"text": _grep_text, "wps": 14},
                    {"wait": 5.0},
                    {
                        "tool": "write_file",
                        "args": {"file_path": "no-timeout.yml", "content": RULE},
                        "write": {"no-timeout.yml": RULE},
                        "result": "Updated file no-timeout.yml",
                        "took": 0.6,
                    },
                    {
                        "tool": "execute",
                        "args": {"command": SCAN},
                        "result": _shell("scan"),
                        "took": 0.6,
                    },
                    {"text": _preview, "wps": 20},
                ],
            },
        ]
    },
}


def after_seed(**_: Any) -> None:
    for tool in ("ast-grep", "ruff"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"{tool} is not on the PATH")
