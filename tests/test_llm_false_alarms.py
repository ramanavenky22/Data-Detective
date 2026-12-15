"""Correct LLM-written queries the verifier used to flag (from the NIM runs), plus the bugs the
same checks must still catch."""

from conftest import failed_checks
from verifier import verify

STATUS = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": []}
BY_CHANNEL = {"required_filters": [{"column": "status", "value": "completed"}],
              "expected_group_by": ["sales_channel"]}


def test_scalar_subquery_reading_a_filtered_cte_counts_its_filter(connection):
    sql = ("WITH completed AS (SELECT order_id FROM orders WHERE status = 'completed') "
           "SELECT CAST((SELECT COUNT(*) FROM completed WHERE order_id <> 'x') AS DOUBLE) "
           "/ (SELECT COUNT(*) FROM completed) AS share")
    assert "required_filters" not in failed_checks(verify(connection, sql, STATUS))


def test_scalar_subquery_reading_an_unfiltered_cte_is_flagged(connection):
    sql = ("WITH every_order AS (SELECT order_id FROM orders), "
           "completed AS (SELECT order_id FROM orders WHERE status = 'completed') "
           "SELECT CAST((SELECT COUNT(*) FROM completed) AS DOUBLE) / (SELECT COUNT(*) FROM every_order) AS share")
    assert "required_filters" in failed_checks(verify(connection, sql, STATUS))


def test_query_without_from_has_no_grouping(connection):
    sql = ("WITH per_order AS (SELECT order_id FROM orders WHERE status = 'completed' GROUP BY order_id) "
           "SELECT (SELECT COUNT(*) FROM per_order) AS n")
    assert "grouping" not in failed_checks(verify(connection, sql, STATUS))


AS_OF = {"required_filters": [], "expected_group_by": [],
         "as_of": {"date": "2026-01-15", "columns": ["delivered_date"]}}


def test_as_of_bound_on_max_in_having_counts(connection):
    sql = ("SELECT COUNT(*) AS n FROM (SELECT order_id FROM shipments GROUP BY order_id "
           "HAVING MAX(delivered_date) <= DATE '2026-01-15') t")
    assert "as_of" not in failed_checks(verify(connection, sql, AS_OF))


def test_time_varying_column_without_as_of_bound_is_still_flagged(connection):
    sql = "SELECT COUNT(*) AS n FROM shipments WHERE delivered_date IS NOT NULL"
    assert "as_of" in failed_checks(verify(connection, sql, AS_OF))


RATE = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": [],
        "result_type": "rate"}
PREMIUM_SHARE = ("SELECT SUM(CASE WHEN c.segment = 'Premium' THEN oi.quantity * oi.unit_price ELSE 0 END) "
                 "AS premium_revenue, SUM(oi.quantity * oi.unit_price) AS total_revenue, "
                 "SUM(CASE WHEN c.segment = 'Premium' THEN oi.quantity * oi.unit_price ELSE 0 END) "
                 "/ SUM(oi.quantity * oi.unit_price){scale} AS premium_share FROM orders o "
                 "JOIN order_items oi ON oi.order_id = o.order_id JOIN customers c ON c.customer_id = o.customer_id "
                 "WHERE o.status = 'completed'")


def test_totals_next_to_a_named_rate_are_not_checked_as_rates(connection):
    sql = PREMIUM_SHARE.format(scale="")
    assert "result_sanity" not in failed_checks(verify(connection, sql, RATE))


def test_named_rate_out_of_range_is_still_flagged(connection):
    sql = PREMIUM_SHARE.format(scale=" * 100")
    assert "result_sanity" in failed_checks(verify(connection, sql, RATE))


def test_left_join_null_rows_are_not_fanout(connection):
    sql = ("SELECT o.sales_channel, COALESCE(SUM(d.discount_amount), 0) AS discounts FROM orders o "
           "LEFT JOIN order_discounts d ON o.order_id = d.order_id WHERE o.status = 'completed' "
           "GROUP BY o.sales_channel")
    assert "join_fanout" not in failed_checks(verify(connection, sql, BY_CHANNEL))


def test_real_fanout_through_left_join_is_still_flagged(connection):
    sql = ("SELECT o.sales_channel, SUM(d.discount_amount) AS discounts FROM orders o "
           "LEFT JOIN order_items oi ON oi.order_id = o.order_id "
           "LEFT JOIN order_discounts d ON o.order_id = d.order_id WHERE o.status = 'completed' "
           "GROUP BY o.sales_channel")
    assert "join_fanout" in failed_checks(verify(connection, sql, BY_CHANNEL))


def test_nested_lower_trim_filter_counts(connection):
    sql = ("SELECT SUM(oi.quantity * oi.unit_price) AS revenue FROM orders o "
           "JOIN order_items oi ON oi.order_id = o.order_id WHERE LOWER(TRIM(o.status)) = 'completed'")
    assert "required_filters" not in failed_checks(verify(connection, sql, STATUS))


def test_nested_lower_trim_with_wrong_value_is_flagged(connection):
    sql = ("SELECT SUM(oi.quantity * oi.unit_price) AS revenue FROM orders o "
           "JOIN order_items oi ON oi.order_id = o.order_id WHERE LOWER(TRIM(o.status)) = 'pending'")
    assert "required_filters" in failed_checks(verify(connection, sql, STATUS))
