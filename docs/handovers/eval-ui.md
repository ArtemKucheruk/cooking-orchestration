# Handover: Evaluation + UI (round 1 → round 2)

Ryan Omondi · 6 Dec 2026

From Ryan to Artem (builds Eval + UI in round 2). Ivayla reviews it. Code in PR #8. DRAFT: real numbers get filled in on Mon 7 Dec, once retrieval and the agent are on main.

> Converted from Ryan's PDF on 8 Dec 2026. Text unchanged except the real-run row of the numbers table (Artem, 8 Dec). For what is still open now, see [`docs/round2-watchlist.md`](../round2-watchlist.md) and [`docs/eval-ui-plan.md`](../eval-ui-plan.md).

## What works

- **Question check:** `python -m app.evaluation.questions`. Checks every line of `data/eval/questions.jsonl` (fields, route names, lowercase sections, duplicate ids, known tools, recipe ids that exist) and counts what the questions cover. Errors stop the evaluation; warnings don't.
- **Evaluation:** `python -m app.evaluation.run_eval`. Asks every question to `agent()` and scores it step by step (`app/evaluation/scoring.py`):

  | Check | Meaning | Applies to |
  |---|---|---|
  | routing | took the expected route | every question |
  | hit@k, rank, MRR | the labelled recipe id + section is in the retrieved chunks, and how high | rag questions with a label |
  | tools | every tool in `expected_tools` was called without an error | questions with `expected_tools` |
  | numbers | the expected number is in the answer (exact match) | questions with `convert_units` or `scale_recipe` in `expected_tools` |
  | `failed_at` | the first step that broke: routing → retrieval → tool → answer | every question |

  It also saves tokens, latency, TTFT and the model. Output: `results/eval_<time>.csv` (one row per question) and a `.json` summary (`results/` is in `.gitignore`).
- **UI:** `streamlit run app/ui/app.py`. An answer page in the journal look:
  - the question as a heading, the sources it used, the answer;
  - an ingredient list read from `data/recipes`, with the Belgian swap from `data/substitutes.csv` under hard-to-find items;
  - tool results as food (scaled list, swap cards, converted amount);
  - "Sources and details" under every answer: route, chunks with score and text, MCP tool calls, telemetry (TTFT vs total, tokens, model);
  - session totals in the sidebar.
- **Tests:** `python -m pytest tests`. 10 tests check that the scoring marks right and wrong answers correctly (61 with the MCP tests).

## How to run it

```bash
python -m app.evaluation.run_eval --label "C3 sections"   # name each run so runs can be compared
python -m app.evaluation.run_eval --mock                  # the UI's mock agent: try the scoring without Groq
streamlit run app/ui/app.py                               # sidebar: Mock data / Live agent
```

The real agent needs `GROQ_API_KEY` in `.env`. `--pause` (default 6 s between questions) keeps a full run under Groq's free limit of about 8,000 tokens a minute (D4).

## Numbers so far (not real yet)

| Run | Routing | Hit@k | MRR | Tools | Numbers |
|---|---|---|---|---|---|
| Skeleton fakes (keyword router, 2 fixed chunks) | 12/18 | 1/9 | 0.11 | 0/3 | 0/2 |
| UI mock agent (only knows my 5 questions) | 16/18 | 4/9 | 0.44 | 3/3 | 2/2 |
| **Real retrieval + agent (8 Dec, 21 questions, whole-recipe k=2)** | 20/21 | 8/11 | 0.73 | 6/8 | 3/5 |

The first two rows only prove that the scoring works. The real row was run after the scoring fixes in PR #11 (whole-recipe chunks count, tool errors count, 5 more tool questions labelled), so its tool and number counts cover more questions than the rows above. ~1,240 prompt + 130 output tokens and 0.9 s per question; TTFT not measured yet.

## What does not work yet

- **No real scores:** retrieval on main is still the fake, and the agent (#7) isn't merged.
- **No Ragas** (context precision, context recall, faithfulness). That's the round 2 job.
- **TTFT shows "–":** the agent's answer step doesn't stream yet (agent, round 2).
- **Live mode in the UI isn't tested against the real agent yet.** The UI imports `app.agent.graph` only in Live mode, because #7 creates the Groq client when it's imported.
- **`--pause` isn't tested against real Groq limits.**
- **The mock agent** (`app/ui/mock_agent.py`) only knows a few questions. Delete it once the live agent works.

## Known problems in the data

- **List questions over several recipes can't be labelled:** rya-q2 ("vegan and under 30 minutes") and art-q4. `recipe_id` holds one recipe, so hit@k is wrong or skipped for them. Options: allow a list of recipe ids, or score these from metadata.
- **5 tool questions have no `expected_tools`** (iva-q3, iva-q5, art-q3, art-q5, q-example-2), so the tool and number checks skip them. Adding `["convert_units"]` or `["find_substitute"]` fixes that.
- **rya-q4 (scale the pilau) needs recipe search and then a tool.** The agent in #7 has no route for that, so it will fail at "tool" until the agent gets a rag → tool path (agent, round 2).
- **No question uses the pantry yet.**
- `q-example-1..3` are Danylo's skeleton examples. `q-example-1` points to `dan-potato-pancakes`, so delete them together.

## Next steps for round 2

1. Rerun `run_eval` with the real retrieval and agent, and fill in the table above.
2. **Ragas** on the 2 best set-ups: Context Precision, Context Recall, Faithfulness, using the same model as judge (gpt-oss-20b, teacher: one LLM for everything first). Label about 5 answers by hand to check the judge agrees, because judges favour long answers.
3. **Failure log:** for every miss, the question, what was expected, what came back, and the cause (routing / retrieval / generation). The `failed_at` column is the start of it.
4. **Chunking comparison and reranker before/after** (with Danylo): one `--label`ed run per set-up, compared on hit@k, MRR and context tokens.
5. **UI panels:** a strategy or reranker switch for the demo if there's time, and show TTFT once the agent streams.

## How to diagnose a failure (oral)

| Symptom | Where it broke |
|---|---|
| wrong route | routing (agent) |
| right route, labelled chunk not in the top k | retrieval: chunking, embedding, filters, top-k |
| right chunk found, wrong answer | generation (the LLM); in Ragas, low faithfulness |
