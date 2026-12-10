# Artem's log

## My part
<!-- what I own, in 1-2 lines -->
Round 1: the agent (LangGraph router -> retrieve / tool / chat -> answer, Groq client, token telemetry). Round 2: evaluation and UI.

## Work log
<!-- YYYY-MM-DD: what I did -->

## My decisions
<!-- YYYY-MM-DD: decision → why → what I rejected → evidence -->
- 2026-12-06: one model (openai/gpt-oss-20b) for router, tool choice and answer → Groq shut down llama-3.1-8b-instant, and the teacher asked for one LLM first → rejected qwen3.8-27b (preview, can disappear) → evidence: /v1/models list, D4.
- 2026-12-06: router uses strict JSON-schema output with the route and the filters in one call → the answer always has the right shape, no parsing errors → rejected letting the LLM call retrieve as a tool, because then routing is hard to measure.

## AI use
<!-- YYYY-MM-DD, tool: what I asked → what I kept / changed → what I learned -->
- 2026-12-06, Claude Code: asked it to put my recipes, test questions and substitutes on a branch and open the pull request → it checked the format of all 10 recipes (all pass) and, when the branch clashed with Ryan's `substitutes.csv`, kept both his `off_category` and my `search_term` column instead of dropping one; I kept that → learned: pull `main` before branching, two people creating the same file gives a merge conflict.
- 2026-12-06, Claude Code: asked it to write the "My note" line in my 10 recipes → it wrote practical tips and common mistakes, not family stories; I still have to check each one against how we cook at home.
- 2026-12-06, Claude Code: asked for research on how to build the agent (Groq models, LangGraph, MCP adapters) → it found llama-3.1-8b-instant is shut down; I checked the model list myself and we moved to openai/gpt-oss-20b → learned: check the provider's deprecation page before planning around a model.
- 2026-12-06, Claude Code: asked it to write the first real agent (router, tool node, answer node) → 17 of 18 test questions take the expected route; it showed the tool step invented ingredient amounts for "pilau for 2", so I kept a prompt guard and want a "both" route → learned: a confident wrong answer is worse than "I don't know".
- 2026-12-08, Claude Code: asked it to turn Ryan's handover PDF into `docs/handovers/eval-ui.md`, explain his eval + UI code, and fix the first 3 points of Danylo's PR #8 review → hit@k now accepts whole-recipe chunks, a tool error fails the tool check even without `expected_tools`, 5 tool questions got `expected_tools`; it changed q-example-2 to "Kenyan glasses" because a plain "glass" errors on purpose (D3). Plan in `docs/eval-ui-plan.md`.
- 2026-12-08, Claude Code: asked it to run the first real evaluation and add Ragas → `run_eval --ragas` with `app/evaluation/judge.py`, judged by our own gpt-oss-20b; first scores precision 0.50, recall 0.69, faithfulness 0.73. It found that the judge costs ~9K tokens per question (one Ragas run a day on the free tier) and that Ragas marks the correct "no sushi" answer as unfaithful. Still to do myself: check ~5 judge scores by hand.
- 2026-12-08, Claude Code: asked it for the failure log (step 4) → `app/evaluation/failures.py` prints every miss with the first broken step, and `docs/failure-log.md` has the 8 Dec misses with fix and owner. It proposed `recipe_ids` for list questions (D7, needs a team OK). Reading the answers showed two generation errors the scores hide (art-q4 calls sukuma wiki Ukrainian, dan-q2 calls sides main dishes).
- 2026-12-10, Claude Code: asked it to merge main into my branch, rerun the eval with Ragas on the round 2 agent and update the failure log → routing 21/21, tools 8/8, faithfulness 0.73 → 0.83, TTFT measured (~1.5 s). It found two one-line agent bugs (router schema rejects `exclude_allergens: null`; the answer step doesn't see the tool's input, so q-example-2 says "not covered" next to a correct 500 ml) and that rya-q4 is flaky. It drafted the hand check of 7 judge answers: context precision is 0 on list questions even with the right chunk at rank 1. Still to do myself: check those hand scores.
- 2026-12-10, Claude Code: asked it for UI tasks 5.1–5.3 → Live agent is the default, the mock is deleted, and "Recorded answers" replays real answers saved from Live mode (my decision A); honest sidebar text, "Ask another question", no "all" section, the scaled-ingredient note shown. Tested headless with Streamlit's AppTest: 5 of 6 examples work live, the 6th hits the router bug, a wrong key shows an error, recorded mode works offline. Not yet clicked through by hand in a browser.
- 2026-12-10, Claude Code: asked it to fix the two agent bugs from the eval in Ryan's module (PR #19, Ryan reviews) → the router schema now allows `exclude_allergens: null` and reads it as `[]` (so Danylo's #18 still gets a list), and the answer step gets each tool's input next to its result; 2 new tests, and the three failing questions answer right on real Groq → learned: a strict schema has to allow what the prompt tells the model to send.
- 2026-12-10, Claude Code: asked it to go through Ivayla's review of PR #11 → merged main (#20) into the branch and fixed the watch-list conflict, wrote her iva-q4 confirmation into the failure log, pointed the router crash at #20 (Ryan fixed it on main), and made the 10 Dec run the reranker "before" instead of the 8 Dec one, which was still the round 1 agent. The category filter was already a known limitation, D8 was already free, and the hand check of the judge is still mine to do.

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
