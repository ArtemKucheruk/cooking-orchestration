# Team decision log

Newest at the bottom. Never edit an old entry; add a new one that replaces it ("replaces D3").
Keep it short: one entry is a few lines, not an essay.

## Template

```
### D<n>: <title> (YYYY-MM-DD, <who>)
- Decision:
- Why:
- Rejected: <alternative> because <reason>
- Evidence: <number, test, link> (if any)
```

## Decisions

### D1: GenAI rules and logs (2026-11-27, Danylo)
- Decision: AI use is logged per person in `docs/logs/<name>.md` while we work. Team decisions go here.
- Why: the course requires AI use to be noted during development, and last time's feedback said our docs sounded like AI, not like us.
- Rejected: one shared AI log, because then you can't see who did what, and the oral is individual.

### D2: Skeleton with fake data and shared shapes (2026-12-04, Danylo, proposal)
- Decision: `app/contracts.py` fixes the data shapes between retrieval, MCP, agent and eval. Every part starts as a fake with that shape, so all four can work at the same time.
- Why: lets everyone start Saturday without waiting on each other; `main` always runs.
- Rejected: each part defining its own outputs, because merging later breaks everything at once.
- Status: needs a team OK on WhatsApp before round 1.

### D3: MCP tables and output shapes (2026-12-06, Ivayla, proposal)
- Decision: units live in `data/units.csv` (new `aliases` column), counted units like "1 onion" in a new `data/piece-weights.csv` (also with `aliases`), and a cup is 250 ml (was 240 in the skeleton). A plain "glass" or "spoon" gives an error that asks which one is meant. `scale_recipe` returns `ScaledIngredient` (new in `app/contracts.py`): an `Ingredient` with an optional `note` ("Not a whole number: use 1 or 2."). `pantry://inventory` returns JSON items `{amount, unit, name}` instead of a list of names. `requirements.txt` pins `mcp<2`.
- Why: a counted unit needs a weight per ingredient, not one size for everything; the note keeps the exact maths but tells the cook what to do; the agent needs amounts to know if there is enough at home. `langchain-mcp-adapters` 0.3.2 fails to import with mcp 2.x (found by Artem in the review of PR #4).
- Rejected: rounding 1.5 eggs automatically, because it hides the real amount; guessing unknown weights, because a wrong answer that looks right is worse than an error; one size for "spoon", because a teaspoon is 5 ml and a tablespoon 15 ml.
- Evidence: `tests/test_mcp_server.py` (51 tests); all 288 ingredient lines in the recipes on main scale and convert to g or ml.
- For the agent: a failed tool call comes back with `status == "error"`, not an exception. Read the pantry with `get_resources`.
- Status: needs a team OK.

### D4: Groq model openai/gpt-oss-20b instead of llama-3.1-8b-instant (2026-12-06, Artem)
- Decision: every LLM step (router, tool choice, answer) uses `openai/gpt-oss-20b`, set by `GROQ_MODEL` in `.env`, with temperature 0 and reasoning effort low.
- Why: Groq shut down llama-3.1-8b-instant (and llama-3.3-70b) for the free tier on 16 Aug 2026; gpt-oss-20b is Groq's listed replacement. It supports strict JSON-schema output for the router and tool calling.
- Rejected: qwen/qwen3.8-27b because it is a preview model that Groq can remove at short notice; gpt-oss-120b because it has the same free limits but is slower, keep it for later if answers are weak.
- Evidence: our `/v1/models` call on 6 Dec lists no Llama chat models; console.groq.com/docs/deprecations. Free tier is about 30 requests/min and 8K tokens/min, one question costs about 700 tokens.

### D5: Adaptive top-k, chosen by the router (2026-12-07, Danylo, proposal)
- Decision: the router labels each recipe question "one dish" or "several dishes". One dish -> top_k=1, several -> top_k=3. Until the router does this, `retrieve()` defaults to top_k=2. With D6 a chunk is a whole recipe, so k = number of recipes sent to the LLM.
- Why: one fixed k is a compromise. Whole-recipe chunks, 11 labelled rag questions, no filters: k=1 found the right recipe 8/11 at ~1,850 characters sent, k=2 10/11 at ~3,600, k=4 10/11 at ~7,100. All three k=1 misses are "which dishes ..." questions (rya-q2, iva-q4, dan-q2); every one-dish question was found at k=1.
- Rejected for now: one fixed k for every question, because it either misses list questions (k=1) or doubles the tokens of one-dish questions (k=2+). A score cut-off (B) and keyword rules (C) are kept for later, combined with A, one change at a time.
- Evidence: `python -m app.retrieval.experiment` (2026-12-07). To measure in the full pipeline: run the eval with `--label "fixed k=2"` vs `--label "adaptive k"`.
- Owners: router change = agent part (Ryan, round 2); cut-off = retrieval part (Ivayla, round 2); measuring = eval part (Artem, round 2).
- Status: needs a team OK.

### D6: One chunk = one whole recipe (2026-12-07, Danylo, proposal)
- Decision: every recipe is one chunk: title, an overview line with the front-matter facts (origin, category, servings, time, vegetarian, vegan, allergens, other names), then About, Ingredients, Steps, Notes. Front-matter values are also metadata for filters (diet, time, one `has_<allergen>` flag per allergen). `Chunk.section` is `"all"` (new value in `contracts.py`).
- Why: our recipes are small (median 1,760 characters, max 2,390, about 450 tokens), the size of one normal chunk. In the experiment, 1 whole recipe cost the same as 4 section chunks (~1,850 characters) and found the right recipe as often; at k=2 it found the right recipe 10/11 (MRR 0.82), better than any other strategy. The LLM always gets the complete recipe instead of loose pieces. The overview line is there because time, diet and allergens are not in the recipe text otherwise, so the LLM could not answer "which dishes are vegan and quick?".
- Rejected: one chunk per section (A), because the four sections of one recipe compete and the right section was ranked first only 3/11 times (73% in top 4 at the same cost as C at k=1); fixed 128-token chunks (B), because they cut through meaning (82% at k=6) even though they are cheap; parent-child (D: search sections, send the recipe), because it only pays off with long documents (82% at k=4, ~4,000 characters).
- Evidence: `python -m app.retrieval.experiment`, results in `results/chunking_*.csv` (2026-12-07). Only 11 labelled questions, so one question = 9 points: a direction, not proof. Ragas faithfulness still has to show that answers get better too.
- Revisit if: recipes get much longer (then sections or parent-child win), or the corpus grows past ~50 recipes.
- Status: needs a team OK (the `"all"` section changes the contract and one line in the eval's hit@k).

### D7: List questions name every recipe they need (2026-12-08, Artem, proposal)
- Decision: a test question that needs several recipes ("which dishes are vegan?") gets `recipe_ids`, a list of every recipe the answer needs, next to `recipe_id` (the main one, which must be in the list). Hit@k for it = all of them in the top k; the rank and MRR still use `recipe_id`. Labelled now: rya-q2, iva-q4, dan-q2, dan-q3 (checked against the recipe front matter); art-q4 has one answer (hrechka), so it only got its missing section.
- Why: with one `recipe_id` a list question counted as a hit when 1 of 4 dishes came back (dan-q3: hit at rank 1, answer names 1 of 3 dishes). Now hit@k shows that k=2 can't answer list questions, which is the case for D5.
- Rejected: scoring list questions from the front matter, because it needs a second label format; leaving them unlabelled, because then hit@k says nothing about them and only Ragas recall does.
- Evidence: `tests/test_evaluation.py` (a list question needs every recipe); `docs/failure-log.md`. `TestQuestion` in `contracts.py` is unchanged (`recipe_ids` is optional, like `expected_tools`), and `app/retrieval/experiment.py` still reads only `recipe_id`.
- Status: needs a team OK.

### D9: The agent talks to the abroad-pantry server over MCP, in-process by default (2026-12-08, Ryan, proposal)
- Decision: `app/agent/graph.py` uses `fastmcp.Client` for everything MCP: the tools the LLM gets come from the server's `list_tools`, calls go through `call_tool`, and the pantry is read with `read_resource("pantry://inventory")`. By default the client runs the server object in the same process (FastMCP's in-memory transport, still MCP messages). With `MCP_URL` set (e.g. `http://localhost:8000/mcp`) it uses the HTTP server instead. `agent()` stays synchronous; the async client runs inside it (in a worker thread when an event loop is already running, e.g. in a notebook).
- Why: the brief asks for an MCP connection, and the agent should not import `tools.py`. In-process by default means the eval, the UI and the notebook work without starting a second process; HTTP is one environment variable away for the demo. A failed call is an error result, not an exception (D3), so its text goes into `ToolCall.error`.
- Rejected: `langchain-mcp-adapters`, because `fastmcp.Client` is already installed and used by `try_client.py`, so there's one dependency less; HTTP as the default, because then every run needs the server started first.
- Evidence: `tests/test_agent.py` (17 tests, the real MCP server in-process); the same calls checked over HTTP against `python -m app.mcp_server.server` on 8 Dec (tools listed, `convert_units` called, the pantry read; 10 requests in the server log).
- For the MCP part (Danylo, round 2): the agent only depends on the tool names, their input schemas and the pantry URI. Changing those changes what the LLM sees.
- Status: needs a team OK.

### D10: Three more MCP tools: check_pantry, check_equipment, check_allergens (2026-12-09, Danylo, proposal)
- Decision: the abroad-pantry server gets three tools that do exact checks in code: ingredients against the pantry with unit conversion (`check_pantry`), the equipment a recipe uses against `data/kitchen.csv` with workarounds from `data/equipment.csv` (`check_equipment`), and named dishes against allergens or a diet, read from the recipe files (`check_allergens`).
- Why: the LLM should not compare lists by reading text. `check_allergens` answers dan-q1 and iva-q4 by dish name, whatever the router's filters do. Anything it can't compare ("wok", "1 tin" against grams, an unknown allergen) comes back as "unknown" or an error, never a guess. The tool texts are what the model reads, so they are checked on the real model (`app/mcp_server/check_tool_choice.py`).
- Rejected: a shopping-list tool and `scale_recipe` by recipe id, because each adds more tokens to every tool call than it saves; `nutrition_lookup` (Open Food Facts), because it needs a local snapshot and a rate-limited API for little gain.
- Evidence: 118 tests (main + this branch); real model, 25 tool-choice questions, one run: 24/25 first, the miss fixed in the tool (an empty allergen list now lists what the dish has); after that only the allergen and unit cases were re-run (2/2 and 5 cases), not all 25. Cost: prompt tokens per tool call went from about 550 (3 tools) to about 1,000 (6 tools), because the agent sends every listed tool (D9). 11 of the 25 questions are eval questions, so the eval's tool scores are not fully independent of this check.
- Open: the agent's router doesn't send allergen, pantry or equipment questions to the tool step yet; that is a separate PR. The equipment workarounds and the garlic bulb weight are AI-made and marked "to verify". `kitchen.csv` and `pantry.csv` are demo data.
- Status: needs a team OK.
