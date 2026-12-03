"""New checks on query shapes that are not in the benchmark cases."""

from conftest import failed_checks
from verifier import verify

DOLLARS = {"expected_group_by": [], "output_unit": "dollars"}


def checks(connection, sql, spec):
    return failed_checks(verify(connection, sql, spec))


def test_null_comparison_in_join_condition(connection):
    sql = ("SELECT COUNT(*) AS n FROM customers c JOIN customer_profiles p "
           "ON p.customer_id = c.customer_id AND p.age <> NULL")
    assert "null_comparison" in checks(connection, sql, {"expected_group_by": []})


def test_units_accepts_division_by_100_after_aggregation_and_flags_cents_in_case(connection):
    ok = "SELECT ROUND(SUM(shipping_cost_cents) / 100, 2) AS dollars FROM shipments"
    bad = ("SELECT SUM(CASE WHEN carrier = 'FastShip' THEN shipping_cost_cents ELSE 0 END) AS dollars "
           "FROM shipments")
    assert "units" not in checks(connection, ok, DOLLARS)
    assert "units" in checks(connection, bad, DOLLARS)


def test_units_flags_mixed_units_inside_one_aggregate(connection):
    sql = ("SELECT SUM(oi.quantity * oi.unit_price + s.shipping_cost_cents) AS total FROM order_items oi "
           "JOIN shipments s ON s.order_id = oi.order_id")
    assert "units" in checks(connection, sql, DOLLARS)


def test_as_of_accepts_half_open_bound_and_flags_current_state(connection):
    spec = {"expected_group_by": [], "as_of": {"date": "2026-01-15", "columns": ["delivered_date"]}}
    ok = "SELECT COUNT(*) AS n FROM shipments WHERE delivered_date < DATE '2026-01-16'"
    bad = "SELECT COUNT(*) AS n FROM shipments WHERE delivered_date IS NOT NULL"
    assert "as_of" not in checks(connection, ok, spec)
    assert "as_of" in checks(connection, bad, spec)


def test_date_range_flags_missing_condition_and_accepts_equivalent_inequalities(connection):
    spec = {"expected_group_by": [], "date_range": {"column": "order_date", "start": "2026-01-05", "end": "2026-01-10"}}
    ok = "SELECT COUNT(*) AS n FROM orders WHERE order_date > DATE '2026-01-04' AND order_date <= '2026-01-10'"
    missing = "SELECT COUNT(*) AS n FROM orders"
    assert "date_range" not in checks(connection, ok, spec)
    assert "date_range" in checks(connection, missing, spec)


def test_average_grain_flags_sum_over_count_star_of_lines(connection):
    spec = {"expected_group_by": [], "average_over": {"key": "order_id"}}
    bad = "SELECT SUM(quantity) * 1.0 / COUNT(*) AS avg_units FROM order_items"
    ok = "SELECT SUM(quantity) * 1.0 / COUNT(DISTINCT order_id) AS avg_units FROM order_items"
    assert "average_grain" in checks(connection, bad, spec)
    assert "average_grain" not in checks(connection, ok, spec)


def test_missing_values_accepts_where_is_not_null_with_count_star(connection):
    spec = {"expected_group_by": [], "missing_values": [{"column": "age", "policy": "exclude"}]}
    ok = "SELECT SUM(age) * 1.0 / COUNT(*) AS avg_age FROM customer_profiles WHERE age IS NOT NULL"
    bad = "SELECT SUM(age) * 1.0 / COUNT(*) AS avg_age FROM customer_profiles"
    assert "missing_values" not in checks(connection, ok, spec)
    assert "missing_values" in checks(connection, bad, spec)


def test_scalar_denominator_without_filter_is_flagged(connection):
    spec = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": []}
    bad = ("SELECT COUNT(*) * 1.0 / (SELECT COUNT(*) FROM orders) AS share FROM orders "
           "WHERE status = 'completed' AND sales_channel = 'online'")
    ok = ("SELECT COUNT(*) * 1.0 / (SELECT COUNT(*) FROM orders WHERE status = 'completed') AS share FROM orders "
          "WHERE status = 'completed' AND sales_channel = 'online'")
    assert "required_filters" in checks(connection, bad, spec)
    assert "required_filters" not in checks(connection, ok, spec)
