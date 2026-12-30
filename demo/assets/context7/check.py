import asyncio

from mcp import Client


async def main() -> None:
    async with Client("http://127.0.0.1:8977/mcp") as client:
        args = {"value": 12, "from_unit": "in", "to_unit": "cm"}
        result = await client.call_tool("convert_length", args)
        print("12 in =", result.content[0].text, "cm")


asyncio.run(main())
