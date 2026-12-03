"""Shared DuckDB helpers: load the benchmark database, run queries, read schema metadata."""

from __future__ import annotations

import json
import math
import re
from decimal import Decimal
from pathlib import Path

import duckdb
import sqlglot
from sqlglot import exp

BENCHMARK_DIR = Path(__file__).resolve().parent
DATA_DIR = BENCHMARK_DIR / "data"
CASES_DIR = BENCHMARK_DIR / "cases"
SCHEMA_PATH = DATA_DIR / "schema.sql"
TABLES = ("customers", "products", "orders", "order_discounts", "order_items", "shipments",
          "customer_profiles")


def sql_string(value: str) -> str:
    """Return a SQL string literal with embedded quotes escaped."""
    return "'" + value.replace("'", "''") + "'"


def connect() -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB database loaded with the benchmark schema and CSVs."""
    connection = duckdb.connect(":memory:")
    connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    for table_name in TABLES:
        csv_path = (DATA_DIR / f"{table_name}.csv").resolve()
        connection.execute(
            f"COPY {table_name} FROM {sql_string(str(csv_path))} (HEADER, DELIMITER ',')"
        )
    return connection


_FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command,
                    exp.Copy, exp.Pragma, exp.Set, exp.Merge)


def check_read_only(sql: str) -> str | None:
    """Return a rejection reason, or None if the SQL is a single read-only query.

    Used both for the LLM's tool calls and before the verifier/evaluator execute a
    candidate, so a generated DELETE or CREATE cannot change the shared benchmark data.
    """
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as exc:  # ParseError and TokenError (e.g. unclosed quote)
        return f"SQL parse error: {str(exc).splitlines()[0][:300]}"
    if len(statements) != 1:
        return "Exactly one SQL statement is allowed."
    if not isinstance(statements[0], exp.Query):
        return "Only SELECT queries are allowed."
    if any(statements[0].find(node) for node in _FORBIDDEN_NODES):
        return "Only SELECT queries are allowed."
    return None


def _plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def run_query(connection: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    """Execute a query and return rows as JSON-friendly dicts."""
    cursor = connection.execute(query)
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, (_plain(v) for v in row))) for row in cursor.fetchall()]


def _normalize_row(row: dict, digits: int) -> tuple:
    items = []
    for key in sorted(row):
        value = row[key]
        if isinstance(value, float) and not math.isnan(value):
            value = round(value, digits)
        items.append((key.lower(), value))
    return tuple(items)


def results_equal(actual: list[dict], expected: list[dict], digits: int = 6) -> bool:
    """Compare result sets ignoring row order, column order and float noise."""
    if len(actual) != len(expected):
        return False
    norm_a = sorted((_normalize_row(r, digits) for r in actual), key=repr)
    norm_e = sorted((_normalize_row(r, digits) for r in expected), key=repr)
    return norm_a == norm_e


def results_match_values(actual: list[dict], expected: list[dict], digits: int = 6) -> bool:
    """Like results_equal, but ignores column names: rows are compared as sorted value tuples.

    Used to grade externally generated SQL, which may alias its output columns differently
    (e.g. total_revenue instead of revenue). Extra or missing columns still count as different.
    """
    def values(row: dict) -> tuple:
        out = []
        for value in row.values():
            if isinstance(value, float) and not math.isnan(value):
                value = round(value, digits)
            out.append(value)
        return tuple(sorted(out, key=repr))

    if len(actual) != len(expected):
        return False
    return sorted(map(values, actual), key=repr) == sorted(map(values, expected), key=repr)


def candidate_answers_question(actual: list[dict], case: dict, digits: int = 6) -> bool:
    """Grade externally generated SQL against a case, ignoring column names.

    A candidate is correct if its values match the full trusted result, or, when the case
    lists `answer_columns`, the trusted result restricted to those columns (so an answer
    that omits a helper column such as a count is not marked wrong).
    """
    expected = case["expected_correct_result"]
    if results_match_values(actual, expected, digits):
        return True
    columns = case.get("answer_columns")
    if not columns:
        return False
    projected = [{c: row[c] for c in columns} for row in expected]
    return results_match_values(actual, projected, digits)


def load_cases() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_DIR.glob("case_*.json"))
    ]


def load_schema_metadata() -> dict:
    """Parse primary keys and foreign keys from schema.sql.

    Returns {"primary_keys": {table: [cols]}, "foreign_keys": [(child, col, parent, col)]}.
    """
    text = SCHEMA_PATH.read_text(encoding="utf-8")
    primary_keys: dict[str, list[str]] = {}
    foreign_keys: list[tuple[str, str, str, str]] = []
    for match in re.finditer(r"CREATE TABLE (\w+)\s*\((.*?)\);", text, re.S | re.I):
        table, body = match.group(1).lower(), match.group(2)
        for line in body.splitlines():
            line = line.strip().rstrip(",")
            col_pk = re.match(r"(\w+)\s+\w+.*\bPRIMARY KEY\b", line, re.I)
            tbl_pk = re.match(r"PRIMARY KEY\s*\(([^)]*)\)", line, re.I)
            fk = re.match(
                r"FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)\s*\((\w+)\)", line, re.I
            )
            if tbl_pk:
                primary_keys[table] = [c.strip().lower() for c in tbl_pk.group(1).split(",")]
            elif col_pk and not line.upper().startswith(("FOREIGN", "PRIMARY")):
                primary_keys[table] = [col_pk.group(1).lower()]
            if fk:
                foreign_keys.append(
                    (table, fk.group(1).lower(), fk.group(2).lower(), fk.group(3).lower())
                )
    return {"primary_keys": primary_keys, "foreign_keys": foreign_keys}
