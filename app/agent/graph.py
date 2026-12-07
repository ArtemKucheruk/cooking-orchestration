"""Agent part: LangGraph router -> rag | tool | chat -> answer, one Groq model for every step.

    python -m app.agent.graph "How do I make potato pancakes?"

Round 1: retrieve() and the tools are imported directly (still fakes until those parts land).
Round 2: call the tools over MCP instead of importing them. Keep agent()'s output shape.
"""

import operator
import os
import sys
import time
from typing import Annotated

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel
from typing_extensions import TypedDict

from app.contracts import AgentResult, Chunk, Filters, Route, ToolCall
from app.mcp_server import tools
from app.retrieval.retriever import retrieve

load_dotenv()
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
# temperature 0 so eval runs are comparable; low reasoning effort saves free-tier tokens
llm = ChatGroq(model=MODEL, temperature=0, reasoning_effort="low", max_retries=3)


class State(TypedDict, total=False):
    question: str
    route: Route
    filters: Filters
    chunks: list[Chunk]
    tool_calls: list[ToolCall]
    answer: str
    usage: Annotated[list[dict], operator.add]  # token usage of every LLM call, summed in agent()


# --- router: one structured-output call picks the route and the retrieval filters ---

class RouterOut(BaseModel):
    # strict json_schema: every field required, so "not asked" is null / [] instead of missing
    route: Route
    vegetarian: bool | None
    vegan: bool | None
    max_total_min: int | None
    exclude_allergens: list[str]


ROUTER_PROMPT = """You route questions for a cooking assistant that knows our team's family recipes
(Ukrainian and other home dishes) and has calculation tools.

Routes:
- rag: anything answered from our recipes: ingredients, steps, cooking times, which dishes are
  vegetarian / vegan / quick, allergens, what a dish is.
- tool: converting an amount between units (glass, spoon, cup, g, ml), scaling servings,
  or finding a Belgian supermarket substitute for a home ingredient.
- chat: greetings, thanks, questions about the assistant itself. No recipe facts needed.

Filters (only for rag): set vegetarian / vegan to true and max_total_min only when the question asks
for them, otherwise null. exclude_allergens uses EU-14 names (gluten, milk, eggs, nuts, ...), otherwise []."""

router_llm = llm.with_structured_output(RouterOut, method="json_schema", strict=True, include_raw=True)


def router(state: State) -> State:
    out = router_llm.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(state["question"])])
    usage = [out["raw"].usage_metadata or {}]
    r = out["parsed"]
    if r is None:  # unparseable output: recipe search is the safest default
        return {"route": "rag", "filters": {}, "usage": usage}
    # drop null / false / [] so retrieve() only gets filters the user asked for
    filters = {k: v for k, v in r.model_dump().items() if k != "route" and v}
    return {"route": r.route, "filters": filters, "usage": usage}


# --- rag ---

def retrieve_node(state: State) -> State:
    return {"chunks": retrieve(state["question"], state.get("filters") or None)}


# --- tool: the LLM picks one tool and its arguments, Python does the maths ---

TOOLS = {
    "convert_units": StructuredTool.from_function(
        tools.convert_units,
        description="Convert a cooking amount between units, e.g. 2 faceted glass -> ml, 3 cup -> g. "
        "Pass the units as the user wrote them; the tool knows home units and plurals. "
        "Pass the ingredient when converting between volume and weight.",
    ),
    "scale_recipe": StructuredTool.from_function(
        tools.scale_recipe, description="Scale ingredient amounts from one number of servings to another."
    ),
    "find_substitute": StructuredTool.from_function(
        tools.find_substitute,
        description="Find a Belgian supermarket substitute for a home ingredient, e.g. smetana, tvorog.",
    ),
}
tool_llm = llm.bind_tools(list(TOOLS.values()))


def tool_node(state: State) -> State:
    msg = tool_llm.invoke([
        SystemMessage(
            "Call the one tool that answers the user's request. Ingredient names in English. "
            # ponytail: guard until the "both" route gives this node the recipe's real ingredients
            "Only use amounts the user wrote. If a recipe's ingredient list is needed and the user did not "
            "give it, call no tool."
        ),
        HumanMessage(state["question"]),
    ])
    calls: list[ToolCall] = []
    for tc in msg.tool_calls:
        call: ToolCall = {"name": tc["name"], "args": tc["args"], "result": None, "error": None}
        try:
            call["result"] = TOOLS[tc["name"]].invoke(tc["args"])
        except Exception as e:  # LLM-made args (unknown tool, bad unit, missing field) must not crash the turn
            call["error"] = f"{type(e).__name__}: {e}"
        calls.append(call)
    return {"tool_calls": calls, "usage": [msg.usage_metadata or {}]}


# --- answer: only from what the earlier steps found ---

ANSWER_PROMPT = """You are a cooking assistant for international students in Belgium.
Answer using ONLY the recipe context and tool results below. If they do not contain the answer,
say that our recipes or tools do not cover it. Do not invent ingredients, amounts or times.
If a tool returned an error, say what went wrong. Keep it short.

Recipe context:
{chunks}

Tool results:
{tool_calls}"""

CHAT_PROMPT = """You are a cooking assistant for international students in Belgium. You know our team's
home recipes, convert units (also a glass or a spoon), scale servings and suggest Belgian supermarket
substitutes. Reply briefly and friendly. Do not state recipe facts here."""


def answer_node(state: State) -> State:
    if state["route"] == "chat":
        system = CHAT_PROMPT
    else:
        chunks = "\n\n".join(f"[{c['title']} / {c['section']}]\n{c['text']}" for c in state.get("chunks", []))
        calls = "\n".join(str(c) for c in state.get("tool_calls", []))
        system = ANSWER_PROMPT.format(chunks=chunks or "(none)", tool_calls=calls or "(none)")
    msg = llm.invoke([SystemMessage(system), HumanMessage(state["question"])])
    return {"answer": msg.content, "usage": [msg.usage_metadata or {}]}


# --- graph ---

builder = StateGraph(State)
builder.add_node("router", router)
builder.add_node("retrieve", retrieve_node)
builder.add_node("tool", tool_node)
builder.add_node("answer", answer_node)
builder.add_edge(START, "router")
builder.add_conditional_edges("router", lambda s: s["route"], {"rag": "retrieve", "tool": "tool", "chat": "answer"})
builder.add_edge("retrieve", "answer")
builder.add_edge("tool", "answer")
builder.add_edge("answer", END)
graph = builder.compile()


def agent(question: str) -> AgentResult:
    start = time.perf_counter()
    s = graph.invoke({"question": question})
    return {
        "answer": s["answer"],
        "route": s["route"],
        "chunks": s.get("chunks", []),
        "tool_calls": s.get("tool_calls", []),
        "telemetry": {
            "prompt_tokens": sum(u.get("input_tokens", 0) for u in s["usage"]),
            "completion_tokens": sum(u.get("output_tokens", 0) for u in s["usage"]),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "ttft_ms": None,  # ponytail: needs a streamed answer node; add with the telemetry work
            "model": MODEL,
        },
    }


if __name__ == "__main__":
    import json

    print(json.dumps(agent(" ".join(sys.argv[1:]) or "How do I make potato pancakes?"), indent=2, ensure_ascii=False))
