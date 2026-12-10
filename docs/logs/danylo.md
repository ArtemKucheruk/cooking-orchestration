# Danylo's log

## My part
Round 1 (5-7 Dec): retrieval: turning our recipe files into chunks in a vector store, and `retrieve()` that the agent calls. Round 2: MCP, and I review the agent.

## Work log
- 2026-11-27: set up the GenAI rules, the decision log and the personal log templates.

## My decisions
- 2026-11-27: one log file per person instead of one shared log → the oral is individual, so each of us needs our own trail → rejected a shared log.
- 2026-12-07: I add no new recipes → we already have 30 (10 Ukrainian, 10 Bulgarian, 10 Kenyan), which meets the 30-50 of the brief; 10 more Ukrainian ones would make it unbalanced, and I'm no expert in other cuisines, so they'd be AI-made and messy → rejected adding my 6 Portuguese AI drafts.
- 2026-12-07: deleted the potato-pancake example recipe and its test question → it was only an example from the skeleton, we don't need it in the index.
- 2026-12-07: adaptive k, option A (the router decides one dish or several dishes), written up as D5 (k=1 / k=3 after D6) → it seemed the most reliable option; later we can combine it with a score cut-off (B) and keyword rules (C), but everything has to be measured to see what performs better → rejected k=1 for simple questions after seeing it found the right section only 4/10 times.
- 2026-12-07: chunking, for now one chunk per section (option A) → simple and convenient. Not final: this part is really important, so we have to be careful and run experiments on each option (sections, fixed size, whole recipe, parent-child) and combined ones before deciding.
- 2026-12-07: chunking decided after the experiment: one chunk = one whole recipe (option C, Claude's recommendation), D6 → our recipes are small, and C found the right recipe most often at the same cost; section chunks compete with each other. Approved my 4 test questions (dan-q1 to dan-q4: allergens, several dishes, an unanswerable one). Kept the overview line, the title first, metadata out of the vector, one flag per allergen.
- 2026-12-07: reviewed Artem's 10 Ukrainian recipes as a Ukrainian → all fine. Steps (5-8) and seasonings (salt, pepper, bay leaf, garlic, dill) are light but typical for home cooking; borshch's "milk" tag is the smetana (EU name for the allergen, lactose included).
- 2026-12-07: reviewed Ryan's PR #8 (eval + UI) → posted 5 points as a comment review, addressed to Artem because he takes eval + UI in round 2 and fixes them; Ryan only informed. Claude found the points by reading the code and the real-run results; I chose who fixes what.
- 2026-12-07, idea: answers must be short and personal, not "2 million characters of documentation". If the user doesn't say what food they have, their allergies or how much time, the assistant should find that out itself and then route to the right recipe. Open question: more sections in the recipes, so more questions get answered right?

## AI use
- 2026-11-27, Claude Code: extracted the challenge brief and slides into one context file, brainstormed project concepts, drafted these rules and templates → kept the structure, the rules and wording still need team review → learned: write decisions down when they happen, not at the end.
- 2026-11-27, Claude Code: brainstormed concepts (we picked Taste of Home Abroad), drafted the 4-page plan with an even slice split, and researched open data for Belgian products and nutrition (Open Food Facts, CIQUAL, NEVO) → the team still has to confirm the slices and scope at the kickoff.
- 2026-12-03, Claude Code: web research and first draft of the slice A research document (recipe format, chunking, embeddings, reranker, UI) → proposals only, I still have to review them and the team has to agree.
- 2026-12-03, Claude Code: talked through how to split the work and drafted the team work plan → I rejected the A/B/C/D slices and the stage-by-stage option, and chose pairs that review each other; team still has to agree.
- 2026-12-03, Claude Code: brainstormed names, taglines, colours and a layout (brand.docx) → nothing chosen yet, team picks.
- 2026-12-04, Claude Code: explored UI looks; my idea of a terminal printing the chat as a receipt was built by Claude as two mock-ups (CSS and Three.js) → not chosen yet, demo answers only.
- 2026-12-04, Claude Code: my 3D fridge idea (pantry you fill, door you open) built by Claude as a mock-up → not chosen yet, demo answers only.
- 2026-12-04, Claude Code: wrote the project skeleton (folders, contracts.py, fake retrieve/agent/MCP tools, eval script, Streamlit page) from our work plan and tested that every command runs → fakes only, each pair replaces their part; the shapes in contracts.py still need a team OK.
- 2026-12-04, Claude Code: checked the team's recipe files on Drive against the template, and drafted 6 Portuguese recipes (5 hard ones to test long multi-step answers) → marked source: ai-draft, not checked by a Portuguese cook; I review before they go to Drive.

- 2026-12-07, Claude Code: explained the pipeline and the course terms, audited all recipes and test questions with a script, and wrote the retrieval code (`build_index.py`, `retriever.py`) before I had made the design choices → I'm now going through each choice to keep or change it; the decisions are mine and noted above.
- 2026-12-07, Claude Code: wrote the chunking experiment (5 strategies × k=1/2/4/6), drafted my 4 test questions, switched the index to whole-recipe chunks after I picked C, wrote D5/D6 and the handover → I picked the strategy from the numbers and approved the questions; the code and the wording are Claude's.
- 2026-12-07, Claude Code: merged #7 + #8 + #9 locally, ran the real agent on all 21 questions, diagnosed the 5 failures and posted them on PR #9 for the team → I chose to share them with everyone; the banitsa filter bug is my example of a router failure, not retrieval.
- 2026-12-09, Claude Code: reviewed Ryan's agent PR #15 (ran its tests, called the MCP server over HTTP, ran 6 questions on the real model) and wrote the review → I decided what to ask Ryan for (named-dish filters in code, a measured k setup); the code and wording are Claude's, the decisions are mine.
- 2026-12-09, Claude Code: my MCP part, round 2 → wrote a tool-choice check (`check_tool_choice.py`, 14 questions on the real model: 14/14 right with the current descriptions) and found that the model sends "hranchak glass" for "hranchak", which the server rejected; added home-unit aliases to `units.csv` with tests, fixed the stale header in `server.py`, saved an HTTP run in `results/` → I asked for the work list and said Claude should write all the code; Claude wrote it.
- 2026-12-09, Claude Code: asked for new MCP features beyond the first version (kitchen equipment, what else could be an MCP tool) → Claude proposed a ranked list, I picked what to build and said to test each before the next; it built `check_pantry`, `check_equipment` and `check_allergens` with 38 new tests and extended the real-model check to 25 questions (24/25 first run, the miss fixed by changing a tool description) → the equipment workarounds are Claude's cooking suggestions and are marked "to verify" in `data/equipment.csv`; the recipe authors should check them.
- 2026-12-09, Claude Code: checked Ryan's fixed agent (#17, replaces #15) on the real model: dan-q1 and iva-q4 now right, 78 tests pass; his note that prompts copied eval questions made me check my own tool descriptions → two copied eval questions (convert_units from Ivayla's text, check_allergens from mine) and I reworded both. Re-running the allergen question without the copied text failed, so `check_allergens` now accepts an empty allergen list and just reports what a dish lists → the fix is in the tool, not in the description text; Claude wrote it.

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
