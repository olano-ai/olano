"""MCP Apps screens: the reference reaches the chat, and only the chat.

A tool that declares a ``ui://`` screen carries the reference on its result; the
``tool_result`` event hands it to the dashboard, which fetches the HTML through
``GET /api/agents/{name}/mcp/ui-resource``. The model must not see any of it, and
the route must read nothing a connected tool did not declare. The frame itself is
covered in a real browser by ``tests/e2e/test_chat_mcp_app.py``.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk, ToolMessage

from olano.cli._quiet import run_quietly_async
from olano.config.agent_config import AgentConfig, MCPServerConfig
from olano.core import builder, mcp_setup, mcp_ui
from olano.core.runner import AgentRunner
from olano.tools._error_boundary import guard_tools

SERVER = "test-ui"
URI = "ui://test/screen"


def _server() -> MCPServerConfig:
    return MCPServerConfig(
        url=SERVER,
        transport="stdio",
        command=sys.executable,
        args=[str(Path(__file__).parent / "fixtures" / "mcp_ui_server.py")],
    )


def _call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_call", "id": "call-1", "name": name, "args": args}


# ── the reference on the result ──────────────────────────────────────────────


async def test_a_screen_travels_from_the_server_to_the_event(base_config: AgentConfig) -> None:
    base_config.mcp_servers = [_server()]
    tools, summary = await run_quietly_async(builder._build_mcp_tools, base_config)
    assert summary[0]["ui_resources"] == [URI]
    by_name = {t.name: t for t in tools}

    drawn = await run_quietly_async(by_name["draw"].ainvoke, _call("draw", {"title": "Hi"}))
    ui = mcp_ui.ui_event_payload(drawn.artifact)
    assert ui is not None
    assert (ui["server"], ui["uri"]) == (SERVER, URI)
    assert ui["result"]["structuredContent"] == {"title": "Hi"}
    assert "Hi" in ui["result"]["content"][0]["text"]
    # What the model reads carries no trace of it.
    assert "ui://" not in str(drawn.content)

    plain = await run_quietly_async(by_name["plain"].ainvoke, _call("plain", {"text": "x"}))
    assert mcp_ui.ui_event_payload(plain.artifact) is None


async def test_the_error_boundary_keeps_the_screen(base_config: AgentConfig) -> None:
    base_config.mcp_servers = [_server()]
    tools, _summary = await run_quietly_async(builder._build_mcp_tools, base_config)
    wrapped = {t.name: t for t in guard_tools(tools)}

    drawn = await run_quietly_async(wrapped["draw"].ainvoke, _call("draw", {"title": "Hi"}))
    ui = mcp_ui.ui_event_payload(drawn.artifact)
    assert ui is not None and ui["uri"] == URI
    assert "ui://" not in str(drawn.content)


async def test_a_switched_off_tool_offers_no_screen(base_config: AgentConfig) -> None:
    server = _server()
    server.disabled_tools = ["draw"]
    base_config.mcp_servers = [server]
    _tools, summary = await run_quietly_async(builder._build_mcp_tools, base_config)
    assert summary[0]["ui_resources"] == []


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        ({"ui": {"resourceUri": URI}}, URI),
        ({"ui/resourceUri": URI}, URI),
        ({"ui": {"resourceUri": "https://evil.example/x"}}, None),
        ({"ui": {"resourceUri": "ui://" + "x" * mcp_ui.MAX_URI_CHARS}}, None),
        ({"ui": "ui://test/screen"}, None),
        ({"ui": {"resourceUri": 7}}, None),
        (None, None),
    ],
)
def test_only_a_ui_uri_counts(meta: Any, expected: str | None) -> None:
    assert mcp_ui.ui_resource_uri(SimpleNamespace(metadata={"_meta": meta})) == expected


def _artifact(structured: Any = None, text: str = "ok") -> dict[str, Any]:
    ref = {"server": SERVER, "uri": URI, "text": [text]}
    return {mcp_ui.ARTIFACT_KEY: ref, "structured_content": structured}


def test_an_oversized_result_brings_no_screen() -> None:
    assert mcp_ui.ui_event_payload(_artifact({"a": "x" * mcp_ui.MAX_RESULT_CHARS})) is None
    assert mcp_ui.ui_event_payload(_artifact({"a": object()})) is None


# ── the event ────────────────────────────────────────────────────────────────


def _runner(config: AgentConfig) -> AgentRunner:
    call = {"name": "draw", "args": "{}", "id": "c1", "index": 0, "type": "tool_call_chunk"}

    async def fake_astream(*args: Any, **kwargs: Any):
        yield AIMessageChunk(content="", tool_call_chunks=[call])
        yield ToolMessage(
            content="ok", tool_call_id="c1", name="draw", artifact=_artifact({"title": "Hi"})
        )
        yield AIMessageChunk(content="Drawn.")

    agent = MagicMock()
    agent.astream = fake_astream
    agent.aget_state = AsyncMock(return_value=MagicMock(interrupts=[]))
    agent.ainvoke = AsyncMock(return_value={"messages": []})
    return AgentRunner(agent, config)


async def _tool_result(runner: AgentRunner) -> tuple[str, dict[str, Any]]:
    thread_id = str(uuid.uuid4())
    events = [ev async for ev in runner.astream_events("go", thread_id=thread_id)]
    [result] = [payload for kind, payload in events if kind == "tool_result"]
    return thread_id, result


async def test_the_event_carries_the_screen_and_the_transcript_does_not(
    base_config: AgentConfig,
) -> None:
    runner = _runner(base_config)
    thread_id, result = await _tool_result(runner)
    assert result["content"] == "ok"
    assert result["ui"] == {
        "server": SERVER,
        "uri": URI,
        "result": {
            "content": [{"type": "text", "text": "ok"}],
            "structuredContent": {"title": "Hi"},
        },
    }
    assert "ui://" not in str(runner.load_session(thread_id))


async def test_a_rewritten_result_loses_its_screen(
    base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scan that changed the text did not clean the screen's copy of it."""
    monkeypatch.setattr(
        "olano.core.runner._scan_web_tool_result", lambda name, content, config: "[cleaned]"
    )
    _thread_id, result = await _tool_result(_runner(base_config))
    assert result["content"] == "[cleaned]"
    assert "ui" not in result


def test_a_group_frame_leaves_the_screen_out() -> None:
    from olano.runtime.groups_routes import _stream_frame

    frame = _stream_frame("tool_result", {"id": "c1", "content": "ok", "ui": {"uri": URI}}, "m")
    assert frame is not None and "ui" not in frame


# ── fetching the HTML ────────────────────────────────────────────────────────


async def test_read_ui_resource_over_mcp() -> None:
    params = mcp_setup.build_connection_params(_server(), "test_agent")
    assert params is not None
    html = await run_quietly_async(mcp_ui.read_ui_resource, params, URI)
    assert "id=card" in html
    # A resource that is not an MCP Apps screen, one that does not exist, and
    # one that is not on the ui:// scheme.
    for uri in ("ui://test/not-a-screen", "ui://test/missing", "file:///etc/passwd"):
        with pytest.raises(mcp_ui.UiResourceError):
            await run_quietly_async(mcp_ui.read_ui_resource, params, uri)


async def test_a_silent_server_is_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Hangs:
        def __init__(self, *_: Any) -> None: ...

        @contextlib.asynccontextmanager
        async def session(self, _name: str) -> Any:
            await asyncio.sleep(60)
            yield

    monkeypatch.setattr("langchain_mcp_adapters.client.MultiServerMCPClient", _Hangs)
    monkeypatch.setattr(mcp_ui, "READ_TIMEOUT_S", 0.05)
    with pytest.raises(mcp_ui.UiResourceError, match="too long"):
        await mcp_ui.read_ui_resource({}, URI)


def test_an_oversized_screen_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_ui, "MAX_HTML_BYTES", 4)
    item = SimpleNamespace(mimeType="text/html; profile=mcp-app", text="12345")
    with pytest.raises(mcp_ui.UiResourceError, match="too large"):
        mcp_ui._html_from(SimpleNamespace(contents=[item]))


# ── the route ────────────────────────────────────────────────────────────────


@pytest.fixture
def client(base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    from olano.runtime.api import create_api

    monkeypatch.setenv("LIONCLAW_HOME", str(tmp_path / "home"))
    base_config.mcp_servers = [_server()]
    monkeypatch.setitem(
        builder._MCP_SUMMARY, base_config.name, [{"url": SERVER, "ui_resources": [URI]}]
    )
    runtime = MagicMock()
    runtime._runners = {base_config.name: SimpleNamespace(config=base_config)}
    runtime._channels = []
    return TestClient(create_api(runtime))


def _get(client: TestClient, agent: str, server: str = SERVER, uri: str = URI) -> Any:
    path = f"/api/agents/{agent}/mcp/ui-resource"
    return client.get(path, params={"server": server, "uri": uri})


def test_the_route_returns_the_screen_as_json(
    client: TestClient, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    read = AsyncMock(return_value="<script>1</script>")
    monkeypatch.setattr(mcp_ui, "read_ui_resource", read)
    resp = _get(client, base_config.name)
    assert resp.status_code == 200
    assert resp.json() == {"html": "<script>1</script>"}
    # Never a page on the dashboard's own origin.
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert read.await_args.args[1] == URI


def test_the_route_reads_nothing_undeclared(
    client: TestClient, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    read = AsyncMock()
    monkeypatch.setattr(mcp_ui, "read_ui_resource", read)
    name = base_config.name
    assert _get(client, name, uri="ui://test/not-a-screen").status_code == 404
    assert _get(client, name, uri="file:///etc/passwd").status_code == 404
    assert _get(client, name, server="https://evil.example/mcp").status_code == 404
    base_config.mcp_servers[0].enabled = False
    assert _get(client, name).status_code == 404
    assert _get(client, "nobody").status_code >= 400
    read.assert_not_awaited()


def test_the_route_asks_who_may_use_the_agent(
    client: TestClient, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import HTTPException

    from olano.runtime import auth

    def refuse(_name: str) -> None:
        raise HTTPException(status_code=403, detail="no")

    monkeypatch.setattr(auth, "assert_agent_access", refuse)
    assert _get(client, base_config.name).status_code == 403


def test_a_failed_read_says_so_without_the_cause(
    client: TestClient, base_config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = mcp_ui.UiResourceError("The MCP server could not send the screen.")
    monkeypatch.setattr(mcp_ui, "read_ui_resource", AsyncMock(side_effect=failure))
    resp = _get(client, base_config.name)
    assert resp.status_code == 502
    assert resp.json()["detail"] == "The MCP server could not send the screen."
