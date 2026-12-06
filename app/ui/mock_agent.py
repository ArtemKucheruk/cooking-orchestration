"""Mock agent so the UI can be built before the real agent exists.

Returns an AgentResult in the shapes from app/contracts.py, filled with text
from our own recipes and tool tables, so the page looks like the real thing.
In the UI, switch "Data" to "Live agent" to use app/agent/graph.py instead.
Delete this file once the real agent works.
"""

import random
import re
import time
from pathlib import Path

import yaml

from app.contracts import AgentResult, Chunk, Route, ToolCall

MODEL = "openai/gpt-oss-20b (mock)"
RECIPES_DIR = Path(__file__).resolve().parents[2] / "data" / "recipes"

# Shown as example buttons in the UI: (label, question)
EXAMPLES = [
    ("From our recipes", "How long does chapati dough rest before rolling?"),
    ("Find a dish", "Which of our dishes are vegan and ready in under 30 minutes?"),
    ("Swap an ingredient", "I can't find sukuma wiki in Belgium. What can I use instead?"),
    ("Scale a recipe", "The pilau is for 6 people. How much rice and beef do I need for 2?"),
    ("Convert a measure", "How many grams is 3 cups of flour?"),
    ("From Bulgaria", "What can I use instead of sirene for banitsa?"),
]


def _chunk(recipe_id: str, section: str, title: str, text: str, score: float) -> Chunk:
    return {"chunk_id": f"mock-{recipe_id}-{section}", "recipe_id": recipe_id, "section": section,
            "title": title, "text": text, "score": score}


def _call(name: str, args: dict, result: object, error: str | None = None) -> ToolCall:
    return {"name": name, "args": args, "result": result, "error": error}


# Checked in order; the first scenario with a matching word wins.
SCENARIOS = [
    {
        "words": ["sukuma"],
        "route": "tool",
        "answer": "Use kale (boerenkool / chou frisé). It's in season in autumn and winter, and Albert Heijn "
                  "sells it ready cut. Cook it 3 to 5 minutes, like sukuma. Out of season, spinach works, "
                  "but give it only 1 to 2 minutes.",
        "chunks": [],
        "tool_calls": [_call("find_substitute", {"ingredient": "sukuma wiki"}, [
            {"substitute": "kale (boerenkool / chou frisé)", "store": "supermarket; ready cut at Albert Heijn",
             "note": "cook 3-5 min like sukuma"},
            {"substitute": "spinach", "store": "any supermarket", "note": "out of season; cook only 1-2 min"},
        ])],
        "tokens": (1210, 71),
    },
    {
        "words": ["pilau"],
        "route": "rag",
        "answer": "For 2 people you need 1 cup of basmati rice and about 333 g of beef. The recipe is for 6, "
                  "with 3 cups of rice and 1 kg of beef, so everything is divided by 3.",
        "chunks": [
            _chunk("rya-pilau", "ingredients", "Spiced beef pilau",
                   "- 3 cup | basmati rice\n- 1 kg | beef | stewing beef, cubed\n- 2 piece | onion | sliced\n"
                   "- 4 clove | garlic | crushed\n- 2 tbsp | pilau masala | spice mix", 0.88),
            _chunk("rya-pilau", "about", "Spiced beef pilau",
                   "Rice cooked with beef and pilau masala (cumin, cardamom, cloves, cinnamon and black pepper). "
                   "Made all over Kenya for weddings, Christmas and big family meals.", 0.61),
        ],
        "tool_calls": [_call("scale_recipe", {
            "ingredients": [{"amount": 3, "unit": "cup", "name": "basmati rice"},
                            {"amount": 1, "unit": "kg", "name": "beef"}],
            "from_servings": 6, "to_servings": 2,
        }, [{"amount": 1.0, "unit": "cup", "name": "basmati rice"},
            {"amount": 0.33, "unit": "kg", "name": "beef"}])],
        "tokens": (2140, 88),
    },
    {
        "words": ["sirene", "banitsa", "feta"],
        "route": "rag",
        "answer": "Use feta: Aldi, Lidl (Milbona), Delhaize and Albert Heijn (Dodoni) all sell it. Feta is drier "
                  "than sirene, so add 2 extra tablespoons of yogurt to the filling.",
        "chunks": [
            _chunk("iva-banitsa", "notes", "Banitsa with sirene",
                   "In Belgium: for sirene use feta, sold at Aldi, Lidl (Milbona), Delhaize and Albert Heijn "
                   "(Dodoni). Feta is drier, so add 2 tbsp extra yogurt.", 0.84),
            _chunk("iva-banitsa", "ingredients", "Banitsa with sirene",
                   "- 400 g | filo pastry | ready-made sheets\n- 300 g | sirene | Bulgarian white brined cheese\n"
                   "- 4 piece | egg\n- 1 tea cup | yogurt | plain full-fat yogurt", 0.69),
        ],
        "tool_calls": [],
        "tokens": (1720, 62),
    },
    {
        "words": ["gram", "grams", "cup", "cups", "convert", "ml"],
        "route": "tool",
        "answer": "3 cups of flour is about 375 g. One metric cup is 250 ml, and a cup of flour weighs about 125 g.",
        "chunks": [],
        "tool_calls": [_call("convert_units",
                             {"amount": 3, "from_unit": "cup", "to_unit": "g", "ingredient": "wheat flour"},
                             {"amount": 375.0, "unit": "g"})],
        "tokens": (1090, 52),
    },
    {
        "words": ["vegan", "vegetarian", "quick", "30"],
        "route": "rag",
        "answer": "Two of our dishes are vegan and ready in under 30 minutes: ugali (25 min) and sukuma wiki "
                  "(25 min). They're eaten together, so that's a full meal.",
        "chunks": [
            _chunk("rya-ugali", "about", "Maize meal ugali",
                   "A stiff porridge of white maize flour, the everyday staple all over Kenya.", 0.72),
            _chunk("rya-sukuma-wiki", "about", "Collard greens with tomato",
                   "Collard greens fried with onion and tomato. The name means \"push the week\".", 0.70),
        ],
        "tool_calls": [],
        "tokens": (1580, 57),
    },
    {
        "words": ["chapati", "chapo"],
        "route": "rag",
        "answer": "Let the chapati dough rest for 30 minutes, covered, before you divide it into balls and roll "
                  "it out. Keep it covered so it doesn't dry out: it should end up softer than pizza dough.",
        "chunks": [
            _chunk("rya-chapati", "steps", "Chapati",
                   "2. Add the warm water bit by bit, then the 2 tbsp oil. Knead for 10 minutes until the dough "
                   "is soft and doesn't stick.\n3. Cover the dough and let it rest for 30 minutes.\n"
                   "4. Divide it into 8 balls.", 0.86),
            _chunk("rya-chapati", "notes", "Chapati",
                   "- The dough should be softer than pizza dough. Keep it covered so it doesn't dry out.", 0.74),
            _chunk("rya-mandazi", "steps", "Cardamom coconut doughnuts",
                   "3. Cover and let it rise for 60 minutes.\n4. Roll it out to about 1 cm thick.", 0.51),
            _chunk("iva-banitsa", "notes", "Banitsa with sirene",
                   "Keep the filo sheets you are not using under a damp towel.", 0.38),
        ],
        "tool_calls": [],
        "tokens": (1840, 64),
    },
    {
        "words": ["pantry", "cook with"],
        "route": "rag",
        "answer": "With what's in your kitchen you can make chapati (flour, sugar, oil and salt) or mandazi "
                  "(flour, sugar, yeast and coconut milk). For githeri you already have the kidney beans; "
                  "you'd only need the maize, or a tin of sweetcorn.",
        "chunks": [
            _chunk("rya-chapati", "ingredients", "Chapati",
                   "- 3 cup | wheat flour | all-purpose flour\n- 1 tsp | salt\n- 1 tbsp | sugar\n- 1 cup | water | warm\n"
                   "- 2 tbsp | vegetable oil | for the dough", 0.79),
            _chunk("rya-mandazi", "ingredients", "Cardamom coconut doughnuts",
                   "- 3 cup | wheat flour | all-purpose flour\n- 0.5 cup | sugar\n- 2 tsp | instant yeast\n"
                   "- 1 cup | coconut milk | warm", 0.74),
        ],
        "tool_calls": [],
        "tokens": (1930, 74),
    },
    {
        "words": ["thanks", "thank", "hello", "hi", "hey", "who are you"],
        "route": "chat",
        "answer": "Glad to help! Ask me about a dish from home, a unit conversion, or what to buy in a Belgian shop.",
        "chunks": [],
        "tool_calls": [],
        "tokens": (420, 28),
    },
]

# Anything else: show the "not in our recipes" case, which must not guess.
FALLBACK = {
    "route": "rag",
    "answer": "I couldn't find that in our recipes, so I won't guess. Try one of our dishes, like chapati, "
              "pilau or banitsa.",
    "chunks": [
        _chunk("rya-pilau", "about", "Spiced beef pilau", "Rice cooked with beef and pilau masala.", 0.31),
        _chunk("rya-matoke", "about", "Green banana stew", "Green cooking bananas stewed with onion and tomato.", 0.27),
    ],
    "tool_calls": [],
    "tokens": (1650, 41),
}

BASE_LATENCY_MS = {"rag": 1300, "tool": 1000, "chat": 450}


def _ingredients_scenario(question: str) -> dict | None:
    """'What are the ingredients for X?' for any of our dishes in data/recipes."""
    q = question.lower()
    if not re.search(r"\bingredients?\b|\bwhat do i need\b", q):
        return None
    for path in sorted(RECIPES_DIR.glob("*.md")):
        if path.name.startswith("_"):
            continue
        _, front, body = path.read_text(encoding="utf-8").split("---", 2)
        recipe = yaml.safe_load(front)
        names = [recipe["title"], recipe.get("home_name") or "", *(recipe.get("aliases") or [])]
        if not any(name and name.lower() in q for name in names):
            continue
        sections = {name.strip().lower(): text.strip() for name, _, text in
                    (block.partition("\n") for block in re.split(r"^## ", body, flags=re.M)[1:])}
        items = [line[2:].split("|")[1].strip() for line in sections.get("ingredients", "").splitlines() if "|" in line]
        listed = ", ".join(items[:-1]) + f" and {items[-1]}" if len(items) > 1 else "".join(items)
        return {
            "route": "rag",
            "answer": f"For {recipe['title']} (serves {recipe['servings']}) you need {listed}. "
                      "The full list with amounts is below.",
            "chunks": [_chunk(recipe["id"], "ingredients", recipe["title"], sections.get("ingredients", ""), 0.91),
                       _chunk(recipe["id"], "about", recipe["title"], sections.get("about", ""), 0.63)],
            "tool_calls": [],
            "tokens": (1700, 70),
        }
    return None


def _scenario(question: str) -> dict:
    ingredients = _ingredients_scenario(question)
    if ingredients:
        return ingredients
    q = question.lower()
    for scenario in SCENARIOS:
        if any(re.search(rf"\b{re.escape(word)}\b", q) for word in scenario["words"]):
            return scenario
    return FALLBACK


def mock_agent(question: str) -> AgentResult:
    scenario = _scenario(question)
    route: Route = scenario["route"]
    latency = BASE_LATENCY_MS[route] * random.uniform(0.85, 1.15)
    time.sleep(0.5)  # feel like a real call
    prompt_tokens, completion_tokens = scenario["tokens"]
    return {
        "answer": scenario["answer"],
        "route": route,
        "chunks": scenario["chunks"],
        "tool_calls": scenario["tool_calls"],
        "telemetry": {
            "prompt_tokens": prompt_tokens + random.randint(-40, 40),
            "completion_tokens": completion_tokens + random.randint(-5, 5),
            "latency_ms": round(latency, 1),
            "ttft_ms": round(latency * random.uniform(0.18, 0.26), 1),
            "model": MODEL,
        },
    }
