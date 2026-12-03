"""required_filters: which conditions really restrict the aggregated rows; GROUP BY ALL."""

from conftest import BY_SEGMENT, REVENUE, SEGMENT_SPEC, failed_checks
from verifier import EXECUTION, STATIC, verify

SELECT = f"SELECT c.segment, {REVENUE} AS revenue "
GROUP = " GROUP BY c.segment"


def flagged_by(connection, sql, kinds=(STATIC, EXECUTION)):
    return failed_checks(verify(connection, sql, SEGMENT_SPEC, kinds=kinds))


def test_exists_subquery_does_not_satisfy_the_filter(connection):
    sql = SELECT + BY_SEGMENT + " WHERE EXISTS (SELECT 1 FROM orders o2 WHERE o2.status = 'completed')" + GROUP
    assert "required_filters" in flagged_by(connection, sql)


def test_or_branch_does_not_satisfy_the_filter(connection):
    sql = SELECT + BY_SEGMENT + " WHERE o.status = 'completed' OR o.sales_channel = 'online'" + GROUP
    assert "required_filters" in flagged_by(connection, sql)


def test_in_list_with_extra_values_does_not_satisfy_the_filter(connection):
    sql = SELECT + BY_SEGMENT + " WHERE o.status IN ('completed', 'cancelled')" + GROUP
    assert "required_filters" in flagged_by(connection, sql)


def test_filter_in_inner_join_on_counts(connection):
    sql = (SELECT + "FROM orders o JOIN customers c ON o.customer_id = c.customer_id AND o.status = 'completed' "
           "JOIN order_items oi ON oi.order_id = o.order_id" + GROUP)
    assert flagged_by(connection, sql) == []


def test_filter_in_left_join_on_does_not_count(connection):
    sql = (SELECT + "FROM orders o LEFT JOIN customers c ON o.customer_id = c.customer_id AND o.status = 'completed' "
           "JOIN order_items oi ON oi.order_id = o.order_id" + GROUP)
    assert "required_filters" in flagged_by(connection, sql)


def test_equivalent_exclusion_counts_with_data_but_not_in_static_ablation(connection):
    for where in (" WHERE o.status <> 'cancelled'", " WHERE o.status NOT IN ('cancelled')"):
        sql = SELECT + BY_SEGMENT + where + GROUP
        assert flagged_by(connection, sql) == [], where
        assert "required_filters" in flagged_by(connection, sql, kinds=(STATIC,)), where


def test_exclusion_that_leaves_other_values_does_not_count(connection):
    sql = SELECT + BY_SEGMENT + " WHERE o.status <> 'returned'" + GROUP
    assert "required_filters" in flagged_by(connection, sql)


def test_group_by_all_is_resolved(connection):
    sql = SELECT + BY_SEGMENT + " WHERE o.status = 'completed' GROUP BY ALL"
    assert flagged_by(connection, sql) == []


def test_group_by_all_with_extra_column_is_a_grouping_mistake(connection):
    sql = f"SELECT c.segment, c.region, {REVENUE} AS revenue " + BY_SEGMENT + " WHERE o.status = 'completed' GROUP BY ALL"
    assert "grouping" in flagged_by(connection, sql)
