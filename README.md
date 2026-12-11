# Lord of the Wings: Return of the Token

NLP cooking helper: an agentic culinary assistant with RAG, LangGraph and MCP.

## Team: Deep Fried Learning
- Artem
- Danylo
- Ivayla
- Ryan

## Class
Deep Learning, NLP & LLM Challenge (2026-2027)
Applied Computer Science, Thomas More

## Run it
```
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add your Groq key
python -m app.agent.graph "How do I make syrnyky?"
python -m app.evaluation.questions   # check the test questions
python -m app.evaluation.run_eval    # score the agent; --label "C3 sections", --ragas
python -m app.retrieval.build_index
python -m app.mcp_server.server   # MCP server on :8000/mcp
streamlit run app/ui/app.py
python -m app.web.server          # web chat on http://localhost:8502 (WEB_PORT to change)
python -m pytest tests
```
Everything returns **fake data** for now. Each part swaps its fake for the real thing and keeps the shapes in `app/contracts.py`.

## Layout
- `app/contracts.py` → shared data shapes. Change only with a team OK + `docs/decisions.md`.
- `app/retrieval/` → recipes to chunks to Chroma, `retrieve()`.
- `app/mcp_server/` → abroad-pantry: `convert_units`, `scale_recipe`, `find_substitute`, `check_pantry` (enough at home?), `check_equipment` (right kitchen tools?), `check_allergens` (named dishes vs allergens or diet), pantry resource.
- `app/agent/` → LangGraph router and nodes, `agent()`.
- `app/evaluation/` → test questions, routing/retrieval checks, Ragas.
- `app/ui/` → Streamlit page.
- `app/web/` → web chat (Starlette + one HTML page): streams the agent's steps and answer, a jar shows what filled the context per answer, follow-up questions are rewritten from the last 3 turns, and a pantry panel edits your pantry and kitchen (saved to `data/*.local.csv`, not in git; the MCP tools read them).
- `data/recipes/` → one `<id>.md` per recipe, see `_template.md`.
- `data/eval/questions.jsonl` → test questions, labelled by recipe id + section.
- `docs/handovers/` → one note per part after round 1.

## Team rules
- **Round 2: read the [watch list](docs/round2-watchlist.md) first** (people and AI assistants), and tick items when they're done.
- [GenAI rules](GENAI.md): how we use and log AI
- [Decision log](docs/decisions.md): team decisions and why
- Personal logs: `docs/logs/<name>.md`
