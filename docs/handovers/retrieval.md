# Handover: retrieval (round 1 Danylo → round 2 Ivayla)

## What works
- `python -m app.retrieval.build_index` → 30 recipes → 30 chunks in `chroma_db/` (~7 s, downloads bge-small once, ~130 MB).
- `python -m app.retrieval.retriever "your question"` → the top recipes with their scores.
- `retrieve(query, filters=None, top_k=2)` from `app/contracts.py`: real vector search (bge-small-en-v1.5, Chroma, cosine).
- Filters: `vegetarian`, `vegan`, `max_total_min`, `exclude_allergens`. An unknown filter raises a `ValueError` (never dropped silently).
- `python -m app.retrieval.experiment` → compares 5 chunking strategies at k=1/2/4/6, no LLM, ~1 min. Results in `results/chunking_*.csv`.

## How it is built (the choices, see D5 and D6)
- **One chunk = one whole recipe** (D6): title + an overview line (origin, category, servings, time, vegetarian, vegan, allergens, other names) + About, Ingredients, Steps, Notes. `Chunk.section` is `"all"`.
- **Metadata for filters**: `vegetarian`/`vegan` as 0/1 (LlamaIndex filters refuse bools), `total_min`, and one `has_<allergen>` flag per allergen (`has_tree_nuts`), because Chroma metadata can't hold lists. Excluding an allergen = `has_x != 1`, which keeps recipes without the key.
- **Metadata is kept out of the embedded text** (`excluded_embed_metadata_keys`): the facts that matter are already in the overview line.
- **Same embedding model** in `build_index` and `retriever` (one constant, `EMBED_MODEL`). Without it LlamaIndex falls back to OpenAI and fails.

## Numbers (11 labelled rag questions, no filters)
- Whole recipe: k=1 8/11 at ~1,850 characters, k=2 10/11 at ~3,600 (MRR 0.82).
- Sections: k=4 9/11 right recipe, 8/11 right section, ~1,870 characters. Fixed 128 tokens: k=6 10/11, 9/11 section. Parent-child: k=4 9/11, ~4,000 characters.
- With the router's filters, the two "vegan and under 30 min" questions are found too.

## Known failures
- **No "nothing matches"**: "How do I make sushi?" still returns 2 recipes (score 0.71 vs 0.73-0.82 for right ones). The answer prompt has to say "not in our recipes" (test question dan-q4).
- **"Which dishes ..." questions** need more than 2 recipes (dan-q2: 4 vegan mains). Fix = D5 (router passes top_k=3), or filters.
- **The eval's hit@k** (Ryan's `scoring.py`, `hit_rank`) checks `chunk["section"] == q["section"]`. With whole-recipe chunks it must also accept `"all"`: `chunk["section"] in (q["section"], "all")`.
- **Only 11 labelled questions**: one question = 9 points. More labelled rag questions make every comparison more trustworthy.

## Next steps (round 2, pick what fits)
1. Score cut-off in `retrieve()` (D5 option B): drop recipes far below the best score, then measure; it may also fix the sushi case.
2. Re-run the experiment with the router's filters, and after more questions are labelled.
3. Extra Mile: cross-encoder reranker (bge-reranker) after the vector search, measure the Ragas delta.
4. Ragas Context Precision / Recall with whole-recipe chunks (eval part).

## Files
`app/retrieval/build_index.py` · `app/retrieval/retriever.py` · `app/retrieval/experiment.py` · `app/contracts.py` (`ChunkSection`, `top_k=2`) · decisions D5, D6.
