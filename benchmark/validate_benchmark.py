"""Validate benchmark cases locally without sending ground truth to an LLM."""

import json
from pathlib import Path

import duckdb


BENCHMARK_DIR = Path(__file__).resolve().parent
DATA_DIR = BENCHMARK_DIR / "data"
CASES_DIR = BENCHMARK_DIR / "cases"
TABLES = ("customers", "products", "orders", "order_discounts", "order_items")


def sql_string(value: str) -> str:
    """Return a SQL string literal with embedded quotes escaped."""
    return "'" + value.replace("'", "''") + "'"


def run_query(connection: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    cursor = connection.execute(query)
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def main() -> int:
    case_paths = sorted(CASES_DIR.glob("*.json"))
    if not case_paths:
        print("FAIL: no benchmark case JSON files found")
        return 1

    connection = duckdb.connect(":memory:")

    try:
        connection.execute((DATA_DIR / "schema.sql").read_text(encoding="utf-8"))
        for table_name in TABLES:
            csv_path = (DATA_DIR / f"{table_name}.csv").resolve()
            connection.execute(
                f"COPY {table_name} FROM {sql_string(str(csv_path))} "
                "(HEADER, DELIMITER ',')"
            )

        all_passed = True
        for case_path in case_paths:
            case = json.loads(case_path.read_text(encoding="utf-8"))
            case_id = case.get("case_id", case_path.stem)
            actual_results = {}
            case_passed = True

            for query_key, expected_key in (
                ("correct_sql", "expected_correct_result"),
                ("buggy_sql", "expected_buggy_result"),
            ):
                actual = run_query(connection, case[query_key])
                expected = case[expected_key]
                actual_results[query_key] = actual
                if actual != expected:
                    case_passed = False
                    print(f"  FAIL: {query_key} does not match {expected_key}")
                    print(f"    Expected: {expected}")
                    print(f"    Actual:   {actual}")

            results_differ = (
                actual_results["correct_sql"] != actual_results["buggy_sql"]
            )
            if results_differ != case["expected_detection"]:
                case_passed = False
                print(
                    "  FAIL: expected_detection is "
                    f"{case['expected_detection']}, but query results "
                    f"differ={results_differ}"
                )

            status = "PASS" if case_passed else "FAIL"
            print(f"{status}: {case_id}")
            all_passed = all_passed and case_passed

        overall = "PASS" if all_passed else "FAIL"
        print(f"{overall}: benchmark validation ({len(case_paths)} cases)")
        return 0 if all_passed else 1
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
