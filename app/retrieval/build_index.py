"""Builds the vector index from data/recipes/*.md.

    python -m app.retrieval.build_index

FAKE for now: only lists the recipe files it would index.
"""

from pathlib import Path

RECIPES_DIR = Path(__file__).resolve().parents[2] / "data" / "recipes"


def main() -> None:
    files = sorted(p for p in RECIPES_DIR.glob("*.md") if not p.name.startswith("_"))
    print(f"Found {len(files)} recipe file(s) in {RECIPES_DIR}")
    for p in files:
        print(" -", p.name)
    # TODO(retrieval): parse front matter, chunk (strategy is an experiment), embed, store in Chroma.


if __name__ == "__main__":
    main()
