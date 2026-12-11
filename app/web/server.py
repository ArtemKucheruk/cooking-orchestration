"""Web chat: one page that talks to the real agent and shows what filled its context window.

Run:  python -m app.web.server      then open http://localhost:8502  (WEB_PORT changes the port)

The page streams each answer: the agent's steps as they finish (router, pantry, recipe search, tool, answer),
then the answer text token by token, then the totals. It uses the same compiled LangGraph graph as agent()
in app/agent/graph.py, so the answers are the ones the eval scores; the Streamlit page (app/ui) still works.
"""

import json
import os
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
from app.web import context

STATIC = Path(__file__).parent / "static"
MINUTE = 60.0
_spent: deque[tuple[float, int]] = deque()  # (time, tokens) of every answer, to show the 8K/minute budget
_one_at_a_time = threading.Lock()           # one question at a time: the free tier has 8K tokens a minute

# Example questions on the start screen, each with the path it should take (rag / tool / chat).
EXAMPLES = [
    ("How long does chapati dough rest before rolling?", "recipe"),
    ("I can't find sukuma wiki in Belgium. What can I use instead?", "tool"),
    ("The pilau is for 6 people. How much rice and beef do I need for 2?", "recipe + tool"),
    ("How many grams is 3 cups of flour?", "tool"),
    ("What can I cook with what I have in my pantry?", "recipe + pantry"),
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


def run_question(question: str):
    """Stream one question through the agent graph as server-sent events."""
    with _one_at_a_time:
        start = time.perf_counter()
        state: dict = {"question": question, "start": start}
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
        yield sse("done", {**result, "parts": context.split(result, question),
                           "peek": context.peek(result, question), "minute_used": minute_used()})


async def ask(request: Request):
    question = str((await request.json()).get("question", "")).strip()[:1000]
    if not question:
        return JSONResponse({"error": "empty question"}, status_code=400)
    return StreamingResponse(run_question(question), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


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
        "pantry": pantry_items(),
    })


async def index(request: Request):
    return FileResponse(STATIC / "index.html")


app = Starlette(routes=[
    Route("/", index),
    Route("/api/info", info),
    Route("/api/ask", ask, methods=["POST"]),
    Mount("/static", StaticFiles(directory=STATIC), name="static"),
])


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("WEB_PORT", "8502"))
    print(f"Web chat on http://localhost:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
