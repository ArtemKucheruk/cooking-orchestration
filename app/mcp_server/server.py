"""abroad-pantry MCP server.

    python -m app.mcp_server.server      # serves http://localhost:8000/mcp
    MCP_PORT=8001 python -m app.mcp_server.server   # if 8000 is taken

Wraps app/mcp_server/tools.py. The agent connects with langchain-mcp-adapters:
    MultiServerMCPClient({"pantry": {"url": "http://localhost:8000/mcp", "transport": "streamable_http"}})
"""

import os

from fastmcp import FastMCP

from app.mcp_server import tools

mcp = FastMCP("abroad-pantry")


@mcp.tool
def convert_units(amount: float, from_unit: str, to_unit: str, ingredient: str | None = None) -> dict:
    """Convert a cooking amount between units, e.g. 2 glass -> ml."""
    return tools.convert_units(amount, from_unit, to_unit, ingredient)


@mcp.tool
def scale_recipe(ingredients: list[dict], from_servings: int, to_servings: int) -> list[dict]:
    """Scale ingredient amounts from one number of servings to another."""
    return tools.scale_recipe(ingredients, from_servings, to_servings)


@mcp.tool
def find_substitute(ingredient: str) -> list[dict]:
    """Find a Belgian supermarket substitute for a home ingredient."""
    return tools.find_substitute(ingredient)


@mcp.resource("pantry://inventory")
def pantry() -> list[str]:
    """What the user has at home. TODO(mcp): real pantry, Round 2."""
    return ["potato", "egg", "wheat flour"]


if __name__ == "__main__":
    mcp.run(transport="http", port=int(os.getenv("MCP_PORT", "8000")))
