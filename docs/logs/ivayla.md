# Ivayla's log

## My part
first version of the MCP server abroad-pantry, with unit conversion, scaling, substitutes and the pantry

Round 2 (8-9 Dec): retrieval, taken over from Danylo: allergen filter fix, reranker, hybrid search, chunking experiment

## Work log
- 2026-12-04: 10 Bulgarian recipes in the template, with 5 test questions and a substitutes table
- 2026-12-04: convert_units and scale_recipe with the unit and weight tables, plus 30 tests
- 2026-12-04: find_substitute and the pantry made real
- 2026-12-06: ran the server and test client myself and checked the output
- 2026-12-07: read Danylo's handover, D5/D6 and the PR #9 review, connected my Groq key, built the index and ran the agent myself
- 2026-12-07: fixed the nut-allergy filter (FIX-1, retrieval half): allergen names are mapped to the EU-14 names, unknown names raise, recipes are checked at build time; 12 new tests
- 2026-12-07: wrote 15 harder retrieval questions (look-alike dishes, other spellings), 8 dishes we don't have and 6 open questions in data/eval/retrieval_questions.jsonl
- 2026-12-08: added hybrid search (BM25), a cross-encoder reranker and a cut-off to retrieve(), each as a switch, and compare.py to measure them without the LLM
- 2026-12-08: added fixed-size chunks with the overview line and semantic chunking to the chunking experiment (R2-1, R2-4); reproduced Danylo's numbers

## My decisions
- 2026-12-04: scaling keeps the exact amount (1.5 eggs) and adds a note "use 1 or 2" → the tool shouldn't hide the real maths, the cook decides → rejected rounding automatically → `test_scale_keeps_exact_number_and_adds_note`
- 2026-12-04: an unknown weight or substitute gives an error instead of an answer → a wrong answer that looks right is worse than no answer → rejected guessing a value → `test_convert_bad_input`, `test_substitute_never_invents`, the two ERROR lines in `try_client`
- 2026-12-04: a plain "glass" asks which glass is meant → a Kenyan glass is 250 ml and a Ukrainian one 200 ml → rejected picking one size → `test_convert_bad_input` ("2 glasses")
- 2026-12-04: a Bulgarian tea cup is 200 ml → that is the size of a chaena chasha at home → rejected nothing, it is the standard size → `test_convert`: 3 tea cups of flour = 300 g
- 2026-12-08: the agent uses the bge reranker on 8 candidates → right recipe 1st 24/26 instead of 21/26, top 2 25/26 instead of 24/26 → rejected 3 candidates (2.5 s, no real gain) and leaving it off (no Extra Mile) → costs ~5 s more per question on CPU → compare.py, results/retrieval_20261208_2210.csv
- 2026-12-08: hybrid search is built but switched off → alone it finds all 15 hard questions (vector 13/15), but on top of the reranker it adds nothing and costs time → compare.py
- 2026-12-08: the cut-off always keeps the best recipe and only drops the extra ones below 0.05 → my first version returned nothing for "allergic to nuts, what can I make with yogurt?"; vague questions score as low as dishes we don't have, so no threshold can say "nothing matches" → rejected an empty result, the answer step says "not in our recipes" → test_cut_off_drops_extras_but_keeps_the_best ⚠️
- 2026-12-08: "nuts" excludes tree nuts and peanuts → people who say "nuts" often mean both; with an allergy, excluding too much is safer than too little → rejected only tree nuts (the review's suggestion) → test_synonyms_map_to_eu14_names ⚠️
- 2026-12-08: an unknown allergen raises an error instead of being skipped → a filter that silently does nothing is what caused the nut bug → test_unknown_allergen_raises ⚠️
- 2026-12-08: whole-recipe chunks stay (D6 confirmed) → fixed-size with the overview did worse (64% at k=2), semantic was the best split strategy (82%) but below whole recipes (91%) → experiment.py
- 2026-12-08: my harder questions go in a separate file, not questions.jsonl → that file is Artem's; he can merge them → only touched files of my own part

## AI use
<!-- YYYY-MM-DD, tool: what I asked → what I kept / changed → what I learned -->
- 2026-12-04, Claude Code: explain MCP, retrieval and evaluation → kept the explanations as notes for the oral → MCP lets the agent find and call our tools; the LLM picks, the code calculates
- 2026-12-04, Claude Code: write the MCP server, the tools and the tests but consult with me on decisions with it→ kept them;
- 2026-12-04, Claude Code: merge my tables with Ryan's after his PR → moved his counted units to piece-weights.csv and added an aliases column → check main before changing shared files
- 2026-12-08: I'm taking over retrieval from Danylo. Go through his handover, D5, D6 and the PR #9 review and tell me what I need to do. Then help me set up my Groq key, build the index and run the agent.
- 2026-12-08: The nut allergy filter is broken (FIX-1). Fix the retrieval part: map allergen words to the EU-14 names, make "nuts" cover peanuts too, throw an error for unknown ones and check the recipes at build time. Add tests.
- 2026-12-08: Our test questions are too easy. Write 15 harder ones with look-alike dishes and different spellings, 8 for dishes we don't have and 6 open ones. Put them in a new file.
- 2026-12-08: Add BM25 hybrid search, a reranker and a cut-off to retrieve(). I want to switch each one on and off. Also make a compare.py that measures them without using the LLM.
- 2026-12-08: "Allergic to nuts, what can I make with yogurt?" returns nothing now. Why? Fix it so we always keep at least the best recipe.
- 2026-12-08: Which setup should the agent use? Compare accuracy and speed and tell me if the extra seconds are worth it.
- 2026-12-08: Add semantic chunking and fixed-size chunks with the overview line to the chunking experiment. Check we get the same numbers as Danylo, then tell me if whole-recipe chunks are still best.
- 2026-12-08: Add my Round 2 line under "My part", then write up today's work log and decisions, including what we rejected and what each choice costs.

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
- 2026-12-04: a tool description showed text meant for us, not the LLM → the docstring of IngredientInput is sent to the LLM → used a comment instead
- 2026-12-04: my CSVs clashed with Ryan's after his PR was merged → we both changed the shared tables → updated to main and adapted my code to his columns
- 2026-12-06: the browser showed "Not Acceptable: Client must accept text/event-stream" → a browser is not an MCP client → tested with `try_client` instead
- 2026-12-08: excluding "nuts" filtered out nothing → recipes store "tree nuts", so the key has_nuts never exists and Chroma's != keeps every recipe → map names to EU-14 and raise on unknown names
- 2026-12-08: the cut-off emptied an open question in the real agent, not in my measurement → my test questions had no open ones → added 6 open questions; test with the real agent, not only the numbers
- 2026-12-08: my first shortlist-size test gave the same result for every size → the script asked for the top 10, so the reranker always got 10 → re-measured the way the agent calls it (top_k=2)
- 2026-12-08: the vector scores can't tell a right recipe from an unrelated one → they are all between 0.6 and 0.8 (pizza 0.73 > mandazi 0.67) → a reranker spreads the scores much further apart

