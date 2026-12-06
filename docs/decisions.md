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
