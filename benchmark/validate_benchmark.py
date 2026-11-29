"""Validate the expected results for the starter benchmark case."""

import json
from pathlib import Path

import duckdb


BENCHMARK_DIR = Path(__file__).resolve().parent
DATA_DIR = BENCHMARK_DIR / "data"
CASE_PATH = BENCHMARK_DIR / "cases" / "case_001_wrong_join.json"
TABLES = ("customers", "products", "orders", "order_discounts", "order_items")


def sql_string(value: str) -> str:
    """Return a SQL string literal with embedded quotes escaped."""
    return "'" + value.replace("'", "''") + "'"


def run_query(connection: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    cursor = connection.execute(query)
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def main() -> int:
    case = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    connection = duckdb.connect(":memory:")

    try:
        connection.execute((DATA_DIR / "schema.sql").read_text(encoding="utf-8"))
        for table_name in TABLES:
            csv_path = (DATA_DIR / f"{table_name}.csv").resolve()
            connection.execute(
                f"COPY {table_name} FROM {sql_string(str(csv_path))} "
                "(HEADER, DELIMITER ',')"
            )

        checks = (
            ("correct_sql", "expected_correct_result"),
            ("buggy_sql", "expected_buggy_result"),
        )
        passed = True
        for query_key, expected_key in checks:
            actual = run_query(connection, case[query_key])
            expected = case[expected_key]
            matches = actual == expected
            if matches:
                print(f"PASS: {query_key} matches {expected_key}")
            else:
                print(f"FAIL: {query_key} does not match {expected_key}")
                print(f"  Expected: {expected}")
                print(f"  Actual:   {actual}")
                passed = False

        overall = "PASS" if passed else "FAIL"
        print(f"{overall}: benchmark validation")
        return 0 if passed else 1
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
