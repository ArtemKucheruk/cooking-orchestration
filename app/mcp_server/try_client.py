"""Small MCP client to check the server by hand. Start the server first.

    python -m app.mcp_server.try_client
"""

import asyncio
import os

from fastmcp import Client

URL = f"http://localhost:{os.getenv('MCP_PORT', '8000')}/mcp"

CALLS = [
    ("convert_units", {"amount": 3, "from_unit": "tea cup", "to_unit": "g", "ingredient": "wheat flour"}),
    (
        "scale_recipe",
        {
            "ingredients": [
                {"amount": 300, "unit": "g", "name": "sirene"},
                {"amount": 3, "unit": "piece", "name": "egg"},
            ],
            "from_servings": 6,
            "to_servings": 3,
        },
    ),
    ("find_substitute", {"ingredient": "sirene"}),
    # these two must give an error, not a guess
    ("convert_units", {"amount": 1, "from_unit": "cup", "to_unit": "g", "ingredient": "chocolate"}),
    ("find_substitute", {"ingredient": "dragon fruit"}),
]


async def main() -> None:
    async with Client(URL) as client:
        print("Tools:", [t.name for t in await client.list_tools()])
        for name, args in CALLS:
            result = await client.call_tool(name, args, raise_on_error=False)
            print(f"\n{name}({args})")
            print("  ERROR:" if result.is_error else "  ->", result.content[0].text)

        print("\nResources:", [str(r.uri) for r in await client.list_resources()])
        print("  ->", (await client.read_resource("pantry://inventory"))[0].text)


if __name__ == "__main__":
    asyncio.run(main())
