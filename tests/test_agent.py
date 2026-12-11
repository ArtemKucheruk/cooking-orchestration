"""Tests for the agent graph (round 2): the routing, the MCP calls, the pantry, recipe -> tool and TTFT.

    python -m pytest tests/test_agent.py

The Groq model is replaced by a small stand-in that returns fixed router output, tool calls and answer
chunks. Everything else is real: the LangGraph graph and the abroad-pantry MCP server (in-process).
So these tests need no Groq key and no retrieval packages; what the real model decides still needs one
real run: python -m app.evaluation.run_eval --pause 15
"""

import asyncio
import json
import re
import subprocess
import sys
import types

import httpx
import pytest
from groq import BadRequestError
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.utils.function_calling import convert_to_json_schema

from app.agent import graph as g
from app.evaluation.questions import QUESTIONS

USAGE = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
PILAU = {"chunk_id": "c1", "recipe_id": "rya-pilau", "section": "all", "title": "Spiced beef pilau", "score": 0.8,
         "text": "Spiced beef pilau\nServes 6\nIngredients\n- 3 cup | basmati rice\n- 1 kg | beef | stewing beef, cubed"}


class FakeLLM:
    """Stands in for ChatGroq: fixed router output, fixed tool calls, an answer in three chunks."""

    def __init__(self, route="rag", tool_calls=(), **flags):
        self.router_out = g.RouterOut(route=route, needs_tool=flags.get("needs_tool", False),
                                      several_dishes=flags.get("several_dishes", False),
                                      uses_pantry=flags.get("uses_pantry", False),
                                      dish_names=flags.get("dish_names", []), vegetarian=None,
                                      vegan=flags.get("vegan"), max_total_min=None,
                                      exclude_allergens=flags.get("allergens", []))
        self.tool_calls = [{"name": n, "args": a, "id": f"t{i}", "type": "tool_call"} for i, (n, a) in enumerate(tool_calls)]
        self.seen = {}

    def invoke(self, messages):  # after with_structured_output or bind_tools
        if "router" not in self.seen:
            self.seen["router"] = messages
            return {"raw": AIMessage("", usage_metadata=USAGE), "parsed": self.router_out}
        self.seen["tool"] = messages
        return AIMessage("", tool_calls=self.tool_calls, usage_metadata=USAGE)

    def bind_tools(self, specs):
        self.seen["specs"] = specs
        return self

    def stream(self, messages):
        self.seen["answer"] = messages
        yield AIMessageChunk(content="")  # reasoning first: no content yet, so not the first token
        yield AIMessageChunk(content="Here ")
        yield AIMessageChunk(content="you go.", usage_metadata=USAGE)


@pytest.fixture
def fake(monkeypatch):
    """Use a FakeLLM and a fake retriever. Returns (install(**fake_llm_args), retrieve call log)."""
    calls = []
    retriever = types.ModuleType("app.retrieval.retriever")
    retriever.retrieve = lambda query, filters=None, top_k=2: calls.append((query, filters, top_k)) or [PILAU]
    monkeypatch.setitem(sys.modules, "app.retrieval.retriever", retriever)

    def install(**kwargs) -> FakeLLM:
        llm = FakeLLM(**kwargs)
        monkeypatch.setattr(g, "llm", lambda: llm)
        monkeypatch.setattr(g, "router_llm", lambda: llm)
        return llm

    return install, calls


# --- MCP: the agent talks to the abroad-pantry server, it doesn't import tools.py ---

def test_importing_the_agent_needs_no_groq_key_or_retrieval_packages():
    code = ("import sys, app.agent.graph; "
            "print(any(m.split('.')[0] in ('langchain_groq', 'llama_index', 'chromadb') for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "False"


def test_the_llm_gets_the_tools_the_mcp_server_lists():
    specs = g.mcp_tool_specs()
    # the agent gets whatever the server lists, so a new tool must not break this test: the original three are there
    assert {"convert_units", "scale_recipe", "find_substitute"} <= {s["function"]["name"] for s in specs}
    assert all("properties" in s["function"]["parameters"] for s in specs)


def test_tool_calls_go_over_mcp_and_errors_come_back_as_text():
    ok, glass, unknown = g.call_tools([
        ("convert_units", {"amount": 3, "from_unit": "cup", "to_unit": "g", "ingredient": "wheat flour"}),
        ("convert_units", {"amount": 1, "from_unit": "glass", "to_unit": "ml"}),
        ("oven", {}),
    ])
    assert ok["result"] == {"amount": 375.0, "unit": "g"} and ok["error"] is None
    assert glass["result"] is None and "kenyan glass" in glass["error"]  # D3: asks which glass
    assert unknown["result"] is None and unknown["error"]


def test_the_pantry_resource_is_read_over_mcp():
    items = g.read_pantry()
    assert items and {"amount", "unit", "name"} <= set(items[0])


def test_mcp_calls_also_work_inside_a_running_event_loop():
    async def in_a_notebook():  # Jupyter already runs a loop, where asyncio.run() would fail
        return g.call_tools([("find_substitute", {"ingredient": "sirene"})])

    assert "feta" in asyncio.run(in_a_notebook())[0]["result"][0]["substitute"]


# --- router ---

def test_the_router_can_only_send_eu14_allergen_names():
    field = g.RouterOut.model_json_schema()["properties"]["exclude_allergens"]
    allowed = next(s for s in field["anyOf"] if s["type"] == "array")["items"]["enum"]
    assert "tree nuts" in allowed and "peanuts" in allowed and "nuts" not in allowed


def test_null_allergens_are_allowed_and_read_as_none_asked():
    # Groq rejected the router's call when the model sent null here (10 Dec eval, rya-q2)
    assert {"type": "null"} in g.RouterOut.model_json_schema()["properties"]["exclude_allergens"]["anyOf"]
    r = g.RouterOut(route="rag", needs_tool=False, several_dishes=True, uses_pantry=False, dish_names=[],
                    vegetarian=True, vegan=True, max_total_min=30, exclude_allergens=None)
    assert r.exclude_allergens == [] and g.filters_from(r) == {"vegetarian": True, "vegan": True, "max_total_min": 30}


def test_only_asked_filters_are_passed_on():
    r = g.RouterOut(route="rag", needs_tool=False, several_dishes=True, uses_pantry=False, dish_names=[],
                    vegetarian=None, vegan=True, max_total_min=30, exclude_allergens=["tree nuts", "peanuts", "tree nuts"])
    assert g.filters_from(r) == {"vegan": True, "max_total_min": 30, "exclude_allergens": ["tree nuts", "peanuts"]}


def test_a_null_allergen_list_is_allowed_and_means_no_filter():
    # rya-q2 on the real model: the model wrote "exclude_allergens": null and Groq refused it (array only)
    sent_to_groq = convert_to_json_schema(g.RouterOut, strict=True)["properties"]["exclude_allergens"]
    assert {"type": "null"} in sent_to_groq["anyOf"]
    r = g.RouterOut(route="rag", needs_tool=False, several_dishes=True, uses_pantry=False, dish_names=[],
                    vegetarian=None, vegan=True, max_total_min=30, exclude_allergens=None)
    assert g.filters_from(r) == {"vegan": True, "max_total_min": 30}


class RefusingRouter:
    """Stands in for the router call when Groq answers 400 with the given error code."""

    def __init__(self, code):
        self.code = code

    def invoke(self, messages):
        body = {"error": {"message": "refused", "type": "invalid_request_error", "code": self.code}}
        request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        raise BadRequestError(f"Error code: 400 - {body}", response=httpx.Response(400, request=request, json=body), body=body)


def test_router_output_groq_refuses_is_a_plain_search_not_a_crash(fake, monkeypatch):
    install, calls = fake
    install()
    monkeypatch.setattr(g, "router_llm", lambda: RefusingRouter("json_validate_failed"))
    result = g.agent("Which soups are vegan?")
    assert result["route"] == "rag" and result["answer"] == "Here you go."
    assert calls[0][1:] == (None, 1)  # no filters, one recipe: the same default as unparseable output


def test_other_groq_errors_in_the_router_still_fail_loudly(fake, monkeypatch):
    install, _ = fake
    install()
    monkeypatch.setattr(g, "router_llm", lambda: RefusingRouter("invalid_request_error"))
    with pytest.raises(BadRequestError):
        g.agent("Which soups are vegan?")


def test_no_eval_question_is_copied_into_a_prompt():
    # The router prompt's examples were near-copies of five eval questions (found 9 Dec), so the eval was
    # partly scoring examples the model had been shown. Four words in a row from a question count as a copy.
    def runs(text: str) -> set[str]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        return {" ".join(words[i:i + 4]) for i in range(len(words) - 3)}

    prompts = set().union(*(runs(p) for p in (g.ROUTER_PROMPT, g.TOOL_PROMPT, g.ANSWER_PROMPT, g.CHAT_PROMPT)))
    copied = {}
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            q = json.loads(line)
            if overlap := runs(q["question"]) & prompts:
                copied[q["id"]] = sorted(overlap)
    assert copied == {}


def test_the_next_step_after_each_node():
    assert g.after_router({"route": "chat", "uses_pantry": True}) == "answer"
    assert g.after_router({"route": "rag", "uses_pantry": True}) == "pantry"
    assert g.after_router({"route": "rag"}) == "retrieve" and g.after_router({"route": "tool"}) == "tool"
    assert g.after_retrieve({"needs_tool": True, "chunks": [PILAU]}) == "tool"
    assert g.after_retrieve({"needs_tool": True, "chunks": []}) == "answer"  # no recipe: no invented amounts


# --- the whole graph ---

def test_recipe_then_tool_in_one_question(fake):
    install, retrieved = fake
    llm = install(route="rag", needs_tool=True, tool_calls=[("scale_recipe", {
        "ingredients": [{"amount": 3, "unit": "cup", "name": "basmati rice"}, {"amount": 1, "unit": "kg", "name": "beef"}],
        "from_servings": 6, "to_servings": 2})])
    r = g.agent("The pilau is for 6 people. How much rice and beef do I need for 2?")

    assert r["route"] == "rag" and retrieved[0][2] == 1  # one dish -> 1 recipe (D5)
    assert "- 3 cup | basmati rice" in llm.seen["tool"][0].content  # the tool step saw the recipe
    assert [i["amount"] for i in r["tool_calls"][0]["result"]] == [1.0, 0.333]  # calculated by the MCP server
    assert r["answer"] == "Here you go."
    tel = r["telemetry"]
    assert tel["ttft_ms"] is not None and 0 <= tel["ttft_ms"] <= tel["latency_ms"]
    assert tel["prompt_tokens"] == 300 and tel["completion_tokens"] == 30  # router + tool + answer


def test_pantry_question_reads_the_resource_and_searches_several_dishes(fake):
    install, retrieved = fake
    llm = install(route="rag", uses_pantry=True, several_dishes=True)
    r = g.agent("What can I cook with what I have at home?")

    assert r["tool_calls"][0]["name"] == g.PANTRY_URI and r["tool_calls"][0]["result"]
    query, _, top_k = retrieved[0]
    assert "Ingredients at home:" in query and top_k == 3  # several dishes -> 3 recipes (D5)
    assert "[Pantry: what the user has at home]" in llm.seen["answer"][1].content


@pytest.mark.parametrize("question, names, flags", [
    ("I'm allergic to eggs. Can I eat banitsa?", ["banitsa"], {"allergens": ["eggs"]}),  # dan-q1
    ("I'm vegan. Can I eat yahnia or the Chirpan-style meatballs?",
     ["yahnia", "Chirpan-style meatballs"], {"vegan": True}),  # iva-q4
])
def test_named_dishes_are_searched_without_filters(fake, question, names, flags):
    # Danylo's real run (9 Dec): with this rule only in the prompt, the router still sent these filters,
    # and they removed the very dishes the user asked about ("not covered"). Now the code drops them.
    install, retrieved = fake
    install(route="rag", dish_names=names, **flags)  # the router also says "one dish" here
    g.agent(question)
    _, filters, top_k = retrieved[0]
    assert filters is None
    assert top_k == (3 if len(names) > 1 else 1)  # two named dishes -> 3 recipes, whatever the router said


def test_a_failed_tool_call_reaches_the_answer_as_an_error(fake):
    install, _ = fake
    llm = install(route="tool", tool_calls=[("convert_units", {"amount": 2, "from_unit": "glass", "to_unit": "ml"})])
    r = g.agent("How many ml is 2 glasses of milk?")

    assert r["route"] == "tool" and r["tool_calls"][0]["error"]
    assert "error:" in llm.seen["answer"][1].content


def test_an_unreachable_mcp_server_is_an_error_not_a_crash(fake, monkeypatch):
    import socket
    with socket.socket() as s:  # a free port: nothing listens there
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("MCP_URL", f"http://127.0.0.1:{port}/mcp")  # the HTTP server wasn't started
    install, _ = fake
    g.mcp_tool_specs.cache_clear()  # so the tool step has to list the tools again
    try:
        llm = install(route="tool")
        r = g.agent("How many grams is 3 cups of flour?")
        assert "can't be reached" in r["tool_calls"][0]["error"] and r["answer"] == "Here you go."
        assert "error: the MCP server can't be reached" in llm.seen["answer"][1].content
        # tools already listed, then the server goes away: each call gets the error
        calls = g.call_tools([("convert_units", {"amount": 3, "from_unit": "cup", "to_unit": "g"})])
        assert "can't be reached" in calls[0]["error"]
    finally:
        g.mcp_tool_specs.cache_clear()


def test_chat_skips_retrieval_and_tools(fake):
    install, retrieved = fake
    llm = install(route="chat")
    r = g.agent("Thanks, that was great!")
    assert r["route"] == "chat" and not retrieved and r["tool_calls"] == [] and "specs" not in llm.seen


def test_tool_results_go_in_with_their_input():
    # without the input, "500 ml" didn't answer "2 Kenyan glasses of milk" for the model (10 Dec eval, q-example-2)
    call = {"name": "convert_units", "args": {"amount": 2, "from_unit": "kenyan glass", "to_unit": "ml"},
            "result": {"amount": 500.0, "unit": "ml"}, "error": None}
    message = g.context_message({"question": "Convert 2 Kenyan glasses of milk to ml", "chunks": [], "tool_calls": [call]})
    assert '[Tool convert_units({"amount": 2, "from_unit": "kenyan glass", "to_unit": "ml"})] {"amount": 500.0, "unit": "ml"}' in message


def test_recipe_text_goes_in_as_delimited_data():
    message = g.context_message({"question": "How long?", "chunks": [PILAU], "tool_calls": []})
    assert message.startswith("<context>") and "</context>\n\nQuestion: How long?" in message


# --- the checks from the MCP server: check_allergens (in code), check_pantry and check_equipment (the tool step) ---

def test_named_dish_and_an_allergy_is_checked_by_check_allergens_in_code(fake):
    install, calls = fake
    llm = install(dish_names=["banitsa"], allergens=["eggs"])
    result = g.agent("I'm allergic to eggs. Can I eat banitsa?")
    [check] = result["tool_calls"]
    assert check["name"] == "check_allergens" and check["error"] is None
    assert check["args"] == {"recipes": ["banitsa"], "allergens": ["eggs"], "diet": None}
    assert check["result"]["results"][0]["contains"] == ["eggs"]            # from the real recipe file
    assert calls[0][1] in (None, {})                                         # and still no filters on the search (#17)
    assert "tool" not in llm.seen                                            # no second LLM call to pick the tool
    assert '"contains": ["eggs"]' in llm.seen["answer"][1].content           # the answer step sees the result
    assert result["route"] == "rag"                                          # the eval's route stays rag


def test_named_dishes_and_a_diet_are_checked_for_each_dish(fake):
    install, _ = fake
    install(dish_names=["yahnia", "Chirpan-style meatballs"], vegan=True)
    [check] = g.agent("I'm vegan. Can I eat yahnia or the Chirpan-style meatballs?")["tool_calls"]
    assert check["args"]["diet"] == "vegan"
    yahnia, meatballs = check["result"]["results"]
    assert yahnia["diet_ok"] is True and meatballs["diet_ok"] is False


def test_no_allergen_check_when_the_user_asks_us_to_find_dishes(fake):
    install, _ = fake
    llm = install(allergens=["eggs"], vegan=True)                          # a find question: no dish names
    assert g.agent("Which dishes are vegan and have no eggs?")["tool_calls"] == []
    assert "tool" not in llm.seen


def test_no_allergen_check_when_the_user_names_a_dish_but_no_allergy_or_diet(fake):
    install, _ = fake
    install(dish_names=["banitsa"])
    assert g.agent("How long does banitsa bake?")["tool_calls"] == []


def test_an_unknown_dish_is_an_entry_in_the_result_not_a_crash(fake):
    install, _ = fake
    llm = install(dish_names=["sushi"], allergens=["fish"])
    [check] = g.agent("I'm allergic to fish. Can I eat sushi?")["tool_calls"]
    assert check["error"] is None and "No recipe called 'sushi'" in check["result"]["results"][0]["error"]
    assert "No recipe called 'sushi'" in llm.seen["answer"][1].content


def test_an_unreachable_server_is_an_error_for_the_allergen_check_too(fake, monkeypatch):
    install, _ = fake
    install(dish_names=["banitsa"], allergens=["eggs"])
    monkeypatch.setenv("MCP_URL", "http://localhost:1/mcp")
    [check] = g.agent("I'm allergic to eggs. Can I eat banitsa?")["tool_calls"]
    assert check["result"] is None and "can't be reached" in check["error"]


def test_the_allergen_check_and_the_tool_step_can_both_run(fake):
    install, _ = fake
    llm = install(dish_names=["pilau"], allergens=["milk"], needs_tool=True,
                  tool_calls=[("scale_recipe", {"ingredients": [{"amount": 3, "unit": "cup", "name": "basmati rice"}],
                                                "from_servings": 6, "to_servings": 2})])
    names = [c["name"] for c in g.agent("I can't have milk. How much rice for 2 in the pilau?")["tool_calls"]]
    assert names == ["check_allergens", "scale_recipe"]                      # in this order
    assert "tool" in llm.seen


def test_check_pantry_and_check_equipment_run_in_the_tool_step_with_the_recipe_text(fake):
    install, _ = fake
    llm = install(needs_tool=True, tool_calls=[
        ("check_pantry", {"ingredients": [{"amount": 3, "unit": "cup", "name": "basmati rice"}]}),
        ("check_equipment", {"equipment": ["saucepan", "oven"]})])
    result = g.agent("Do I have enough for the pilau, and the right pots?")
    pantry, equipment = result["tool_calls"]
    assert pantry["name"] == "check_pantry" and pantry["result"]["items"][0]["status"] == "missing"   # no rice in the demo pantry
    assert equipment["result"]["missing"] == ["oven"]                                              # the demo kitchen has no oven
    assert "Spiced beef pilau" in llm.seen["tool"][0].content                                     # the tool step got the recipe


def test_the_router_prompt_names_the_new_checks():
    prompt = " ".join(g.ROUTER_PROMPT.split())          # the prompt wraps lines
    for word in ("check the pantry", "equipment", "allergens", "do I have enough"):
        assert word in prompt


def test_the_answer_prompt_never_turns_unknown_into_a_yes():
    assert "unknown" in g.ANSWER_PROMPT and "never turn it into a yes" in g.ANSWER_PROMPT
