"""Tests for the abroad-pantry tools.

    python -m pytest
"""

import asyncio
import csv
import json

import pytest
from fastmcp import Client

from app.mcp_server.server import mcp
from app.mcp_server import tools
from app.mcp_server.tools import convert_units, find_substitute, get_pantry, scale_recipe


# --- convert_units ---

@pytest.mark.parametrize(
    "amount, from_unit, to_unit, ingredient, expected",
    [
        (2, "kenyan glass", "ml", None, 500),
        (2, "faceted glass", "ml", None, 400),
        (1.5, "kg", "g", None, 1500),
        (1.5, "tea cup", "ml", None, 300),             # water in tarator
        (3, "cup", "g", "wheat flour", 375),           # Ryan's test question 5
        (3, "tea cup", "g", "wheat flour", 300),       # Ivayla's test question 5
        (300, "g", "tea cup", "wheat flour", 3),       # and back
        (2, "clove", "g", "garlic", 10),
        (300, "g", "piece", "onion", 2),
        (1, "tin", "cup", "coconut milk", 1.6),
        (0, "g", "kg", None, 0),
        (1, "ml", "l", None, 0.001),                   # small numbers don't become 0
        (4, "piece", "g", "potato", 600),              # Artem's borshch
        (8, "piece", "g", "matoke", 960),              # alias of green banana, Ryan's matoke
        (2, "piece", "g", "bay leaf", 0.4),
    ],
)
def test_convert(amount, from_unit, to_unit, ingredient, expected):
    assert convert_units(amount, from_unit, to_unit, ingredient)["amount"] == pytest.approx(expected)


def test_convert_accepts_other_spellings():
    assert convert_units(3, "Tea Cups", "grams", "Flour") == {"amount": 300, "unit": "g"}
    assert convert_units(2, "pieces", "g", "tomatoes") == {"amount": 240, "unit": "g"}


@pytest.mark.parametrize(
    "unit, expected_ml",
    [
        ("Ukrainian faceted glasses", 400),  # art-q5 as users write it (the model may keep "Ukrainian")
        ("ukrainian faceted glass", 400),
        ("hranchak", 400),                   # the spelling in Artem's recipe notes
        ("hranchak glass", 400),             # what gpt-oss-20b sent for "hranchak" (real run, 9 Dec)
        ("granchak", 400),
        ("kenyan drinking glass", 500),
    ],
)
def test_convert_home_unit_spellings(unit, expected_ml):
    assert convert_units(2, unit, "ml") == {"amount": expected_ml, "unit": "ml"}


def test_longer_glass_names_still_ask_which_glass():
    # a name that ends in "glass" must not make a plain "glass" pick one: still the "choose one" error
    with pytest.raises(ValueError, match="choose one of: kenyan glass, faceted glass"):
        convert_units(2, "glass", "ml")


@pytest.mark.parametrize(
    "args, message",
    [
        ((-1, "g", "kg"), "0 or more"),
        ((float("nan"), "g", "kg"), "0 or more"),
        ((1, "bucket", "g"), "Unknown unit 'bucket'"),
        ((2, "glasses", "ml"), "choose one of: kenyan glass, faceted glass"),
        ((1, "spoon", "ml"), "choose one of: tsp, tbsp"),
        ((2, "spoons", "g", "sugar"), "choose one of: tsp, tbsp"),
        ((1, "cup", "g"), "give the ingredient"),
        ((1, "piece", "g"), "give the ingredient"),
        ((1, "cup", "g", "chocolate"), "weight of 'chocolate'"),    # never guess a weight
        ((1, "piece", "g", "pumpkin"), "'piece' of 'pumpkin'"),
    ],
)
def test_convert_bad_input(args, message):
    with pytest.raises(ValueError, match=message):
        convert_units(*args)


# --- scale_recipe ---

def test_scale_pilau_from_6_to_2():  # Ryan's test question 4
    scaled = scale_recipe(
        [{"amount": 3, "unit": "cup", "name": "basmati rice"}, {"amount": 1000, "unit": "g", "name": "beef"}], 6, 2
    )
    assert scaled == [
        {"amount": 1, "unit": "cup", "name": "basmati rice"},
        {"amount": 333.33, "unit": "g", "name": "beef"},
    ]


def test_scale_keeps_exact_number_and_adds_note():
    egg = {"amount": 3, "unit": "piece", "name": "egg"}
    assert scale_recipe([egg], 6, 3) == [{**egg, "amount": 1.5, "note": "Not a whole number: use 1 or 2."}]
    assert scale_recipe([egg], 6, 1)[0]["note"] == "Less than one: use a part of it."
    assert "note" not in scale_recipe([egg], 6, 4)[0]


def test_scale_no_note_for_measured_units():
    assert "note" not in scale_recipe([{"amount": 1, "unit": "tbsp", "name": "paprika"}], 4, 2)[0]
    # "spoon" can't be converted (tsp or tbsp?), but half a spoon is still fine to measure
    assert "note" not in scale_recipe([{"amount": 1, "unit": "spoon", "name": "salt"}], 4, 2)[0]


def test_scale_works_for_units_we_do_not_know():
    assert scale_recipe([{"amount": 2, "unit": "sprig", "name": "thyme"}], 2, 4)[0]["amount"] == 4


@pytest.mark.parametrize("from_servings, to_servings", [(0, 2), (4, 0), (4, -1)])
def test_scale_bad_servings(from_servings, to_servings):
    with pytest.raises(ValueError, match="1 or more"):
        scale_recipe([{"amount": 1, "unit": "g", "name": "salt"}], from_servings, to_servings)


def test_scale_bad_ingredients():
    with pytest.raises(ValueError, match="no ingredients"):
        scale_recipe([], 4, 2)
    with pytest.raises(ValueError, match="0 or more"):
        scale_recipe([{"amount": -1, "unit": "g", "name": "salt"}], 4, 2)


# --- find_substitute ---

@pytest.mark.parametrize(
    "ingredient, expected",
    [
        ("sirene", "feta"),                # Ivayla's test question 3
        ("Sirene ", "feta"),
        ("сирене", "feta"),
        ("sukuma wiki", "kale"),           # Ryan's test question 3
        ("collard greens", "kale"),
        ("unga wa mahindi", "polenta"),
    ],
)
def test_substitute(ingredient, expected):
    [result] = find_substitute(ingredient)
    assert expected in result["substitute"]
    assert result["store"]


@pytest.mark.parametrize("ingredient", ["dragon fruit", ""])
def test_substitute_never_invents(ingredient):
    with pytest.raises(ValueError, match="No substitute"):
        find_substitute(ingredient)


# --- pantry ---

def test_pantry_shows_changes_without_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    file = tmp_path / "pantry.csv"
    file.write_text("amount,unit,name\n2,piece,egg\n", encoding="utf-8")
    assert get_pantry() == [{"amount": 2, "unit": "piece", "name": "egg"}]
    file.write_text("amount,unit,name\n", encoding="utf-8")
    assert get_pantry() == []


# --- shared tables: a name used twice would silently overwrite the first one ---

@pytest.mark.parametrize(
    "filename, column",
    [("units.csv", "unit"), ("ingredient-weights.csv", "canonical_name"), ("substitutes.csv", "canonical_name")],
)
def test_no_name_twice(filename, column):
    with (tools.DATA_DIR / filename).open(encoding="utf-8", newline="") as f:
        names = [name for row in csv.DictReader(f) for name in set(tools._names(row, column))]
    assert sorted(names) == sorted(set(names))


def test_no_piece_twice():
    with (tools.DATA_DIR / "piece-weights.csv").open(encoding="utf-8", newline="") as f:
        keys = [(row["unit"], name) for row in csv.DictReader(f) for name in set(tools._names(row, "canonical_name"))]
    assert sorted(keys) == sorted(set(keys))


# --- through MCP, like the agent does it ---

def call(name, args):
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool(name, args, raise_on_error=False)

    return asyncio.run(run())


def test_mcp_lists_tools_with_descriptions():
    async def run():
        async with Client(mcp) as client:
            return await client.list_tools()

    found = {t.name: t for t in asyncio.run(run())}
    assert {"convert_units", "scale_recipe", "find_substitute"} <= set(found)
    assert all(t.description for t in found.values())


def test_mcp_calls_tools():
    result = call("convert_units", {"amount": 3, "from_unit": "tea cup", "to_unit": "g", "ingredient": "flour"})
    assert result.structured_content == {"amount": 300, "unit": "g"}

    egg = {"amount": 3, "unit": "piece", "name": "egg"}
    result = call("scale_recipe", {"ingredients": [egg], "from_servings": 6, "to_servings": 3})
    assert result.structured_content["result"][0]["amount"] == 1.5

    result = call("find_substitute", {"ingredient": "sirene"})
    assert result.structured_content["result"][0]["substitute"] == "feta"


def test_mcp_reads_pantry():
    async def run():
        async with Client(mcp) as client:
            return await client.read_resource("pantry://inventory")

    assert json.loads(asyncio.run(run())[0].text) == get_pantry()


def test_mcp_returns_readable_error():
    result = call("convert_units", {"amount": 1, "from_unit": "cup", "to_unit": "g", "ingredient": "chocolate"})
    assert result.is_error
    assert "weight of 'chocolate'" in result.content[0].text

    result = call("find_substitute", {"ingredient": "dragon fruit"})
    assert result.is_error
    assert "No substitute" in result.content[0].text
