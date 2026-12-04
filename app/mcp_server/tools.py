"""Plain Python logic behind the MCP tools, so it can be tested without a server.

FAKE / partial for now. Round 1 (owner: MCP pair): real unit table incl. home
units (glass, spoon), input checks. Round 2: find_substitute from our CSV.
"""

from app.contracts import Amount, Ingredient, Substitute

# grams or ml per unit; TODO(mcp): complete table, density per ingredient
_TO_ML = {"ml": 1.0, "l": 1000.0, "tsp": 5.0, "tbsp": 15.0, "cup": 240.0, "glass": 250.0}
_TO_G = {"g": 1.0, "kg": 1000.0}


def convert_units(amount: float, from_unit: str, to_unit: str, ingredient: str | None = None) -> Amount:
    if amount < 0:
        raise ValueError("amount must be >= 0")
    for table in (_TO_ML, _TO_G):
        if from_unit in table and to_unit in table:
            return {"amount": round(amount * table[from_unit] / table[to_unit], 2), "unit": to_unit}
    raise ValueError(f"cannot convert {from_unit} to {to_unit} (yet)")


def scale_recipe(ingredients: list[Ingredient], from_servings: int, to_servings: int) -> list[Ingredient]:
    if from_servings <= 0 or to_servings <= 0:
        raise ValueError("servings must be > 0")
    factor = to_servings / from_servings
    return [{**ing, "amount": round(ing["amount"] * factor, 2)} for ing in ingredients]


def find_substitute(ingredient: str) -> list[Substitute]:
    # TODO(mcp): read data/substitutes.csv, checked against an Open Food Facts snapshot
    return [{"substitute": "fake substitute", "store": "any", "note": f"placeholder for {ingredient}"}]
