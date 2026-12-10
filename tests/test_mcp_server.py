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


# --- check_pantry ---

def ing(amount, unit, name):
    return {"amount": amount, "unit": unit, "name": name}


@pytest.fixture
def pantry(tmp_path, monkeypatch):
    """A small pantry of our own, so these tests don't depend on the demo data."""
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)

    def stock(*rows):
        lines = ["amount,unit,name"] + [f"{amount},{unit},{name}" for amount, unit, name in rows]
        (tmp_path / "pantry.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return stock


def status_of(result):
    return {item["name"]: item["status"] for item in result["items"]}


def test_check_pantry_enough_short_missing(pantry):
    pantry((1, "kg", "potato"), (4, "piece", "egg"))
    result = tools.check_pantry([ing(1, "kg", "potato"), ing(6, "piece", "egg"), ing(200, "g", "feta")])
    assert status_of(result) == {"potato": "enough", "egg": "short", "feta": "missing"}
    assert result["can_cook"] is False
    assert result["short"] == ["egg"] and result["missing"] == ["feta"]
    egg = result["items"][1]
    assert egg["have"] == {"amount": 4, "unit": "piece"} and egg["short_by"] == {"amount": 2, "unit": "piece"}


def test_check_pantry_can_cook_when_everything_is_there(pantry):
    pantry((1, "kg", "potato"), (500, "ml", "vegetable oil"))
    result = tools.check_pantry([ing(500, "g", "potatoes"), ing(3, "tbsp", "oil")])
    assert result["can_cook"] is True and result["missing"] == [] and result["short"] == []


def test_check_pantry_converts_units_and_knows_other_names(pantry):
    pantry((1, "kg", "wheat flour"))
    # 4 faceted glasses of "flour" = 800 ml x 0.5 g/ml = 400 g. At home: 1 kg of "wheat flour" = 10 glasses.
    [item] = tools.check_pantry([ing(4, "faceted glass", "flour")])["items"]
    assert item["status"] == "enough" and item["have"] == {"amount": 10, "unit": "faceted glass"}


def test_check_pantry_adds_up_the_same_ingredient_listed_twice(pantry):
    pantry((250, "g", "wheat flour"))
    # 2 cups (250 g) in the dough + 100 g for the table: 350 g needed, 250 g at home
    result = tools.check_pantry([ing(2, "cup", "flour"), ing(100, "g", "wheat flour")])
    [item] = result["items"]
    assert item["status"] == "short" and item["short_by"] == {"amount": 0.8, "unit": "cup"}


def test_check_pantry_adds_up_several_pantry_rows(pantry):
    pantry((200, "g", "wheat flour"), (1, "cup", "flour"))
    [item] = tools.check_pantry([ing(300, "g", "flour")])["items"]
    assert item["status"] == "enough" and item["have"]["amount"] == 325


def test_check_pantry_a_bulb_of_garlic_counts_as_cloves(pantry):
    pantry((1, "piece", "garlic bulb"))
    assert status_of(tools.check_pantry([ing(8, "clove", "garlic")])) == {"garlic": "enough"}
    assert status_of(tools.check_pantry([ing(12, "clove", "garlic")])) == {"garlic": "short"}


def test_check_pantry_never_guesses_units_it_cannot_compare(pantry):
    pantry((2, "tin", "kidney beans"))
    result = tools.check_pantry([ing(300, "g", "kidney beans")])
    [item] = result["items"]
    assert item["status"] == "unknown" and "2 tin" in item["note"]
    assert result["can_cook"] is None       # we can't tell, so not True and not False


def test_check_pantry_a_missing_ingredient_beats_an_unknown_one(pantry):
    pantry((2, "tin", "kidney beans"))
    assert tools.check_pantry([ing(300, "g", "kidney beans"), ing(1, "piece", "lemon")])["can_cook"] is False


def test_check_pantry_does_not_mix_up_similar_names(pantry):
    pantry((1, "l", "coconut milk"))
    assert status_of(tools.check_pantry([ing(200, "ml", "milk")])) == {"milk": "missing"}


def test_check_pantry_empty_pantry_and_bad_input(pantry):
    pantry()
    assert tools.check_pantry([ing(1, "piece", "egg")])["can_cook"] is False
    with pytest.raises(ValueError, match="no ingredients"):
        tools.check_pantry([])
    with pytest.raises(ValueError, match="0 or more"):
        tools.check_pantry([ing(-1, "g", "salt")])


def test_check_pantry_works_on_the_demo_pantry():
    # data/pantry.csv has 1 kg potato, 3 onions, 4 eggs, 1 kg flour, oil: what varenyky with potato needs
    result = tools.check_pantry([ing(1, "kg", "potatoes"), ing(2, "piece", "onion"), ing(4, "faceted glass", "flour")])
    assert result["can_cook"] is True


# --- check_equipment ---

@pytest.fixture
def kitchen(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)

    def stock(*names):
        (tmp_path / "kitchen.csv").write_text("\n".join(["name", *names]) + "\n", encoding="utf-8")

    return stock


def test_check_equipment_have_and_missing_with_workaround(kitchen):
    kitchen("hob", "pot", "whisk")
    result = tools.check_equipment(["oven", "saucepan", "whisk"])
    assert {i["name"]: i["status"] for i in result["items"]} == {"oven": "missing", "saucepan": "have", "whisk": "have"}
    assert result["can_cook"] is False and result["missing"] == ["oven"]
    assert "frying pan" in result["items"][0]["workaround"]      # from data/equipment.csv


def test_check_equipment_knows_other_names(kitchen):
    kitchen("skillet", "stove")                     # what the student calls them
    result = tools.check_equipment(["frying pan", "hob", "Pan"])
    assert result["can_cook"] is True
    assert [i["name"] for i in result["items"]] == ["frying pan", "hob"]   # "Pan" is the frying pan again: checked once


def test_check_equipment_never_guesses_unknown_equipment(kitchen):
    kitchen("hob")
    result = tools.check_equipment(["wok", "hob"])
    wok = result["items"][0]
    assert wok["status"] == "unknown" and "not in our equipment table" in wok["note"]
    assert result["can_cook"] is None               # we can't tell
    assert tools.check_equipment(["wok", "oven"])["can_cook"] is False   # a missing one still decides


def test_check_equipment_missing_without_a_workaround_has_no_workaround_field(kitchen):
    kitchen("hob")
    [item] = tools.check_equipment(["knife"])["items"]
    assert item == {"name": "knife", "status": "missing"}


def test_check_equipment_empty_kitchen_and_bad_input(kitchen):
    kitchen()
    assert tools.check_equipment(["hob"])["can_cook"] is False
    with pytest.raises(ValueError, match="no equipment"):
        tools.check_equipment([])


def test_check_equipment_demo_kitchen_has_no_oven():
    # data/kitchen.csv is a student kitchen without an oven: the case the workaround is for
    result = tools.check_equipment(["saucepan", "oven"])
    assert result["missing"] == ["oven"] and result["items"][0]["status"] == "have"


def test_every_demo_kitchen_item_is_in_the_equipment_table():
    assert [name for name in tools.get_kitchen() if tools._equipment_name(name) is None] == []


def test_mcp_check_equipment_and_its_error():
    result = call("check_equipment", {"equipment": ["hob", "oven"]})
    assert result.structured_content["missing"] == ["oven"]
    assert call("check_equipment", {"equipment": []}).is_error


# --- check_allergens ---

@pytest.fixture
def recipes(tmp_path, monkeypatch):
    """Three tiny recipe files of our own."""
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    folder = tmp_path / "recipes"
    folder.mkdir()
    files = {
        "a-cake.md": "id: a-cake\ntitle: Honey cake\naliases: [medovik, layered cake]\nvegetarian: true\nvegan: false\nallergens: [gluten, eggs, milk]",
        "a-stew.md": "id: a-stew\ntitle: Potato stew\naliases: [yahnia]\nvegetarian: true\nvegan: true\nallergens: []",
        "a-balls.md": "id: a-balls\ntitle: Meatballs with potatoes\nvegetarian: false\nvegan: false\nallergens: [eggs]",
        "b-balls.md": "id: b-balls\ntitle: Pork meatballs\nvegetarian: false\nvegan: false\nallergens: [gluten]",
        "_template.md": "id: <your id>\ntitle: <English title>",   # the template must be skipped
    }
    for name, front in files.items():
        (folder / name).write_text(f"---\n{front}\n---\n## About\nx\n", encoding="utf-8")


def test_check_allergens_finds_what_the_recipe_lists(recipes):
    result = tools.check_allergens(["honey cake"], ["eggs", "fish"])
    [cake] = result["results"]
    assert cake["contains"] == ["eggs"] and cake["ok"] is False and cake["listed_allergens"] == ["gluten", "eggs", "milk"]
    assert tools.check_allergens(["yahnia"], ["eggs"])["results"][0]["ok"] is True
    assert "label" in result["caveat"]


def test_check_allergens_finds_recipes_by_id_alias_or_part_of_the_name(recipes):
    for query in ["a-cake", "Medovik", "the layered cake", "HONEY CAKE", "honey"]:
        assert tools.check_allergens([query], ["milk"])["results"][0]["id"] == "a-cake", query


def test_check_allergens_says_when_a_name_fits_several_recipes(recipes):
    [result] = tools.check_allergens(["meatballs"], ["eggs"])["results"]
    assert "several recipes" in result["error"] and "Pork meatballs" in result["error"]
    assert "ok" not in result                      # no answer is better than a guess


def test_check_allergens_one_unknown_dish_does_not_hide_the_others(recipes):
    results = tools.check_allergens(["sushi", "yahnia"], ["eggs"])["results"]
    assert "No recipe called 'sushi'" in results[0]["error"] and results[1]["ok"] is True


def test_check_allergens_knows_everyday_words_for_allergens(recipes):
    assert set(tools.check_allergens(["a-cake"], ["Dairy", "wheat"])["results"][0]["contains"]) == {"gluten", "milk"}
    assert tools.check_allergens(["a-cake"], ["nuts"])["avoiding"] == ["tree nuts", "peanuts"]
    assert tools.check_allergens(["a-cake"], ["egg"])["avoiding"] == ["eggs"]


def test_check_allergens_never_guesses_an_allergen_name(recipes):
    with pytest.raises(ValueError, match="Unknown allergen 'gluton'"):
        tools.check_allergens(["a-cake"], ["gluton"])


def test_check_allergens_diet(recipes):
    results = tools.check_allergens(["yahnia", "a-balls"], [], diet="vegan")["results"]
    assert [r["diet_ok"] for r in results] == [True, False] and [r["ok"] for r in results] == [True, False]
    assert tools.check_allergens(["a-cake"], ["eggs"], diet="vegetarian")["results"][0]["diet_ok"] is True   # but it has eggs
    assert tools.check_allergens(["a-cake"], ["eggs"], diet="vegetarian")["results"][0]["ok"] is False


def test_check_allergens_without_allergens_or_diet_just_shows_what_the_recipe_lists(recipes):
    [cake] = tools.check_allergens(["honey cake"], [])["results"]
    assert cake["listed_allergens"] == ["gluten", "eggs", "milk"] and cake["contains"] == []
    assert cake["ok"] is None                       # nothing was asked, so no yes or no


def test_check_allergens_bad_input(recipes):
    with pytest.raises(ValueError, match="no recipes"):
        tools.check_allergens([], ["eggs"])
    with pytest.raises(ValueError, match="Unknown diet"):
        tools.check_allergens(["a-cake"], [], diet="keto")


def test_check_allergens_on_our_recipes_dan_q1_and_iva_q4():
    # the two questions that failed on a router filter: the dish is looked up by name, nothing filters it out
    [banitsa] = tools.check_allergens(["banitsa"], ["eggs"])["results"]
    assert banitsa["contains"] == ["eggs"] and banitsa["ok"] is False
    yahnia, meatballs = tools.check_allergens(["yahnia", "Chirpan-style meatballs"], [], diet="vegan")["results"]
    assert yahnia["ok"] is True and meatballs["diet_ok"] is False


def test_our_recipes_only_use_the_eu14_allergen_names():
    names = {a for front in tools._recipe_fronts() for a in front.get("allergens") or []}
    assert names <= set(tools.EU14)


def test_mcp_check_allergens_and_its_error():
    result = call("check_allergens", {"recipes": ["banitsa"], "allergens": ["eggs"]})
    assert result.structured_content["results"][0]["contains"] == ["eggs"]
    result = call("check_allergens", {"recipes": ["banitsa"], "allergens": ["gluton"]})
    assert result.is_error and "Unknown allergen" in result.content[0].text


# --- shared tables: a name used twice would silently overwrite the first one ---

@pytest.mark.parametrize(
    "filename, column",
    [
        ("units.csv", "unit"),
        ("ingredient-weights.csv", "canonical_name"),
        ("substitutes.csv", "canonical_name"),
        ("equipment.csv", "equipment"),
    ],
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
    assert {"convert_units", "scale_recipe", "find_substitute", "check_pantry"} <= set(found)
    assert all(t.description for t in found.values())


def test_mcp_calls_tools():
    result = call("convert_units", {"amount": 3, "from_unit": "tea cup", "to_unit": "g", "ingredient": "flour"})
    assert result.structured_content == {"amount": 300, "unit": "g"}

    egg = {"amount": 3, "unit": "piece", "name": "egg"}
    result = call("scale_recipe", {"ingredients": [egg], "from_servings": 6, "to_servings": 3})
    assert result.structured_content["result"][0]["amount"] == 1.5

    result = call("find_substitute", {"ingredient": "sirene"})
    assert result.structured_content["result"][0]["substitute"] == "feta"


def test_mcp_check_pantry_and_its_error():
    result = call("check_pantry", {"ingredients": [{"amount": 1, "unit": "kg", "name": "potatoes"}]})
    assert result.structured_content["can_cook"] is True and result.structured_content["items"][0]["status"] == "enough"

    result = call("check_pantry", {"ingredients": []})
    assert result.is_error and "no ingredients" in result.content[0].text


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
