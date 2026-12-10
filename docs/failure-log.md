# Failure log

Every question that missed a check, where it broke and who fixes it. The full entries (expected answer, what came back, Ragas scores) come from:

```bash
python -m app.evaluation.failures results/eval_<time>.csv
```

The cause is the first step that broke: routing → retrieval → tool → generation. Ragas adds two signals: context recall < 1 (retrieval brought too little) and faithfulness < 1 (the answer says things the chunks don't).

## 10 Dec 2026: round 2 agent (MCP, rag → tool, named dishes unfiltered, adaptive k)

Run `eval_20261210_132531` (Ragas on). Main after #16 and #17, before #14 (no reranker) and #18 (router doesn't use the 3 new MCP checks yet).

| | 8 Dec | 10 Dec |
|---|---|---|
| Routing | 20/21 | **21/21** |
| Hit@k (lists need every recipe, D7) | 8/11 at k=2 | 9/12 at k≤3 · MRR 0.82 |
| Tools | 6/8 | **8/8** |
| Numbers | 3/5 | 3/5 |
| Context precision · recall · faithfulness | 0.50 · 0.69 · 0.73 (12) | 0.61 · 0.65 · **0.83** (13) |
| Without dan-q4 (no chunk can back "we don't have it") | | 0.67 · 0.71 · 0.90 (12) |
| Latency · first token | 0.9 s · – | 1.5 s · **1.5 s** (TTFT now measured) |

**Fixed since 8 Dec:** dan-q1 and iva-q4 (named dishes no longer filtered, all Ragas 1.0), art-q5 (unit alias), rya-q4 routing (rag → tool), art-q4's answer (only hrechka, the origin rule works).

Missed: 9 of 22.

| Question | Step | What went wrong | Fix · owner |
|---|---|---|---|
| rya-q2 · Kenyan, vegan, < 30 min | crash (router) | Groq rejects the router's JSON: `exclude_allergens: null`, the schema wants an array. Reproducible: the UI example "Which of our dishes are vegan and ready in under 30 minutes?" crashes the same way. | Make `exclude_allergens` nullable or default `[]` in the router schema · Ryan · fixed on main (#20) |
| q-example-2 · 2 Kenyan glasses of milk | generation | `convert_units` returns 500 ml, but the answer says "our tools do not cover" it. Reproducible. The answer step sees `[Tool convert_units] {"amount": 500.0, "unit": "ml"}` without the input, so it can't tell 500 ml is the answer. | Put `c['args']` in the tool line of `context_message` · Ryan · fix in PR #19 |
| rya-q4 · pilau for 2 | generation / tool args (flaky) | In the run: "½ cup rice, 170 g beef" (scaled to 1, not 2). Asked again: 1 cup, 333 g, right. The CSV doesn't keep tool arguments, so the run's call can't be checked. | Run twice; keep tool args in the CSV · me |
| dan-q2 · vegan main dishes | retrieval | k=3 now, still 3 of 4 missing (no category filter, sides come back). | Category filter: known limitation (Ivayla, PR #11 review) |
| dan-q3 · tree nuts | retrieval | Only snezhanka of 3. An allergen is a fact search can't rank; `check_allergens` (#16) answers it exactly once the router uses it (#18). | #18 · Danylo |
| rya-q6 · cook with what I have | retrieval | Pantry read, but one unrelated recipe (green borshch) came back. Needs `check_pantry` over recipes (#18). | #18 · Danylo + Ryan |
| art-q2 · sorrel borshch | (reference) | Answer right. Recall 0.67 because our reference also says "red borshch has beef", which no retrieved chunk needs to hold. | Shorter reference · me |
| art-q4 · Ukrainian, vegan, ≤ 30 min | (judge + reference) | Answer right. Precision 0 is a judge error (hrechka is rank 1); recall 0.5 is our long reference again. | See hand check |
| dan-q4 · sushi | (none) | Right answer; Ragas can't score a "no". | Leave out of Ragas averages |

**Reading:** routing and tools now pass everything. Two real agent bugs, both one line (router schema, tool input in the answer context). The rest are list and allergen/pantry questions that need several recipes or an exact check, not a better ranking.

### Hand check of the judge (10 Dec run)

7 answers read against their chunks and the recipe files, each metric scored by hand (21 scores). **Draft by Claude (AI log, 10 Dec); Artem still has to check these scores before we quote them.**

| Question | Judge P · R · F | Mine | Verdict |
|---|---|---|---|
| rya-q1 chapati rest | 1 · 1 · 1 | 1 · 1 · 1 | agree |
| iva-q4 yahnia / meatballs | 1 · 1 · 1 | 1 · 1 · 1 | agree (both relevant chunks at rank 1–2, hrechka at 3 doesn't lower it) |
| dan-q1 banitsa, eggs | 1 · 1 · 1 | 1 · 1 · 1 | agree |
| art-q2 sorrel borshch | 1 · 0.67 · 1 | 1 · 0.67 · 1 | agree by the metric; the 0.67 is our reference |
| art-q4 Ukrainian vegan | **0** · 0.5 · 0.86 | **1** · 0.5 · **1** | precision wrong (relevant chunk at rank 1); every fact in the answer is in the hrechka chunk |
| dan-q3 tree nuts | **0** · 0.33 · 1 | **1** · 0.33 · 1 | precision wrong (snezhanka at rank 1 is relevant) |
| dan-q4 sushi | 0 · 0 · 0 | – | metric doesn't apply |

Agree on 15 of 18 scores that apply; the 3 misses all go the same way (too low). **Context precision is 0 on list questions even when the first chunk is right**: the judge seems to ask whether one chunk is enough for the whole multi-dish reference. Same pattern on 8 Dec (rya-q2, dan-q3). So: quote faithfulness and recall; for ranking on list questions use hit@k and MRR, not Ragas precision. Long answers weren't scored higher here: all answers were short.

## 8 Dec 2026: whole recipe per chunk, k=2

Runs `eval_20261208_145621` (no Ragas) and `eval_20261208_154742` (Ragas). Missed: 8 of 21 questions. 6 one-dish lookups, 5 tool questions and the chat question passed everything.

| Question | Step | What went wrong | Fix · owner |
|---|---|---|---|
| rya-q4 · pilau for 2 | routing | Needs a recipe and then `scale_recipe`. The agent has no rag → tool path, so it routed to tool and found no recipe. (In the Ragas run it crashed on a Groq connection error instead.) | rag → tool edge, AGENT-1 · Ryan |
| dan-q1 · egg allergy, banitsa? | retrieval | The router turned "allergic to eggs" into an egg filter, which removed banitsa itself. Answer: "we don't cover banitsa". All Ragas scores 0. | Filter only for "what can I eat?", not for a named dish, AGENT-4 · Ryan |
| iva-q4 · vegan: yahnia or meatballs? | retrieval | Only yahnia came back, so the answer says the meatballs "aren't covered". The vegan filter again, same as dan-q1: with `{"vegan": true}` the meatballs (kyufteta, not vegan) are filtered out, so only yahnia comes back. Confirmed by Ivayla (PR #11 review), not a retrieval miss. | AGENT-4 · Ryan |
| dan-q2 · vegan main dishes | retrieval + generation | 4 recipes needed, k=2. There is no category filter, so ugali and sukuma wiki (sides) came back, and the answer calls them main dishes. | Adaptive top-k (D5) · Ryan; a category filter · Ivayla |
| dan-q3 · dishes with tree nuts | retrieval | 3 recipes needed, k=2: the answer only names snezhanka (context recall 0.33). | D5 top-k · Ryan |
| art-q4 · Ukrainian, vegan, ≤ 30 min | generation | Retrieval was right (hrechka + sukuma wiki), but the answer calls sukuma wiki Ukrainian, although the chunk says Kenyan (faithfulness 0.71). Recall 0.5 is partly our reference: it also names varenyky and vinehret, which the question doesn't need. | Answer prompt: use the origin line · Ryan; shorten the reference · me |
| art-q5 · 2 Ukrainian faceted glasses | tool | The LLM sent the unit "Ukrainian faceted glass"; `units.csv` only knows "faceted glass", "ukrainian glass", "granchak". | Alias or suffix match in `units.csv` / `tools.py` · Danylo |
| dan-q4 · sushi | (none) | Not a real failure: "we don't cover sushi" is the right answer. Ragas gives faithfulness 0 because no chunk can back a "no". | Read Ragas by hand for "nothing matches" questions · me |

**Reading:** retrieval and generation work for one dish. Most misses need several recipes (k=2 is too few) or come from the allergen/diet filter firing on a question about one named dish. Only one tool problem and one real generation error (art-q4).

**Limits of this log:** the cause rule takes recall < 1 as a retrieval problem, but a reference with more facts than the question needs (art-q4) also lowers recall. The Ragas judge is our own model and isn't hand-checked yet (step 3). Hit@k counts list questions only from the next run on (`recipe_ids`, D7).
