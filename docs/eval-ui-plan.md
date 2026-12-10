# Round 2 plan: Evaluation + UI (Artem)

Started 8 Dec 2026, branch `r2/eval-ui-artem`, PR #11. Ivayla reviews.
Freeze **Wed 9 Dec evening** · report and slides Thu 10 · submit Fri 11 (aim noon, hard 17:00).

Read first: Ryan's handover [`handovers/eval-ui.md`](handovers/eval-ui.md), Danylo's review on PR #8, [`round2-watchlist.md`](round2-watchlist.md).

## Where I am (10 Dec)

| Step | Status |
|---|---|
| 0. Handover and setup | ✅ done |
| 1. Make the scores right | ✅ done |
| 2. First real run | ✅ done |
| 3. Ragas | ✅ works, rerun 10 Dec · hand check drafted (I still check it) · second set-up waits for #14 |
| 4. Failure log | ✅ rerun 10 Dec on the round 2 agent; 2 agent bugs for Ryan |
| 5. UI | ✅ 5.1–5.3 done (tested headless, not yet by hand in the VM) · 5.4/5.5 cut |
| 6. Reranker before/after | ⏳ before = 10 Dec run · after waits for #14 (Ivayla's key) |
| 7. Hand-in | ⏳ agent handover, report, slides |

Steps 1–5 are in PR #11. Main merged in on 10 Dec (#16, #17).

## What is expected

- **Grade:** Evaluation and diagnosis 20% + Telemetry, local pipeline and UI 10%.
- **Brief MVP (missing it risks the 85% cap):** Ragas Context Precision, Context Recall, Faithfulness on 15–20 questions. A local UI showing the chat, chunks, MCP calls and live telemetry.
- **Work plan:** Ragas, a failure log by cause, UI panels for chunks, tool calls and telemetry.
- **Oral:** explain every metric, and say whether a failure came from routing, retrieval or generation.
- **Report:** about 1 page in first person on each of my parts (agent + eval/UI), plus 2–3 slides. I write it myself (GENAI rule 4).

## Steps

### 0. Handover and setup ✅ 8 Dec
- [x] Checked the team Drive (project plan, work plan, Part A research: unchanged since 3 Dec) against my round 2 part
- [x] Ryan's handover PDF → [`handovers/eval-ui.md`](handovers/eval-ui.md), PDF deleted
- [x] Branch `r2/eval-ui-artem`; PR #11 opened with steps 1–4
- [x] Watch list kept up to date: FIX-2 and the eval row ticked, progress on the Ragas row, new row for the art-q5 unit bug (Danylo)

### 1. Make the scores right ✅ 8 Dec
- [x] hit@k accepts whole-recipe chunks (`section == "all"`, D6): `scoring.py` `hit_rank`
- [x] A tool error fails the tool check even without `expected_tools` (art-q5 used to pass)
- [x] `expected_tools` on iva-q3, iva-q5, art-q3, art-q5, q-example-2 (tool checks: 3 → 8 questions)
- [x] q-example-2 is now "2 **Kenyan** glasses": a plain "glass" errors on purpose (D3), so the old question could never pass
- [x] 2 new tests, 63 pass

### 2. First real run ✅ 8 Dec
- [x] `--pause` default 6 → 15 s (Danylo: real cost is ~1,240 tokens per question, 6 s goes over Groq's 8K/min)
- [x] Number check: allow ±2% with `math.isclose` (333.33 vs "333"); 1 new test
- [x] Setup on a fresh checkout: `uv pip install --python .venv/bin/python -r requirements.txt`, then `python -m app.retrieval.build_index`
- [x] `python -m app.evaluation.run_eval --label "baseline whole-recipe k=2"` (needs `GROQ_API_KEY` in `.env`): 8 Dec, `results/eval_20261208_145621.csv`
- [x] Put the numbers in the table in `handovers/eval-ui.md`

**Baseline 8 Dec:** routing 20/21 · hit@2 8/11 (MRR 0.73) · tools 6/8 · numbers 3/5 · ~1,240 prompt tokens and 0.9 s per question · TTFT –.
All 4 misses, the start of the failure log (step 4):

| Question | failed_at | Cause | Owner |
|---|---|---|---|
| rya-q4 (pilau for 2) | routing | needs rag → tool; routed to tool, no recipe found | Ryan, AGENT-1 |
| art-q5 (2 Ukrainian faceted glasses) | tool | LLM sent unit "Ukrainian faceted glass"; the unit table only knows "faceted glass", "ukrainian glass", "granchak" | Danylo (MCP) |
| dan-q1 (egg allergy, banitsa?) | retrieval | the egg filter removes banitsa on a lookup question | Ryan, AGENT-4 |
| dan-q2 (vegan mains) | retrieval | list question: k=2 is too few, and one recipe id can't label it | Ryan (D5 top-k) + me (list labels) |

The numbers misses are rya-q4 and art-q5, which broke earlier. When the route and filters are right, retrieval found the recipe in 8 of 8 cases.

### 3. Ragas (biggest missing MVP item) ✅ 8 Dec (hand check + second set-up open)
- [x] `ragas>=0.4,<0.5` in `requirements.txt`; judge = the agent's model `openai/gpt-oss-20b` on Groq (one LLM for everything first), through Groq's OpenAI-compatible endpoint because Ragas' instructor adapter rejects the groq client
- [x] `app/evaluation/judge.py` + `run_eval --ragas`: Context Precision (with reference), Context Recall, Faithfulness per question, in the same CSV/JSON. Only questions with retrieved chunks; tools stay exact-match
- [x] Judge answers cached in `results/ragas_cache` (a rerun of the same answers is free); 2 new tests, 65 pass
- [x] First run: whole-recipe k=2, 8 Dec, `results/eval_20261208_154742.csv`
- [ ] Second set-up (reranker or another chunking) when Ivayla has it
- [x] Hand check drafted for 7 answers of the 10 Dec run (`failure-log.md`): 15/18 agree, context precision is 0 on list questions with the right chunk at rank 1. I still check the hand scores

**Ragas, whole-recipe k=2 (12 questions with chunks):** context precision **0.50** · context recall **0.69** · faithfulness **0.73**.
Same run: routing 20/20, hit@2 8/10 (MRR 0.80), tools 6/7, numbers 3/4; rya-q4 crashed on a Groq `APIConnectionError` (transient; misrouted in the first run).

| Question | Precision | Recall | Faithful | What it means |
|---|---|---|---|---|
| rya-q1, iva-q1, iva-q2, art-q1, art-q2 | 1.0 | 1.0 | 1.0 | one-dish lookups: perfect |
| iva-q4 (yahnia or meatballs, vegan?) | 1.0 | 0.5 | 0.5 | needs 2 recipes, only yahnia found; the meatball part of the answer is not from our recipes |
| rya-q2, art-q4, dan-q2, dan-q3 (lists) | 0.0 | 0–1 | 0.5–1 | list questions: k=2 is too few (D5 top-k); precision 0 even where the right recipe is rank 1 (rya-q2, dan-q3): **check by hand** |
| dan-q1 (egg allergy, banitsa?) | 0.0 | 0.0 | 0.0 | the allergen filter removed banitsa (AGENT-4) |
| dan-q4 (sushi) | 0.0 | 1.0 | 0.0 | false alarm: "we don't have sushi" is the right answer, but it can't be backed by chunks. Ragas doesn't fit "nothing matches" questions |

Reading: retrieval and generation are fine for one dish. Low scores come from questions that need several recipes, the allergen filter, and one metric artefact.
Hand-check: rya-q1 (all 1.0), rya-q2 and dan-q3 (precision 0 despite rank 1), iva-q4 (0.5), dan-q4 (artefact).

**Quota:** the judge costs ~9.2K tokens and 5 calls per question (smoke test, rya-q1), about 7× the agent. Groq free tier: 8K tokens/min, 1,000 requests/day (headers), and a daily token cap (likely 200K for gpt-oss-20b, not checked). One full `--ragas` run is ~150K tokens, so **about one Ragas run per day per key**. Plan the second set-up for tomorrow or on a teammate's key.

### 4. Failure log ✅ 8 Dec (rerun pending)
- [x] [`failure-log.md`](failure-log.md): every miss of the 8 Dec runs with step, why, fix and owner. `python -m app.evaluation.failures [csv]` prints the full entries for any run (cause = first broken step, then Ragas recall < 1 → retrieval, faithfulness < 1 → generation)
- [x] List questions: optional `recipe_ids`, all must be in the top k (D7, proposal). rya-q2, iva-q4, dan-q2, dan-q3 labelled; art-q4 got its section (one answer). New CSV columns `retrieved` and `missing`; 2 new tests, 67 pass
- [x] Rerun 10 Dec, `results/eval_20261210_132531.csv`: routing 21/21 · hit@k 9/12 (MRR 0.82) · tools 8/8 · numbers 3/5 · P 0.61 · R 0.65 · F 0.83 · TTFT 1.5 s. `failure-log.md` updated
- [x] Pantry question rya-q6 (Ryan): reads the pantry, but fails until the router uses `check_pantry` (#18)

Found while reading the answers: art-q4 calls sukuma wiki Ukrainian and dan-q2 calls two sides "main dishes" (generation errors the automatic cause doesn't show), and dan-q4 is a Ragas artefact. Details in the failure log.

### 5. UI
Grade: "Telemetry, local pipeline and UI" 10%. Brief MVP: a local UI with chat, chunks, MCP calls and live telemetry. It is also what the examiners see in the demo.

**What Ryan built** (`streamlit run app/ui/app.py`):
- [x] Cover with a question box and 6 example buttons
- [x] One section per question: the question as a heading, source cards (recipe · section · score), the answer
- [x] Tool results drawn as cards (scaled list, Belgian swaps, converted amount), plus the top recipe's ingredient list with the Belgian swap under hard-to-find items
- [x] "Sources and details": route, every chunk with score and text, MCP calls with arguments, telemetry (first token vs total, tokens, model)
- [x] Sidebar: Mock data / Live agent switch, session totals (questions, tokens, average latency, latency chart)

**Gaps found in the code (8 Dec):**
- Mock is the default (`default="Mock data"`), and Live mode was never tested against the real agent. The sidebar still says the live agent is "still fake until round 1".
- The "streaming" is a typing effect: `stream_words()` shows the finished answer word by word with an 18 ms pause. **Don't call it streaming in the oral.** Real TTFT needs the agent to stream (AGENT-3, Ryan); until then the details show "no first-token time".
- "Ask a follow-up…" isn't one: the agent answers each question alone, with no memory, so "and for 2 people?" fails.
- "MCP tool calls" aren't MCP yet: the agent imports the tool functions directly (watch list, Ryan + Danylo). The label becomes true when they wire MCP in.
- With whole-recipe chunks every source card says "all" as the section.

**Tasks, in order** (5.1–5.3 before the freeze; 5.5 is the first thing to cut):
- [x] **5.1 Live by default, tested** (10 Dec, AppTest: 5/6 examples live, the 6th hits the router bug; wrong key → error; still to click through in the VM). Default to Live; ask the example questions and some test questions in the VM; check real chunks, real tool result shapes (`ScaledIngredient` has a `note` the card ignores), and errors (no key, Groq down). Small
- [x] **5.2 Honest labels.** Fix the sidebar text, rename "Ask a follow-up…" (decision B), hide the section when it is "all". Small
- [x] **5.3 Remove the mock** (decision A: Live mode saves answers to `data/demo_answers.json`, "Recorded answers" replays them). Move the 6 example questions into `app.py`; drop `run_eval --mock` or point it at the fallback (decision A); delete `app/ui/mock_agent.py`. Small, mostly deletion
- [ ] **5.4 (cut)** The TTFT number is real since #17; the word-by-word typing effect stays, don't call it streaming. Was: **Real TTFT** once Ryan's answer step streams. Agree with him today how the agent hands over the stream (e.g. a function that yields the answer text), then feed it to `st.write_stream` and drop the typing effect. Medium, depends on Ryan
- [ ] **5.5 Chunking / reranker switch** for the demo, if there is time. Needs `retrieve()` to take a setting. Medium, depends on Ivayla

**Decisions (mine to take):**
- **A. A fallback for the demo?** The live demo needs Groq (free quota, network); if it fails, the page shows an error. Options: delete the mock completely (Ryan's handover), keep it hidden as "offline demo", or **replace it with recorded real answers from an eval run** (my pick: honest and small).
- **B. Follow-up:** **rename to "Ask another question"** (my pick: the brief doesn't ask for multi-turn chat), or ask Ryan for chat history in the agent.

### 6. Reranker before/after (with Ivayla)
- [x] Before: the 10 Dec run `eval_20261210_132531` (round 2 agent, no reranker), not the 8 Dec one: that was the round 1 agent (k=2, named dishes filtered), so it would count the agent fixes as reranker gain
- [ ] After: Ivayla runs `--ragas --label "reranker"` on her own Groq key once #14 is on main (reranker on by default). Note which other PRs landed in between (#20 fixes rya-q2's crash) and compare question by question
- [ ] Compare hit@k, MRR, Ragas, context tokens. Report honestly if the gain is small

### 7. Hand-in
- [ ] `docs/handovers/agent.md` for Ryan (my round 1 part, still owed)
- [x] AI log entries in `docs/logs/artem.md` for steps 1–4 (drafted; check they read like me). Keep adding as I go
- [ ] Report section + slides (Thu 10)
- [ ] Notebook: nobody owns it yet (watch list)

## Oral cheat sheet

| Metric | Meaning | Needs an LLM |
|---|---|---|
| Routing | the router picked the expected route (rag / tool / chat) | no |
| hit@k | the labelled recipe is in the top k chunks; for list questions every recipe in `recipe_ids` (D7) | no |
| MRR | average of 1 / rank of the first right chunk (1st → 1, 2nd → 0.5, missed → 0) | no |
| Context Precision | are the retrieved chunks relevant, and are the relevant ones ranked high? | yes |
| Context Recall | did retrieval bring everything the reference answer needs? | yes |
| Faithfulness | is every claim in the answer backed by the retrieved context? | yes |

| Symptom | Where it broke |
|---|---|
| wrong route | routing (agent) |
| right route, right recipe not in the top k | retrieval: chunking, embedding, filters, top-k |
| right chunk found, wrong answer | generation; in Ragas, low faithfulness |
| tool error or wrong tool | tool step: the LLM's arguments or the MCP input check |
