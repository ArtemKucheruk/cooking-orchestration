"""Scores one agent answer against one test question, step by step.

Each check is one step of the pipeline, so a failure shows where it broke:

    routing   did the question take the expected route (rag / tool / chat)?
    retrieval was the labelled recipe + section in the retrieved chunks? (hit@k, rank)
              List questions ("which dishes are vegan?") name every recipe the answer needs in
              recipe_ids: all of them must be in the top k. The rank stays the one of recipe_id.
    tool      were the expected MCP tools called, without an error?
    answer    for calculations (convert_units, scale_recipe): is the expected number in the answer?

Exact match only works for numbers a tool calculates ("375 g = 375 g"). Free-text answers
can be right in other words, so they are judged by Ragas (faithfulness) in round 2.
No LLM here, so it's free and gives the same result every run.
"""

import math
import re
from collections import Counter

from app.contracts import AgentResult, TestQuestion

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
CALCULATING_TOOLS = {"convert_units", "scale_recipe"}
RAGAS = ["context_precision", "context_recall", "faithfulness"]  # filled by judge.py with --ragas, 0..1


def numbers(text: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in NUMBER.findall(text)]


def expected_numbers(expected_answer: str) -> list[float]:
    """The numbers an answer must contain. Text in brackets is another way to say it, e.g. '333 g (0.33 kg)'."""
    return numbers(re.sub(r"\([^)]*\)", "", expected_answer))


def hit_rank(q: TestQuestion, result: AgentResult) -> int | None:
    """Position (1 = top) of the first chunk from the labelled recipe + section, or None if it wasn't retrieved.
    A whole-recipe chunk (section "all", D6) holds every section, so it counts too."""
    for rank, chunk in enumerate(result["chunks"], start=1):
        if chunk["recipe_id"] == q["recipe_id"] and chunk["section"] in (q["section"], "all"):
            return rank
    return None


def score(q: TestQuestion, result: AgentResult) -> dict:
    """One row of the score sheet. None means the check doesn't apply to this question."""
    route_ok = result["route"] == q["expected_route"]
    labelled = q["expected_route"] == "rag" and bool(q["recipe_id"] and q["section"])
    rank = hit_rank(q, result) if labelled else None
    retrieved = [chunk["recipe_id"] for chunk in result["chunks"]]
    missing = [r for r in q.get("recipe_ids") or [] if r not in retrieved] if labelled else []
    hit = rank is not None and not missing
    expected_tools = q.get("expected_tools") or []
    worked = {call["name"] for call in result["tool_calls"] if not call["error"]}  # an error is not a correct call
    errored = any(call["error"] for call in result["tool_calls"])
    # without expected_tools a tool error still counts: the agent never retries, so the answer is built on it
    tools_ok = set(expected_tools) <= worked if expected_tools else (False if errored else None)
    wanted = expected_numbers(q["expected_answer"]) if CALCULATING_TOOLS & set(expected_tools) else []
    got = numbers(result["answer"])
    # ±2%: the tool says 333.33 g where the label says 333 g; 360 for 375 (4%) still fails
    numbers_ok = all(any(math.isclose(w, g, rel_tol=0.02) for g in got) for w in wanted) if wanted else None

    if not route_ok:
        failed_at = "routing"
    elif labelled and not hit:
        failed_at = "retrieval"
    elif tools_ok is False:
        failed_at = "tool"
    elif numbers_ok is False:
        failed_at = "answer"
    else:
        failed_at = ""

    tel = result["telemetry"]
    return {
        "id": q["id"],
        "question": q["question"],
        "expected_route": q["expected_route"],
        "route": result["route"],
        "route_ok": route_ok,
        "hit": hit if labelled else None,
        "hit_rank": rank,
        "reciprocal_rank": (1 / rank if rank else 0.0) if labelled else None,
        "retrieved": "; ".join(retrieved),
        "missing": "; ".join(missing),
        "expected_tools": "; ".join(expected_tools),
        "called_tools": "; ".join(f'{c["name"]} (error)' if c["error"] else c["name"] for c in result["tool_calls"]),
        "tools_ok": tools_ok,
        "numbers_ok": numbers_ok,
        "failed_at": failed_at,
        "chunks": len(result["chunks"]),
        "prompt_tokens": tel["prompt_tokens"],
        "completion_tokens": tel["completion_tokens"],
        "latency_ms": tel["latency_ms"],
        "ttft_ms": tel["ttft_ms"],
        "model": tel["model"],
        "answer": result["answer"],
        "error": "",
    }


def error_row(q: TestQuestion, error: Exception) -> dict:
    """The agent crashed on this question: every check fails, and the error is kept."""
    return {"id": q["id"], "question": q["question"], "expected_route": q["expected_route"],
            "failed_at": "error", "error": f"{type(error).__name__}: {error}"}


def summarise(rows: list[dict]) -> dict:
    def rate(column: str) -> tuple[int, int]:
        values = [row.get(column) for row in rows if row.get(column) is not None]
        return sum(bool(v) for v in values), len(values)

    ok = [row for row in rows if not row.get("error")]

    def mean(column: str) -> float | None:
        values = [row[column] for row in ok if row.get(column) is not None]
        return round(sum(values) / len(values), 3) if values else None

    reciprocal = [row["reciprocal_rank"] for row in ok if row.get("reciprocal_rank") is not None]
    ttft = [row["ttft_ms"] for row in ok if row.get("ttft_ms") is not None]
    models = Counter(row["model"] for row in ok)
    return {
        "questions": len(rows),
        "routing": rate("route_ok"),
        "hit": rate("hit"),
        "k": max((row["chunks"] for row in ok if row.get("hit") is not None), default=0),
        "mrr": sum(reciprocal) / len(reciprocal) if reciprocal else None,
        "tools": rate("tools_ok"),
        "numbers": rate("numbers_ok"),
        "failed_at": dict(Counter(row["failed_at"] for row in rows if row["failed_at"])),
        "judged": sum(any(row.get(c) is not None for c in RAGAS) for row in ok),
        **{column: mean(column) for column in RAGAS},
        "prompt_tokens": sum(row["prompt_tokens"] for row in ok),
        "completion_tokens": sum(row["completion_tokens"] for row in ok),
        "avg_latency_ms": sum(row["latency_ms"] for row in ok) / len(ok) if ok else None,
        "avg_ttft_ms": sum(ttft) / len(ttft) if ttft else None,
        "model": models.most_common(1)[0][0] if models else None,
    }
