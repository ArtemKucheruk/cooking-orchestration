"""Plain Python logic behind the MCP tools, so it can be tested without a server.

The data lives in CSV files, so a new home unit or ingredient is a new row, not new code:
    data/units.csv               1 tea cup = 200 ml
    data/ingredient-weights.csv  wheat flour = 0.50 g per ml
    data/piece-weights.csv       1 clove of garlic = 5 g
    data/substitutes.csv         sirene -> feta, at Aldi, Lidl, ...
    data/pantry.csv              what the user has at home (demo data)
    data/pantry.local.csv        the user's own pantry once they edit it in the web chat (not in git)

Bad input raises ValueError with a message the LLM and the user can read.
"""

import csv
import math
import os
import re
import tempfile
from pathlib import Path

import yaml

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


def _canonical_names(filename: str, column: str = "canonical_name") -> dict[str, str]:
    """Every name and alias in a table -> the main name of its row."""
    found = {}
    for row in _read(filename):
        names = _names(row, column)
        found.update({name: names[0] for name in names})
    return found


# "flour" -> "wheat flour", "matoke" -> "green banana": the same ingredient written differently
_CANONICAL = {**_canonical_names("ingredient-weights.csv"), **_canonical_names("piece-weights.csv")}
# "pot" -> "saucepan", "skillet" -> "frying pan", and what to do without each one
_EQUIPMENT = _canonical_names("equipment.csv", "equipment")
_WORKAROUNDS = {_clean(row["equipment"]): row["workaround"] for row in _read("equipment.csv") if row["workaround"]}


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


# Where the user's own pantry and kitchen live. None = data/ (one user, run locally). The hosted web chat
# gives every visitor a folder and sets this while that visitor's question runs (one question at a time).
USER_DIR: Path | None = None


def _folder(folder: Path | None) -> Path:
    return folder or USER_DIR or DATA_DIR


def _user_file(name: str, folder: Path | None = None) -> str:
    """The user's own copy ("pantry.local.csv") once they edited it, else the demo data in git ("pantry.csv")."""
    own = _folder(folder) / f"{name}.local.csv"
    return str(own) if own.exists() else f"{name}.csv"


def get_pantry(folder: Path | None = None) -> list[Ingredient]:
    """Reads the file on every call, so a change in the pantry shows without a restart."""
    return [{"amount": float(row["amount"]), "unit": row["unit"], "name": row["name"]}
            for row in _read(_user_file("pantry", folder))]


def get_kitchen(folder: Path | None = None) -> list[str]:
    """The equipment the user has. Reads the file on every call, like the pantry."""
    return [row["name"] for row in _read(_user_file("kitchen", folder))]


# --- editing the pantry and the kitchen (the web chat's pantry panel) ---

def pantry_units() -> list[str]:
    """Units a pantry row may use: every unit our conversions know, so check_pantry can compare it."""
    return list(dict.fromkeys(["g", "kg", "ml", "l", "piece", *_UNITS, *sorted(_PIECE_UNITS)]))


def equipment_names() -> list[str]:
    """Every piece of equipment our table knows, by its main name, in table order."""
    return list(dict.fromkeys(_EQUIPMENT.values()))


def _write(filename: str, header: list[str], rows: list[list], folder: Path | None = None) -> None:
    """Write a whole CSV at once (temp file, then rename), so a reader never sees half a file."""
    folder = _folder(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    os.replace(tmp, folder / filename)


def save_pantry(items: list[dict], folder: Path | None = None) -> list[Ingredient]:
    """Replace the user's pantry. Checks every row; the same name and unit twice are added up."""
    units, rows = pantry_units(), {}
    for item in items:
        name = _clean(str(item.get("name", "")))
        unit = _UNIT_NAMES.get(_clean(str(item.get("unit", ""))), _clean(str(item.get("unit", ""))))
        if not name or len(name) > 60:
            raise ValueError("Each pantry item needs a name of at most 60 characters.")
        if unit not in units:
            raise ValueError(f"Unknown unit '{item.get('unit')}'. Use one of: {', '.join(units)}.")
        try:
            amount = float(item.get("amount"))
        except (TypeError, ValueError):
            raise ValueError(f"The amount of {name} must be a number.") from None
        _check_amount(amount)
        rows[(name, unit)] = _round(rows.get((name, unit), 0) + amount)
    if len(rows) > 200:
        raise ValueError("A pantry can hold at most 200 items.")
    _write("pantry.local.csv", ["amount", "unit", "name"], [[f"{a:g}", u, n] for (n, u), a in rows.items()], folder)
    return get_pantry(folder)


def save_kitchen(names: list[str], folder: Path | None = None) -> list[str]:
    """Replace the user's kitchen with these pieces of equipment (main names from our table only)."""
    known = equipment_names()
    have = []
    for name in names:
        main = _equipment_name(str(name))
        if main is None:
            raise ValueError(f"'{name}' is not in our equipment table. We know: {', '.join(known)}.")
        if main not in have:
            have.append(main)
    _write("kitchen.local.csv", ["name"], [[n] for n in have], folder)
    return get_kitchen(folder)


def reset_user_data(folder: Path | None = None) -> None:
    """Back to the demo pantry and kitchen in git."""
    for name in ("pantry", "kitchen"):
        (_folder(folder) / f"{name}.local.csv").unlink(missing_ok=True)


def _equipment_name(name: str) -> str | None:
    """The main name of a piece of equipment ("pot" -> "saucepan"), or None if our table doesn't know it."""
    return next((_EQUIPMENT[s] for s in _spellings(name) if s in _EQUIPMENT), None)


def check_equipment(equipment: list[str]) -> dict:
    """Does the user's kitchen have the equipment a recipe needs? Gives a workaround for what is missing.

    Per item: "have", "missing" (with a workaround when our table has one) or "unknown" (not in our table,
    so we don't guess). Workarounds are a short table of ours, never invented.
    """
    if not equipment:
        raise ValueError("There is no equipment to check.")
    have = {_equipment_name(name) or _clean(name) for name in get_kitchen()}

    items, seen = [], set()
    for name in equipment:
        main = _equipment_name(name)
        if (main or _clean(name)) in seen:
            continue                      # "pot" and "saucepan" are one thing, check it once
        seen.add(main or _clean(name))
        if main is None:
            known = ", ".join(dict.fromkeys(_EQUIPMENT.values()))  # each main name once, in table order
            items.append({"name": name, "status": "unknown", "note": f"'{name}' is not in our equipment table. We know: {known}."})
        elif main in have:
            items.append({"name": main, "status": "have"})
        else:
            item = {"name": main, "status": "missing"}
            if main in _WORKAROUNDS:
                item["workaround"] = _WORKAROUNDS[main]
            items.append(item)

    statuses = {item["status"] for item in items}
    if "missing" in statuses:
        can_cook = False
    else:
        can_cook = None if "unknown" in statuses else True
    return {"can_cook": can_cook, "missing": [i["name"] for i in items if i["status"] == "missing"], "items": items}


# --- check_allergens: reads the allergen list in each recipe's front matter ---

EU14 = ("celery", "gluten", "crustaceans", "eggs", "fish", "lupin", "milk", "molluscs", "mustard",
        "tree nuts", "peanuts", "sesame", "soya", "sulphites")  # the names our recipes use (EU Regulation 1169/2011)
_ALLERGEN_WORDS = {  # what people say -> the EU-14 names. "nuts" means both kinds, as in the router prompt.
    "egg": ["eggs"], "dairy": ["milk"], "lactose": ["milk"], "wheat": ["gluten"], "soy": ["soya"], "soybeans": ["soya"],
    "peanut": ["peanuts"], "nuts": ["tree nuts", "peanuts"], "nut": ["tree nuts", "peanuts"], "tree nut": ["tree nuts"],
    "shellfish": ["crustaceans", "molluscs"], "sulfites": ["sulphites"], "sulfite": ["sulphites"], "sulphite": ["sulphites"],
}
_ARTICLES = ("the ", "a ", "an ", "our ", "my ")


def _allergen_names(names: list[str]) -> list[str]:
    """The user's allergens as EU-14 names. An unknown word is an error: for allergies we never guess."""
    found: list[str] = []
    for name in names:
        key = _clean(name)
        matches = [key] if key in EU14 else _ALLERGEN_WORDS.get(key, [])
        if not matches:
            raise ValueError(f"Unknown allergen '{name}'. Use the EU-14 names: {', '.join(EU14)}.")
        found += [m for m in matches if m not in found]
    return found


def _words(text: str) -> str:
    """Lower case, punctuation gone: "Chirpan-style meatballs" -> "chirpan style meatballs"."""
    return " ".join(re.sub(r"[\W_]+", " ", text.lower()).split())


def _recipe_fronts() -> list[dict]:
    """The front matter of every recipe file. Read on every call, so a new recipe shows without a restart."""
    fronts = []
    for path in sorted((DATA_DIR / "recipes").glob("*.md")):
        match = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
        if not path.name.startswith("_") and match:
            fronts.append(yaml.safe_load(match.group(1)))
    return fronts


def _find_recipe(query: str, fronts: list[dict]) -> dict:
    """By id, title or alias. A part of a name ("yahnia") works when only one recipe fits; if several do, we say so."""
    names = {f["id"]: [_words(n) for n in [f["id"], f["title"], *(f.get("aliases") or [])]] for f in fronts}
    q = _words(query)
    for q in dict.fromkeys([q, next((q[len(a):] for a in _ARTICLES if q.startswith(a)), q)]):  # as written, then without "the"
        exact = [f for f in fronts if q in names[f["id"]]]
        partial = [f for f in fronts if any(f" {q} " in f" {n} " for n in names[f["id"]])]
        found = exact or partial
        if found:
            break
    if len(found) == 1 and q:
        return found[0]
    if found:
        raise ValueError(f"'{query}' fits several recipes: {'; '.join(f['title'] for f in found)}. Which one?")
    raise ValueError(f"No recipe called '{query}' in our collection.")


def check_allergens(recipes: list[str], allergens: list[str], diet: str | None = None) -> dict:
    """Which of the user's allergens does each recipe list? Reads the recipe files, so it never guesses.
    With no allergens and no diet it just reports what each recipe lists (the model may leave them out when
    the user only asks "does it contain ...").

    One result per recipe: a recipe we can't find, or a name that fits several, is an error entry for that recipe
    only. The allergen list is what the recipe file says; packaged ingredients can add others, so the caveat is always there.
    """
    if not recipes:
        raise ValueError("There are no recipes to check.")
    if diet not in (None, "vegetarian", "vegan"):
        raise ValueError(f"Unknown diet '{diet}'. Use vegetarian or vegan.")
    avoid = _allergen_names(allergens)

    fronts, results = _recipe_fronts(), []
    for query in recipes:
        try:
            front = _find_recipe(query, fronts)
        except ValueError as e:
            results.append({"query": query, "error": str(e)})
            continue
        listed = list(front.get("allergens") or [])
        contains = [a for a in avoid if a in listed]
        result = {"recipe": front["title"], "id": front["id"], "contains": contains, "listed_allergens": listed}
        if diet:
            result["diet_ok"] = bool(front.get(diet))
        # nothing to avoid and no diet: we only report what the recipe lists, there is no yes or no to give
        result["ok"] = (not contains and result.get("diet_ok", True)) if (avoid or diet) else None
        results.append(result)
    return {
        "avoiding": avoid,
        "diet": diet,
        "results": results,
        "caveat": "Based on the allergens listed in our recipe files. Packaged ingredients (stock, filo, sauces) can contain "
                  "others: check the label. For a serious allergy, check with a doctor.",
    }


def _same_ingredient(a: str, b: str) -> bool:
    """"potatoes" = "potato", "flour" = "wheat flour". Known aliases first, then the plural endings."""

    def forms(name: str) -> set[str]:
        for spelling in _spellings(name):
            if spelling in _CANONICAL:
                return set(_spellings(_CANONICAL[spelling]))
        return set(_spellings(name))

    return bool(forms(a) & forms(b))


def _amount_in(amount: float, from_unit: str, to_unit: str, ingredient: str) -> float | None:
    """The amount in another unit, or None when we can't convert it (we never guess)."""
    try:
        return convert_units(amount, from_unit, to_unit, ingredient)["amount"]
    except ValueError:
        return None


def check_pantry(ingredients: list[Ingredient]) -> dict:
    """Does the user have enough of each ingredient at home? Compares with the pantry, in the recipe's unit.

    Per ingredient: "enough", "short" (some at home, not enough), "missing" (none at home) or "unknown"
    (we can't compare the units, e.g. a cup of an ingredient whose weight we don't know). The same
    ingredient listed twice is added up first, so it isn't counted against the pantry twice.
    """
    if not ingredients:
        raise ValueError("There are no ingredients to check.")

    needs: list[Ingredient] = []  # one entry per ingredient, duplicates added up when their units convert
    for ing in ingredients:
        _check_amount(ing["amount"])
        for need in needs:
            more = _amount_in(ing["amount"], ing["unit"], need["unit"], need["name"]) if _same_ingredient(ing["name"], need["name"]) else None
            if more is not None:
                need["amount"] = _round(need["amount"] + more)
                break
        else:
            needs.append(dict(ing))

    pantry = get_pantry()
    items = []
    for need in needs:
        unit = need["unit"]
        item: dict = {"name": need["name"], "needed": {"amount": need["amount"], "unit": unit}}
        rows = [row for row in pantry if _same_ingredient(row["name"], need["name"])]
        have, unclear = 0.0, []
        for row in rows:
            converted = _amount_in(row["amount"], row["unit"], unit, need["name"])
            if converted is None:
                unclear.append(f'{row["amount"]:g} {row["unit"]}')
            else:
                have += converted
        if not rows:
            item["status"], item["short_by"] = "missing", {"amount": need["amount"], "unit": unit}
        elif unclear and have == 0:
            item["status"] = "unknown"
            item["note"] = f"At home: {', '.join(unclear)}. Can't compare that with {unit} without more data."
        else:
            item["have"] = {"amount": _round(have), "unit": unit}
            if have + 0.01 >= need["amount"]:  # 0.01: the conversions are rounded to 2 decimals
                item["status"] = "enough"
            else:
                item["status"] = "short"
                item["short_by"] = {"amount": _round(need["amount"] - have), "unit": unit}
            if unclear:
                item["note"] = f"Not counted (units we can't compare): {', '.join(unclear)}."
        items.append(item)

    statuses = {item["status"] for item in items}
    if statuses & {"missing", "short"}:
        can_cook = False       # one missing ingredient is enough to say no, whatever the unknown ones are
    else:
        can_cook = None if "unknown" in statuses else True  # None = we can't tell
    return {
        "can_cook": can_cook,
        "missing": [i["name"] for i in items if i["status"] == "missing"],
        "short": [i["name"] for i in items if i["status"] == "short"],
        "items": items,
    }
