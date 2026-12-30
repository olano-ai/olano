"""Olano's own agent evals, run by a made-up maintainer agent: the team in the evals video.

The video is about ``evals/``, the checks that ask whether an Olano agent still answers well after a
prompt or a tool description changes. They are run by promptfoo (MIT, made by promptfoo, now part of
OpenAI, not made by Olano). They are a developer's tool: nothing in them ships in the product.

What is real in the take: ``evals/run.py`` runs twice in a checkout of olano-ai/olano, against a real
model. Before the first run the description of ``rag_search`` is the short one the repository used to
have; the agent puts the longer one back and runs again. Names, results and reasons are read from the
results files. It costs a few cents and stops if the first run passes or the second fails.

Needs: ``EVALS_REPO``, a throwaway checkout with ``evals/`` in it, a ``.venv`` and promptfoo installed
(``npm ci --ignore-scripts --prefix evals``), and ``OPENAI_API_KEY``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

AGENT = "assay"
COMMAND = "uv run python evals/run.py agent --filter-pattern documents"
SOURCE = "olano/memory/rag_memory.py"
SHORT = "Search vector memory (all collections) for semantically similar content."
LONG = """Search the documents in your knowledge base, by meaning rather than exact words.

        Covers every file added to the knowledge base (policies, manuals, price lists)
        plus your indexed notes and memory. Search here first when a question could be
        settled by a document you were given, before answering from general knowledge,
        saying you do not know, or searching the web.
        """
KEEP = ("PATH", "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE")
KEEP += ("REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "OPENAI_API_KEY")


def _repo() -> Path:
    return Path(os.environ["EVALS_REPO"])


def _describe(old: str, new: str) -> None:
    path = _repo() / SOURCE
    text = path.read_text(encoding="utf-8")
    if f'"""{old}"""' in text:
        path.write_text(text.replace(f'"""{old}"""', f'"""{new}"""'), encoding="utf-8")
    elif f'"""{new}"""' not in text:
        raise RuntimeError("the description of rag_search is neither of the two")


def _evals(key: str) -> Any:
    def run(ctx: dict[str, Any]) -> str:
        repo = _repo()
        # Only what the run needs: no other credential of this machine reaches promptfoo.
        env = {name: os.environ[name] for name in KEEP if name in os.environ}
        env |= {"HOME": str(repo / "evals" / "results"), "PYTHONPATH": str(repo)}
        (repo / "evals" / "results").mkdir(exist_ok=True)
        done = subprocess.run(
            [
                str(repo / ".venv/bin/python"),
                "evals/run.py",
                "agent",
                "--filter-pattern",
                "documents",
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=240,
            check=False,
        )
        report = done.stdout[done.stdout.find("### Evals") :]
        rows = re.findall(r"^\| (documents: .+?) \| (pass|flaky|fail) \|$", report, re.M)
        if len(rows) != 3:
            raise RuntimeError((done.stdout + done.stderr)[-3000:])
        ctx[key] = rows
        return report[:2500]

    return run


def _table(rows: list[tuple[str, str]]) -> str:
    lines = [
        f"| {name.removeprefix('documents: ')} | {'**failed**' if v == 'fail' else 'passed'} |"
        for name, v in rows
    ]
    return "| Case | Result |\n|---|---|\n" + "\n".join(lines)


def _failed(ctx: dict[str, Any]) -> str:
    bad = [name for name, verdict in ctx["before"] if verdict == "fail"]
    if not bad:
        raise RuntimeError("every case passed with the short description")
    results = json.loads((_repo() / "evals/results/agent-retry.json").read_text(encoding="utf-8"))
    tools = [
        t["name"]
        for r in results["results"]["results"]
        for t in r["response"]["metadata"]["tool_calls"]
    ]
    if "rag_search" in tools:
        raise RuntimeError(f"rag_search was called: {tools}")
    return (
        f"Yes, it broke something:\n\n{_table(ctx['before'])}\n\n"
        "In the failed runs the agent never called `rag_search`. The short text doesn't say it searches "
        "your documents. I'll put the longer one back and run the checks again."
    )


def _restore(ctx: dict[str, Any]) -> str:
    _describe(SHORT, LONG)
    return f"Updated file {SOURCE}"


def _passed(ctx: dict[str, Any]) -> str:
    if any(verdict == "fail" for _, verdict in ctx["after"]):
        raise RuntimeError(f"still failing: {ctx['after']}")
    return f"Fixed. The same checks, with the longer description:\n\n{_table(ctx['after'])}"


def after_seed(*_: object, **__: object) -> None:
    _describe(LONG, SHORT)


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🧪",
            "description": "Runs the checks before a release.",
            "title": "Release checks",
            "manager": None,
        }
    ],
    "files": {AGENT: {"AGENTS.md": "# assay\n\nRuns the checks before a release.\n"}},
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.5},
                    {
                        "tool": "execute",
                        "args": {"command": COMMAND},
                        "result": _evals("before"),
                        "took": 0.5,
                    },
                    {"text": _failed, "wps": 14},
                    {"wait": 5.0},
                    {
                        "tool": "edit_file",
                        "args": {
                            "file_path": SOURCE,
                            "old_string": SHORT,
                            "new_string": LONG.split("\n")[0],
                        },
                        "result": _restore,
                        "took": 0.4,
                    },
                    {
                        "tool": "execute",
                        "args": {"command": COMMAND},
                        "result": _evals("after"),
                        "took": 0.5,
                    },
                    {"text": _passed, "wps": 14},
                ]
            }
        ]
    },
}
