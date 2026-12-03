"""The verifier must look inside CTEs and FROM subqueries, not only the outer SELECT."""

from conftest import CHANNEL_SPEC, REVENUE, SEGMENT_SPEC, failed_checks
from verifier import verify

WRONG_JOIN_IN_CTE = (
    f"WITH t AS (SELECT c.segment, {REVENUE} AS revenue FROM orders o "
    "JOIN customers c ON o.customer_id = c.customer_id "
    "JOIN order_items oi ON oi.customer_id = o.customer_id "
    "WHERE o.status = 'completed' GROUP BY c.segment) SELECT * FROM t")

FANOUT_IN_CTE = (
    f"WITH t AS (SELECT o.sales_channel, {REVENUE} AS revenue FROM orders o "
    "JOIN order_items oi ON oi.order_id = o.order_id "
    "JOIN order_discounts d ON d.order_id = o.order_id "
    "WHERE o.status = 'completed' GROUP BY o.sales_channel) SELECT * FROM t")

FANOUT_IN_SUBQUERY = (
    f"SELECT sales_channel, revenue FROM (SELECT o.sales_channel, {REVENUE} AS revenue FROM orders o "
    "JOIN order_items oi ON oi.order_id = o.order_id "
    "JOIN order_discounts d ON d.order_id = o.order_id "
    "WHERE o.status = 'completed' GROUP BY o.sales_channel) s")

BAD_LITERAL_IN_CTE = (
    f"WITH t AS (SELECT o.sales_channel, {REVENUE} AS revenue FROM orders o "
    "JOIN order_items oi ON oi.order_id = o.order_id "
    "WHERE o.status = 'Completed' GROUP BY o.sales_channel) SELECT * FROM t")

# Correct: pre-aggregate items per order, then join to orders, all inside CTEs.
CORRECT_LAYERED_CTES = (
    "WITH items AS (SELECT order_id, SUM(quantity * unit_price) AS revenue FROM order_items GROUP BY order_id), "
    "done AS (SELECT o.order_id, o.sales_channel FROM orders o WHERE o.status = 'completed' "
    "AND EXISTS (SELECT 1 FROM order_discounts d WHERE d.order_id = o.order_id)) "
    "SELECT done.sales_channel, SUM(items.revenue) AS revenue FROM done JOIN items ON items.order_id = done.order_id "
    "GROUP BY done.sales_channel")


def test_wrong_join_inside_cte_is_flagged(connection):
    verdict = verify(connection, WRONG_JOIN_IN_CTE, SEGMENT_SPEC)
    assert "join_keys" in failed_checks(verdict)


def test_fanout_inside_cte_is_flagged(connection):
    verdict = verify(connection, FANOUT_IN_CTE, CHANNEL_SPEC)
    assert "join_fanout" in failed_checks(verdict)


def test_fanout_inside_from_subquery_is_flagged(connection):
    verdict = verify(connection, FANOUT_IN_SUBQUERY, CHANNEL_SPEC)
    assert "join_fanout" in failed_checks(verdict)


def test_unknown_literal_inside_cte_is_flagged(connection):
    verdict = verify(connection, BAD_LITERAL_IN_CTE, {"expected_group_by": ["sales_channel"]})
    assert "filter_literal_domain" in failed_checks(verdict)


def test_correct_layered_ctes_are_not_flagged(connection):
    verdict = verify(connection, CORRECT_LAYERED_CTES, CHANNEL_SPEC)
    assert verdict.error is None
    assert failed_checks(verdict) == []
