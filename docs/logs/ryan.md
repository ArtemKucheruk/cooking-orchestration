# Ryan's log

## My part
<!-- what I own, in 1-2 lines -->

## Work log
<!-- YYYY-MM-DD: what I did -->

## My decisions
<!-- YYYY-MM-DD: decision → why → what I rejected → evidence -->

## AI use
<!-- YYYY-MM-DD, tool: what I asked → what I kept / changed → what I learned -->
- 2026-12-03, Claude Code: asked for a first draft of my 10 Kenyan recipes and 5 test questions → swapped kachumbari and omena for matoke and samaki wet fry; the amounts and the "My note" lines still need checking against how we cook at home.
- 2026-12-04, Claude Code: asked it to find Belgian substitutes for my dishes, build the unit tables and move everything into the team template (Artem's format points) → substitutes checked against Open Food Facts Belgium; after a second AI review I fixed the bean boiling time to EFSA's 30 minutes and added "done when" checks for meat and fish → learned: a plain "glass" is a different size in every country, so units need a name.
- 2026-12-04, Codex: requested a repo and assignment review and an alternative UI. Codex added a separate recipe-first Streamlit prototype with an AI-generated pilau photo, an in-process MCP scaling demo and a view of saved evaluation runs. Ryan's design decision is pending.
- 2026-12-04, Codex: requested four UI options. Added switchable recipe, shopping, pantry and group-dinner prototypes using the shared recipes and an AI-generated photo sheet. Team selection pending.
- 2026-12-04, Codex: removed the four comparison prototypes after Ryan chose a final UI. Generated a shared-table image with Kenyan pilau, Bulgarian banitsa and Ukrainian varenyky and saved it to Downloads.
- 2026-12-04, Claude Code: asked for the Streamlit UI with mock data in our contract shapes → went through a dark dashboard, four chat looks and four layouts; I picked the answer-page layout with the journal look and the shared-table photo, and asked for each recipe answer to show its ingredients with the Belgian swaps → learned: keep the technical parts (chunks, tool calls, telemetry) one click away instead of on the main screen.
- 2026-12-04 to 06, Claude Code: asked for the evaluation script → kept the step-by-step scoring (route, retrieval hit@k and MRR, tools, numbers, tokens, latency) and the question checker; after merging main I limited the number check to calculations, because correct free-text answers failed it, and counted a tool call with an error as a miss → learned: exact match only works for numbers, free text needs Ragas.
- 2026-12-07 to 08, Claude Code: asked it to review Danylo's retrieval (#9) and Artem's agent (#7) against the brief, Bram's feedback and the course notes, then to list the gaps for round 2 → it found the nut-allergy filter does nothing ("nuts" vs "tree nuts", I had it tested in Chroma) and that MCP, Ragas and TTFT are still missing from the MVP; I merged both PRs with the follow-ups as comments and put the list in `docs/round2-watchlist.md` → learned: check against the brief's MVP list before polishing extras.

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
