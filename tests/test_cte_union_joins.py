"""Join keys through CTEs/subqueries, and filters inside UNION branches.

Regression tests for false positives on the held-out v3 negatives (case_123, 124, 127): a
join to a CTE was judged as joining an unknown table, and UNION branches were invisible.
"""

from conftest import REVENUE, failed_checks
from verifier import verify

STATUS = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": []}
CATEGORY = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": ["category"]}


def test_join_to_filtered_cte_traces_key_to_base_table(connection):
    sql = ("WITH east AS (SELECT customer_id FROM customers WHERE region = 'East') "
           f"SELECT {REVENUE} AS revenue FROM orders o JOIN east c USING (customer_id) "
           "JOIN order_items oi USING (order_id) WHERE o.status = 'completed'")
    verdict = verify(connection, sql, STATUS)
    assert "join_keys" not in failed_checks(verdict)
    assert next(c for c in verdict.checks if c.name == "join_keys").status == "pass"


def test_wrong_key_through_cte_is_still_flagged(connection):
    # The CTE renames orders.order_id to customer_id; lineage must follow the rename, so the
    # join is judged as orders.order_id = customers.customer_id, which is not an FK pair.
    sql = ("WITH o2 AS (SELECT order_id AS customer_id, status FROM orders) "
           "SELECT c.segment, COUNT(*) AS n FROM o2 JOIN customers c USING (customer_id) "
           "WHERE o2.status = 'completed' GROUP BY c.segment")
    verdict = verify(connection, sql, {"required_filters": [], "expected_group_by": ["segment"]})
    assert "join_keys" in failed_checks(verdict)


def test_join_to_preaggregated_cte_is_accepted(connection):
    sql = ("WITH per_product AS (SELECT oi.product_id, SUM(oi.quantity * oi.unit_price) AS revenue "
           "FROM orders o JOIN order_items oi USING (order_id) WHERE o.status = 'completed' "
           "GROUP BY oi.product_id) SELECT p.category, SUM(per_product.revenue) AS revenue "
           "FROM per_product JOIN products p USING (product_id) GROUP BY p.category")
    assert failed_checks(verify(connection, sql, CATEGORY)) == []


def test_two_ctes_grouped_by_join_key_are_accepted(connection):
    sql = ("WITH a AS (SELECT o.sales_channel, COUNT(*) AS n FROM orders o WHERE o.status = 'completed' "
           "GROUP BY o.sales_channel), b AS (SELECT o.sales_channel, SUM(oi.quantity) AS units FROM orders o "
           "JOIN order_items oi USING (order_id) WHERE o.status = 'completed' GROUP BY o.sales_channel) "
           "SELECT a.sales_channel, a.n, b.units FROM a JOIN b ON a.sales_channel = b.sales_channel")
    spec = {"required_filters": [{"column": "status", "value": "completed"}],
            "expected_group_by": ["sales_channel"]}
    assert "join_keys" not in failed_checks(verify(connection, sql, spec))


UNION_BRANCH = (f"SELECT {REVENUE} AS revenue FROM orders o JOIN order_items oi USING (order_id) "
                "WHERE {status}o.sales_channel = '{channel}'")


def _union(first_status: str, second_status: str) -> str:
    return ("SELECT SUM(revenue) AS revenue FROM ("
            + UNION_BRANCH.format(status=first_status, channel="online") + " UNION ALL "
            + UNION_BRANCH.format(status=second_status, channel="partner") + ") t")


def test_filter_in_every_union_branch_counts(connection):
    sql = _union("o.status = 'completed' AND ", "o.status = 'completed' AND ")
    assert "required_filters" not in failed_checks(verify(connection, sql, STATUS))


def test_filter_missing_from_one_union_branch_is_flagged(connection):
    sql = _union("o.status = 'completed' AND ", "")
    assert "required_filters" in failed_checks(verify(connection, sql, STATUS))


def test_top_level_union_branches_are_scopes(connection):
    sql = (UNION_BRANCH.format(status="o.status = 'completed' AND ", channel="online") + " UNION ALL "
           + UNION_BRANCH.format(status="", channel="partner"))
    assert "required_filters" in failed_checks(verify(connection, sql, STATUS))


CHANNELS = {"required_filters": [{"column": "status", "value": "completed"},
                                 {"column": "sales_channel", "values": ["online", "partner"]}],
            "expected_group_by": []}
TWO_CHANNEL_BASE = (f"SELECT {REVENUE} AS revenue FROM orders o JOIN order_items oi USING (order_id) "
                    "WHERE o.status = 'completed' AND ")


def test_value_set_filter_matches_in_list(connection):
    sql = TWO_CHANNEL_BASE + "o.sales_channel IN ('online', 'partner')"
    assert "required_filters" not in failed_checks(verify(connection, sql, CHANNELS))


def test_value_set_filter_flags_wrong_member(connection):
    sql = TWO_CHANNEL_BASE + "o.sales_channel IN ('online', 'retail')"
    assert "required_filters" in failed_checks(verify(connection, sql, CHANNELS))


def test_value_set_filter_flags_subset(connection):
    sql = TWO_CHANNEL_BASE + "o.sales_channel = 'online'"
    assert "required_filters" in failed_checks(verify(connection, sql, CHANNELS))


def test_or_on_one_column_counts_as_value_set(connection):
    sql = TWO_CHANNEL_BASE + "(o.sales_channel = 'online' OR o.sales_channel = 'partner')"
    assert "required_filters" not in failed_checks(verify(connection, sql, CHANNELS))


def test_or_over_two_columns_restricts_nothing(connection):
    sql = (f"SELECT {REVENUE} AS revenue FROM orders o JOIN order_items oi USING (order_id) "
           "WHERE o.status = 'completed' OR o.sales_channel = 'online'")
    assert "required_filters" in failed_checks(verify(connection, sql, STATUS))


def test_union_branches_combine_their_values(connection):
    sql = _union("o.status = 'completed' AND ", "o.status = 'completed' AND ")  # online + partner
    assert "required_filters" not in failed_checks(verify(connection, sql, CHANNELS))


PER_CUSTOMER = {"required_filters": [{"column": "status", "value": "completed"}],
                "expected_group_by": [], "average_over": {"key": "customer_id"}}


def test_average_over_cte_grouped_by_other_key_is_flagged(connection):
    sql = (f"WITH t AS (SELECT o.order_id, {REVENUE} AS r FROM orders o JOIN order_items oi USING (order_id) "
           "WHERE o.status = 'completed' GROUP BY o.order_id) SELECT AVG(r) AS avg_revenue FROM t")
    assert "average_grain" in failed_checks(verify(connection, sql, PER_CUSTOMER))


def test_average_over_cte_grouped_by_key_without_projecting_it_passes(connection):
    sql = (f"WITH t AS (SELECT {REVENUE} AS r FROM orders o JOIN order_items oi USING (order_id) "
           "WHERE o.status = 'completed' GROUP BY o.customer_id) SELECT AVG(r) AS avg_revenue FROM t")
    assert "average_grain" not in failed_checks(verify(connection, sql, PER_CUSTOMER))
