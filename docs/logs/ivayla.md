# Ivayla's log

## My part
first version of the MCP server abroad-pantry, with unit conversion, scaling, substitutes and the pantry

## Work log
- 2026-12-04: 10 Bulgarian recipes in the template, with 5 test questions and a substitutes table
- 2026-12-04: convert_units and scale_recipe with the unit and weight tables, plus 30 tests
- 2026-12-04: find_substitute and the pantry made real
- 2026-12-06: ran the server and test client myself and checked the output

## My decisions
- 2026-12-04: scaling keeps the exact amount (1.5 eggs) and adds a note "use 1 or 2" → the tool shouldn't hide the real maths, the cook decides → rejected rounding automatically → `test_scale_keeps_exact_number_and_adds_note`
- 2026-12-04: an unknown weight or substitute gives an error instead of an answer → a wrong answer that looks right is worse than no answer → rejected guessing a value → `test_convert_bad_input`, `test_substitute_never_invents`, the two ERROR lines in `try_client`
- 2026-12-04: a plain "glass" asks which glass is meant → a Kenyan glass is 250 ml and a Ukrainian one 200 ml → rejected picking one size → `test_convert_bad_input` ("2 glasses")
- 2026-12-04: a Bulgarian tea cup is 200 ml → that is the size of a chaena chasha at home → rejected nothing, it is the standard size → `test_convert`: 3 tea cups of flour = 300 g

## AI use
<!-- YYYY-MM-DD, tool: what I asked → what I kept / changed → what I learned -->
- 2026-12-04, Claude Code: explain MCP, retrieval and evaluation → kept the explanations as notes for the oral → MCP lets the agent find and call our tools; the LLM picks, the code calculates
- 2026-12-04, Claude Code: write the MCP server, the tools and the tests but consult with me on decisions with it→ kept them;
- 2026-12-04, Claude Code: merge my tables with Ryan's after his PR → moved his counted units to piece-weights.csv and added an aliases column → check main before changing shared files

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
- 2026-12-04: a tool description showed text meant for us, not the LLM → the docstring of IngredientInput is sent to the LLM → used a comment instead
- 2026-12-04: my CSVs clashed with Ryan's after his PR was merged → we both changed the shared tables → updated to main and adapted my code to his columns
- 2026-12-06: the browser showed "Not Acceptable: Client must accept text/event-stream" → a browser is not an MCP client → tested with `try_client` instead

