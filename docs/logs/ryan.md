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
- 2026-12-08, Claude Code: asked it to do my round-2 part of the agent from the watch list → the tools now go over MCP (fastmcp.Client, in-process or HTTP, D9), plus the pantry, recipe → tool in one question, adaptive top-k, EU-14 allergen names in the router, TTFT from a streamed answer, and recipe text passed as data; 13 tests with a stand-in model and the real MCP server, and the MCP calls checked over HTTP → not run with the real model yet, because I had no Groq key in `.env` → learned: keep the model calls thin so everything else can be tested without the model.
- 2026-12-09, Claude Code: asked it to check Ivayla's retrieval PR (#12) against our rules (GENAI.md, the PR checklist, the decision log, the watch list) → the code was good, but the decision entry, the full AI-log entries and the watch-list ticks were missing; I merged it and put those in a comment. Ivayla then said it wasn't ready, so I had it reverted (#13); her work stays on her branch. My MCP decision became D9 because #11 already uses D7 → learned: ask the author whether a PR is ready before merging it, and claim a decision number only when the PR is opened, or two people pick the same one.
- 2026-12-09, Claude Code: asked it to find the PR feedback assigned to me (Danylo on #8 and #9, Ivayla on #11, Artem's failure log) and see what to improve → most of it my round-2 code already covered; two gaps were left: iva-q4, where the vegan filter (not an allergen) removed the meatballs the user asked about, and art-q4 / dan-q2, where the answer called sukuma wiki Ukrainian and sides "main dishes" although each recipe says its origin and category. I changed the router prompt (no filters at all when the user names the dishes) and the answer prompt (use Origin and Category as written) → only a real run can show if the model follows them → learned: read the failure log's owner column before calling my part done.
- 2026-12-09, Claude Code: asked it whether my round 2 is done and complete against the team plan ("connect the real retrieval and MCP, improve routing, handle tool errors and empty results") → it ran the failure paths with the stand-in model: an empty search and a tool step without a tool call were fine, but with `MCP_URL` set and the HTTP server not started, a tool question crashed the turn. Now an unreachable server becomes a tool error the answer explains, with a test → learned: test what happens when each step fails, not only when it works.

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
