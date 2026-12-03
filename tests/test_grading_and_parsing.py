import pytest

from db import candidate_answers_question, connect, load_cases, run_query
from llm import parse_json
from tools import schema_text
from verifier import verify

CASES = {case["case_id"]: case for case in load_cases()}


def grade(connection, case_id, sql):
    return candidate_answers_question(run_query(connection, sql), CASES[case_id])


# --- grading ---------------------------------------------------------------------------

PCT = ("ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM orders WHERE status = 'completed'), 2)")


def test_answer_without_helper_count_column_is_correct(connection):
    sql = (f"SELECT c.segment, {PCT} AS pct FROM orders o JOIN customers c ON o.customer_id = c.customer_id "
           "WHERE o.status = 'completed' GROUP BY c.segment")
    assert grade(connection, "case_004_wrong_denominator", sql)


def test_answer_with_helper_count_column_is_still_correct(connection):
    sql = (f"SELECT c.segment, COUNT(*) AS n, {PCT} AS pct FROM orders o JOIN customers c "
           "ON o.customer_id = c.customer_id WHERE o.status = 'completed' GROUP BY c.segment")
    assert grade(connection, "case_004_wrong_denominator", sql)


def test_answer_with_only_the_group_column_is_wrong(connection):
    sql = "SELECT DISTINCT segment FROM customers"
    assert not grade(connection, "case_004_wrong_denominator", sql)


def test_schema_shown_to_llm_defines_revenue():
    assert "before discounts" in schema_text()


def test_schema_comment_does_not_break_loading():
    con = connect()
    assert run_query(con, "SELECT COUNT(*) AS n FROM orders") == [{"n": 6}]


# --- rate sanity check ------------------------------------------------------------------

RATE_SPEC = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": [],
             "result_type": "rate"}
SHARE = "AVG(CASE WHEN sales_channel = 'online' THEN 1.0 ELSE 0.0 END)"


def sanity(connection, sql):
    return next(c for c in verify(connection, sql, RATE_SPEC).checks if c.name == "result_sanity")


def test_count_column_next_to_a_rate_is_not_flagged(connection):
    sql = f"SELECT COUNT(*) AS completed_orders, {SHARE} AS online_share FROM orders WHERE status = 'completed'"
    assert sanity(connection, sql).status == "pass"


def test_percentage_named_column_may_use_0_to_100(connection):
    sql = f"SELECT 100 * {SHARE} AS online_pct FROM orders WHERE status = 'completed'"
    assert sanity(connection, sql).status == "pass"


def test_share_above_one_is_flagged(connection):
    sql = f"SELECT 100 * {SHARE} AS online_share FROM orders WHERE status = 'completed'"
    assert sanity(connection, sql).status == "fail"


# --- JSON parsing of model replies -----------------------------------------------------

@pytest.mark.parametrize("reply", [
    'Query:\n```sql\nSELECT 1\n```\nAnswer:\n```json\n{"verdict": "correct"}\n```',
    '```\n{"verdict": "correct"}\n```',
    'Here you go: {"verdict": "correct"} hope that helps',
    '```sql\nSELECT 1\n```\n{"verdict": "correct"}',
])
def test_parse_json_finds_the_answer_object(reply):
    assert parse_json(reply) == {"verdict": "correct"}


def test_parse_json_raises_when_there_is_no_object():
    with pytest.raises(ValueError):
        parse_json("```sql\nSELECT 1\n```")
