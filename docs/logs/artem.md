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

## Problems and what I learned
<!-- YYYY-MM-DD: what broke → cause → fix -->
