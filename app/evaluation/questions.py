"""The test questions: load them and check the format before any evaluation runs.

    python -m app.evaluation.questions      # format check + what the questions cover

Errors stop the evaluation (the scores would be wrong). Warnings don't: for example a
recipe a teammate hasn't added to data/recipes yet.
"""

import json
import sys
from collections import Counter
from pathlib import Path
from typing import get_args

from app.contracts import Route, Section

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "data" / "eval" / "questions.jsonl"
RECIPES = ROOT / "data" / "recipes"
FIELDS = ("id", "question", "expected_answer", "expected_route", "recipe_id", "section")
TOOLS = {"convert_units", "scale_recipe", "find_substitute"}  # the abroad-pantry MCP tools


def check(path: Path = QUESTIONS) -> tuple[list[dict], list[str], list[str]]:
    """Returns (questions, errors, warnings)."""
    questions, errors, warnings, seen = [], [], [], set()
    recipe_ids = {p.stem for p in RECIPES.glob("*.md") if not p.name.startswith("_")}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        where = f"line {n}"
        try:
            q = json.loads(line)
        except json.JSONDecodeError as error:
            errors.append(f"{where}: not valid JSON ({error.msg})")
            continue
        missing = [field for field in FIELDS if field not in q]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
            continue
        where = f"{where} ({q['id']})"
        if q["id"] in seen:
            errors.append(f"{where}: the id is used twice")
        seen.add(q["id"])
        if q["expected_route"] not in get_args(Route):
            errors.append(f"{where}: expected_route must be one of {', '.join(get_args(Route))}")
        if q["section"] is not None and q["section"] not in get_args(Section):
            errors.append(f"{where}: section must be one of {', '.join(get_args(Section))} (lowercase)")
        unknown = set(q.get("expected_tools") or []) - TOOLS
        if unknown:
            errors.append(f"{where}: unknown tool {', '.join(sorted(unknown))}")
        if q["expected_route"] == "rag" and not (q["recipe_id"] and q["section"]):
            warnings.append(f"{where}: rag question without recipe_id + section, so retrieval can't be scored")
        needed = q.get("recipe_ids")  # list questions: every recipe the answer needs (scoring.py)
        if needed is not None and not (isinstance(needed, list) and q["recipe_id"] in needed):
            errors.append(f"{where}: recipe_ids must be a list that includes recipe_id")
            needed = None
        for rid in dict.fromkeys(filter(None, [q["recipe_id"], *(needed or [])])):
            if rid not in recipe_ids:
                warnings.append(f"{where}: recipe {rid} is not in data/recipes yet")
        questions.append(q)
    return questions, errors, warnings


def coverage(questions: list[dict]) -> dict[str, Counter]:
    """What the questions cover. The brief asks for lookups, substitutions and conversions."""
    kinds = Counter()
    for q in questions:
        tools = set(q.get("expected_tools") or [])
        if "find_substitute" in tools:
            kinds["substitution"] += 1
        if tools & {"convert_units", "scale_recipe"}:
            kinds["conversion or scaling"] += 1
        if q["expected_route"] == "rag" and not tools:
            kinds["lookup"] += 1
        if q["expected_route"] == "tool" and not tools:
            kinds["tool, but no expected_tools"] += 1
        if q["expected_route"] == "chat":
            kinds["chat"] += 1
    return {
        "routes": Counter(q["expected_route"] for q in questions),
        "kinds": kinds,
        "by author": Counter(q["id"].split("-")[0] for q in questions),
    }


def main() -> None:
    questions, errors, warnings = check()
    print(f"{len(questions)} questions in {QUESTIONS.relative_to(ROOT)}")
    for name, counts in coverage(questions).items():
        print(f"  {name}: " + ", ".join(f"{key} {value}" for key, value in counts.most_common()))
    for warning in warnings:
        print(f"  warning: {warning}")
    for error in errors:
        print(f"  ERROR: {error}")
    print("Format OK" if not errors else f"{len(errors)} error(s): fix them before running the evaluation")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
