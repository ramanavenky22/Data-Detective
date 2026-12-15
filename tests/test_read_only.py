from db import check_read_only
from tools import ToolBox


def test_select_and_cte_are_allowed():
    assert check_read_only("SELECT 1") is None
    assert check_read_only("WITH t AS (SELECT 1 AS a) SELECT a FROM t") is None


def test_mutating_and_multi_statement_sql_is_rejected():
    for sql in ("DELETE FROM orders", "CREATE TABLE x AS SELECT 1", "DROP TABLE orders",
                "SELECT 1; DELETE FROM orders", "COPY orders TO 'out.csv'"):
        assert check_read_only(sql) is not None, sql


def test_tokenizer_error_is_a_rejection_not_a_crash():
    assert "parse error" in check_read_only("SELECT 'abc")


def test_tool_returns_error_to_model_for_unclosed_quote():
    result = ToolBox().run_sql("SELECT 'abc")
    assert "error" in result
