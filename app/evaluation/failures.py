"""Failure log: every question that missed a check, what came back, and the step that broke.

    python -m app.evaluation.failures                                   # the newest results/eval_*.csv
    python -m app.evaluation.failures results/eval_<time>.csv > results/failures.md

The cause is the first step that broke, so the fix goes to the right part:

    routing     wrong route                                                 -> agent (router)
    retrieval   a needed recipe is not in the top k, or Ragas context recall < 1
                                                                            -> chunking, embedding, filters, top-k
    tool        a tool call failed, or the expected tool wasn't called      -> LLM's tool arguments, MCP input check
    generation  wrong number although the tool worked, or Ragas faithfulness < 1
                                                                            -> answer step (prompt, model)
    crash       the agent raised an error

Ragas context precision is shown but is not a failure: an extra wrong chunk costs tokens, not the answer.
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from app.evaluation.questions import ROOT, check
from app.evaluation.scoring import RAGAS

STEP = {"routing": "routing", "retrieval": "retrieval", "tool": "tool", "answer": "generation", "error": "crash"}


def cause(row: dict) -> str:
    """The first step that broke, from one CSV row (strings; empty = not measured). "" = nothing broke."""
    if row.get("failed_at"):
        return STEP[row["failed_at"]]
    if row.get("context_recall") and float(row["context_recall"]) < 1:
        return "retrieval"
    if row.get("faithfulness") and float(row["faithfulness"]) < 1:
        return "generation"
    return ""


def log(path: Path) -> str:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    summary = path.with_suffix(".json")
    label = json.loads(summary.read_text(encoding="utf-8")).get("label") if summary.exists() else ""
    expected = {q["id"]: q["expected_answer"] for q in check()[0]}
    misses = [(row, cause(row)) for row in rows if cause(row)]
    by_cause = Counter(c for _, c in misses).most_common()
    lines = [f"# Failure log: {path.name}" + (f" ({label})" if label else ""), "",
             f"{len(misses)} of {len(rows)} questions missed a check. By cause: "
             + (", ".join(f"{c} {n}" for c, n in by_cause) or "none") + "."]
    for row, c in misses:
        ragas = " · ".join(f"{name.replace('_', ' ')} {row[name]}" for name in RAGAS if row.get(name))
        recipes = (row.get("retrieved") or "–") + (f" (missing: {row['missing']})" if row.get("missing") else "")
        tools = row.get("called_tools") or "–"
        lines += ["", f"## {row['id']}: {c}", "",
                  f"- **Question:** {row['question']}",
                  f"- **Expected:** {expected.get(row['id'], '?')}",
                  f"- **Route:** {row.get('route') or '–'} (expected {row['expected_route']})",
                  f"- **Recipes retrieved:** {recipes}",
                  f"- **Tools:** {tools}" + (f" (expected {row['expected_tools']})" if row.get("expected_tools") else ""),
                  *([f"- **Ragas:** {ragas}"] if ragas else []),
                  f"- **Answer:** {' '.join((row.get('answer') or row.get('error') or '–').split())}"]
    return "\n".join(lines)


def main() -> None:
    runs = sorted((ROOT / "results").glob("eval_*.csv"))
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else (runs[-1] if runs else None)
    if path is None:
        sys.exit("No results/eval_*.csv yet: run python -m app.evaluation.run_eval first.")
    print(log(path))


if __name__ == "__main__":
    main()
