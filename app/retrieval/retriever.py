"""Retrieval part: search over the recipes in Chroma (one chunk = one whole recipe, D6).

    python -m app.retrieval.build_index                     # once, and after recipes change
    python -m app.retrieval.retriever "vegan dish under 30 minutes"
    python -m app.retrieval.compare                         # measures the steps below, no LLM

retrieve() runs up to four steps; the switches below pick which ones (see app/retrieval/compare.py):
  1. vector search      bge-small embeddings in Chroma: finds recipes that *mean* the same as the question
  2. keyword search     BM25 over the same texts: finds exact rare words (dish names) the embeddings blur
     (hybrid)           the two lists are merged with reciprocal rank fusion (rank-based, so no score scaling)
  3. reranker           a cross-encoder reads question + recipe together and scores the shortlist again
  4. cut-off            keep the best recipe, drop the others the reranker scores below MIN_SCORE
                        (shkembe chorba no longer comes with an unrelated stew). It never empties the list:
                        open questions ("a quick dinner idea") score as low as dishes we don't have.
                        Only after the reranker: vector scores are all squeezed into 0.6-0.8.

The index and the models are loaded once per process (loading them is the slow part).
"""

import re
import sys
from functools import lru_cache

import chromadb
from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.vector_stores import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.vector_stores.chroma import ChromaVectorStore

from app.contracts import Chunk, Filters
from app.retrieval.allergens import to_eu14
from app.retrieval.build_index import CHROMA_DIR, COLLECTION, allergen_key, embed_model

KNOWN_FILTERS = {"vegetarian", "vegan", "max_total_min", "exclude_allergens"}

# --- switches: what the agent uses. Set from the numbers of app/retrieval/compare.py (8 Dec 2026,
# 26 answerable + 8 "not our recipe" questions). Vector only: right recipe 1st 21/26, top 2 24/26.
# Vector + bge reranker on 8 candidates: 24/26 and 25/26, but ~5.4 s more per question on CPU.
# Hybrid adds nothing on top of this reranker, so it stays off.
HYBRID = False                       # add BM25 keyword search to the vector search
RERANKER = "BAAI/bge-reranker-base"  # cross-encoder model name, or None for no reranking
MIN_SCORE = 0.05      # extra recipes below this are dropped; the lowest right recipe scored 0.098
POOL = 8              # how many candidates each search passes on to the fusion / reranker
RRF_K = 60            # reciprocal rank fusion constant (the usual value from the RRF paper)


# --- filters: one list of rules, used for Chroma (vector search) and in Python (keyword search) ---

def _rules(filters: Filters | None) -> list[tuple[str, str, int]]:
    """Checks the filters and turns them into (metadata key, operator, value) rules."""
    if not filters:
        return []
    unknown = set(filters) - KNOWN_FILTERS
    if unknown:   # contract: never drop a diet/allergen filter silently
        raise ValueError(f"Unknown filter(s): {sorted(unknown)}")
    rules = []
    if filters.get("vegetarian"):
        rules.append(("vegetarian", "==", 1))
    if filters.get("vegan"):
        rules.append(("vegan", "==", 1))
    if filters.get("max_total_min"):
        rules.append(("total_min", "<=", int(filters["max_total_min"])))
    allergens = filters.get("exclude_allergens") or []
    if isinstance(allergens, str):   # "nuts" on its own would be looped over letter by letter
        allergens = [allergens]
    # map "nuts" / "walnuts" / "dairy" to the EU-14 names the recipes use; an unknown name raises,
    # because a key no recipe has (has_nuts) would make != keep every recipe
    for eu in dict.fromkeys(e for a in allergens for e in to_eu14(a)):
        # recipes without the allergen have no has_<x> key, and != keeps them
        rules.append((allergen_key(eu), "!=", 1))
    return rules


_OPERATORS = {"==": FilterOperator.EQ, "<=": FilterOperator.LTE, "!=": FilterOperator.NE}


def _to_metadata_filters(filters: Filters | None) -> MetadataFilters | None:
    rules = [MetadataFilter(key=k, value=v, operator=_OPERATORS[op]) for k, op, v in _rules(filters)]
    return MetadataFilters(filters=rules) if rules else None


def _passes(metadata: dict, rules: list[tuple[str, str, int]]) -> bool:
    """The same rules in Python, for the keyword search (tests check it agrees with Chroma)."""
    for key, op, value in rules:
        have = metadata.get(key)
        if op == "==" and have != value:
            return False
        if op == "<=" and (have is None or have > value):
            return False
        if op == "!=" and have == value:
            return False
    return True


# --- 1. vector search ---

@lru_cache(maxsize=1)
def _collection():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        return client.get_collection(COLLECTION)
    except Exception as e:
        raise RuntimeError("No recipe index yet: run `python -m app.retrieval.build_index` first.") from e


@lru_cache(maxsize=1)
def _index() -> VectorStoreIndex:
    # must be the same model as in build_index, or the question vectors don't match the chunk vectors
    Settings.embed_model = embed_model()
    Settings.llm = None
    return VectorStoreIndex.from_vector_store(ChromaVectorStore(chroma_collection=_collection()))


def _chunk(chunk_id: str, metadata: dict, text: str, score: float) -> Chunk:
    return {
        "chunk_id": chunk_id,
        "recipe_id": metadata["recipe_id"],
        "section": metadata["section"],
        "title": metadata["title"],
        "text": text,
        "score": round(float(score), 4),   # higher is better
    }


def _vector(query: str, filters: Filters | None, n: int) -> list[Chunk]:
    retriever = _index().as_retriever(similarity_top_k=n, filters=_to_metadata_filters(filters))
    return [_chunk(r.node.node_id, r.node.metadata, r.node.get_content(), r.score) for r in retriever.retrieve(query)]


# --- 2. keyword search (BM25) and the merge ---

def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())   # \w keeps Cyrillic letters too


@lru_cache(maxsize=1)
def _keyword_index():
    from rank_bm25 import BM25Okapi
    # the same texts and metadata Chroma holds, so both searches always see the same recipes
    stored = _collection().get(include=["documents", "metadatas"])
    docs = list(zip(stored["ids"], stored["metadatas"], stored["documents"]))
    return BM25Okapi([_tokens(text) for _, _, text in docs]), docs


def _keyword(query: str, filters: Filters | None, n: int) -> list[Chunk]:
    rules = _rules(filters)
    bm25, docs = _keyword_index()
    scored = sorted(zip(bm25.get_scores(_tokens(query)), docs), key=lambda x: -x[0])
    # score 0 = no word in common: not a match, even if few recipes pass the filters
    hits = [(s, d) for s, d in scored if s > 0 and _passes(d[1], rules)]
    return [_chunk(i, m, t, s) for s, (i, m, t) in hits[:n]]


def _fuse(*ranked: list[Chunk]) -> list[Chunk]:
    """Reciprocal rank fusion: each list gives 1 / (60 + rank). Uses ranks only, so the cosine
    scores (0-1) and the BM25 scores (0-20+) never have to be put on one scale."""
    total, chunk = {}, {}
    for results in ranked:
        for rank, c in enumerate(results, start=1):
            total[c["recipe_id"]] = total.get(c["recipe_id"], 0) + 1 / (RRF_K + rank)
            chunk.setdefault(c["recipe_id"], c)
    order = sorted(total, key=lambda rid: -total[rid])
    return [{**chunk[rid], "score": round(total[rid], 4)} for rid in order]


# --- 3. reranker ---

@lru_cache(maxsize=2)
def _cross_encoder(name: str):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(name, max_length=512)   # 512 tokens: a whole recipe is ~450


def _rerank(query: str, chunks: list[Chunk], model: str) -> list[Chunk]:
    if not chunks:
        return []
    scores = _cross_encoder(model).predict([(query, c["text"]) for c in chunks], show_progress_bar=False)
    reranked = [{**c, "score": round(float(s), 4)} for c, s in zip(chunks, scores)]
    return sorted(reranked, key=lambda c: -c["score"])


# --- the function the agent calls ---

SWITCH = object()   # "use the switch at the top of the file"; None already means "off"


def retrieve(query: str, filters: Filters | None = None, top_k: int = 2, *,
             hybrid=SWITCH, reranker=SWITCH, min_score=SWITCH) -> list[Chunk]:
    """Top recipes for the question. top_k = number of whole recipes (D5: 1 for one dish, 3 for several).
    The keyword arguments override the switches above; compare.py uses them, the agent doesn't."""
    hybrid = HYBRID if hybrid is SWITCH else hybrid
    reranker = RERANKER if reranker is SWITCH else reranker
    min_score = MIN_SCORE if min_score is SWITCH else min_score

    pool = max(POOL, top_k) if (hybrid or reranker) else top_k
    found = _vector(query, filters, pool)
    if hybrid:
        found = _fuse(found, _keyword(query, filters, pool))
    if reranker:
        found = _rerank(query, found, reranker)
        if min_score is not None:
            # the best recipe always stays: vague questions ("a quick dinner idea" 0.004) score as low as
            # dishes we don't have (sushi <= 0.075), so no threshold can tell them apart. The cut-off only
            # drops the extra recipes the reranker finds unrelated; "not in our recipes" is the answer step's job.
            found = found[:1] + [c for c in found[1:] if c["score"] >= min_score]
    return found[:top_k]


if __name__ == "__main__":
    for c in retrieve(" ".join(sys.argv[1:]) or "What do I need for syrnyky?"):
        print(f"{c['score']:.3f}  {c['recipe_id']:<26} {c['section']}")
