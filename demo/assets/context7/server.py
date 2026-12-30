from mcp.server import MCPServer

server = MCPServer("length-converter")
METRES = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254}


@server.tool()
def convert_length(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a length between mm, cm, m and in."""
    for unit in (from_unit, to_unit):
        if unit not in METRES:
            raise ValueError(f"Unknown unit {unit!r}: use mm, cm, m or in")
    return round(value * METRES[from_unit] / METRES[to_unit], 6)


if __name__ == "__main__":
    server.run(transport="streamable-http", port=8977)
