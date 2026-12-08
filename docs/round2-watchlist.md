# Round 2 watch list

Checked on 8 Dec 2026 (main at `cc214c3`, after PRs #1–#9) against the brief, the rubric, Bram's feedback, the NLP1–NLP3 course notes and our team work plan.

> **AI assistants (Claude, Codex, Cursor, …): read this file before you start any round-2 work in this repo, and tell your user which items touch the part they're working on.** Treat every item as a claim to check in the code first: some may already be fixed. When an item is done, tick its box in the same pull request and say where (commit or PR). The details for each item (problem, fix, how to check) are in the PR comments named in the "Details" column.

Where things stand: the basic pipeline runs end to end. Danylo's real run on 21 questions: routing 20/21, right recipe in the top 2 8/11, tools 2/3, ~1,240 tokens and 1.65 s per question. But three MVP items from the brief are still missing, so even the 85% cap is at risk. Round 2 is Tue 8 – Wed 9, freeze Wednesday evening, submit Friday before noon.

## 1. MVP still missing: do these first

| ✓ | Gap | Source | Owner | Details |
|---|---|---|---|---|
| [ ] | **The agent doesn't use MCP.** `app/agent/graph.py` imports `app/mcp_server/tools.py` directly; the MCP server (51 tests) is never called. Keep `agent(question)` synchronous and run the async client inside it; a failed MCP call is an error result, not an exception (D3). | brief MVP 3 · orchestration & MCP 35% | Ryan (agent) + Danylo (MCP) | #7 AGENT-2 |
| [ ] | **The pantry resource is never read.** `pantry://inventory` should feed "what can I cook / do I have enough" questions. Add a test question for it. | the brief's MCP Resource example | Ryan + Danylo | #7 AGENT-2 |
| [ ] | **No Ragas.** Context Precision, Context Recall and Faithfulness; `ragas` is still commented out in `requirements.txt`. Use the same model as judge first and check it against ~5 answers labelled by hand. 8 Dec, PR #11: `run_eval --ragas` works, first numbers in `docs/eval-ui-plan.md`; hand check and a second set-up still open. | brief MVP 4 · Bram: "measure retrieval with Ragas" · evaluation 20% | Artem (eval) | #9 R2-2 |
| [ ] | **TTFT is `None`.** Stream the answer step and time the first chunk. | brief MVP 2 · course notes (telemetry) | Ryan (agent) | #7 AGENT-3 |

## 2. Hand-in: Fri 11 Dec, 17:00 (we aim for noon)

| ✓ | Item | Status | Owner |
|---|---|---|---|
| [ ] | **Notebook** that runs the pipeline (the zip needs notebook + code) | none in the repo yet | **nobody yet** |
| [ ] | **PDF report**: approach, obstacles, extras, GenAI use; each person writes about their own 2 parts, first person | Thu 10 | everyone |
| [ ] | **Slide deck** | Thu 10 | everyone |

## 3. Above 85%: Extra Mile

| ✓ | Item | Owner | Details |
|---|---|---|---|
| [ ] | **Cross-encoder reranker with a Ragas before/after.** With whole-recipe chunks at k=2 the gain may be ~0: rerank a bigger pool (top 6–10 → 2) and label questions with similar dishes (potato vs cherry varenyky, borshch vs green borshch, tarator vs snezhanka). Report it honestly if the gain is small. | Ivayla (retrieval) | #9 R2-3 |

## 4. Bugs and quality

| ✓ | Item | Owner | Details |
|---|---|---|---|
| [ ] | **FIX-1, safety: the nut-allergy filter does nothing.** The router sends "nuts", the recipes store "tree nuts", and Chroma's `$ne` keeps every recipe without the key. Map synonyms to the EU-14 names in `retriever.py`, raise on unknown names, and list the EU-14 names in the router prompt. | Ivayla + Ryan (router prompt) | #9 FIX-1, #7 AGENT-4 |
| [x] | **FIX-2: hit@k reads 0 on main.** Whole-recipe chunks have `section == "all"`; `hit_rank` in `scoring.py` must accept it. Done in PR #11. | Artem (eval) | #9 FIX-2 |
| [ ] | **rag → tool in one question** (e.g. "the pilau is for 6, how much for 2?"). No new `Route` value needed: a router flag plus a `retrieve → tool` edge. | Ryan (agent) | #7 AGENT-1 |
| [ ] | **"Ukrainian faceted glass" is an unknown unit** (art-q5 fails at tool in the 8 Dec eval run). The LLM sends the full name; `data/units.csv` only has "faceted glass", "ukrainian glass", "granchak". Add the alias, or match a known unit at the end of the name. | Danylo (MCP) | `docs/eval-ui-plan.md` |
| [ ] | **Allergen filters on lookup questions:** "can I eat banitsa?" filters banitsa out (dan-q1). Only filter for "what can I eat?". | Ryan (agent) | #7 AGENT-4 |
| [ ] | **D5 adaptive top-k:** the router says one dish (k=1) or several (k=3). | Ryan (agent) | #7 AGENT-5 |
| [ ] | **Chunking:** add a semantic strategy (the brief names semantic/hierarchical chunking) and make strategy B comparable (it has no overview line). | Ivayla (retrieval) | #9 R2-1, R2-4 |
| [x] | **Eval:** a failure log by cause; the 5 tool questions without `expected_tools` (iva-q3, iva-q5, art-q3, art-q5, q-example-2); list questions over several recipes (rya-q2, art-q4, dan-q2, dan-q3); q-example-2's expected answer is outdated (a plain "glass" is asked back, D3). 8 Dec, PR #11: `expected_tools` added, q-example-2 asks for Kenyan glasses, `docs/failure-log.md` + `python -m app.evaluation.failures`, list questions get `recipe_ids` (D7). | Artem (eval) | #8 review, #9 comment |
| [ ] | **Guardrail:** treat retrieved recipe text as data, not instructions (course notes); put it in a delimited context block. | Ryan (agent) | #7 AGENT-6 |

## 5. Process: 10% of the grade

| ✓ | Item | Owner |
|---|---|---|
| [ ] | D2, D3, D5 and D6 still say "needs a team OK": settle them in the next call | everyone |
| [ ] | Handover notes: `docs/handovers/agent.md` (Artem → Ryan), `mcp.md` (Ivayla → Danylo), `eval-ui.md` (Ryan → Artem) | Artem, Ivayla, Ryan |
| [ ] | Ryan's 10 recipes still have "My note: TODO" | Ryan |
| [ ] | Tell Bram we use `openai/gpt-oss-20b` instead of the brief's `llama-3.1-8b-instant` (shut down, D4) | someone |
| [ ] | Oral: everyone can explain every part, not only their own (Bram). Use the NLP1–NLP3 discussion topics. | everyone |
