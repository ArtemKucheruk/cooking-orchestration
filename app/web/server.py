"""Web chat: one page that talks to the real agent and shows what filled its context window.

Run:  python -m app.web.server      then open http://localhost:8502  (WEB_PORT changes the port)

Hosted (nlp.danylopatiuk.com, see Dockerfile): PUBLIC=1 gives every visitor their own pantry (a cookie names
their folder under USER_DATA), questions wait in line for the one Groq key, and DAILY_TOKENS stops the page
before the free tier's day runs out. DECK_DIR serves the presentation at / and moves the chat to /chat.
Follow-along: the presenter's browser (it knows DECK_KEY) posts its slide to /api/deck; everyone else's deck
listens on /api/deck/events and moves with it until the live chat frame, from where they are free.

The page streams each answer: the agent's steps as they finish (router, pantry, recipe search, tool, answer),
then the answer text token by token, then the totals. It uses the same compiled LangGraph graph as agent()
in app/agent/graph.py, so the answers are the ones the eval scores; the Streamlit page (app/ui) still works.
"""

import asyncio
import json
import os
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from app.agent import graph
from app.mcp_server import tools
from app.web import context

STATIC = Path(__file__).parent / "static"
MINUTE = 60.0
_spent: deque[tuple[float, int]] = deque()  # (time, tokens) of every answer, to show the 8K/minute budget
_one_at_a_time = threading.Lock()           # one question at a time: the free tier has 8K tokens a minute
PUBLIC = os.getenv("PUBLIC") == "1"
USER_DATA = Path(os.getenv("USER_DATA", str(tools.DATA_DIR / "users")))
DECK_DIR = os.getenv("DECK_DIR")
DAILY_TOKENS = int(os.getenv("DAILY_TOKENS", "0"))  # 0 = no daily cap
ROOM = 4000            # tokens a question needs free in the minute window before it starts (most use 1.5-3.6K)
QUEUE_WAIT = 150       # seconds a question waits in line before it gives up
_day: dict = {"date": "", "tokens": 0}
DECK_KEY = os.getenv("DECK_KEY", "")  # the presenter's key; empty = nobody can move the others' slides
_deck: dict = {"id": None, "step": 0, "seq": 0}  # where the presenter is; seq goes up on every move
_watchers = {"n": 0}

# Example questions on the start screen, each with the path it should take (rag / tool / chat).
EXAMPLES = [
    ("How long does chapati dough rest before rolling?", "recipe"),
    ("I can't find sukuma wiki in Belgium. What can I use instead?", "tool"),
    ("The pilau is for 6 people. How much rice and beef do I need for 2?", "recipe + tool"),
    ("How many grams is 3 cups of flour?", "tool"),
    ("What can I cook with what I have in my pantry?", "recipe + pantry"),
    ("Do I have enough at home to make chapati?", "recipe + pantry"),
]

# The start screen's example jar: a real answer recorded on 10 Dec (the pilau question above),
# split with context.split(). Shown as "example", never as the user's own usage.
EXAMPLE_JAR = {"question": EXAMPLES[2][0],
               "parts": {"system": 2192, "history": 0, "chunks": 891, "tool": 31, "question": 48, "answer": 436}}


def minute_used(now: float | None = None) -> int:
    """Tokens our answers used in the last 60 seconds (only what this server sent)."""
    now = now or time.time()
    while _spent and now - _spent[0][0] > MINUTE:
        _spent.popleft()
    return sum(t for _, t in _spent)


# Follow-up questions ("and for 2 people without beef?"): the agent answers each question alone, so before
# it runs, one small LLM call rewrites the last message into a question that stands alone, using the last
# few turns. Only when there are earlier turns; the page shows the rewritten question.
REWRITE_PROMPT = """You turn the last message of a cooking chat into one question that stands alone.
Use the earlier messages only to fill in what the last message leaves out: which dish, how many people,
what to leave out or replace. Keep the user's own words and intent where you can and never answer the question: "I don't have X"
becomes "without X", not "what can I use instead of X" unless they ask for a replacement.
If the last message already stands alone, or is small talk, return it unchanged.
Reply with the question only, on one line."""
HISTORY_TURNS = 3       # the last 3 question/answer pairs
HISTORY_ANSWER = 400    # characters of each earlier answer


def history_text(history: list) -> str:
    lines = []
    for turn in (history or [])[-HISTORY_TURNS:]:
        if isinstance(turn, dict) and str(turn.get("q", "")).strip():
            lines.append(f"User: {str(turn['q']).strip()[:1000]}")
            if str(turn.get("a", "")).strip():
                lines.append(f"Assistant: {str(turn['a']).strip()[:HISTORY_ANSWER]}")
    return "\n".join(lines)


def rewrite(question: str, history: str) -> tuple[str, dict]:
    """The question as it stands alone, and the token usage of that call."""
    from langchain_core.messages import HumanMessage, SystemMessage

    msg = graph.llm().invoke([SystemMessage(REWRITE_PROMPT),
                              HumanMessage(f"Earlier messages:\n{history}\n\nLast message: {question}")])
    text = " ".join(str(msg.content).split()).strip().strip('"')
    return (text[:1000] or question), (msg.usage_metadata or {})


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def step_summary(node: str, update: dict) -> dict:
    """What one finished step tells the page: enough to draw the live path, nothing heavy."""
    out: dict = {"node": node}
    if node == "router":
        out.update(route=update.get("route"), needs_tool=update.get("needs_tool"),
                   several_dishes=update.get("several_dishes"), uses_pantry=update.get("uses_pantry"),
                   filters=update.get("filters") or {})
    elif node == "retrieve":
        out["chunks"] = [{"title": c["title"], "score": round(c["score"], 2)} for c in update.get("chunks", [])]
    elif node in ("tool", "pantry"):
        out["calls"] = [{"name": c["name"], "args": c.get("args"), "error": c.get("error")} for c in update.get("tool_calls", [])]
    return out


def day_used() -> int:
    today = time.strftime("%Y-%m-%d")
    if _day["date"] != today:
        _day.update(date=today, tokens=0)
    return _day["tokens"]


def run_question(question: str, history: list | None = None, folder: Path | None = None):
    """Stream one question through the agent graph as server-sent events. Waits its turn: one question at a
    time, and only when the last minute left room for it (the free tier allows 8K tokens a minute)."""
    if DAILY_TOKENS and day_used() >= DAILY_TOKENS:
        yield sse("error", "The demo used today's free model budget. Try again tomorrow.")
        return
    waited = time.time()
    while not _one_at_a_time.acquire(timeout=2):
        if time.time() - waited > QUEUE_WAIT:
            yield sse("error", "Too many questions at once. Try again in a minute.")
            return
        yield sse("step", {"node": "queue"})
    try:
        while minute_used() > context.CAP - ROOM and time.time() - waited < QUEUE_WAIT:
            yield sse("step", {"node": "budget", "minute_used": minute_used()})
            time.sleep(2)
        tools.USER_DIR = folder
        yield from _run(question, history)
    finally:
        tools.USER_DIR = None
        _one_at_a_time.release()


def _run(question: str, history: list | None):
    start = time.perf_counter()
    asked, earlier, usage = question, history_text(history), []
    try:
        if earlier:
            question, used = rewrite(asked, earlier)
            usage.append(used)
            yield sse("step", {"node": "rewrite", "question": question})
    except Exception as e:
        yield sse("error", f"{type(e).__name__}: {e}")
        return
    state: dict = {"question": question, "start": start, "usage": list(usage)}
    try:
        for mode, payload in graph.graph.stream(state, stream_mode=["updates", "messages"]):
            if mode == "messages":
                msg, meta = payload
                if meta.get("langgraph_node") == "answer" and getattr(msg, "content", ""):
                    yield sse("token", msg.content)
                continue
            for node, update in payload.items():
                update = update or {}
                for key, value in update.items():  # the same merge LangGraph does (lists with operator.add)
                    state[key] = state.get(key, []) + value if key in ("tool_calls", "usage") else value
                yield sse("step", step_summary(node, update))
    except Exception as e:  # the page shows what went wrong instead of hanging
        yield sse("error", f"{type(e).__name__}: {e}")
        return
    result = {
        "question": question, "asked": asked,
        "answer": state.get("answer", ""),
        "route": state.get("route"),
        "chunks": state.get("chunks", []),
        "tool_calls": state.get("tool_calls", []),
        "telemetry": {
            "prompt_tokens": sum(u.get("input_tokens", 0) for u in state.get("usage", [])),
            "completion_tokens": sum(u.get("output_tokens", 0) for u in state.get("usage", [])),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "ttft_ms": state.get("ttft_ms"),
            "model": graph.MODEL,
        },
    }
    tel = result["telemetry"]
    _spent.append((time.time(), tel["prompt_tokens"] + tel["completion_tokens"]))
    day_used()
    _day["tokens"] += tel["prompt_tokens"] + tel["completion_tokens"]
    rw = {"prompt": REWRITE_PROMPT, "history": earlier, "question": asked} if earlier else None
    yield sse("done", {**result, "parts": context.split(result, question, rw),
                       "peek": context.peek(result, question, rw), "minute_used": minute_used()})


async def ask(request: Request):
    body = await request.json()
    question = str(body.get("question", "")).strip()[:1000]
    if not question:
        return JSONResponse({"error": "empty question"}, status_code=400)
    history = body.get("history") if isinstance(body.get("history"), list) else []
    folder, new = visitor(request)
    return with_cookie(StreamingResponse(run_question(question, history, folder), media_type="text/event-stream",
                                         headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}), new)


# --- visitors (PUBLIC=1): a random id in a cookie names the folder that holds their own pantry and kitchen

def visitor(request: Request) -> tuple[Path | None, str | None]:
    """(their folder, a new id to set as cookie or None). Run locally (not PUBLIC) everyone shares data/."""
    if not PUBLIC:
        return None, None
    vid = request.cookies.get("vid", "")
    new = None
    if not re.fullmatch(r"[0-9a-f]{32}", vid):
        vid = new = secrets.token_hex(16)
    return USER_DATA / vid, new


def with_cookie(response, new: str | None):
    if new:
        response.set_cookie("vid", new, max_age=60 * 60 * 24 * 30, httponly=True, samesite="lax", secure=True)
    return response


def pantry_items() -> list[dict]:
    try:
        return graph.read_pantry()
    except Exception:
        return []


async def info(request: Request):
    return JSONResponse({
        "model": graph.MODEL, "cap": context.CAP, "minute_used": minute_used(),
        "examples": [{"q": q, "path": p} for q, p in EXAMPLES], "example_jar": EXAMPLE_JAR,
        "parts": [{"key": k, "color": c, "label": l} for k, c, l in context.PARTS],
        "pantry": pantry_items(), "day_used": day_used(), "day_cap": DAILY_TOKENS,
    })


# --- the pantry panel: the user's own pantry and kitchen (tools.save_*; the MCP tools read them on every call)

def recipe_ingredients() -> list[str]:
    """Ingredient names our recipes use, as suggestions when adding to the pantry (so check_pantry matches)."""
    used: dict[str, int] = {}  # name -> how many recipes use it, so the common ones are suggested first
    for path in sorted((tools.DATA_DIR / "recipes").glob("*.md")):
        if path.name.startswith("_"):
            continue
        names = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^-\s*[^|]*\|\s*([^|]+?)\s*(\||$)", line)
            if m:
                names.add(" ".join(m.group(1).lower().split()))
        for name in names:
            used[name] = used.get(name, 0) + 1
    return sorted(used, key=lambda n: (-used[n], n))


def pantry_state(folder: Path | None = None) -> dict:
    own = folder or tools.DATA_DIR
    return {
        "items": tools.get_pantry(folder), "units": tools.pantry_units(),
        "is_demo": not (own / "pantry.local.csv").exists() and not (own / "kitchen.local.csv").exists(),
        "kitchen": tools.get_kitchen(folder), "equipment": tools.equipment_names(), "suggestions": recipe_ingredients(),
    }


async def pantry_get(request: Request):
    folder, new = visitor(request)
    return with_cookie(JSONResponse(pantry_state(folder)), new)


async def pantry_put(request: Request):
    folder, new = visitor(request)
    body = await request.json()
    try:
        if "items" in body:
            tools.save_pantry(body["items"] if isinstance(body["items"], list) else [], folder)
        if "kitchen" in body:
            tools.save_kitchen(body["kitchen"] if isinstance(body["kitchen"], list) else [], folder)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return with_cookie(JSONResponse(pantry_state(folder)), new)


async def pantry_reset(request: Request):
    folder, new = visitor(request)
    tools.reset_user_data(folder)
    return with_cookie(JSONResponse(pantry_state(folder)), new)


# --- follow the presenter: one browser moves, the others' decks follow until the live chat ---

async def deck_move(request: Request):
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"error": "bad position"}, status_code=400)
    if not DECK_KEY or not secrets.compare_digest(str(body.get("key", "")), DECK_KEY):
        return JSONResponse({"error": "not the presenter"}, status_code=403)
    frame, step = str(body.get("id", "")), body.get("step")
    if not re.fullmatch(r"[a-z0-9-]{1,40}", frame) or not isinstance(step, int) or not 0 <= step <= 50:
        return JSONResponse({"error": "bad position"}, status_code=400)
    _deck.update(id=frame, step=step, seq=_deck["seq"] + 1)
    return JSONResponse({"watching": _watchers["n"]})


async def deck_events(request: Request):
    async def stream():
        _watchers["n"] += 1
        seen, quiet = -1, time.time()
        try:
            while not await request.is_disconnected():
                if _deck["seq"] != seen:
                    seen, quiet = _deck["seq"], time.time()
                    yield sse("pos", {"id": _deck["id"], "step": _deck["step"]})
                elif time.time() - quiet > 15:  # keeps the connection open through Cloudflare
                    quiet = time.time()
                    yield ": ping\n\n"
                await asyncio.sleep(0.2)
        finally:
            _watchers["n"] -= 1
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def index(request: Request):
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


class FreshPages(StaticFiles):
    """Static files, but browsers ask again for the HTML page each time, so a new deck shows without a hard refresh."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        if response.media_type == "text/html":
            response.headers["Cache-Control"] = "no-cache"
        return response


deck = [Route("/chat", index), Mount("/", FreshPages(directory=DECK_DIR, html=True), name="deck")] \
    if DECK_DIR and Path(DECK_DIR).is_dir() else [Route("/", index)]

app = Starlette(routes=[
    *deck[:-1],
    Route("/api/info", info),
    Route("/api/ask", ask, methods=["POST"]),
    Route("/api/pantry", pantry_get),
    Route("/api/pantry", pantry_put, methods=["PUT"]),
    Route("/api/pantry/reset", pantry_reset, methods=["POST"]),
    Route("/api/deck", deck_move, methods=["POST"]),
    Route("/api/deck/events", deck_events),
    Mount("/static", StaticFiles(directory=STATIC), name="static"),
    deck[-1],
])


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("WEB_PORT", "8502"))
    if PUBLIC:  # load the embedding model, the index and the reranker now, not during the first visitor's question
        from app.retrieval.retriever import retrieve
        threading.Thread(target=retrieve, args=("warm up",), daemon=True).start()
    print(f"Web chat on http://localhost:{port}")
    uvicorn.run(app, host=os.getenv("WEB_HOST", "127.0.0.1"), port=port, log_level="warning",
                proxy_headers=True, forwarded_allow_ips="*")
