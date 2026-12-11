"""The web chat server (app/web/server.py) with a fake agent graph: no Groq, no index needed."""
import json

import pytest
from starlette.testclient import TestClient

from app.web import context, server


class Msg:
    def __init__(self, content):
        self.content = content


CHUNK = {"chunk_id": "c1", "recipe_id": "rya-pilau", "section": "all", "title": "Spiced beef pilau",
         "text": "Spiced beef pilau\nServes 6.\nIngredients\n- 3 cups basmati rice\n- 1 kg beef", "score": 0.24}
CALL = {"name": "scale_recipe", "args": {"from_servings": 6, "to_servings": 2,
                                         "ingredients": [{"amount": 3, "name": "basmati rice", "unit": "cup"}]},
        "result": [{"amount": 1.0, "name": "basmati rice", "unit": "cup"}], "error": None}


class FakeGraph:
    """Streams like graph.graph.stream(..., stream_mode=["updates", "messages"])."""

    def stream(self, state, stream_mode):
        yield "updates", {"router": {"route": "rag", "needs_tool": True, "several_dishes": False,
                                     "uses_pantry": False, "filters": {},
                                     "usage": [{"input_tokens": 900, "output_tokens": 40}]}}
        yield "updates", {"retrieve": {"chunks": [CHUNK]}}
        yield "updates", {"tool": {"tool_calls": [CALL], "usage": [{"input_tokens": 1200, "output_tokens": 30}]}}
        yield "messages", (Msg("For 2 people: "), {"langgraph_node": "answer"})
        yield "messages", (Msg("ignored"), {"langgraph_node": "router"})
        yield "messages", (Msg("1 cup rice."), {"langgraph_node": "answer"})
        yield "updates", {"answer": {"answer": "For 2 people: 1 cup rice.", "ttft_ms": 800.0,
                                     "usage": [{"input_tokens": 1100, "output_tokens": 60}]}}


class BrokenGraph:
    def stream(self, state, stream_mode):
        yield "updates", {"router": {"route": "rag"}}
        raise RuntimeError("rate limit")


def events(text: str) -> list[tuple[str, object]]:
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server.graph, "read_pantry", lambda: [{"name": "egg", "amount": 4, "unit": "piece"}])
    server._spent.clear()
    return TestClient(server.app)


def test_info(client):
    info = client.get("/api/info").json()
    assert info["cap"] == context.CAP == 8000
    assert [p["key"] for p in info["parts"]] == ["system", "history", "chunks", "tool", "question", "answer"]
    assert info["pantry"][0]["name"] == "egg"
    assert info["minute_used"] == 0 and len(info["examples"]) == 5


def test_page_and_static(client):
    assert "What are we cooking?" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200


def test_empty_question_is_refused(client):
    assert client.post("/api/ask", json={"question": "   "}).status_code == 400


def test_ask_streams_steps_tokens_and_done(client, monkeypatch):
    monkeypatch.setattr(server.graph, "graph", FakeGraph())
    evs = events(client.post("/api/ask", json={"question": "Pilau for 2?"}).text)
    kinds = [e for e, _ in evs]
    assert kinds[:3] == ["step", "step", "step"] and kinds[-1] == "done"
    assert "".join(d for e, d in evs if e == "token") == "For 2 people: 1 cup rice."  # only the answer node
    done = evs[-1][1]
    tel = done["telemetry"]
    assert (tel["prompt_tokens"], tel["completion_tokens"], tel["ttft_ms"]) == (3200, 130, 800.0)
    assert done["tool_calls"] == [CALL] and done["chunks"] == [CHUNK]
    parts = done["parts"]
    assert sum(v for k, v in parts.items() if k != "answer") == 3200  # the ≈ split adds up to the real prompt
    assert parts["answer"] == 130 and parts["chunks"] > 0 and parts["tool"] > 0
    assert done["minute_used"] == 3330
    assert client.get("/api/info").json()["minute_used"] == 3330


def test_agent_error_becomes_an_error_event(client, monkeypatch):
    monkeypatch.setattr(server.graph, "graph", BrokenGraph())
    evs = events(client.post("/api/ask", json={"question": "x"}).text)
    assert evs[-1] == ("error", "RuntimeError: rate limit")
    assert server.minute_used() == 0


def test_minute_window_forgets_old_answers():
    server._spent.clear()
    server._spent.extend([(100.0, 500), (150.0, 700)])
    assert server.minute_used(now=155.0) == 1200
    assert server.minute_used(now=200.0) == 700
    server._spent.clear()
