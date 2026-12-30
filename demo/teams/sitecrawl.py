"""Pellworm IT, a small help desk: the team in the sitecrawl video.

The video is about ``kb_add_site``: an agent reads a website, page by page, into its knowledge base and
then answers from it, naming the page. The site is Olano's own public documentation.

What is real in the take: ``kb_add_site`` crawls docs.olano.ai during the recording and ``kb_search``
searches what it indexed. The answer quotes the page; the take stops if the sentence is not there.

Needs a runtime with ``kb_add_site`` (olano-ai/olano pull request 150) and access to docs.olano.ai.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from teams.memory import _kb

AGENT = "sable"
SITE = "https://docs.olano.ai/latest/dashboard/"
KB_TOOLS = ["kb_add_site", "kb_search", "kb_list", "kb_remove"]
QUESTION = {"query": "How do I pin an agent to the top of the list?", "k": 4}


def _root() -> Path:
    return Path(os.environ["LIONCLAW_HOME"]) / "agents" / AGENT / "workspace"


def _crawl(ctx: dict[str, Any]) -> str:
    from olano.tools import knowledge_tools as kt

    ctx["site"] = str(kt.kb_add_site.invoke({"url": SITE, "max_pages": 8}))
    if len(re.findall(r"^\s+- https://", ctx["site"], re.M)) != 8:
        raise RuntimeError(ctx["site"])
    return ctx["site"]


def _added(ctx: dict[str, Any]) -> str:
    pages = re.findall(r"^\s+- (https://\S+)", ctx["site"], re.M)
    listed = "\n".join(f"- {p}" for p in pages)
    return f"Done. I read {len(pages)} pages, and I can answer from them now:\n\n{listed}"


def _search(ctx: dict[str, Any]) -> str:
    from olano.tools import knowledge_tools as kt

    ctx["hits"] = str(kt.kb_search.invoke(QUESTION))
    return ctx["hits"]


def _answer(ctx: dict[str, Any]) -> str:
    for hit in re.split(r"\n(?=\[\d+\])", ctx["hits"]):
        text = " ".join(hit.split())
        source = re.search(r"source: (https://\S+)", text)
        found = re.search(
            r"(Agents can be dragged [^,]*, and dragged across [^;.]*unpin them)", text
        )
        if found and source:
            return (
                "Yes. Drag the agent above the divider, into **Pinned**. The docs say:\n\n"
                f"> {found.group(1)}.\n\nFrom {source.group(1)}"
            )
    raise RuntimeError(ctx["hits"])


def after_seed(
    home: Path | None = None, runtime_url: str = "", gateway: Any = None, **_: object
) -> None:
    import json

    from olano.memory.rag_memory import RAGMemory
    from olano.tools import knowledge_tools as kt

    cfg_path = _root().parent / "agent.json5"
    entry = json.loads(cfg_path.read_text(encoding="utf-8"))
    entry["tools"] = KB_TOOLS
    cfg_path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    if gateway is not None:
        gateway._runners[AGENT].config.tools = list(KB_TOOLS)
    # An empty index: the take fills it. Loading the embedding model happens off camera.
    rag = RAGMemory(persist_dir=_root() / "rag", collection_name="knowledgebase")
    kt.set_rag(rag)
    rag.ingest_text("warm up", source_id="warm-up", collection="scratch")


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🛟",
            "description": "Answers how-to questions for the office.",
            "title": "Help desk",
            "manager": None,
        }
    ],
    "files": {AGENT: {"AGENTS.md": "# sable\n\nHelp desk at Pellworm IT.\n"}},
    "turns": {
        AGENT: [
            {"match": "kb_", "steps": [{"text": _kb, "wps": 4000}]},
            {
                "match": "pin an agent",
                "steps": [
                    {"wait": 0.6},
                    {"tool": "kb_search", "args": QUESTION, "result": _search, "took": 0.6},
                    {"text": _answer, "wps": 14},
                ],
            },
            {
                "steps": [
                    {"wait": 0.5},
                    {
                        "tool": "kb_add_site",
                        "args": {"url": SITE, "max_pages": 8},
                        "result": _crawl,
                        "took": 0.5,
                    },
                    {"text": _added, "wps": 26},
                ]
            },
        ]
    },
}
