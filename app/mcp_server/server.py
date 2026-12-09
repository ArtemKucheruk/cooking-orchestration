"""abroad-pantry MCP server.

    python -m app.mcp_server.server      # serves http://localhost:8000/mcp
    MCP_PORT=8001 python -m app.mcp_server.server   # if 8000 is taken
    python -m app.mcp_server.try_client  # second terminal: lists and calls the tools

Wraps app/mcp_server/tools.py. The agent connects with fastmcp.Client (D9): in the same process by
default, or over HTTP when MCP_URL is set:
    MCP_URL=http://localhost:8000/mcp

The LLM only sees the tool names, docstrings and input schemas below, so it picks
a tool based on those texts.
"""

import json
import os
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from app.mcp_server import tools

mcp = FastMCP("abroad-pantry")


# Same fields as Ingredient in app/contracts.py. A comment and not a docstring,
# because a docstring would be sent to the LLM with the schema.
class IngredientInput(BaseModel):
    amount: float = Field(description="Number only, e.g. 0.5")
    unit: str = Field(description="e.g. g, ml, tbsp, tea cup, piece, clove")
    name: str = Field(description="English name, e.g. wheat flour")


@mcp.tool
def convert_units(
    amount: Annotated[float, Field(description="Number only, e.g. 3")],
    from_unit: Annotated[str, Field(description="Unit to convert from, e.g. tea cup, kenyan glass, tbsp, g, piece")],
    to_unit: Annotated[str, Field(description="Unit to convert to, e.g. g, ml, cup")],
    ingredient: Annotated[
        str | None,
        Field(description="English name, e.g. wheat flour. Needed between volume and weight, and for pieces."),
    ] = None,
) -> dict:
    """Convert one cooking amount to another unit, e.g. 2 cups of rice to grams.

    Knows home units such as kenyan glass, faceted glass (Ukrainian) and tea cup (Bulgarian). Use this instead of calculating yourself.
    """
    try:
        return tools.convert_units(amount, from_unit, to_unit, ingredient)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool
def scale_recipe(
    ingredients: Annotated[list[IngredientInput], Field(description="All ingredients to scale")],
    from_servings: Annotated[int, Field(description="Servings the recipe is written for")],
    to_servings: Annotated[int, Field(description="Servings the user wants")],
) -> list[dict]:
    """Scale ingredient amounts from one number of servings to another, e.g. from 6 to 2 people.

    Needs the ingredient amounts, so look up the recipe first. Cooking times are not scaled.
    """
    try:
        return tools.scale_recipe([i.model_dump() for i in ingredients], from_servings, to_servings)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool
def find_substitute(
    ingredient: Annotated[str, Field(description="Only the ingredient name, e.g. sirene or sukuma wiki")],
) -> list[dict]:
    """Find what to buy in Belgium instead of an ingredient from home, and in which shop.

    Use this when the user can't find an ingredient in Belgium or asks what to use instead.
    """
    try:
        return tools.find_substitute(ingredient)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool
def check_pantry(
    ingredients: Annotated[
        list[IngredientInput], Field(description="The ingredients a recipe needs, with the amounts for the servings the user wants")
    ],
) -> dict:
    """Check if the user has enough of each ingredient at home, using their pantry.

    Use this for "do I have enough ...", "can I make this with what I have" and "what am I missing".
    Needs the ingredient amounts, so look up the recipe first. Gives enough, short, missing or unknown for each.
    """
    try:
        return tools.check_pantry([i.model_dump() for i in ingredients])
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool
def check_equipment(
    equipment: Annotated[
        list[str], Field(description="Kitchen equipment the recipe's steps use, e.g. oven, saucepan, whisk, baking dish")
    ],
) -> dict:
    """Check if the user's kitchen has the equipment a recipe needs, and what to do without what is missing.

    Use this for "can I make this in my kitchen", "do I have the right pots and pans" or "I have no oven".
    Needs the recipe's steps, so look the recipe up first and list the equipment they use.
    """
    try:
        return tools.check_equipment(equipment)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.tool
def check_allergens(
    recipes: Annotated[list[str], Field(description="Names of the dishes to check, e.g. goulash, paneer curry. One entry per dish.")],
    allergens: Annotated[
        list[str],
        Field(
            description="The allergens to look for, e.g. eggs, milk, gluten, tree nuts, peanuts. Also for 'does X contain nuts?': "
            "put nuts here. Always include an allergen the user says they have."
        ),
    ] = [],
    diet: Annotated[Literal["vegetarian", "vegan"] | None, Field(description="Only if the user follows a diet")] = None,
) -> dict:
    """Check whether named dishes contain the user's allergens or fit their diet, from our recipe files.

    Use this for "I can't have milk, is the goulash fine", "does the lasagne contain nuts" or "is the paneer curry vegan".
    Use it when the user names the dishes; to find dishes that fit, search the recipes instead.
    Gives the allergens each recipe lists.
    """
    try:
        return tools.check_allergens(recipes, allergens, diet)
    except ValueError as e:
        raise ToolError(str(e)) from e


@mcp.resource("pantry://inventory", mime_type="application/json")
def pantry() -> str:
    """What the user has at home, as a JSON list of {amount, unit, name}."""
    return json.dumps(tools.get_pantry(), ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="http", port=int(os.getenv("MCP_PORT", "8000")))
