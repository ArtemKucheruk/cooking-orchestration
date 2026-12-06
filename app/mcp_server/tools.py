"""Plain Python logic behind the MCP tools, so it can be tested without a server.

The data lives in CSV files, so a new home unit or ingredient is a new row, not new code:
    data/units.csv               1 tea cup = 200 ml
    data/ingredient-weights.csv  wheat flour = 0.50 g per ml
    data/piece-weights.csv       1 clove of garlic = 5 g
    data/substitutes.csv         sirene -> feta, at Aldi, Lidl, ...
    data/pantry.csv              what the user has at home (demo data)

Bad input raises ValueError with a message the LLM and the user can read.
"""

import csv
import math
from pathlib import Path

from app.contracts import Amount, Ingredient, ScaledIngredient, Substitute

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _clean(text: str) -> str:
    return " ".join(text.lower().split())


def _read(filename: str) -> list[dict[str, str]]:
    with (DATA_DIR / filename).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _names(row: dict[str, str], column: str) -> list[str]:
    """The main name of a row plus its aliases."""
    return [_clean(n) for n in [row[column], *row["aliases"].split(";")] if n.strip()]


# "teaspoon" -> "tsp"
_UNIT_NAMES = {name: row["unit"] for row in _read("units.csv") for name in _names(row, "unit")}
# "tsp" -> (5.0, "ml")
_UNITS = {row["unit"]: (float(row["amount"]), row["base"]) for row in _read("units.csv")}
# "flour" -> 0.5
_G_PER_ML = {
    name: float(row["g_per_ml"]) for row in _read("ingredient-weights.csv") for name in _names(row, "canonical_name")
}
# ("clove", "garlic") -> (5.0, "g"), also under each alias: ("piece", "matoke")
_PIECES = {
    (row["unit"], name): (float(row["amount"]), row["base"])
    for row in _read("piece-weights.csv")
    for name in _names(row, "canonical_name")
}
_PIECE_UNITS = {unit for unit, _ in _PIECES}
# "sirene" -> {"substitute": "feta", "store": "Aldi, ...", "note": "drier ..."}
_SUBSTITUTES: dict[str, Substitute] = {
    name: {"substitute": row["substitute_in_belgium"], "store": row["where"], "note": row["note"]}
    for row in _read("substitutes.csv")
    for name in _names(row, "canonical_name")
}


def _spellings(text: str) -> list[str]:
    """The text itself, then without a plural ending: "tomatoes" -> "tomatoe", "tomato"."""
    text = _clean(text)
    return [text] + [text[: -len(end)] for end in ("s", "es") if text.endswith(end)]


def _sizes_to_choose(name: str) -> list[str]:
    """Units whose name ends with this word: "glass" -> kenyan glass, faceted glass; "spoon" -> tsp, tbsp."""
    if len(name) < 4:  # a short ending like "l" or "ter" would match too much
        return []
    found = [unit for other, unit in _UNIT_NAMES.items() if other != name and other.endswith(name)]
    return list(dict.fromkeys(found))  # each unit once, in table order


def _find_unit(unit: str) -> str:
    """The unit name used in our tables."""
    for name in _spellings(unit):
        if name in _UNIT_NAMES:
            return _UNIT_NAMES[name]
        if name in _PIECE_UNITS:
            return name
        # "glass" alone: a Kenyan glass is 250 ml, a Ukrainian one 200 ml, so ask instead of guessing.
        # Same for "spoon": a teaspoon is 5 ml, a tablespoon 15 ml.
        options = _sizes_to_choose(name)
        if options:
            raise ValueError(f"'{unit}' has no fixed size. Please choose one of: {', '.join(options)}.")
    known = ", ".join([*_UNITS, *sorted(_PIECE_UNITS)])
    raise ValueError(f"Unknown unit '{unit}'. Known units: {known}.")


def _unit_size(unit: str, ingredient: str | None) -> tuple[float, str]:
    """How much one unit is, in g or ml."""
    if unit in _UNITS:
        return _UNITS[unit]
    if not ingredient:
        raise ValueError(f"The size of one '{unit}' depends on the ingredient. Please give the ingredient.")
    for name in _spellings(ingredient):
        if (unit, name) in _PIECES:
            return _PIECES[(unit, name)]
    raise ValueError(f"I don't know how much one '{unit}' of '{ingredient}' weighs, so I can't convert it.")


def _g_per_ml(ingredient: str | None) -> float:
    if not ingredient:
        raise ValueError("Converting between volume and weight depends on the ingredient. Please give the ingredient.")
    for name in _spellings(ingredient):
        if name in _G_PER_ML:
            return _G_PER_ML[name]
    raise ValueError(f"I don't know the weight of '{ingredient}' per ml, so I can't convert between volume and weight.")


def _check_amount(amount: float) -> None:
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"The amount must be 0 or more, got {amount}.")


def _round(x: float) -> float:
    """2 decimals, or more for very small numbers so they don't become 0."""
    if x == 0:
        return 0.0
    return round(x, max(2, 2 - math.floor(math.log10(x))))


def convert_units(amount: float, from_unit: str, to_unit: str, ingredient: str | None = None) -> Amount:
    """Goes through a base unit: 3 tea cup -> 600 ml -> 300 g (flour) -> target unit."""
    _check_amount(amount)
    source, target = _find_unit(from_unit), _find_unit(to_unit)
    if source == target:
        return {"amount": _round(amount), "unit": target}

    source_size, source_base = _unit_size(source, ingredient)
    target_size, target_base = _unit_size(target, ingredient)

    in_base = amount * source_size
    if source_base == "ml" and target_base == "g":
        in_base *= _g_per_ml(ingredient)
    elif source_base == "g" and target_base == "ml":
        in_base /= _g_per_ml(ingredient)
    return {"amount": _round(in_base / target_size), "unit": target}


def _is_measured(unit: str) -> bool:
    """True for g, ml, cups and so on. False for things you count, like pieces."""
    return any(name in _UNIT_NAMES or _sizes_to_choose(name) for name in _spellings(unit))


def scale_recipe(ingredients: list[Ingredient], from_servings: int, to_servings: int) -> list[ScaledIngredient]:
    """new amount = old amount x new servings / old servings. The exact number is always kept."""
    if from_servings <= 0 or to_servings <= 0:
        raise ValueError(f"Servings must be 1 or more, got {from_servings} and {to_servings}.")
    if not ingredients:
        raise ValueError("There are no ingredients to scale.")

    scaled: list[ScaledIngredient] = []
    for ing in ingredients:
        _check_amount(ing["amount"])
        amount = _round(ing["amount"] * to_servings / from_servings)
        new: ScaledIngredient = {"amount": amount, "unit": ing["unit"], "name": ing["name"]}
        if not _is_measured(ing["unit"]) and amount != int(amount):
            low, high = math.floor(amount), math.ceil(amount)
            new["note"] = f"Not a whole number: use {low} or {high}." if low else "Less than one: use a part of it."
        scaled.append(new)
    return scaled


def find_substitute(ingredient: str) -> list[Substitute]:
    """Only looks in our own table, so it never invents a substitute."""
    for name in _spellings(ingredient):
        if name in _SUBSTITUTES:
            return [_SUBSTITUTES[name]]
    known = ", ".join(row["canonical_name"] for row in _read("substitutes.csv"))
    raise ValueError(f"No substitute for '{ingredient}' in our table. We only have: {known}.")


def get_pantry() -> list[Ingredient]:
    """Reads the file on every call, so a change in the pantry shows without a restart."""
    return [{"amount": float(row["amount"]), "unit": row["unit"], "name": row["name"]} for row in _read("pantry.csv")]
