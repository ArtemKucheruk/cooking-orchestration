"""Retrieval part: vector search over the recipes in Chroma (one chunk = one whole recipe, D6).

    python -m app.retrieval.build_index                     # once, and after recipes change
    python -m app.retrieval.retriever "vegan dish under 30 minutes"

The index is loaded once per process (loading the embedding model is the slow part).
"""

import sys
from functools import lru_cache

import chromadb
from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.vector_stores import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.vector_stores.chroma import ChromaVectorStore

from app.contracts import Chunk, Filters
from app.retrieval.build_index import CHROMA_DIR, COLLECTION, allergen_key, embed_model

KNOWN_FILTERS = {"vegetarian", "vegan", "max_total_min", "exclude_allergens"}


@lru_cache(maxsize=1)
def _index() -> VectorStoreIndex:
    # must be the same model as in build_index, or the question vectors don't match the chunk vectors
    Settings.embed_model = embed_model()
    Settings.llm = None
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        collection = client.get_collection(COLLECTION)
    except Exception as e:
        raise RuntimeError("No recipe index yet: run `python -m app.retrieval.build_index` first.") from e
    return VectorStoreIndex.from_vector_store(ChromaVectorStore(chroma_collection=collection))


def _to_metadata_filters(filters: Filters | None) -> MetadataFilters | None:
    if not filters:
        return None
    unknown = set(filters) - KNOWN_FILTERS
    if unknown:   # contract: never drop a diet/allergen filter silently
        raise ValueError(f"Unknown filter(s): {sorted(unknown)}")
    rules = []
    if filters.get("vegetarian"):
        rules.append(MetadataFilter(key="vegetarian", value=1, operator=FilterOperator.EQ))
    if filters.get("vegan"):
        rules.append(MetadataFilter(key="vegan", value=1, operator=FilterOperator.EQ))
    if filters.get("max_total_min"):
        rules.append(MetadataFilter(key="total_min", value=int(filters["max_total_min"]), operator=FilterOperator.LTE))
    for a in filters.get("exclude_allergens") or []:
        # recipes without the allergen have no has_<x> key; Chroma's $ne keeps them
        rules.append(MetadataFilter(key=allergen_key(a), value=1, operator=FilterOperator.NE))
    return MetadataFilters(filters=rules) if rules else None


def retrieve(query: str, filters: Filters | None = None, top_k: int = 2) -> list[Chunk]:
    # top_k = number of whole recipes. 2 found the right dish 10/11 in the experiment; D5: the router
    # should pass 1 for a one-dish question and 3 for a "which dishes ..." question.
    retriever = _index().as_retriever(similarity_top_k=top_k, filters=_to_metadata_filters(filters))
    return [
        {
            "chunk_id": r.node.node_id,
            "recipe_id": r.node.metadata["recipe_id"],
            "section": r.node.metadata["section"],
            "title": r.node.metadata["title"],
            "text": r.node.get_content(),
            "score": round(float(r.score), 4),   # higher is better
        }
        for r in retriever.retrieve(query)
    ]


if __name__ == "__main__":
    for c in retrieve(" ".join(sys.argv[1:]) or "What do I need for syrnyky?"):
        print(f"{c['score']:.3f}  {c['recipe_id']:<26} {c['section']}")
