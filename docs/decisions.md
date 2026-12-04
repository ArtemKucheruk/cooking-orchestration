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
