"""Runs every test question through the agent, scores each step and saves the results.

    python -m app.evaluation.run_eval                        # the agent in app/agent/graph.py
    python -m app.evaluation.run_eval --mock                 # the UI's mock agent, to try the scoring
    python -m app.evaluation.run_eval --label "C3 sections"  # name the run, e.g. a chunking strategy
    python -m app.evaluation.run_eval --pause 8              # seconds between questions (Groq free tier)
    python -m app.evaluation.run_eval --ragas                # + Ragas (app/evaluation/judge.py), ~9K tokens a question

Checks the questions first (app/evaluation/questions.py), then scores routing, retrieval
(hit@k and MRR), tool calls and numbers in the answer, plus tokens and latency, without
an LLM (no Groq quota). With --ragas an LLM judge adds Context Precision, Context Recall and
Faithfulness after all questions are answered. Saves results/eval_<time>.csv (one row per
question) and a summary .json next to it, so runs can be compared (chunking, reranker on/off).
"""

import argparse
import csv
import json
import sys
import time
from datetime import datetime

from app.evaluation.questions import ROOT, check
from app.evaluation.scoring import RAGAS, error_row, score, summarise

RESULTS_DIR = ROOT / "results"
COLUMNS = ["id", "question", "expected_route", "route", "route_ok", "hit", "hit_rank", "reciprocal_rank",
           "retrieved", "missing", "expected_tools", "called_tools", "tools_ok", "numbers_ok", "failed_at", *RAGAS, "chunks",
           "prompt_tokens", "completion_tokens", "latency_ms", "ttft_ms", "model", "answer", "error"]


def report(summary: dict) -> str:
    def part(pair: tuple[int, int]) -> str:
        ok, n = pair
        return f"{ok}/{n} ({ok / n:.0%})" if n else "not measured"

    mrr = f"   MRR {summary['mrr']:.2f}" if summary["mrr"] is not None else ""
    latency = f"{summary['avg_latency_ms']:.0f} ms" if summary["avg_latency_ms"] is not None else "–"
    ttft = f"{summary['avg_ttft_ms']:.0f} ms" if summary["avg_ttft_ms"] is not None else "–"
    failed = ", ".join(f"{step} {n}" for step, n in summary["failed_at"].items()) or "none"
    ragas = (" · ".join(f"{c.replace('_', ' ')} {summary[c]:.2f}" for c in RAGAS if summary[c] is not None)
             + f"  ({summary['judged']} questions)") if summary["judged"] else "not run (--ragas)"
    return "\n".join([
        f"{summary['questions']} questions · {summary['label'] or 'no label'} · {summary['agent']} · model {summary['model']}",
        f"  Routing     {part(summary['routing'])}",
        f"  Hit@{summary['k']:<7} {part(summary['hit'])}{mrr}",
        f"  Tools       {part(summary['tools'])}",
        f"  Numbers     {part(summary['numbers'])}",
        f"  Ragas       {ragas}",
        f"  Tokens      {summary['prompt_tokens']:,} prompt + {summary['completion_tokens']:,} output",
        f"  Latency     {latency} average · first token {ttft}",
        f"  Failed at   {failed}",
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the agent on our test questions.")
    parser.add_argument("--mock", action="store_true", help="use the UI's mock agent instead of the real one")
    parser.add_argument("--label", default="", help="a name for this run, e.g. the chunking strategy")
    # Groq's free tier allows about 8,000 tokens a minute (D4). A real question costs ~1,240 prompt tokens
    # plus output over 3 LLM calls (Danylo, PR #8 review); 6 s went over the limit, 15 s ran clean.
    parser.add_argument("--pause", type=float, default=None,
                        help="seconds to wait between questions (default 15, or 0 with --mock)")
    parser.add_argument("--ragas", action="store_true",
                        help="also judge context precision, context recall and faithfulness (uses Groq quota)")
    args = parser.parse_args()
    pause = args.pause if args.pause is not None else (0 if args.mock else 15)

    questions, errors, warnings = check()
    if errors:
        print("Fix the questions first (python -m app.evaluation.questions):")
        print("\n".join(f"  {error}" for error in errors))
        sys.exit(1)
    for warning in warnings:
        print(f"warning: {warning}")

    if args.mock:
        from app.ui.mock_agent import mock_agent as agent
    else:
        from app.agent.graph import agent

    rows, answered = [], []
    for n, q in enumerate(questions, start=1):
        if n > 1 and pause:
            time.sleep(pause)
        print(f"[{n}/{len(questions)}] {q['id']}", flush=True)
        try:
            result = agent(q["question"])
            rows.append(score(q, result))
            answered.append((q, result, rows[-1]))
        except Exception as error:  # keep going: one crash shouldn't hide the other scores
            rows.append(error_row(q, error))

    if args.ragas:
        from app.evaluation.judge import judge  # imports ragas only when asked
        judge(answered)

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now()
    out = RESULTS_DIR / f"eval_{stamp:%Y%m%d_%H%M%S}.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    summary = summarise(rows) | {"label": args.label, "agent": "mock agent" if args.mock else "agent",
                                 "time": stamp.isoformat(timespec="seconds"), "rows": out.name}
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(report(summary))
    print(f"Saved {out.relative_to(ROOT)} and {out.with_suffix('.json').name}")


if __name__ == "__main__":
    main()
