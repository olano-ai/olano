"""The transcript records the tool calls a turn made, and nothing else.

Streaming leaves nameless entries behind in the runner's pending table: a
continuation chunk (no id, no name) parsed on its own lands under a ``None``
or index key, and some providers end every turn with an empty ``{}`` chunk.
The turn-end flush used to persist every pending entry, so each turn's JSONL
ended with ``{"role": "tool_call", "name": "tool", "content": ": {}"}`` (seen on
every turn of a real ``openai:gpt-6-luna`` session). These pin that nameless
leftovers are dropped while real calls, finished or not, keep their row.
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from langchain_core.messages import AIMessageChunk, ToolMessage

from olano.config.agent_config import AgentConfig
from olano.core.runner import AgentRunner

CALL_ID = "call-read-1"


def _tool_chunk(*, name: str | None, args: str, call_id: str | None) -> AIMessageChunk:
    return AIMessageChunk(
        content="",
        tool_call_chunks=[
            {
                "name": name,
                "args": args,
                "id": call_id,
                "index": 0,
                "type": "tool_call_chunk",
            }
        ],
    )


def _runner(config: AgentConfig, messages: list[Any]) -> AgentRunner:
    async def fake_astream(*args: Any, **kwargs: Any):
        for msg in messages:
            yield msg

    agent = MagicMock()
    agent.astream = fake_astream
    agent.aget_state = AsyncMock(return_value=MagicMock(interrupts=[]))
    agent.ainvoke = AsyncMock(return_value={"messages": []})
    return AgentRunner(agent, config)


async def _run(runner: AgentRunner) -> tuple[str, list[tuple[str, Any]]]:
    thread_id = str(uuid.uuid4())
    events = [ev async for ev in runner.astream_events("go", thread_id=thread_id)]
    return thread_id, events


def _tool_call_rows(runner: AgentRunner, thread_id: str) -> list[dict[str, Any]]:
    return [e for e in runner.load_session(thread_id) if e.get("role") == "tool_call"]


async def test_trailing_empty_chunk_leaves_no_row(base_config: AgentConfig) -> None:
    runner = _runner(
        base_config,
        [
            AIMessageChunk(content="All done."),
            _tool_chunk(name=None, args="{}", call_id=None),
        ],
    )
    thread_id, events = await _run(runner)

    assert [k for k, _ in events if k == "tool_call"] == []
    assert _tool_call_rows(runner, thread_id) == []
    # The reply itself is still recorded.
    rows = runner.load_session(thread_id)
    assert any(r.get("role") == "assistant" and "All done." in r["content"] for r in rows)


async def test_real_call_keeps_one_named_row(base_config: AgentConfig) -> None:
    runner = _runner(
        base_config,
        [
            _tool_chunk(name="read_file", args="", call_id=CALL_ID),
            # Continuations carry neither id nor name; each parses on its own.
            _tool_chunk(name=None, args='{"file_path": ', call_id=None),
            _tool_chunk(name=None, args='"notes.md"}', call_id=None),
            ToolMessage(content="hello", tool_call_id=CALL_ID, name="read_file"),
            AIMessageChunk(content="It says hello."),
            _tool_chunk(name=None, args="{}", call_id=None),
        ],
    )
    thread_id, events = await _run(runner)

    rows = _tool_call_rows(runner, thread_id)
    assert [r["name"] for r in rows] == ["read_file"]
    assert all(r.get("name") != "tool" for r in runner.load_session(thread_id))
    results = [p for k, p in events if k == "tool_result"]
    assert [(p["id"], p["name"]) for p in results] == [(CALL_ID, "read_file")]


async def test_unfinished_named_call_is_still_recorded(base_config: AgentConfig) -> None:
    """A call the turn ended on (no ToolMessage) is real and keeps its row."""
    runner = _runner(
        base_config,
        [
            _tool_chunk(name="write_file", args='{"file_path": "a.md"}', call_id=CALL_ID),
            _tool_chunk(name=None, args="{}", call_id=None),
        ],
    )
    thread_id, events = await _run(runner)

    calls = [p for k, p in events if k == "tool_call"]
    assert [(p["id"], p["name"]) for p in calls] == [(CALL_ID, "write_file")]
    rows = _tool_call_rows(runner, thread_id)
    assert [r["name"] for r in rows] == ["write_file"]
