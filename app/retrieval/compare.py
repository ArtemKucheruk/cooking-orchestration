"""Compares the retrieval steps in retriever.py: vector, hybrid (+ BM25), reranker, cut-off. No LLM, no Groq.

    python -m app.retrieval.compare

Questions:
  original   the 11 labelled rag questions in data/eval/questions.jsonl
  hard       data/eval/retrieval_questions.jsonl: look-alike dishes asked without their name
             (potato vs cherry varenyky, red vs green borshch, tarator vs snezhanka, ...) and other spellings
  none       dishes we don't have (sushi, pizza, ...)
  open       vague questions ("a quick dinner idea"): no single right recipe, but they need an answer.
             Together with "none" they show why the cut-off can't decide "nothing matches": the
             reranker scores both low, so retriever.py always keeps the best recipe.

Per setup: right recipe at rank 1 / in the top 2 (what the agent gets now), MRR over the top 10, and
milliseconds per question. Ranks are looked up in the top 10, so the reranker always scores 10
recipes here: its time is for 10, while the agent only reranks POOL (see retriever.py). Then, for the reranker setups, whether one score threshold can tell the
"none" questions apart from the right recipes. Results go to results/retrieval_*.csv.
"""

import csv
import json
import time
from datetime import datetime

from app.retrieval.build_index import ROOT
from app.retrieval.retriever import retrieve

MINILM = "cross-encoder/ms-marco-MiniLM-L6-v2"   # small (~90 MB), English, fast
BGE = "BAAI/bge-reranker-base"                     # bigger (~1.1 GB), multilingual
SETUPS = {
    "vector":                {"hybrid": False, "reranker": None},
    "hybrid":                {"hybrid": True,  "reranker": None},
    "vector + MiniLM":       {"hybrid": False, "reranker": MINILM},
    "vector + bge-reranker": {"hybrid": False, "reranker": BGE},
    "hybrid + MiniLM":       {"hybrid": True,  "reranker": MINILM},
    "hybrid + bge-reranker": {"hybrid": True,  "reranker": BGE},
}
DEPTH = 10   # ranks are looked up in the top 10


def load(path: str) -> list[dict]:
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def question_sets() -> dict[str, list[dict]]:
    original = [q for q in load("data/eval/questions.jsonl")
                if q["expected_route"] == "rag" and q["recipe_id"] and q["section"]]
    extra = load("data/eval/retrieval_questions.jsonl")
    return {
        "original": original,
        "hard": [q for q in extra if q["kind"] in ("similar", "spelling")],
        "none": [q for q in extra if q["kind"] == "none"],
        "open": [q for q in extra if q["kind"] == "open"],
    }


def run(setup: dict, questions: list[dict]) -> list[dict]:
    rows = []
    for q in questions:
        start = time.perf_counter()
        found = retrieve(q["question"], top_k=DEPTH, min_score=None, **setup)
        ms = (time.perf_counter() - start) * 1000
        ids = [c["recipe_id"] for c in found]
        rank = ids.index(q["recipe_id"]) + 1 if q["recipe_id"] in ids else None
        rows.append({
            "id": q["id"], "rank": rank, "ms": ms,
            "top": ids[0] if ids else None,
            "top_score": found[0]["score"] if found else None,
            "right_score": found[rank - 1]["score"] if rank else None,
        })
    return rows


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "at1": sum(r["rank"] == 1 for r in rows) / n,
        "at2": sum(r["rank"] is not None and r["rank"] <= 2 for r in rows) / n,
        "mrr": sum(1 / r["rank"] for r in rows if r["rank"]) / n,
        "ms": sum(r["ms"] for r in rows) / n,
    }


def cut_off(positives: list[dict], negatives: list[dict], opens: list[dict]) -> dict:
    """The highest threshold that still keeps every right recipe found in the top 2, how many 'none'
    questions it would empty (good) and how many open questions it would empty too (bad)."""
    kept = [r["right_score"] for r in positives if r["rank"] and r["rank"] <= 2]
    threshold = min(kept)
    return {
        "threshold": threshold,
        "none_emptied": sum(r["top_score"] < threshold for r in negatives),
        "open_emptied": sum(r["top_score"] < threshold for r in opens),
        "lowest_right": threshold,
        "highest_none": max(r["top_score"] for r in negatives),
    }


def main() -> None:
    sets = question_sets()
    print(f"questions: {len(sets['original'])} original, {len(sets['hard'])} hard, {len(sets['none'])} none, {len(sets['open'])} open\n")
    retrieve("warm-up", top_k=1, hybrid=True, reranker=None)   # load the index before timing
    out, misses = [], {}
    print(f"{'setup':<22} {'original @1 @2 MRR':<22} {'hard @1 @2 MRR':<22} {'ms/q':>6}   cut-off on 'none'")
    for name, setup in SETUPS.items():
        if setup["reranker"]:
            retrieve("warm-up", top_k=1, **setup)   # load the reranker before timing
        res = {k: run(setup, qs) for k, qs in sets.items()}
        o, h = summary(res["original"]), summary(res["hard"])
        ms = summary(res["original"] + res["hard"] + res["none"] + res["open"])["ms"]
        row = {"setup": name,
               **{f"original_{k}": round(v, 3) for k, v in o.items() if k != "ms"},
               **{f"hard_{k}": round(v, 3) for k, v in h.items() if k != "ms"},
               "ms_per_question": round(ms)}
        line = (f"{name:<22} {o['at1']:>4.0%} {o['at2']:>4.0%} {o['mrr']:.2f}         "
                f"{h['at1']:>4.0%} {h['at2']:>4.0%} {h['mrr']:.2f}         {ms:>6.0f}   ")
        c = cut_off(res["original"] + res["hard"], res["none"], res["open"])
        row.update({f"cutoff_{k}": v for k, v in c.items()})
        line += (f"right >= {c['lowest_right']:.2f}, none <= {c['highest_none']:.2f}: "
                 f"{c['none_emptied']}/{len(sets['none'])} none emptied, but {c['open_emptied']}/{len(sets['open'])} open too")
        print(line)
        out.append(row)
        misses[name] = [f"{r['id']} (got {r['top']}, right one at {r['rank']})"
                        for r in res["original"] + res["hard"] if r["rank"] != 1]

    print("\nnot at rank 1:")
    for name, m in misses.items():
        print(f"  {name:<22} {', '.join(m) or '-'}")
    path = ROOT / "results" / f"retrieval_{datetime.now():%Y%m%d_%H%M}.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"\nsaved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
