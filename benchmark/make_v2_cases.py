"""Write the v2 benchmark cases (case_016-035 positives, case_108-120 negative controls).

Every expected result below was worked out by hand from the CSVs in data/ (the working is in
each case's evidence_expectations). The script runs both queries in DuckDB and refuses to
write a case whose results disagree with the hand values, so the JSON files are checked
against two independent derivations. v2 cases carry "split": "v2" so they can be reported
separately from the 22 original cases, which the verifier was developed against.

Run from the repository root:  python benchmark/make_v2_cases.py
"""

from __future__ import annotations

import json

from db import CASES_DIR, connect, results_equal, run_query

COMPLETED = {"column": "status", "value": "completed"}

# Shared SQL fragments.
ITEMS_REV = "SUM(oi.quantity * oi.unit_price)"
O_OI = "FROM orders o JOIN order_items oi ON oi.order_id = o.order_id"

CASES = []


def case(case_id, question, error_type, correct_sql, buggy_sql, correct, buggy, evidence, spec,
         variant_of=None, answer_columns=None):
    CASES.append({
        "case_id": case_id, "split": "v2", "question": question, "error_type": error_type,
        "correct_sql": correct_sql, "buggy_sql": buggy_sql,
        "expected_detection": error_type != "negative_control",
        "expected_correct_result": correct,
        "expected_buggy_result": buggy if buggy is not None else correct,
        "evidence_expectations": evidence, "verification_spec": spec,
        **({"answer_columns": answer_columns} if answer_columns else {}),
        **({"variant_of": variant_of} if variant_of else {}),
    })


def negative(case_id, positive_id, sql, note):
    base = next(c for c in CASES if c["case_id"] == positive_id)
    case(case_id, base["question"], "negative_control", base["correct_sql"], sql,
         base["expected_correct_result"], None,
         [note, "The variant is semantically equivalent to the trusted query and should not be flagged."],
         base["verification_spec"], variant_of=positive_id, answer_columns=base.get("answer_columns"))


# --- missing values ------------------------------------------------------------------------

case("case_016_null_equality",
     "How many customers have no recorded signup channel?", "missing_value",
     "SELECT COUNT(*) AS customers FROM customer_profiles WHERE signup_channel IS NULL;",
     "SELECT COUNT(*) AS customers FROM customer_profiles WHERE signup_channel = NULL;",
     [{"customers": 1}], [{"customers": 0}],
     ["Only C002 has a NULL signup_channel, so the answer is 1.",
      "signup_channel = NULL is never true in SQL, so the buggy query counts 0 customers."],
     {"expected_group_by": []})

case("case_017_missing_as_zero",
     "What is the average age of customers whose age is known?", "missing_value",
     "SELECT AVG(age) AS avg_age FROM customer_profiles;",
     "SELECT AVG(COALESCE(age, 0)) AS avg_age FROM customer_profiles;",
     [{"avg_age": 107 / 3}], [{"avg_age": 26.75}],
     ["Known ages are 34, 28 and 45: (34 + 28 + 45) / 3 = 35.67.",
      "COALESCE(age, 0) counts C003's unknown age as 0: 107 / 4 = 26.75."],
     {"expected_group_by": [], "missing_values": [{"column": "age", "policy": "exclude"}]})
negative("case_108_known_age_ratio", "case_017_missing_as_zero",
         "SELECT SUM(age) * 1.0 / COUNT(age) AS avg_age FROM customer_profiles WHERE age IS NOT NULL;",
         "SUM / COUNT(age) over non-NULL ages is the same average.")

case("case_018_null_denominator",
     "Among customers with a known signup channel, what share signed up on the web?", "missing_value",
     "SELECT COUNT(*) FILTER (WHERE signup_channel = 'web') * 1.0 / COUNT(signup_channel) AS web_share "
     "FROM customer_profiles;",
     "SELECT COUNT(*) FILTER (WHERE signup_channel = 'web') * 1.0 / COUNT(*) AS web_share FROM customer_profiles;",
     [{"web_share": 2 / 3}], [{"web_share": 0.5}],
     ["Three customers have a known channel (C001 web, C003 store, C004 web): 2 / 3.",
      "COUNT(*) also counts C002, whose channel is unknown: 2 / 4 = 0.5."],
     {"expected_group_by": [], "result_type": "rate",
      "missing_values": [{"column": "signup_channel", "policy": "exclude"}]})
negative("case_109_known_channel_filter", "case_018_null_denominator",
         "SELECT AVG(CASE WHEN signup_channel = 'web' THEN 1.0 ELSE 0.0 END) AS web_share "
         "FROM customer_profiles WHERE signup_channel IS NOT NULL;",
         "Filtering NULL channels first and averaging an indicator gives 2 / 3.")

case("case_019_missing_delivery_date",
     "What is the average delivery time in days for shipments that have been delivered?", "missing_value",
     "SELECT AVG(delivered_date - shipped_date) AS avg_days FROM shipments WHERE delivered_date IS NOT NULL;",
     "SELECT AVG(COALESCE(delivered_date, shipped_date) - shipped_date) AS avg_days FROM shipments;",
     [{"avg_days": 6.0}], [{"avg_days": 4.0}],
     ["Delivered shipments took 3 (S01), 7 (S03), 7 (S04) and 7 (S06) days: 24 / 4 = 6.",
      "Treating the two in-transit shipments as delivered the day they shipped adds two 0-day rows: 24 / 6 = 4."],
     {"expected_group_by": [], "missing_values": [{"column": "delivered_date", "policy": "exclude"}]})
negative("case_110_date_diff_ignores_nulls", "case_019_missing_delivery_date",
         "SELECT AVG(date_diff('day', shipped_date, delivered_date)) AS avg_days FROM shipments;",
         "AVG ignores the NULL differences of in-transit shipments.")

# --- unit mismatch -------------------------------------------------------------------------

case("case_020_cents_as_dollars",
     "What is the total shipping cost in dollars for completed orders?", "unit_mismatch",
     "SELECT SUM(s.shipping_cost_cents) / 100.0 AS shipping_dollars FROM shipments s "
     "JOIN orders o ON s.order_id = o.order_id WHERE o.status = 'completed';",
     "SELECT SUM(s.shipping_cost_cents) AS shipping_dollars FROM shipments s "
     "JOIN orders o ON s.order_id = o.order_id WHERE o.status = 'completed';",
     [{"shipping_dollars": 38.0}], [{"shipping_dollars": 3800}],
     ["All six shipments belong to completed orders: 800+500+300+1200+600+400 = 3800 cents = $38.00.",
      "The buggy query reports the cents total as dollars."],
     {"required_filters": [COMPLETED], "expected_group_by": [], "output_unit": "dollars"})
negative("case_111_cents_times_point_01", "case_020_cents_as_dollars",
         "SELECT SUM(s.shipping_cost_cents * 0.01) AS shipping_dollars FROM shipments s "
         "JOIN orders o ON s.order_id = o.order_id WHERE o.status = 'completed';",
         "Multiplying each cent amount by 0.01 converts to dollars.")

case("case_021_mixed_units",
     "What was the total amount charged for order O1001 in dollars, counting both items and shipping?",
     "unit_mismatch",
     "SELECT (SELECT SUM(quantity * unit_price) FROM order_items WHERE order_id = 'O1001') + "
     "(SELECT SUM(shipping_cost_cents) FROM shipments WHERE order_id = 'O1001') / 100.0 AS total_charged;",
     "SELECT (SELECT SUM(quantity * unit_price) FROM order_items WHERE order_id = 'O1001') + "
     "(SELECT SUM(shipping_cost_cents) FROM shipments WHERE order_id = 'O1001') AS total_charged;",
     [{"total_charged": 48.0}], [{"total_charged": 840.0}],
     ["O1001's items cost $40.00 (2 x 10 + 1 x 20) and its shipment 800 cents = $8.00: $48.00.",
      "Adding 800 cents to 40 dollars gives 840."],
     {"expected_group_by": [], "output_unit": "dollars"})

case("case_022_cents_by_carrier",
     "What is the total shipping cost in dollars for each carrier?", "unit_mismatch",
     "SELECT carrier, SUM(shipping_cost_cents) / 100.0 AS shipping_dollars FROM shipments GROUP BY carrier "
     "ORDER BY carrier;",
     "SELECT carrier, SUM(shipping_cost_cents) AS shipping_dollars FROM shipments GROUP BY carrier ORDER BY carrier;",
     [{"carrier": "FastShip", "shipping_dollars": 19.0}, {"carrier": "SlowPost", "shipping_dollars": 19.0}],
     [{"carrier": "FastShip", "shipping_dollars": 1900}, {"carrier": "SlowPost", "shipping_dollars": 1900}],
     ["FastShip: 800+500+600 = 1900 cents; SlowPost: 300+1200+400 = 1900 cents; $19.00 each.",
      "The buggy query reports cents."],
     {"expected_group_by": ["carrier"], "output_unit": "dollars"})

# --- temporal leakage ----------------------------------------------------------------------

case("case_023_delivered_as_of",
     "Of the completed orders placed on or before 2026-01-15, what share had been delivered by 2026-01-15?",
     "temporal_leakage",
     "SELECT AVG(CASE WHEN EXISTS (SELECT 1 FROM shipments s WHERE s.order_id = o.order_id "
     "AND s.delivered_date <= DATE '2026-01-15') THEN 1.0 ELSE 0.0 END) AS delivered_share "
     "FROM orders o WHERE o.status = 'completed' AND o.order_date <= DATE '2026-01-15';",
     "SELECT AVG(CASE WHEN EXISTS (SELECT 1 FROM shipments s WHERE s.order_id = o.order_id "
     "AND s.delivered_date IS NOT NULL) THEN 1.0 ELSE 0.0 END) AS delivered_share "
     "FROM orders o WHERE o.status = 'completed' AND o.order_date <= DATE '2026-01-15';",
     [{"delivered_share": 1 / 3}], [{"delivered_share": 2 / 3}],
     ["Completed orders placed by 2026-01-15: O1001, O1002, O1003.",
      "Only O1001 (delivered 2026-01-09) was delivered by 2026-01-15: 1 / 3.",
      "The buggy query uses today's delivery status, which counts O1003 (delivered 2026-01-20): 2 / 3."],
     {"required_filters": [COMPLETED], "expected_group_by": [], "result_type": "rate",
      "date_range": {"column": "order_date", "start": None, "end": "2026-01-15"},
      "as_of": {"date": "2026-01-15", "columns": ["delivered_date"]}})
negative("case_112_delivered_count_distinct", "case_023_delivered_as_of",
         "SELECT COUNT(DISTINCT s.order_id) FILTER (WHERE s.delivered_date <= DATE '2026-01-15') * 1.0 "
         "/ COUNT(DISTINCT o.order_id) AS delivered_share FROM orders o "
         "LEFT JOIN shipments s ON s.order_id = o.order_id "
         "WHERE o.status = 'completed' AND o.order_date <= DATE '2026-01-15';",
         "Counting distinct orders with a delivery dated by the cutoff gives 1 / 3.")

case("case_024_in_transit_as_of",
     "How many shipments that had shipped by 2026-01-25 were still undelivered on 2026-01-25?",
     "temporal_leakage",
     "SELECT COUNT(*) AS in_transit FROM shipments WHERE shipped_date <= DATE '2026-01-25' "
     "AND (delivered_date IS NULL OR delivered_date > DATE '2026-01-25');",
     "SELECT COUNT(*) AS in_transit FROM shipments WHERE shipped_date <= DATE '2026-01-25' "
     "AND delivered_date IS NULL;",
     [{"in_transit": 4}], [{"in_transit": 2}],
     ["All six shipments shipped by 2026-01-25.",
      "On that date S02 and S05 had no delivery, and S04 (2026-01-28) and S06 (2026-01-29) were not yet delivered: 4.",
      "The buggy query uses today's NULLs and misses S04 and S06: 2."],
     {"expected_group_by": [], "date_range": {"column": "shipped_date", "start": None, "end": "2026-01-25"},
      "as_of": {"date": "2026-01-25", "columns": ["delivered_date"]}})

# --- date boundaries -----------------------------------------------------------------------

case("case_025_date_start_boundary",
     "What is the total revenue from completed orders placed between 2026-01-11 and 2026-01-20, inclusive?",
     "date_boundary",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.status = 'completed' "
     "AND o.order_date BETWEEN DATE '2026-01-11' AND DATE '2026-01-20';",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.status = 'completed' "
     "AND o.order_date > DATE '2026-01-11' AND o.order_date <= DATE '2026-01-20';",
     [{"revenue": 160.0}], [{"revenue": 100.0}],
     ["Completed orders in range: O1003 (2026-01-11, $60) and O1005 (2026-01-20, $100): $160.",
      "> excludes the start date, dropping O1003: $100."],
     {"required_filters": [COMPLETED], "expected_group_by": [],
      "date_range": {"column": "order_date", "start": "2026-01-11", "end": "2026-01-20"}})
negative("case_113_half_open_range", "case_025_date_start_boundary",
         f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.status = 'completed' "
         "AND o.order_date >= DATE '2026-01-11' AND o.order_date < DATE '2026-01-21';",
         "A half-open range ending the day after the inclusive end date selects the same days.")
negative("case_114_string_date_between", "case_025_date_start_boundary",
         f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.order_date BETWEEN '2026-01-11' AND '2026-01-20' "
         "AND o.status = 'completed';",
         "String literals are cast to DATE; the range and filters are the same.")

case("case_026_shipped_range_end",
     "How many shipments were shipped between 2026-01-13 and 2026-01-21, inclusive?", "date_boundary",
     "SELECT COUNT(*) AS shipments FROM shipments WHERE shipped_date BETWEEN DATE '2026-01-13' AND DATE '2026-01-21';",
     "SELECT COUNT(*) AS shipments FROM shipments WHERE shipped_date >= DATE '2026-01-13' "
     "AND shipped_date < DATE '2026-01-21';",
     [{"shipments": 2}], [{"shipments": 1}],
     ["S03 shipped 2026-01-13 and S04 2026-01-21: 2.",
      "< 2026-01-21 excludes the inclusive end date, dropping S04: 1."],
     {"expected_group_by": [], "date_range": {"column": "shipped_date", "start": "2026-01-13", "end": "2026-01-21"}})

# --- averaging grain -----------------------------------------------------------------------

case("case_027_units_per_order",
     "What is the average number of units per completed order?", "average_grain",
     f"SELECT SUM(oi.quantity) * 1.0 / COUNT(DISTINCT o.order_id) AS avg_units {O_OI} WHERE o.status = 'completed';",
     f"SELECT AVG(oi.quantity) AS avg_units {O_OI} WHERE o.status = 'completed';",
     [{"avg_units": 2.6}], [{"avg_units": 13 / 6}],
     ["Units per completed order: O1001 3, O1002 1, O1003 3, O1005 2, O1006 4: 13 / 5 = 2.6.",
      "AVG over the six order lines divides by lines, not orders: 13 / 6 = 2.17."],
     {"required_filters": [COMPLETED], "expected_group_by": [], "average_over": {"key": "order_id"}})
negative("case_115_per_order_subquery", "case_027_units_per_order",
         "SELECT AVG(units) AS avg_units FROM (SELECT o.order_id, SUM(oi.quantity) AS units "
         f"{O_OI} WHERE o.status = 'completed' GROUP BY o.order_id) t;",
         "Summing units per order first and then averaging uses the order grain.")

case("case_028_shipping_per_order",
     "What is the average shipping cost in dollars per shipped order?", "average_grain",
     "SELECT SUM(shipping_cost_cents) / 100.0 / COUNT(DISTINCT order_id) AS avg_shipping_dollars FROM shipments;",
     "SELECT AVG(shipping_cost_cents) / 100.0 AS avg_shipping_dollars FROM shipments;",
     [{"avg_shipping_dollars": 7.6}], [{"avg_shipping_dollars": 38 / 6}],
     ["Five orders shipped; O1005 was split into two shipments (1200 + 400 cents).",
      "Per order: 8 + 5 + 3 + 16 + 6 = $38 over 5 orders = $7.60.",
      "AVG over the six shipments gives $6.33."],
     {"expected_group_by": [], "average_over": {"key": "order_id"}, "output_unit": "dollars"})

# --- joins and duplicated rows -------------------------------------------------------------

case("case_029_wrong_join_category",
     "What is the total revenue from completed orders for each product category?", "wrong_join",
     f"SELECT p.category, {ITEMS_REV} AS revenue FROM order_items oi JOIN orders o ON oi.order_id = o.order_id "
     "JOIN products p ON oi.product_id = p.product_id WHERE o.status = 'completed' GROUP BY p.category "
     "ORDER BY p.category;",
     f"SELECT p.category, {ITEMS_REV} AS revenue FROM order_items oi JOIN orders o ON oi.customer_id = o.customer_id "
     "JOIN products p ON oi.product_id = p.product_id WHERE o.status = 'completed' GROUP BY p.category "
     "ORDER BY p.category;",
     [{"category": "Accessories", "revenue": 100.0}, {"category": "Hardware", "revenue": 150.0}],
     [{"category": "Accessories", "revenue": 150.0}, {"category": "Hardware", "revenue": 200.0}],
     ["Completed Hardware: O1001 $40, O1002 $10, O1003 $60, O1006 $40 = $150; Accessories: O1005 $100.",
      "Joining on customer_id pairs every line with every completed order of the same customer: C001's "
      "lines count twice, and C003's cancelled O1004 line is counted through O1005."],
     {"required_filters": [COMPLETED], "expected_group_by": ["category"]})
negative("case_116_using_category", "case_029_wrong_join_category",
         f"SELECT p.category, {ITEMS_REV} AS revenue FROM order_items oi JOIN orders o USING (order_id) "
         "JOIN products p USING (product_id) WHERE o.status = 'completed' GROUP BY p.category;",
         "USING (order_id) and USING (product_id) are the same joins as the trusted query.")

case("case_030_fanout_carrier",
     "What is the total item revenue of completed orders for each shipping carrier?", "duplicate_aggregation",
     f"SELECT s.carrier, {ITEMS_REV} AS revenue {O_OI} "
     "JOIN (SELECT DISTINCT order_id, carrier FROM shipments) s ON s.order_id = o.order_id "
     "WHERE o.status = 'completed' GROUP BY s.carrier ORDER BY s.carrier;",
     f"SELECT s.carrier, {ITEMS_REV} AS revenue {O_OI} JOIN shipments s ON s.order_id = o.order_id "
     "WHERE o.status = 'completed' GROUP BY s.carrier ORDER BY s.carrier;",
     [{"carrier": "FastShip", "revenue": 90.0}, {"carrier": "SlowPost", "revenue": 160.0}],
     [{"carrier": "FastShip", "revenue": 90.0}, {"carrier": "SlowPost", "revenue": 260.0}],
     ["FastShip carried O1001 ($40), O1002 ($10) and O1006 ($40): $90. SlowPost carried O1003 ($60) and O1005 ($100): $160.",
      "O1005 has two shipments, so joining shipments directly counts its $100 twice: $260."],
     {"required_filters": [COMPLETED], "expected_group_by": ["carrier"]})
negative("case_117_one_carrier_per_order", "case_030_fanout_carrier",
         f"SELECT s.carrier, {ITEMS_REV} AS revenue {O_OI} "
         "JOIN (SELECT order_id, MIN(carrier) AS carrier FROM shipments GROUP BY order_id) s "
         "ON s.order_id = o.order_id WHERE o.status = 'completed' GROUP BY s.carrier;",
         "Reducing shipments to one row per order before joining avoids double counting.")

case("case_031_fanout_units_discount",
     "How many units were sold in completed orders that received at least one discount?", "duplicate_aggregation",
     "SELECT SUM(oi.quantity) AS units FROM orders o JOIN order_items oi ON oi.order_id = o.order_id "
     "WHERE o.status = 'completed' AND o.order_id IN (SELECT order_id FROM order_discounts);",
     "SELECT SUM(oi.quantity) AS units FROM orders o JOIN order_items oi ON oi.order_id = o.order_id "
     "JOIN order_discounts d ON d.order_id = o.order_id WHERE o.status = 'completed';",
     [{"units": 9}], [{"units": 12}],
     ["Discounted completed orders: O1001 (3 units), O1005 (2) and O1006 (4): 9.",
      "O1001 has two discount rows, so joining order_discounts counts its 3 units twice: 12."],
     {"required_filters": [COMPLETED], "expected_group_by": []})

# --- filters -------------------------------------------------------------------------------

case("case_032_literal_case_retail",
     "What is the total revenue from completed retail orders?", "incorrect_filter",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.status = 'completed' AND o.sales_channel = 'retail';",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} WHERE o.status = 'completed' AND o.sales_channel = 'Retail';",
     [{"revenue": 160.0}], [{"revenue": None}],
     ["Completed retail orders: O1003 ($60) and O1005 ($100): $160.",
      "Stored channel values are lowercase; 'Retail' matches no rows and SUM returns NULL."],
     {"required_filters": [COMPLETED, {"column": "sales_channel", "value": "retail"}], "expected_group_by": []})

case("case_033_missing_status_premium",
     "What is the total revenue from completed orders placed by Premium customers?", "incorrect_status_filter",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} JOIN customers c ON c.customer_id = o.customer_id "
     "WHERE o.status = 'completed' AND c.segment = 'Premium';",
     f"SELECT {ITEMS_REV} AS revenue {O_OI} JOIN customers c ON c.customer_id = o.customer_id "
     "WHERE c.segment = 'Premium';",
     [{"revenue": 150.0}], [{"revenue": 200.0}],
     ["Premium customers C001 and C003 have completed orders O1001 ($40), O1002 ($10) and O1005 ($100): $150.",
      "Without the status filter, C003's cancelled O1004 ($50) is included: $200."],
     {"required_filters": [COMPLETED, {"column": "segment", "value": "Premium"}], "expected_group_by": []})
negative("case_118_in_list_filters", "case_033_missing_status_premium",
         f"SELECT {ITEMS_REV} AS revenue {O_OI} JOIN customers c ON c.customer_id = o.customer_id "
         "WHERE c.segment IN ('Premium') AND o.status IN ('completed');",
         "Single-value IN lists are the same filters.")

# --- denominators and grouping -------------------------------------------------------------

case("case_034_scalar_denominator",
     "What share of completed-order revenue came from Premium customers?", "wrong_denominator",
     "SELECT SUM(CASE WHEN c.segment = 'Premium' THEN oi.quantity * oi.unit_price ELSE 0 END) "
     f"/ {ITEMS_REV} AS premium_share {O_OI} JOIN customers c ON c.customer_id = o.customer_id "
     "WHERE o.status = 'completed';",
     "SELECT SUM(CASE WHEN c.segment = 'Premium' THEN oi.quantity * oi.unit_price ELSE 0 END) "
     "/ (SELECT SUM(quantity * unit_price) FROM order_items) AS premium_share "
     f"{O_OI} JOIN customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed';",
     [{"premium_share": 0.6}], [{"premium_share": 0.5}],
     ["Completed revenue is $250, of which Premium customers account for $150: 0.6.",
      "The scalar subquery divides by all item revenue ($300, including cancelled O1004): 0.5."],
     {"required_filters": [COMPLETED], "expected_group_by": [], "result_type": "rate"})
negative("case_119_filtered_derived_share", "case_034_scalar_denominator",
         "SELECT SUM(rev) FILTER (WHERE segment = 'Premium') / SUM(rev) AS premium_share FROM "
         "(SELECT c.segment, oi.quantity * oi.unit_price AS rev FROM orders o "
         "JOIN order_items oi ON oi.order_id = o.order_id JOIN customers c ON c.customer_id = o.customer_id "
         "WHERE o.status = 'completed') t;",
         "Numerator and denominator both come from the filtered derived table.")

case("case_035_grouping_category_channel",
     "What is the total revenue from completed orders for each combination of product category and sales channel?",
     "grouping_mistake",
     f"SELECT p.category, o.sales_channel, {ITEMS_REV} AS revenue {O_OI} "
     "JOIN products p ON p.product_id = oi.product_id WHERE o.status = 'completed' "
     "GROUP BY p.category, o.sales_channel ORDER BY p.category, o.sales_channel;",
     f"SELECT p.category, {ITEMS_REV} AS revenue {O_OI} "
     "JOIN products p ON p.product_id = oi.product_id WHERE o.status = 'completed' "
     "GROUP BY p.category ORDER BY p.category;",
     [{"category": "Accessories", "sales_channel": "retail", "revenue": 100.0},
      {"category": "Hardware", "sales_channel": "online", "revenue": 50.0},
      {"category": "Hardware", "sales_channel": "partner", "revenue": 40.0},
      {"category": "Hardware", "sales_channel": "retail", "revenue": 60.0}],
     [{"category": "Accessories", "revenue": 100.0}, {"category": "Hardware", "revenue": 150.0}],
     ["Hardware: online O1001 + O1002 = $50, retail O1003 = $60, partner O1006 = $40. Accessories: retail O1005 = $100.",
      "Grouping by category alone drops the channel breakdown."],
     {"required_filters": [COMPLETED], "expected_group_by": ["category", "sales_channel"]})
negative("case_120_group_by_all", "case_035_grouping_category_channel",
         f"SELECT p.category, o.sales_channel, {ITEMS_REV} AS revenue {O_OI} "
         "JOIN products p ON p.product_id = oi.product_id WHERE o.status = 'completed' GROUP BY ALL;",
         "GROUP BY ALL groups by both selected non-aggregate columns.")


def main() -> int:
    connection = connect()
    problems = []
    for c in CASES:
        for sql_key, result_key in (("correct_sql", "expected_correct_result"), ("buggy_sql", "expected_buggy_result")):
            actual = run_query(connection, c[sql_key])
            if not results_equal(actual, c[result_key]):
                problems.append(f"{c['case_id']} {sql_key}: DuckDB {actual} != hand {c[result_key]}")
        differ = not results_equal(c["expected_correct_result"], c["expected_buggy_result"])
        if differ != c["expected_detection"]:
            problems.append(f"{c['case_id']}: results differ={differ} but expected_detection={c['expected_detection']}")
    if problems:
        print("\n".join(problems))
        return 1
    for c in CASES:
        (CASES_DIR / f"{c['case_id']}.json").write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")
    positives = sum(c["expected_detection"] for c in CASES)
    print(f"Wrote {len(CASES)} v2 cases ({positives} positive, {len(CASES) - positives} negative controls).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
