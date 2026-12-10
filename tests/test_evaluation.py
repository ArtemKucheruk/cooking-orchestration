"""Checks that the evaluation marks answers correctly, so we can trust its numbers.

    python -m pytest tests
"""

from app.evaluation.failures import cause
from app.evaluation.questions import QUESTIONS, check
from app.evaluation.scoring import expected_numbers, score, summarise

QUESTION = {"id": "t-1", "question": "How long does chapati dough rest?", "expected_answer": "30 minutes, covered.",
            "expected_route": "rag", "recipe_id": "rya-chapati", "section": "steps"}
CONVERT = {"id": "t-3", "question": "How many grams is 3 cups of flour?", "expected_answer": "About 375 g.",
           "expected_route": "tool", "recipe_id": None, "section": None, "expected_tools": ["convert_units"]}


def result(route="rag", chunks=(("rya-chapati", "steps"),), tools=(), answer="Rest it for 30 minutes.", error=None):
    return {
        "answer": answer,
        "route": route,
        "chunks": [{"chunk_id": f"c{i}", "recipe_id": r, "section": s, "title": "", "text": "", "score": 0.5}
                   for i, (r, s) in enumerate(chunks)],
        "tool_calls": [{"name": name, "args": {}, "result": None, "error": error} for name in tools],
        "telemetry": {"prompt_tokens": 100, "completion_tokens": 10, "latency_ms": 900.0, "ttft_ms": 200.0, "model": "test"},
    }


def test_a_correct_answer_passes_every_step():
    row = score(QUESTION, result())
    assert row["route_ok"] and row["hit"] and row["hit_rank"] == 1 and row["reciprocal_rank"] == 1.0
    assert row["failed_at"] == ""
    row = score(CONVERT, result(route="tool", chunks=[], tools=["convert_units"], answer="That is about 375 g."))
    assert row["tools_ok"] and row["numbers_ok"] and row["failed_at"] == ""


def test_the_first_broken_step_is_named():
    assert score(QUESTION, result(route="chat"))["failed_at"] == "routing"
    assert score(QUESTION, result(chunks=[("rya-chapati", "notes")]))["failed_at"] == "retrieval"
    assert score(CONVERT, result(route="tool", chunks=[], tools=["find_substitute"]))["failed_at"] == "tool"
    assert score(CONVERT, result(route="tool", chunks=[], tools=["convert_units"], answer="About 360 g."))["failed_at"] == "answer"


def test_a_tool_call_that_failed_is_not_a_correct_call():
    row = score(CONVERT, result(route="tool", chunks=[], tools=["convert_units"], error="ValueError: unknown unit"))
    assert row["tools_ok"] is False and row["failed_at"] == "tool" and row["called_tools"] == "convert_units (error)"


def test_a_tool_error_fails_even_without_expected_tools():
    q = CONVERT | {"expected_tools": None}
    row = score(q, result(route="tool", chunks=[], tools=["convert_units"], error="ValueError: unknown unit"))
    assert row["tools_ok"] is False and row["failed_at"] == "tool"


def test_a_whole_recipe_chunk_counts_as_every_section():
    row = score(QUESTION, result(chunks=[("rya-pilau", "all"), ("rya-chapati", "all")]))
    assert row["hit_rank"] == 2 and row["failed_at"] == ""


def test_a_list_question_needs_every_recipe_in_the_top_k():
    q = QUESTION | {"recipe_ids": ["rya-chapati", "rya-ugali"]}
    row = score(q, result(chunks=[("rya-chapati", "all"), ("rya-pilau", "all")]))
    assert row["hit"] is False and row["hit_rank"] == 1 and row["missing"] == "rya-ugali" and row["failed_at"] == "retrieval"
    assert score(q, result(chunks=[("rya-ugali", "all"), ("rya-chapati", "all")]))["hit"] is True


def test_the_cause_is_the_first_broken_step_then_ragas():
    assert cause({"failed_at": "answer", "faithfulness": "0.2"}) == "generation"
    assert cause({"failed_at": "", "context_recall": "0.5", "faithfulness": "0.5"}) == "retrieval"
    assert cause({"failed_at": "", "context_recall": "1.0", "faithfulness": "0.714"}) == "generation"
    assert cause({"failed_at": "", "context_recall": "", "faithfulness": "1.0"}) == ""


def test_free_text_answers_are_not_number_checked():
    # "Rest it for half an hour" is right in other words; Ragas judges free text in round 2
    assert score(QUESTION, result(answer="Rest it for half an hour."))["numbers_ok"] is None


def test_rank_counts_from_the_top():
    row = score(QUESTION, result(chunks=[("rya-pilau", "steps"), ("rya-chapati", "notes"), ("rya-chapati", "steps")]))
    assert row["hit_rank"] == 3 and abs(row["reciprocal_rank"] - 1 / 3) < 1e-9


def test_numbers_in_brackets_are_an_alternative_and_500_equals_500_0():
    assert expected_numbers("1 cup of rice and about 333 g (0.33 kg) of beef.") == [1.0, 333.0]
    q = CONVERT | {"expected_answer": "500 ml"}
    assert score(q, result(route="tool", chunks=[], tools=["convert_units"], answer="That is 500.0 ml."))["numbers_ok"]


def test_numbers_within_2_percent_count():
    q = CONVERT | {"expected_answer": "About 333 g."}
    assert score(q, result(route="tool", chunks=[], tools=["convert_units"], answer="333.33 g"))["numbers_ok"]
    assert not score(q, result(route="tool", chunks=[], tools=["convert_units"], answer="320 g"))["numbers_ok"]


def test_checks_that_do_not_apply_stay_empty():
    chat_q = QUESTION | {"expected_route": "chat", "recipe_id": None, "section": None, "expected_answer": "A greeting"}
    row = score(chat_q, result(route="chat", chunks=[]))
    assert row["hit"] is None and row["tools_ok"] is None and row["numbers_ok"] is None


def test_summary_counts_only_questions_where_a_check_applies():
    chat_q = QUESTION | {"id": "t-2", "expected_route": "chat", "recipe_id": None, "section": None, "expected_answer": "Hi"}
    summary = summarise([score(QUESTION, result()), score(chat_q, result(route="rag", chunks=[]))])
    assert summary["routing"] == (1, 2) and summary["hit"] == (1, 1) and summary["mrr"] == 1.0
    assert summary["failed_at"] == {"routing": 1}
    assert summary["judged"] == 0 and summary["faithfulness"] is None


def test_ragas_averages_skip_questions_that_were_not_judged():
    judged = [score(QUESTION, result()) | {"faithfulness": 1.0, "context_recall": 0.5}, score(QUESTION, result())]
    summary = summarise(judged + [score(QUESTION, result()) | {"faithfulness": 0.5}])
    assert summary["judged"] == 2 and summary["faithfulness"] == 0.75 and summary["context_recall"] == 0.5


def test_the_checker_catches_bad_lines(tmp_path):
    bad = tmp_path / "questions.jsonl"
    bad.write_text("\n".join([
        '{"id": "a", "question": "q", "expected_answer": "x", "expected_route": "mcp", "recipe_id": null, "section": null}',
        '{"id": "a", "question": "q", "expected_answer": "x", "expected_route": "rag", "recipe_id": "rya-chapati", "section": "Steps"}',
        '{"id": "b", "question": "q"}',
        'not json',
        '{"id": "c", "question": "q", "expected_answer": "x", "expected_route": "tool", "recipe_id": null, "section": null, "expected_tools": ["oven"]}',
        '{"id": "d", "question": "q", "expected_answer": "x", "expected_route": "rag", "recipe_id": "rya-chapati", "section": "about", "recipe_ids": ["rya-ugali"]}',
    ]), encoding="utf-8")
    _, errors, _ = check(bad)
    text = " | ".join(errors)
    for problem in ["expected_route must be", "used twice", "section must be", "missing", "not valid JSON", "unknown tool",
                    "recipe_ids must be"]:
        assert problem in text, problem


def test_our_real_question_file_is_valid():
    _, errors, _ = check(QUESTIONS)
    assert errors == []
