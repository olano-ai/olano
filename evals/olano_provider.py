"""promptfoo provider: one eval case is one turn of a real Olano agent.

promptfoo calls ``call_api`` (Python provider contract). Each call scaffolds a
fresh agent workspace in a throwaway home, builds the agent with the runtime's
own ``build_agent_async`` and drives it with ``AgentRunner.astream_events``, so
the prompt assembly, the tools, the security middleware and the RAG index under
test are the ones a deployment runs. Nothing is mocked except, under
``fake:...``, the model.

What comes back:

* ``output``: the reply text a person would read.
* ``metadata.tool_calls``: ``[{"name", "args", "result"}]`` in call order.
* ``metadata.files``: the text files the turn created or changed.
* ``tokenUsage`` / ``cost``: from the runtime's own usage frame.

Case variables (promptfoo ``vars``), all optional but the prompt:

* ``files``: ``{relative path: text}`` written into the workspace first.
* ``knowledgebase``: true gives the agent the documents in
  ``evals/knowledgebase/``, with ``memory.rag`` on and the index built before
  the turn starts.

``search_knowledge`` is a second provider in the same file: the retrieval step
on its own, with no model and no key.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "openai:gpt-6-luna"
PERSONA = (
    "You are the assistant for customers and staff of Tidewater, a company that "
    "sells pumps and a maintenance subscription."
)
KNOWLEDGEBASE = Path(__file__).resolve().parent / "knowledgebase"

# Set before olano is imported: the home is resolved from the environment, and a
# developer's own ~/.olano must be neither read nor written by an eval.
_HOME = Path(tempfile.mkdtemp(prefix="olano-evals-"))
atexit.register(shutil.rmtree, _HOME, ignore_errors=True)
os.environ.pop("OLANO_HOME", None)
os.environ.update(
    {
        "LIONCLAW_HOME": str(_HOME),
        "LIONCLAW_CHECKPOINT_BACKEND": "sqlite",
        # Index the documents before the turn, not in a background thread.
        "LIONCLAW_SYNC_RAG_INGEST": "1",
        "LIONCLAW_SYNC_CARTOGRAPHY": "1",
    }
)


def _seed(workspace: Path, files: dict[str, str]) -> None:
    root = workspace.resolve()
    for rel, text in files.items():
        target = (root / rel).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"case file {rel!r} is outside the workspace")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _snapshot(workspace: Path) -> dict[str, str]:
    """Readable files by relative path, without the runtime's own state."""
    out: dict[str, str] = {}
    for path in sorted(workspace.rglob("*")):
        rel = path.relative_to(workspace)
        if not path.is_file() or rel.parts[0] == "rag" or any(p[0] == "." for p in rel.parts):
            continue
        try:
            out[rel.as_posix()] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return out


def _args(raw: Any) -> Any:
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return raw


async def run_case(message: str, case: dict[str, Any], model: str) -> dict[str, Any]:
    from olano.archetypes.installer import scaffold_agent_workspace
    from olano.config.agent_config import AgentConfig, MemoryConfig
    from olano.config.backend_config import FilesystemBackendConfig
    from olano.config.workspace import _FIRST_RUN_MARKER
    from olano.core.builder import build_agent_async, stop_rag_watchers
    from olano.core.checkpoints import aclose_agent_checkpointer
    from olano.core.runner import AgentRunner

    name = f"eval-{uuid.uuid4().hex[:8]}"
    workspace = _HOME / "agents" / name / "workspace"
    persona = {"description": "The Tidewater assistant.", "system_prompt": PERSONA}
    scaffold_agent_workspace(name, persona, workspace)
    # A scaffold opens with "get to know the person" instructions; an agent past
    # its first conversation is what the cases are about.
    identity = workspace / "IDENTITY.md"
    identity.write_text(identity.read_text(encoding="utf-8").replace(_FIRST_RUN_MARKER, ""))
    with_documents = bool(case.get("knowledgebase"))
    if with_documents:
        shutil.copytree(KNOWLEDGEBASE, workspace / "knowledgebase", dirs_exist_ok=True)
        # The bundled user guide takes over a minute to embed on a CPU and has
        # nothing to do with the documents these cases ask about.
        (workspace / "system" / "knowledge" / "USER_GUIDE.md").unlink(missing_ok=True)
    _seed(workspace, case.get("files") or {})

    config = AgentConfig(
        name=name,
        model=model,
        system_prompt=PERSONA,
        workspace=str(workspace),
        backend=FilesystemBackendConfig(root_dir=str(workspace)),
        memory=MemoryConfig(rag=with_documents, self_learning=False),
        builtin_subagents=[],
    )
    text: list[str] = []
    calls: dict[str, dict[str, Any]] = {}
    usage: dict[str, Any] = {}
    try:
        runner = AgentRunner(await build_agent_async(config), config)
        before = _snapshot(workspace)  # after the build, which writes files of its own
        async for kind, data in runner.astream_events(message, thread_id=uuid.uuid4().hex):
            if kind == "text":
                text.append(data)
            elif kind == "tool_call":
                calls[data["id"]] = {"name": data["name"], "args": _args(data["args"])}
            elif kind == "tool_result":
                call = calls.setdefault(data["id"], {"name": data["name"], "args": {}})
                call["result"] = str(data["content"])
            elif kind == "usage":
                usage = data
    finally:
        stop_rag_watchers()  # or they report the throwaway home's removal as errors
        await aclose_agent_checkpointer(name)

    after = _snapshot(workspace)
    prompt_tokens = int(usage.get("input_tokens", 0) or 0)
    completion_tokens = int(usage.get("output_tokens", 0) or 0)
    return {
        "output": "".join(text),
        "tokenUsage": {
            "prompt": prompt_tokens,
            "completion": completion_tokens,
            "total": prompt_tokens + completion_tokens,
        },
        "cost": float(usage.get("usd", 0.0) or 0.0),
        "metadata": {
            "model": model,
            "tool_calls": list(calls.values()),
            "files": {rel: body for rel, body in after.items() if before.get(rel) != body},
        },
    }


# One loop for the worker's life: the model's HTTP client is shared between
# cases and stays bound to the loop that first used it.
_LOOP = asyncio.new_event_loop()


def call_api(prompt: str, options: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    model = os.environ.get("OLANO_EVAL_MODEL") or DEFAULT_MODEL
    try:
        return _LOOP.run_until_complete(run_case(prompt, context.get("vars") or {}, model))
    except Exception as exc:  # reported on the case; the other cases still run
        return {"error": f"{type(exc).__name__}: {exc}"}


_rag: Any = None


def search_knowledge(
    prompt: str, options: dict[str, Any], context: dict[str, Any]
) -> dict[str, Any]:
    """Search the documents the way an agent's index does; no model involved."""
    global _rag
    try:
        if _rag is None:
            from olano.memory.rag_memory import RAGMemory

            rag = RAGMemory(persist_dir=_HOME / "retrieval")
            rag.sync_directory(directory=KNOWLEDGEBASE, collection="knowledgebase")
            _rag = rag
        hits = _rag.search(prompt, k=3, collection="knowledgebase")
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {
        "output": hits[0]["content"] if hits else "",
        "metadata": {
            "sources": [Path(hit["source"]).name for hit in hits],
            "scores": [hit["score"] for hit in hits],
        },
    }
