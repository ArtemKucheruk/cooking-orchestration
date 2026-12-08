"""Builds the vector index from data/recipes/*.md.

    python -m app.retrieval.build_index

Chunking (decision D6): one chunk = one whole recipe. Our recipes are ~1,760 characters
(~450 tokens), the size of one normal chunk, and in the experiment (app/retrieval/experiment.py)
the whole recipe found the right dish more often than section chunks at the same cost.
The chunk starts with the title and an overview line of front-matter facts (time, servings,
diet, allergens), so the LLM can see them; they are not in the recipe text otherwise.
Rebuilding deletes the old collection first, so nothing is stored twice.
"""

import re
from pathlib import Path

import chromadb
import yaml
from llama_index.core import Document, Settings, StorageContext, VectorStoreIndex
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

from app.retrieval.allergens import EU14

ROOT = Path(__file__).resolve().parents[2]
RECIPES_DIR = ROOT / "data" / "recipes"
CHROMA_DIR = ROOT / "chroma_db"
COLLECTION = "recipes"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"   # the same model must embed the chunks and the questions
SECTIONS = ["about", "ingredients", "steps", "notes"]


def embed_model() -> HuggingFaceEmbedding:
    return HuggingFaceEmbedding(model_name=EMBED_MODEL)


def allergen_key(name: str) -> str:
    # Chroma metadata can't hold lists, so each allergen is its own flag: "tree nuts" -> has_tree_nuts
    return "has_" + name.strip().lower().replace(" ", "_")


def recipe_files() -> list[Path]:
    return sorted(p for p in RECIPES_DIR.glob("*.md") if not p.name.startswith("_"))


def parse_recipe(path: Path) -> tuple[dict, dict[str, str]]:
    """Returns (front matter, {section: text}) for one recipe file."""
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not match:
        raise ValueError(f"{path.name}: no front matter")
    front = yaml.safe_load(match.group(1))
    found = re.findall(r"^## (\w+)\n(.*?)(?=^## |\Z)", match.group(2), re.S | re.M)
    sections = {name.lower(): text.strip() for name, text in found}
    if list(sections) != SECTIONS:
        raise ValueError(f"{path.name}: sections are {list(sections)}, expected {SECTIONS}")
    # a typo like "nuts" in a recipe would make the allergen filter miss it, so only EU-14 names
    wrong = [a for a in front.get("allergens") or [] if a not in EU14]
    if wrong:
        raise ValueError(f"{path.name}: allergens {wrong} are not EU-14 names ({', '.join(EU14)})")
    return front, sections


def overview(front: dict) -> str:
    """One line of front-matter facts."""
    yes_no = lambda v: "yes" if v else "no"
    allergens = ", ".join(front.get("allergens") or []) or "none"
    parts = [
        f"Origin: {front.get('origin', 'unknown')}",
        f"Category: {front['category']}",
        f"Serves {front['servings']}",
        f"Time: {front['total_min']} min total"
        + (f" ({front['prep_min']} prep, {front['cook_min']} cooking)" if "prep_min" in front else ""),
        f"Vegetarian: {yes_no(front['vegetarian'])}",
        f"Vegan: {yes_no(front['vegan'])}",
        f"Allergens: {allergens}",
    ]
    if front.get("aliases"):
        parts.append("Also called: " + ", ".join(front["aliases"]))
    return ". ".join(parts) + "."


def recipe_metadata(front: dict) -> dict:
    metadata = {
        "recipe_id": front["id"],
        "title": front["title"],
        "category": front["category"],
        "vegetarian": int(bool(front["vegetarian"])),   # 0/1: LlamaIndex filters refuse Python bools
        "vegan": int(bool(front["vegan"])),
        "total_min": int(front["total_min"]),
    }
    for a in front.get("allergens") or []:
        metadata[allergen_key(a)] = 1   # recipes without the allergen have no key at all
    return metadata


def recipe_text(front: dict, sections: dict[str, str], with_overview: bool = True) -> tuple[str, dict[str, tuple[int, int]]]:
    """The whole recipe as one text, plus where each section starts and ends (the experiment needs that)."""
    text = front["title"] + ("\n" + overview(front) if with_overview else "")
    spans = {}
    for name in SECTIONS:
        start = len(text) + 1
        text += f"\n{name.capitalize()}\n{sections[name]}"
        spans[name] = (start, len(text))
    return text, spans


def _document(text: str, metadata: dict) -> Document:
    doc = Document(text=text, metadata=metadata)
    # the facts are already in the text; keep the raw keys out of the vector and the prompt
    doc.excluded_embed_metadata_keys = list(metadata)
    doc.excluded_llm_metadata_keys = list(metadata)
    return doc


def recipe_document(path: Path) -> Document:
    """Strategy C (what we index): one document = one whole recipe."""
    front, sections = parse_recipe(path)
    return _document(recipe_text(front, sections)[0], {**recipe_metadata(front), "section": "all"})


def section_documents(path: Path) -> list[Document]:
    """Strategy A (experiment only): one document per section, the about one with the overview."""
    front, sections = parse_recipe(path)
    docs = []
    for name, text in sections.items():
        header = f"{front['title']} - {name.capitalize()}"
        if name == "about":
            header += "\n" + overview(front)
        docs.append(_document(f"{header}\n{text}", {**recipe_metadata(front), "section": name}))
    return docs


def main() -> None:
    files = recipe_files()
    docs = [recipe_document(p) for p in files]

    Settings.llm = None   # building needs no LLM; without this LlamaIndex looks for an OpenAI key
    Settings.embed_model = embed_model()

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    storage = StorageContext.from_defaults(vector_store=ChromaVectorStore(chroma_collection=collection))
    # documents go in as they are, one node each: no splitter, because every recipe is one chunk
    VectorStoreIndex.from_documents(docs, storage_context=storage, transformations=[])

    longest = max(len(d.text) for d in docs)
    print(f"{len(files)} recipes -> {collection.count()} chunks in {CHROMA_DIR.name}/ (longest {longest} characters)")


if __name__ == "__main__":
    main()
