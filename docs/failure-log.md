# Failure log

Every question that missed a check, where it broke and who fixes it. The full entries (expected answer, what came back, Ragas scores) come from:

```bash
python -m app.evaluation.failures results/eval_<time>.csv
```

The cause is the first step that broke: routing → retrieval → tool → generation. Ragas adds two signals: context recall < 1 (retrieval brought too little) and faithfulness < 1 (the answer says things the chunks don't).

## 8 Dec 2026: whole recipe per chunk, k=2

Runs `eval_20261208_145621` (no Ragas) and `eval_20261208_154742` (Ragas). Missed: 8 of 21 questions. 6 one-dish lookups, 5 tool questions and the chat question passed everything.

| Question | Step | What went wrong | Fix · owner |
|---|---|---|---|
| rya-q4 · pilau for 2 | routing | Needs a recipe and then `scale_recipe`. The agent has no rag → tool path, so it routed to tool and found no recipe. (In the Ragas run it crashed on a Groq connection error instead.) | rag → tool edge, AGENT-1 · Ryan |
| dan-q1 · egg allergy, banitsa? | retrieval | The router turned "allergic to eggs" into an egg filter, which removed banitsa itself. Answer: "we don't cover banitsa". All Ragas scores 0. | Filter only for "what can I eat?", not for a named dish, AGENT-4 · Ryan |
| iva-q4 · vegan: yahnia or meatballs? | retrieval | Only yahnia came back, so the answer says the meatballs "aren't covered". Probably the vegan filter again (meatballs aren't vegan), same as dan-q1. To confirm with the `retrieved` column in the next run. | AGENT-4 · Ryan |
| dan-q2 · vegan main dishes | retrieval + generation | 4 recipes needed, k=2. There is no category filter, so ugali and sukuma wiki (sides) came back, and the answer calls them main dishes. | Adaptive top-k (D5) · Ryan; a category filter · Ivayla |
| dan-q3 · dishes with tree nuts | retrieval | 3 recipes needed, k=2: the answer only names snezhanka (context recall 0.33). | D5 top-k · Ryan |
| art-q4 · Ukrainian, vegan, ≤ 30 min | generation | Retrieval was right (hrechka + sukuma wiki), but the answer calls sukuma wiki Ukrainian, although the chunk says Kenyan (faithfulness 0.71). Recall 0.5 is partly our reference: it also names varenyky and vinehret, which the question doesn't need. | Answer prompt: use the origin line · Ryan; shorten the reference · me |
| art-q5 · 2 Ukrainian faceted glasses | tool | The LLM sent the unit "Ukrainian faceted glass"; `units.csv` only knows "faceted glass", "ukrainian glass", "granchak". | Alias or suffix match in `units.csv` / `tools.py` · Danylo |
| dan-q4 · sushi | (none) | Not a real failure: "we don't cover sushi" is the right answer. Ragas gives faithfulness 0 because no chunk can back a "no". | Read Ragas by hand for "nothing matches" questions · me |

**Reading:** retrieval and generation work for one dish. Most misses need several recipes (k=2 is too few) or come from the allergen/diet filter firing on a question about one named dish. Only one tool problem and one real generation error (art-q4).

**Limits of this log:** the cause rule takes recall < 1 as a retrieval problem, but a reference with more facts than the question needs (art-q4) also lowers recall. The Ragas judge is our own model and isn't hand-checked yet (step 3). Hit@k counts list questions only from the next run on (`recipe_ids`, D7).
