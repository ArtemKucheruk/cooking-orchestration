"""Chunking experiment: compares chunk strategies on the labelled rag questions. No LLM, no Groq quota.

    python -m app.retrieval.experiment

Strategies (same embedding model, cosine, no filters, same questions):
  A   sections        one chunk per section, about chunk with the front-matter overview
  A0  sections-plain  same, but without the overview header (shows what the overview adds)
  B   fixed-128       whole recipe cut every 128 tokens, 20 overlap (the naive baseline)
  B1  fixed-128+ov    same, with the overview line, so the comparison with C is fair (review R2-4)
  S   semantic        whole recipe (with overview) cut where the meaning of the next sentence changes:
                      SemanticSplitterNodeParser, same embedding model, no LLM (review R2-1)
  C   whole-recipe    one chunk per recipe, overview included (what build_index does, decision D6)
  D   parent-child    search A's section chunks, send the whole recipe of each hit (deduplicated)

Scores per question: right recipe in the results, right recipe + section (a B chunk counts for a
section when it holds at least half of it, so does an S chunk; C and D hold every section), rank of the first right
chunk (MRR), and the characters sent to the LLM (the cost side). Results go to results/.
"""

import csv
import json
from datetime import datetime

from llama_index.core import Document, Settings, VectorStoreIndex
from llama_index.core.node_parser import SemanticSplitterNodeParser, SentenceSplitter

from app.retrieval.build_index import ROOT, embed_model, parse_recipe, recipe_document, recipe_files, recipe_text, section_documents

KS = (1, 2, 4, 6)


def whole_recipe(path, with_overview: bool) -> tuple[Document, dict[str, tuple[int, int]]]:
    """One document per recipe, plus where each section starts and ends in its text."""
    front, sections = parse_recipe(path)
    text, spans = recipe_text(front, sections, with_overview)
    meta = {"recipe_id": front["id"], "section": "all"}
    doc = Document(text=text, metadata=meta, excluded_embed_metadata_keys=list(meta), excluded_llm_metadata_keys=list(meta))
    return doc, spans


def nodes_for(strategy: str):
    files = recipe_files()
    if strategy in ("A", "D"):
        docs = [d for p in files for d in section_documents(p)]
    elif strategy == "A0":
        docs = [d for p in files for d in section_documents(p)]
        for d in docs:
            if d.metadata["section"] == "about":   # drop the overview line (line 2)
                lines = d.text.split("\n")
                d.set_content("\n".join([lines[0]] + lines[2:]))
    elif strategy == "C":
        return [recipe_document(p) for p in files]   # exactly what build_index stores
    elif strategy in ("B", "B1"):
        return split_whole_recipes(SentenceSplitter(chunk_size=128, chunk_overlap=20), with_overview=strategy == "B1")
    elif strategy == "S":
        # a cut where the distance between neighbouring sentences is in the top 5% (the LlamaIndex default)
        splitter = SemanticSplitterNodeParser(buffer_size=1, breakpoint_percentile_threshold=95, embed_model=Settings.embed_model)
        return split_whole_recipes(splitter, with_overview=True)
    for d in docs:
        d.metadata["sections"] = d.metadata["section"]
    return SentenceSplitter(chunk_size=512, chunk_overlap=50).get_nodes_from_documents(docs)


def split_whole_recipes(splitter, with_overview: bool) -> list:
    """Cuts each whole recipe with the splitter and notes which sections each piece holds (at least half)."""
    nodes = []
    for p in recipe_files():
        doc, spans = whole_recipe(p, with_overview)
        for n in splitter.get_nodes_from_documents([doc]):
            start = n.start_char_idx if n.start_char_idx is not None else doc.text.find(n.get_content())
            end = start + len(n.get_content())
            covered = [s for s, (a, b) in spans.items() if min(b, end) - max(a, start) >= (b - a) / 2]
            n.metadata["sections"] = ",".join(covered)
            n.excluded_embed_metadata_keys = list(n.metadata)
            nodes.append(n)
    return nodes


def full_texts() -> dict[str, str]:
    return {d.metadata["recipe_id"]: d.text for d in map(recipe_document, recipe_files())}


def run(strategy: str, index: VectorStoreIndex, questions: list[dict], k: int, parents: dict[str, str]) -> dict:
    rows = []
    for q in questions:
        hits = index.as_retriever(similarity_top_k=k).retrieve(q["question"])
        if strategy == "D":   # parent-child: keep the order, one whole recipe per distinct hit
            seen = list(dict.fromkeys(h.node.metadata["recipe_id"] for h in hits))
            results = [(rid, "all", parents[rid]) for rid in seen]
        else:
            results = [(h.node.metadata["recipe_id"], h.node.metadata.get("sections", "all"), h.node.get_content()) for h in hits]
        rank = next((i + 1 for i, (rid, secs, _) in enumerate(results)
                     if rid == q["recipe_id"] and (secs == "all" or q["section"] in secs.split(","))), None)
        rows.append({
            "recipe_hit": any(rid == q["recipe_id"] for rid, _, _ in results),
            "section_hit": rank is not None,
            "rr": 1 / rank if rank else 0.0,
            "chars": sum(len(t) for _, _, t in results),
        })
    n = len(rows)
    return {
        "strategy": strategy, "k": k, "chunks": len(index.docstore.docs) or None,
        "recipe_hit": sum(r["recipe_hit"] for r in rows) / n,
        "section_hit": sum(r["section_hit"] for r in rows) / n,
        "mrr": round(sum(r["rr"] for r in rows) / n, 3),
        "avg_chars": round(sum(r["chars"] for r in rows) / n),
    }


def main() -> None:
    Settings.llm = None
    Settings.embed_model = embed_model()
    qs = [json.loads(line) for line in (ROOT / "data/eval/questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    qs = [q for q in qs if q["expected_route"] == "rag" and q["recipe_id"] and q["section"]]
    parents = full_texts()
    out = []
    for strategy in ("A", "A0", "B", "B1", "S", "C", "D"):
        nodes = nodes_for(strategy)
        index = VectorStoreIndex(nodes)   # in memory: the experiment never touches chroma_db/
        for k in KS:
            r = run(strategy, index, qs, k, parents)
            r["chunks"] = len(nodes)
            out.append(r)
            print(f"{strategy:<3} k={k}  chunks {len(nodes):>3}  recipe {r['recipe_hit']:.0%}  "
                  f"section {r['section_hit']:.0%}  MRR {r['mrr']:.2f}  chars {r['avg_chars']:>5}")
    path = ROOT / "results" / f"chunking_{datetime.now():%Y%m%d_%H%M}.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"\n{len(qs)} labelled rag questions · saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
