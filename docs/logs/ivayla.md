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
-- 2026-12-04: a Bulgarian tea cup is 200 ml → that is the size of a chaena chasha at home → rejected nothing, it is the standard size → `test_convert`: 3 tea cups of flour = 300 g

## AI use
<!-- YYYY-MM-DD, tool: what I asked → what I kept / changed → what I learned -->

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
