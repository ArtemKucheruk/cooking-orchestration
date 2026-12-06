"""Checks that the evaluation marks answers correctly, so we can trust its numbers.

    python -m pytest tests
"""

from app.evaluation.questions import QUESTIONS, check
from app.evaluation.scoring import expected_numbers, score, summarise

QUESTION = {"id": "t-1", "question": "How long does chapati dough rest?", "expected_answer": "30 minutes, covered.",
            "expected_route": "rag", "recipe_id": "rya-chapati", "section": "steps"}


def result(route="rag", chunks=(("rya-chapati", "steps"),), tools=(), answer="Rest it for 30 minutes."):
    return {
        "answer": answer,
        "route": route,
        "chunks": [{"chunk_id": f"c{i}", "recipe_id": r, "section": s, "title": "", "text": "", "score": 0.5}
                   for i, (r, s) in enumerate(chunks)],
        "tool_calls": [{"name": name, "args": {}, "result": None, "error": None} for name in tools],
        "telemetry": {"prompt_tokens": 100, "completion_tokens": 10, "latency_ms": 900.0, "ttft_ms": 200.0, "model": "test"},
    }


def test_a_correct_answer_passes_every_step():
    row = score(QUESTION, result())
    assert row["route_ok"] and row["hit"] and row["hit_rank"] == 1 and row["reciprocal_rank"] == 1.0
    assert row["numbers_ok"] and row["failed_at"] == ""


def test_the_first_broken_step_is_named():
    assert score(QUESTION, result(route="chat"))["failed_at"] == "routing"
    assert score(QUESTION, result(chunks=[("rya-chapati", "notes")]))["failed_at"] == "retrieval"
    assert score(QUESTION, result(answer="Rest it for a while."))["failed_at"] == "answer"
    tool_q = QUESTION | {"expected_route": "tool", "recipe_id": None, "section": None, "expected_tools": ["convert_units"]}
    assert score(tool_q, result(route="tool", tools=["find_substitute"]))["failed_at"] == "tool"


def test_rank_counts_from_the_top():
    row = score(QUESTION, result(chunks=[("rya-pilau", "steps"), ("rya-chapati", "notes"), ("rya-chapati", "steps")]))
    assert row["hit_rank"] == 3 and abs(row["reciprocal_rank"] - 1 / 3) < 1e-9


def test_numbers_in_brackets_are_an_alternative_and_500_equals_500_0():
    assert expected_numbers("1 cup of rice and about 333 g (0.33 kg) of beef.") == [1.0, 333.0]
    q = QUESTION | {"expected_answer": "500 ml"}
    assert score(q, result(answer="That is 500.0 ml."))["numbers_ok"]


def test_checks_that_do_not_apply_stay_empty():
    chat_q = QUESTION | {"expected_route": "chat", "recipe_id": None, "section": None, "expected_answer": "A greeting"}
    row = score(chat_q, result(route="chat", chunks=[]))
    assert row["hit"] is None and row["tools_ok"] is None and row["numbers_ok"] is None


def test_summary_counts_only_questions_where_a_check_applies():
    chat_q = QUESTION | {"id": "t-2", "expected_route": "chat", "recipe_id": None, "section": None, "expected_answer": "Hi"}
    summary = summarise([score(QUESTION, result()), score(chat_q, result(route="rag", chunks=[]))])
    assert summary["routing"] == (1, 2) and summary["hit"] == (1, 1) and summary["mrr"] == 1.0
    assert summary["failed_at"] == {"routing": 1}


def test_the_checker_catches_bad_lines(tmp_path):
    bad = tmp_path / "questions.jsonl"
    bad.write_text("\n".join([
        '{"id": "a", "question": "q", "expected_answer": "x", "expected_route": "mcp", "recipe_id": null, "section": null}',
        '{"id": "a", "question": "q", "expected_answer": "x", "expected_route": "rag", "recipe_id": "rya-chapati", "section": "Steps"}',
        '{"id": "b", "question": "q"}',
        'not json',
        '{"id": "c", "question": "q", "expected_answer": "x", "expected_route": "tool", "recipe_id": null, "section": null, "expected_tools": ["oven"]}',
    ]), encoding="utf-8")
    _, errors, _ = check(bad)
    text = " | ".join(errors)
    for problem in ["expected_route must be", "used twice", "section must be", "missing", "not valid JSON", "unknown tool"]:
        assert problem in text, problem


def test_our_real_question_file_is_valid():
    _, errors, _ = check(QUESTIONS)
    assert errors == []
