"""Runs every test question through the agent and saves the results.

    python -m app.evaluation.run_eval

Checks routing and retrieval hits first (no LLM, saves Groq quota).
Round 2 (owner: eval pair): Ragas Context Precision, Context Recall, Faithfulness + failure log.
"""

import csv
import json
from datetime import datetime
from pathlib import Path

from app.agent.graph import agent

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "data" / "eval" / "questions.jsonl"
RESULTS_DIR = ROOT / "results"


def main() -> None:
    questions = [json.loads(line) for line in QUESTIONS.read_text().splitlines() if line.strip()]
    rows = []
    for q in questions:
        r = agent(q["question"])
        hit = any(c["recipe_id"] == q["recipe_id"] and c["section"] == q["section"] for c in r["chunks"])
        rows.append({
            "id": q["id"],
            "route_ok": r["route"] == q["expected_route"],
            "retrieval_hit": hit if q["expected_route"] == "rag" else "",
            "latency_ms": r["telemetry"]["latency_ms"],
            "prompt_tokens": r["telemetry"]["prompt_tokens"],
            "completion_tokens": r["telemetry"]["completion_tokens"],
            "answer": r["answer"],
        })

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"eval_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    route_acc = sum(r["route_ok"] for r in rows) / len(rows)
    print(f"{len(rows)} questions, routing accuracy {route_acc:.0%}, saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
