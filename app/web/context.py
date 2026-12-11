"""What filled the context window for one answer: the parts behind the web chat's jar.

The totals are the agent's real telemetry (prompt_tokens, completion_tokens). Groq only reports the total
per call, not per part, so the split between parts is an estimate: the characters each LLM step really
sent (router, tool step, answer step in app/agent/graph.py), scaled so the parts add up to the real
prompt_tokens. The UI marks those numbers with ≈.
"""

import json
from functools import lru_cache

from app.agent import graph

CAP = 8000  # Groq free tier: about 8K tokens a minute (D4); one full jar
PARTS = [  # key, colour, label
    ("system", "#141414", "system prompt"),
    ("history", "#7d97d6", "earlier messages"),
    ("chunks", "#1D49A7", "recipe chunks"),
    ("tool", "#F2A93B", "tool result"),
    ("question", "#C6F05E", "your question"),
    ("answer", "#d9d4c7", "model output (all calls)"),  # real total: router + tool choice + answer
]
PROMPT_PARTS = [key for key, _, _ in PARTS if key != "answer"]


@lru_cache(maxsize=1)
def tool_specs_json() -> str:
    """The MCP tool list as the LLM sees it in the tool step; empty when the server can't be listed."""
    try:
        return json.dumps(graph.mcp_tool_specs(), ensure_ascii=False)
    except Exception:
        return ""


def router_schema_json() -> str:
    return json.dumps(graph.RouterOut.model_json_schema(), ensure_ascii=False)


def mcp_calls(result: dict) -> list[dict]:
    return [c for c in result["tool_calls"] if c["name"] != graph.PANTRY_URI]


DISCOVERY_FAILED = "abroad-pantry"  # graph.tool_node's error entry when the MCP tools can't be listed


def tool_step_ran(result: dict) -> bool:
    """Did the tool step's LLM call happen? Yes for a route "tool" question and for a recipe question that
    called a tool (rag -> tool). No when graph.tool_node could not list the MCP tools: it then records only
    an error entry named after the server and returns before calling the LLM. The agent doesn't record
    needs_tool, so a rag question where the model chose no tool is counted as having no tool step."""
    calls = mcp_calls(result)
    if result["route"] == "chat" or any(c["name"] == DISCOVERY_FAILED for c in calls):
        return False
    return result["route"] == "tool" or bool(calls)


def telemetry(result: dict) -> dict | None:
    """The agent's telemetry when it has the token and latency numbers; None when it is missing or broken."""
    tel = result.get("telemetry")
    keys = ("prompt_tokens", "completion_tokens", "latency_ms")
    if not isinstance(tel, dict) or not all(isinstance(tel.get(k), (int, float)) for k in keys):
        return None
    return tel


def tool_line(call: dict) -> str:
    out = f"error: {call['error']}" if call["error"] else json.dumps(call["result"], ensure_ascii=False)
    return f"[Tool {call['name']}({json.dumps(call.get('args') or {}, ensure_ascii=False)})] {out}"  # as graph.context_message


def pantry_line(call: dict) -> str:
    """The pantry exactly as graph.context_message puts it in the answer step."""
    items = call["result"] if isinstance(call.get("result"), list) else []
    return "[Pantry: what the user has at home] " + (graph.pantry_text(items) or "could not be read")


def sent_chars(result: dict, question: str, rewrite: dict | None = None) -> dict[str, int]:
    """Characters per part over every LLM call the agent made for this answer (the question goes into each).
    rewrite: the web chat's follow-up step ({prompt, history, question}) when it ran before the agent."""
    q = len(question)
    chars = dict.fromkeys(PROMPT_PARTS, 0)
    if rewrite:  # the only call that sends earlier messages
        chars["system"] += len(rewrite["prompt"])
        chars["history"] += len(rewrite["history"]) + len("Earlier messages:\n\n\nLast message: ")
        chars["question"] += len(rewrite["question"])
    # router: its prompt plus the strict JSON schema of its output
    chars["system"] += len(graph.ROUTER_PROMPT) + len(router_schema_json())
    chars["question"] += q
    if tool_step_ran(result):
        # tool step: its prompt with the top recipe in it (rag -> tool), plus the MCP tool list
        chars["system"] += len(graph.TOOL_PROMPT.replace("{recipe}", "")) + len(tool_specs_json())
        if result["route"] == "rag" and result["chunks"]:
            chars["chunks"] += len(result["chunks"][0]["text"])
        chars["question"] += q
    if result["route"] == "chat":
        chars["system"] += len(graph.CHAT_PROMPT)
    else:  # answer step: the recipes and tool results in a <context> block, then the question
        chars["system"] += len(graph.ANSWER_PROMPT)
        chars["chunks"] += sum(len(f"[Recipe: {c['title']}]\n{c['text']}") for c in result["chunks"])
        chars["tool"] += sum(len(tool_line(c)) for c in mcp_calls(result))
        for call in result["tool_calls"]:  # the pantry goes in as one text line, not as JSON (graph.context_message)
            if call["name"] == graph.PANTRY_URI:
                chars["tool"] += len(pantry_line(call))
    chars["question"] += q
    return chars  # without the rewrite step history stays 0: the agent itself sends no earlier messages


def split(result: dict, question: str, rewrite: dict | None = None) -> dict[str, int] | None:
    """Tokens per part. Prompt parts ≈ (characters scaled to the real prompt_tokens), answer = the real output
    tokens of all LLM calls. None when the split can't be known: no telemetry, or a route we don't know."""
    tel = telemetry(result)
    if tel is None or result.get("route") not in ("rag", "tool", "chat"):
        return None
    chars = sent_chars(result, question, rewrite)
    total_chars = sum(chars.values())
    exact = {k: tel["prompt_tokens"] * v / total_chars for k, v in chars.items()}
    parts = {k: int(v) for k, v in exact.items()}
    # largest remainder, so the parts add up to exactly the real prompt_tokens
    for k in sorted(exact, key=lambda k: exact[k] - parts[k], reverse=True)[: tel["prompt_tokens"] - sum(parts.values())]:
        parts[k] += 1
    parts["answer"] = tel["completion_tokens"]
    return parts


def peek(result: dict, question: str, rewrite: dict | None = None) -> dict[str, str]:
    """The real text behind each part, for the jar's context preview."""
    system = [f"Follow-up step\n{rewrite['prompt']}"] if rewrite else []
    system += [f"Router step\n{graph.ROUTER_PROMPT}\n+ the router's JSON output schema"]
    if tool_step_ran(result):
        system.append(f"Tool step\n{graph.TOOL_PROMPT}\n+ the MCP tool list")
    system.append(f"Answer step\n{graph.CHAT_PROMPT if result['route'] == 'chat' else graph.ANSWER_PROMPT}")
    chunks = [f"{c['title']} · {c['section']} · score {c['score']:.2f}\n{c['text']}" for c in result["chunks"]]
    tools = [f"MCP {c['name']}({json.dumps(c['args'], ensure_ascii=False)})\n→ "
             + (f"error: {c['error']}" if c["error"] else json.dumps(c["result"], ensure_ascii=False))
             for c in result["tool_calls"]]
    return {
        "system": "\n\n".join(system),
        "history": (f"Sent once, to the follow-up step that rewrote your message:\n{rewrite['history']}" if rewrite
                    else "0 tokens: nothing earlier in this chat, so no follow-up step."),
        "chunks": "\n\n".join(chunks) or "(no recipe search for this question)",
        "tool": "\n\n".join(tools) or "(no MCP tool call for this question)",
        "question": (f"You wrote: {rewrite['question']}\nThe agent got: {question}" if rewrite else question),
        "answer": "The real output tokens of every LLM call for this question: the router, the tool choice "
                  "(if any) and the answer, reasoning included. The answer text:\n\n" + result["answer"],
    }
