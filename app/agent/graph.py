"""Agent part. FAKE for now: keyword router, no LLM, calls the fakes directly.

    python -m app.agent.graph "How do I make potato pancakes?"

Round 1 (owner: agent pair): LangGraph StateGraph with router -> rag | tool | chat
-> answer, Groq client (llama-3.1-8b-instant), real token/latency telemetry.
Round 2: call the tools over MCP instead of importing them. Keep agent()'s output shape.
"""

import sys
import time

from app.contracts import AgentResult, Route, ToolCall
from app.mcp_server import tools
from app.retrieval.retriever import retrieve


def _route(question: str) -> Route:
    # TODO(agent): LLM or mixed routing. This is only a placeholder.
    q = question.lower()
    if any(w in q for w in ("scale", "convert", "servings", "substitute", "replace")):
        return "tool"
    if any(w in q for w in ("hello", "hi ", "thanks", "who are you")):
        return "chat"
    return "rag"


def agent(question: str) -> AgentResult:
    start = time.perf_counter()
    route = _route(question)
    chunks, tool_calls = [], []

    if route == "rag":
        chunks = retrieve(question)
        answer = f"[fake] Based on {chunks[0]['title']}: {chunks[0]['text']}"
    elif route == "tool":
        args = {"amount": 2, "from_unit": "glass", "to_unit": "ml"}
        call: ToolCall = {"name": "convert_units", "args": args, "result": None, "error": None}
        try:
            call["result"] = tools.convert_units(**args)
        except ValueError as e:
            call["error"] = str(e)
        tool_calls.append(call)
        answer = f"[fake] Tool result: {call['result'] or call['error']}"
    else:
        answer = "[fake] Hi! Ask me about a home recipe, a conversion or a Belgian substitute."

    return {
        "answer": answer,
        "route": route,
        "chunks": chunks,
        "tool_calls": tool_calls,
        "telemetry": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "ttft_ms": None,
            "model": "fake",
        },
    }


if __name__ == "__main__":
    import json

    print(json.dumps(agent(" ".join(sys.argv[1:]) or "How do I make potato pancakes?"), indent=2))
