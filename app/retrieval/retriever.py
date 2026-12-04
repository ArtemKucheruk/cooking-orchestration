"""Retrieval part. FAKE for now: returns a fixed chunk.

Round 1 (owner: retrieval pair): load data/recipes with LlamaIndex, embed with
BAAI/bge-small-en-v1.5, store in Chroma, apply filters. Keep the signature.
"""

from app.contracts import Chunk, Filters

_FAKE_CHUNKS: list[Chunk] = [
    {
        "chunk_id": "fake-0",
        "recipe_id": "dan-potato-pancakes",
        "section": "ingredients",
        "title": "Potato pancakes",
        "text": "- 800 g | potato\n- 1 piece | egg\n- 2 tbsp | wheat flour",
        "score": 0.82,
    },
    {
        "chunk_id": "fake-1",
        "recipe_id": "dan-potato-pancakes",
        "section": "steps",
        "title": "Potato pancakes",
        "text": "1. Grate the potatoes and squeeze out the water.\n2. Mix with egg and flour. Fry 4 minutes per side.",
        "score": 0.74,
    },
]


def retrieve(query: str, filters: Filters | None = None, top_k: int = 4) -> list[Chunk]:
    # TODO(retrieval): real vector search. Never drop a diet/allergen filter silently.
    return _FAKE_CHUNKS[:top_k]
