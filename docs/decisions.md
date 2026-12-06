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
- Decision: units live in `data/units.csv` (new `aliases` column), counted units like "1 onion" in a new `data/piece-weights.csv`, and a cup is 250 ml (was 240 in the skeleton). `scale_recipe` may add an optional `note` to an ingredient ("Not a whole number: use 1 or 2."). `pantry://inventory` returns JSON items `{amount, unit, name}` instead of a list of names.
- Why: a counted unit needs a weight per ingredient, not one size for everything; the note keeps the exact maths but tells the cook what to do; the agent needs amounts to know if there is enough at home.
- Rejected: rounding 1.5 eggs automatically, because it hides the real amount; guessing unknown weights, because a wrong answer that looks right is worse than an error.
- Evidence: `tests/test_mcp_server.py` (45 tests); all of Ivayla's and Ryan's ingredient lines scale.
- For the agent: a failed tool call comes back with `status == "error"`, not an exception. Read the pantry with `get_resources`.
- Status: needs a team OK.
