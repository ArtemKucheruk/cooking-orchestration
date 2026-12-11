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
    assert info["minute_used"] == 0 and len(info["examples"]) == len(server.EXAMPLES) == 6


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


# --- the pantry panel (writes go to *.local.csv in a temporary data folder) ---

@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    from app.mcp_server import tools
    for name in ("pantry.csv", "kitchen.csv"):
        (tmp_path / name).write_text((tools.DATA_DIR / name).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "recipes").mkdir()
    (tmp_path / "recipes" / "x.md").write_text("## Ingredients\n- 2 piece | beetroot | raw\n- 1 tsp | salt\n", encoding="utf-8")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    return tmp_path


@pytest.mark.user_files
def test_pantry_edit_reset_cycle(client, data_dir):
    from app.mcp_server import tools
    start = client.get("/api/pantry").json()
    assert start["is_demo"] and start["suggestions"] == ["beetroot", "salt"] and "oven" in start["equipment"]
    items = start["items"] + [{"name": " Basmati  Rice ", "amount": "500", "unit": "gram"},
                              {"name": "egg", "amount": 2, "unit": "piece"}]
    after = client.put("/api/pantry", json={"items": items}).json()
    rice = next(i for i in after["items"] if i["name"] == "basmati rice")
    assert rice == {"amount": 500.0, "unit": "g", "name": "basmati rice"}      # cleaned, "gram" -> "g"
    assert next(i for i in after["items"] if i["name"] == "egg")["amount"] == 6  # 4 demo eggs + 2, one row
    assert not after["is_demo"] and (data_dir / "pantry.local.csv").exists()
    assert tools.get_pantry() == after["items"]                                # what the MCP tools read
    assert tools.check_pantry([{"name": "basmati rice", "amount": 300, "unit": "g"}])["items"][0]["status"] == "enough"
    kit = client.put("/api/pantry", json={"kitchen": ["hob", "pot", "oven"]}).json()["kitchen"]
    assert kit == ["hob", "saucepan", "oven"]                                  # "pot" is the saucepan
    reset = client.post("/api/pantry/reset").json()
    assert reset["is_demo"] and reset["items"] == start["items"] and not (data_dir / "pantry.local.csv").exists()


@pytest.mark.parametrize("item, message", [
    ({"name": "egg", "amount": "lots", "unit": "piece"}, "must be a number"),
    ({"name": "egg", "amount": -1, "unit": "piece"}, ""),
    ({"name": "egg", "amount": 2, "unit": "bucket"}, "Unknown unit"),
    ({"name": "", "amount": 2, "unit": "g"}, "needs a name"),
])
@pytest.mark.user_files
def test_bad_pantry_rows_are_refused_and_nothing_is_written(client, data_dir, item, message):
    res = client.put("/api/pantry", json={"items": [item]})
    assert res.status_code == 400 and message in res.json()["error"]
    assert not (data_dir / "pantry.local.csv").exists()


@pytest.mark.user_files
def test_unknown_equipment_is_refused(client, data_dir):
    res = client.put("/api/pantry", json={"kitchen": ["teleporter"]})
    assert res.status_code == 400 and "not in our equipment table" in res.json()["error"]


# --- follow-up questions ---

def test_follow_up_is_rewritten_before_the_agent_and_counted(client, monkeypatch):
    seen = {}

    class Graph(FakeGraph):
        def stream(self, state, stream_mode):
            seen.update(question=state["question"], usage=list(state["usage"]))
            yield from super().stream(state, stream_mode)

    monkeypatch.setattr(server.graph, "graph", Graph())
    monkeypatch.setattr(server, "rewrite", lambda q, h: ("Pilau for 2 without beef?", {"input_tokens": 300, "output_tokens": 20}))
    history = [{"q": "Pilau recipe?", "a": "Spiced beef pilau ..."}]
    evs = events(client.post("/api/ask", json={"question": "and without beef?", "history": history}).text)
    assert evs[0] == ("step", {"node": "rewrite", "question": "Pilau for 2 without beef?"})
    assert seen["question"] == "Pilau for 2 without beef?"
    done = evs[-1][1]
    assert done["asked"] == "and without beef?" and done["question"] == "Pilau for 2 without beef?"
    assert done["telemetry"]["prompt_tokens"] == 3500 and done["telemetry"]["completion_tokens"] == 150
    assert done["parts"]["history"] > 0 and sum(v for k, v in done["parts"].items() if k != "answer") == 3500


def test_no_history_means_no_rewrite_call(client, monkeypatch):
    monkeypatch.setattr(server.graph, "graph", FakeGraph())
    monkeypatch.setattr(server, "rewrite", lambda q, h: pytest.fail("rewrite must not run without history"))
    done = events(client.post("/api/ask", json={"question": "Pilau for 2?", "history": []}).text)[-1][1]
    assert done["parts"]["history"] == 0 and done["asked"] == done["question"]


def test_history_text_keeps_the_last_three_turns_and_cuts_long_answers():
    turns = [{"q": f"q{i}", "a": "x" * 1000} for i in range(5)]
    text = server.history_text(turns)
    assert "q1" not in text and text.startswith("User: q2") and text.count("x") == 3 * server.HISTORY_ANSWER


# --- hosted (PUBLIC=1): every visitor has their own pantry ---

@pytest.mark.user_files
def test_each_visitor_gets_their_own_pantry(data_dir, monkeypatch):
    from app.mcp_server import tools
    monkeypatch.setattr(server, "PUBLIC", True)
    monkeypatch.setattr(server, "USER_DATA", data_dir / "users")
    a, b = (TestClient(server.app, base_url="https://testserver") for _ in range(2))  # the cookie is https-only
    demo = a.get("/api/pantry").json()["items"]
    a.put("/api/pantry", json={"items": [{"name": "saffron", "amount": 1, "unit": "g"}]})
    assert [i["name"] for i in a.get("/api/pantry").json()["items"]] == ["saffron"]
    assert b.get("/api/pantry").json()["items"] == demo                     # b still sees the demo pantry
    assert not (data_dir / "pantry.local.csv").exists()                     # nobody wrote the shared file
    vid = a.cookies.get("vid")
    assert tools.get_pantry(data_dir / "users" / vid)[0]["name"] == "saffron"


def test_daily_cap_stops_questions(client, monkeypatch):
    monkeypatch.setattr(server, "DAILY_TOKENS", 1000)
    monkeypatch.setattr(server, "_day", {"date": server.time.strftime("%Y-%m-%d"), "tokens": 1000})
    evs = events(client.post("/api/ask", json={"question": "Pilau?"}).text)
    assert evs == [("error", "The demo used today's free model budget. Try again tomorrow.")]


# --- follow the presenter ---

def test_only_the_presenter_moves_the_deck(client, monkeypatch):
    monkeypatch.setattr(server, "DECK_KEY", "k3y")
    monkeypatch.setattr(server, "_deck", {"id": None, "step": 0, "seq": 0})
    assert client.post("/api/deck", json={"key": "wrong", "id": "title", "step": 0}).status_code == 403
    assert client.post("/api/deck", json={"key": "k3y", "id": "<script>", "step": 0}).status_code == 400
    assert client.post("/api/deck", json={"key": "k3y", "id": "chunking", "step": 2}).json() == {"watching": 0}
    assert server._deck == {"id": "chunking", "step": 2, "seq": 1}


def test_no_deck_key_means_nobody_presents(client, monkeypatch):
    monkeypatch.setattr(server, "DECK_KEY", "")
    assert client.post("/api/deck", json={"key": "", "id": "title", "step": 0}).status_code == 403


def test_a_broken_body_is_a_400_not_a_crash(client, monkeypatch):
    monkeypatch.setattr(server, "DECK_KEY", "k3y")
    assert client.post("/api/deck", content=b'{"key":"k3y","step":}', headers={"Content-Type": "application/json"}).status_code == 400
