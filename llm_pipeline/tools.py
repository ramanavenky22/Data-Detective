"""Read-only DuckDB tools exposed to the LLM, with guardrails and a call trace.

Guardrails:
* only a single SELECT / WITH ... SELECT statement is accepted (checked with sqlglot);
* external file and network access is disabled in DuckDB after the data is loaded,
  so table functions such as read_csv cannot reach the filesystem;
* each query is interrupted after QUERY_TIMEOUT_S seconds and results are capped at MAX_ROWS.
"""

from __future__ import annotations

import json
import sys
import threading
import time

import sqlglot
from sqlglot import exp

from config import BENCHMARK_DIR

sys.path.insert(0, str(BENCHMARK_DIR))
from db import SCHEMA_PATH, TABLES, connect, run_query  # noqa: E402

QUERY_TIMEOUT_S = 10
MAX_ROWS = 50


def schema_text() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8").strip()


def read_only_connection():
    connection = connect()
    connection.execute("SET enable_external_access = false")
    connection.execute("SET lock_configuration = true")
    return connection


def check_read_only(sql: str) -> str | None:
    """Return a rejection reason, or None if the SQL is a single read-only query."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as exc:
        return f"SQL parse error: {exc}"
    if len(statements) != 1:
        return "Exactly one SQL statement is allowed."
    if not isinstance(statements[0], exp.Query):
        return "Only SELECT queries are allowed."
    forbidden = (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command)
    if any(statements[0].find(node) for node in forbidden):
        return "Only SELECT queries are allowed."
    return None


def execute(connection, sql: str) -> dict:
    """Run a guarded query; return {"columns", "rows", "row_count", "truncated"} or {"error"}."""
    reason = check_read_only(sql)
    if reason:
        return {"error": reason}
    timer = threading.Timer(QUERY_TIMEOUT_S, connection.interrupt)
    timer.start()
    try:
        rows = run_query(connection, sql)
    except Exception as exc:  # noqa: BLE001 - errors are returned to the model as observations
        return {"error": f"{type(exc).__name__}: {exc}".splitlines()[0][:500]}
    finally:
        timer.cancel()
    columns = list(rows[0]) if rows else []
    return {"columns": columns, "rows": rows[:MAX_ROWS], "row_count": len(rows),
            "truncated": len(rows) > MAX_ROWS}


class ToolBox:
    """The tools available to the executor and (optionally) the critic, with a call trace."""

    SPECS = [
        {"type": "function", "function": {
            "name": "get_schema",
            "description": "Return the CREATE TABLE statements (columns, types, keys) for the database.",
            "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {
            "name": "inspect_table",
            "description": "Return the row count, column summaries (distinct and null counts) and sample rows of one table.",
            "parameters": {"type": "object", "properties": {
                "table_name": {"type": "string", "description": "Table to inspect."}},
                "required": ["table_name"]}}},
        {"type": "function", "function": {
            "name": "run_sql",
            "description": f"Run one read-only DuckDB SELECT query and return up to {MAX_ROWS} rows.",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string", "description": "A single SELECT statement."}},
                "required": ["query"]}}},
    ]

    def __init__(self, on_call=None):
        self.connection = read_only_connection()
        self.trace: list[dict] = []
        self.on_call = on_call  # optional callback(entry) for live progress, e.g. the web UI

    def get_schema(self) -> dict:
        return {"schema": schema_text()}

    def inspect_table(self, table_name: str) -> dict:
        table = str(table_name).strip().lower()
        if table not in TABLES:
            return {"error": f"Unknown table {table_name!r}. Tables: {', '.join(TABLES)}"}
        columns = [r[0] for r in self.connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position",
            [table]).fetchall()]
        summary = {}
        for column in columns:
            distinct, nulls = self.connection.execute(
                f'SELECT COUNT(DISTINCT "{column}"), COUNT(*) - COUNT("{column}") FROM {table}').fetchone()
            summary[column] = {"distinct": distinct, "nulls": nulls}
        row_count = self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        sample = run_query(self.connection, f"SELECT * FROM {table} LIMIT 5")
        return {"table": table, "row_count": row_count, "columns": summary, "sample_rows": sample}

    def run_sql(self, query: str) -> dict:
        return execute(self.connection, str(query))

    def call(self, name: str, arguments: dict, role: str) -> dict:
        """Dispatch a tool call by name and record it in the trace."""
        start = time.perf_counter()
        handler = {"get_schema": self.get_schema, "inspect_table": self.inspect_table,
                   "run_sql": self.run_sql}.get(name)
        if handler is None:
            result = {"error": f"Unknown tool {name!r}."}
        else:
            try:
                result = handler(**arguments)
            except TypeError as exc:
                result = {"error": f"Bad arguments for {name}: {exc}"}
        entry = {"role": role, "tool": name, "arguments": arguments, "result": result,
                 "latency_ms": round((time.perf_counter() - start) * 1000, 1)}
        self.trace.append(entry)
        if self.on_call:
            self.on_call(entry)
        return result


def to_message_content(result: dict) -> str:
    return json.dumps(result, default=str)
