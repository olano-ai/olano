"""Minimal stdio MCP server with an MCP Apps screen, for hermetic coverage.

``draw`` declares a ``ui://`` screen and returns text plus structured content;
``plain`` declares none. ``ui://test/not-a-screen`` is a resource that is not an
MCP Apps screen.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

SCREEN_URI = "ui://test/screen"

mcp = FastMCP("olano-test-ui")


@mcp.tool(meta={"ui": {"resourceUri": SCREEN_URI}})
def draw(title: str) -> dict[str, Any]:
    """Draw a titled card."""
    return {"title": title}


@mcp.tool()
def plain(text: str) -> str:
    """Echo the text."""
    return text


@mcp.resource(SCREEN_URI, mime_type="text/html;profile=mcp-app")
def screen() -> str:
    return "<!doctype html><p id=card>card</p>"


@mcp.resource("ui://test/not-a-screen", mime_type="text/html")
def not_a_screen() -> str:
    return "<p>plain page</p>"


if __name__ == "__main__":
    mcp.run(transport="stdio")
