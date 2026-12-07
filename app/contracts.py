"""Shared interfaces between the four parts.

Every part returns data in these shapes, so we can build separately and plug the
real versions in later. Changing a shape needs an OK from the team on WhatsApp,
plus an entry in docs/decisions.md.

Signatures (the fakes live in each part's module):

    retrieve(query, filters=None, top_k=2)                      -> list[Chunk]
    convert_units(amount, from_unit, to_unit, ingredient=None)  -> Amount
    scale_recipe(ingredients, from_servings, to_servings)       -> list[ScaledIngredient]
    find_substitute(ingredient)                                 -> list[Substitute]
    agent(question)                                             -> AgentResult
"""

from typing import Literal, Optional

from typing_extensions import TypedDict  # pydantic (LLM tool schemas) rejects typing.TypedDict on Python < 3.12

Route = Literal["rag", "tool", "chat"]
Section = Literal["about", "ingredients", "steps", "notes"]
ChunkSection = Literal["about", "ingredients", "steps", "notes", "all"]   # "all" = a whole-recipe chunk (D6)


class Chunk(TypedDict):
    chunk_id: str          # changes between chunking strategies, never use it as a label
    recipe_id: str         # e.g. "dan-potato-pancakes"
    section: ChunkSection  # "all" now: one chunk = one whole recipe, so it holds every section (D6)
    title: str             # recipe title
    text: str
    score: float           # similarity, higher is better


class Filters(TypedDict, total=False):
    vegetarian: bool
    vegan: bool
    max_total_min: int
    exclude_allergens: list[str]   # EU-14 names, e.g. ["gluten", "milk"]


class Amount(TypedDict):
    amount: float
    unit: str


class Ingredient(TypedDict):
    amount: float
    unit: str
    name: str


class ScaledIngredient(Ingredient, total=False):
    note: str              # only for counted things that aren't whole, e.g. "Not a whole number: use 1 or 2."


class Substitute(TypedDict):
    substitute: str        # Belgian product
    store: str             # e.g. "Colruyt", "Delhaize", "any"
    note: str


class ToolCall(TypedDict):
    name: str
    args: dict
    result: object
    error: Optional[str]


class Telemetry(TypedDict):
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    ttft_ms: Optional[float]
    model: str


class AgentResult(TypedDict):
    answer: str
    route: Route
    chunks: list[Chunk]
    tool_calls: list[ToolCall]
    telemetry: Telemetry


class TestQuestion(TypedDict):
    id: str
    question: str
    expected_answer: str
    expected_route: Route
    recipe_id: Optional[str]     # label by recipe + section, not chunk_id
    section: Optional[Section]
