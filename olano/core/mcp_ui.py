"""MCP Apps screens: carry a tool's ``ui://`` resource through to the chat.

An MCP server can declare, on a tool, an HTML screen that draws the tool's
result (the MCP Apps extension, ``io.modelcontextprotocol/ui``): the tool's
``_meta.ui.resourceUri`` names a ``ui://`` resource on the same server. The
model never needs any of it. Three small pieces live here:

* :func:`tag_ui_tool` makes such a tool's result carry the reference (and the
  untouched result the screen draws) in the ``ToolMessage`` artifact, which
  LangChain keeps away from the model.
* :func:`ui_event_payload` turns that artifact into the ``ui`` field of the
  ``tool_result`` event the dashboard receives.
* :func:`read_ui_resource` fetches the HTML over MCP when a chat draws it.

This version is view-only: the dashboard draws the screen in a sandboxed frame
with no network, and refuses everything the frame asks the host to do.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

UI_SCHEME = "ui://"
UI_MIME_TYPE = "text/html;profile=mcp-app"

#: Where the reference sits in the ``ToolMessage`` artifact, beside the
#: adapter's own ``structured_content``.
ARTIFACT_KEY = "mcp_ui"

MAX_URI_CHARS = 2048
#: A result above this is shown as text only. The run's replay buffer
#: (``core/runs.py``) holds 4 MB for the whole turn, so one screen must not
#: push the rest of the turn out of it.
MAX_RESULT_CHARS = 512 * 1024
MAX_HTML_BYTES = 8 * 1024 * 1024
READ_TIMEOUT_S = 20.0
_CANCEL_GRACE_S = 2.0


class UiResourceError(RuntimeError):
    """A screen could not be fetched. The message is safe to show in the chat."""


def ui_resource_uri(tool: Any) -> str | None:
    """The ``ui://`` resource *tool* declares, or ``None``.

    Reads the MCP ``_meta`` the adapter keeps in the tool's metadata: the
    current nested key, then the older flat one some servers still send.
    """
    meta = (getattr(tool, "metadata", None) or {}).get("_meta")
    if not isinstance(meta, dict):
        return None
    ui = meta.get("ui")
    uri = ui.get("resourceUri") if isinstance(ui, dict) else None
    uri = uri or meta.get("ui/resourceUri")
    if isinstance(uri, str) and uri.startswith(UI_SCHEME) and len(uri) <= MAX_URI_CHARS:
        return uri
    return None


def _text_blocks(content: Any) -> list[str]:
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    return [
        str(block.get("text", ""))
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    ]


def tag_ui_tool(tool: Any, server_url: str) -> str | None:
    """Make *tool*'s results carry its screen reference. Returns the URI.

    The reference rides on the result itself instead of being looked up by tool
    name later: two servers may offer a tool of the same name.
    """
    uri = ui_resource_uri(tool)
    original = getattr(tool, "coroutine", None)
    if uri is None or original is None:
        return None

    # wraps() keeps the signature: LangGraph reads it to inject the runtime.
    @functools.wraps(original)
    async def call_with_ui(*args: Any, **kwargs: Any) -> Any:
        content, artifact = await original(*args, **kwargs)
        merged = dict(artifact or {})
        # The text as the server sent it: the message the model reads may be
        # capped or marked on its way to the stream.
        merged[ARTIFACT_KEY] = {"server": server_url, "uri": uri, "text": _text_blocks(content)}
        return content, merged

    object.__setattr__(tool, "coroutine", call_with_ui)
    return uri


def ui_event_payload(artifact: Any) -> dict[str, Any] | None:
    """The ``ui`` field for a ``tool_result`` event, or ``None`` for no screen."""
    ref = artifact.get(ARTIFACT_KEY) if isinstance(artifact, dict) else None
    if not isinstance(ref, dict):
        return None
    result: dict[str, Any] = {"content": [{"type": "text", "text": t} for t in ref["text"]]}
    structured = artifact.get("structured_content")
    if structured is not None:
        result["structuredContent"] = structured
    try:
        size = len(json.dumps(result))
    except (TypeError, ValueError):
        return None
    if size > MAX_RESULT_CHARS:
        logger.info("MCP screen %s not drawn: its result is %d characters", ref["uri"], size)
        return None
    return {"server": ref["server"], "uri": ref["uri"], "result": result}


def _html_from(result: Any) -> str:
    for item in getattr(result, "contents", None) or []:
        mime = str(getattr(item, "mimeType", "") or "").replace(" ", "").lower()
        if mime != UI_MIME_TYPE:
            continue
        text = getattr(item, "text", None)
        if text is None:
            try:
                text = base64.b64decode(getattr(item, "blob", "") or "").decode("utf-8")
            except ValueError:
                raise UiResourceError("The MCP server sent a screen that is not text.") from None
        if len(text.encode("utf-8")) > MAX_HTML_BYTES:
            raise UiResourceError("The MCP server sent a screen that is too large.")
        return str(text)
    raise UiResourceError("The MCP server did not send an MCP Apps screen.")


async def read_ui_resource(params: dict[str, Any], uri: str) -> str:
    """Fetch the HTML of one ``ui://`` resource.

    *params* come from ``mcp_setup.build_connection_params``, so the fetch uses
    the same credentials and launch policy as the agent's own tool calls.
    """
    if not uri.startswith(UI_SCHEME):
        raise UiResourceError("Only ui:// resources can be drawn.")

    async def _read() -> Any:
        from langchain_mcp_adapters.client import MultiServerMCPClient
        from pydantic import AnyUrl

        client = MultiServerMCPClient({"ui": params})  # type: ignore[dict-item]
        async with client.session("ui") as session:
            return await session.read_resource(AnyUrl(uri))

    # Not asyncio.wait_for: it awaits the cancellation, which a stuck stdio
    # child can hold up for good (see builder._connect_one).
    task = asyncio.ensure_future(_read())
    try:
        done, _ = await asyncio.wait({task}, timeout=READ_TIMEOUT_S)
    except asyncio.CancelledError:
        task.cancel()
        raise
    if not done:
        task.cancel()
        await asyncio.wait({task}, timeout=_CANCEL_GRACE_S)
        raise UiResourceError("The MCP server took too long to send the screen.")
    try:
        result = task.result()
    except Exception as exc:
        # The type only: a transport error's text can quote the request.
        logger.warning("MCP screen %s could not be read: %s", uri, type(exc).__name__)
        raise UiResourceError("The MCP server could not send the screen.") from exc
    return _html_from(result)
