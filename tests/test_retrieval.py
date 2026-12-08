"""Checks the allergen filter (watch list FIX-1): "nuts" must really exclude the walnut dishes.

    python -m pytest tests

The last test searches the real index; it is skipped when chroma_db/ isn't built yet.
"""

import pytest

from app.retrieval.allergens import EU14, to_eu14
from app.retrieval.build_index import CHROMA_DIR, parse_recipe, recipe_files

WALNUT_DISHES = {"iva-tarator", "iva-snezhanka", "iva-kozunak"}   # the three recipes tagged "tree nuts"


def test_synonyms_map_to_eu14_names():
    assert to_eu14("nuts") == ("tree nuts", "peanuts")
    assert to_eu14(" Walnuts ") == ("tree nuts",)
    assert to_eu14("egg") == ("eggs",)
    assert to_eu14("dairy") == ("milk",)
    assert to_eu14("tree  nuts") == ("tree nuts",)
    assert to_eu14("shellfish") == ("crustaceans", "molluscs")


def test_every_eu14_name_maps_to_itself():
    for name in EU14:
        assert to_eu14(name) == (name,)


@pytest.mark.parametrize("name", ["peanut butter", "strawberries", "", "nutz"])
def test_unknown_allergen_raises(name):
    with pytest.raises(ValueError, match="EU-14"):
        to_eu14(name)


def test_recipes_only_use_eu14_names():
    # parse_recipe raises on a non-EU-14 allergen; this also checks the tags we rely on below
    tagged = {parse_recipe(p)[0]["id"] for p in recipe_files() if "tree nuts" in (parse_recipe(p)[0].get("allergens") or [])}
    assert tagged == WALNUT_DISHES


def test_filter_rules_use_eu14_keys():
    from app.retrieval.retriever import _to_metadata_filters
    keys = [f.key for f in _to_metadata_filters({"exclude_allergens": ["nuts", "walnuts", "egg"]}).filters]
    assert keys == ["has_tree_nuts", "has_peanuts", "has_eggs"]   # no duplicates, no has_nuts
    assert [f.key for f in _to_metadata_filters({"exclude_allergens": "nuts"}).filters] == ["has_tree_nuts", "has_peanuts"]
    with pytest.raises(ValueError):
        _to_metadata_filters({"exclude_allergens": ["peanut butter"]})


@pytest.mark.skipif(not CHROMA_DIR.exists(), reason="run python -m app.retrieval.build_index first")
@pytest.mark.parametrize("name", ["nuts", "walnuts", "tree nuts"])
def test_nut_filter_removes_walnut_dishes(name):
    from app.retrieval.retriever import retrieve
    # the filter alone: no reranker, so no cut-off can empty the list and no model download
    found = {c["recipe_id"] for c in retrieve("dessert with walnuts", {"exclude_allergens": [name]}, top_k=10, reranker=None)}
    assert found and not found & WALNUT_DISHES


# --- hybrid search, reranker and cut-off (app/retrieval/retriever.py) ---

FILTER_CASES = [
    {"vegan": True}, {"vegetarian": True, "max_total_min": 30}, {"exclude_allergens": ["nuts"]},
    {"exclude_allergens": ["gluten", "milk"]}, {"vegetarian": True, "exclude_allergens": ["eggs"]},
]


def test_fuse_ranks_recipes_found_by_both_searches_first():
    from app.retrieval.retriever import _fuse
    c = lambda rid: {"chunk_id": rid, "recipe_id": rid, "section": "all", "title": rid, "text": "", "score": 0.0}
    fused = _fuse([c("a"), c("b"), c("c")], [c("b"), c("d")])
    assert [x["recipe_id"] for x in fused] == ["b", "a", "d", "c"]   # b is in both lists


@pytest.mark.skipif(not CHROMA_DIR.exists(), reason="run python -m app.retrieval.build_index first")
@pytest.mark.parametrize("filters", FILTER_CASES)
def test_keyword_search_filters_like_chroma(filters):
    # the keyword search filters in Python; it must keep exactly the recipes Chroma keeps,
    # or an allergen filter could be bypassed through the hybrid path
    from app.retrieval.retriever import _collection, _keyword_index, _passes, _rules, _vector
    by_chroma = {c["recipe_id"] for c in _vector("recipe", filters, 50)}
    _, docs = _keyword_index()
    by_python = {meta["recipe_id"] for _, meta, _ in docs if _passes(meta, _rules(filters))}
    assert by_python == by_chroma and len(docs) == _collection().count()


@pytest.mark.skipif(not CHROMA_DIR.exists(), reason="run python -m app.retrieval.build_index first")
def test_hybrid_keeps_the_nut_filter():
    from app.retrieval.retriever import retrieve
    found = {c["recipe_id"] for c in retrieve("walnuts", {"exclude_allergens": ["nuts"]}, top_k=10, hybrid=True, reranker=None)}
    assert found and not found & WALNUT_DISHES


@pytest.mark.skipif(not CHROMA_DIR.exists(), reason="run python -m app.retrieval.build_index first")
def test_cut_off_drops_extras_but_keeps_the_best(monkeypatch):
    from app.retrieval import retriever
    # a fake reranker (no model download): the first recipe scores 0.9, the rest 0.01
    fake = lambda q, chunks, model: [{**c, "score": 0.9 if i == 0 else 0.01} for i, c in enumerate(chunks)]
    monkeypatch.setattr(retriever, "_rerank", fake)
    assert len(retriever.retrieve("shkembe", top_k=2, reranker="fake", min_score=0.05)) == 1
    assert len(retriever.retrieve("shkembe", top_k=2, reranker="fake", min_score=None)) == 2
    # everything below the cut-off (a vague question): the best one still stays
    monkeypatch.setattr(retriever, "_rerank", lambda q, chunks, model: [{**c, "score": 0.001} for c in chunks])
    assert len(retriever.retrieve("a quick dinner idea", top_k=2, reranker="fake", min_score=0.05)) == 1
