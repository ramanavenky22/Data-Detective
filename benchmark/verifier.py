"""Deterministic, execution-grounded verifier for Data Detective.

The verifier inspects a candidate SQL query using three evidence sources:

* the query text (parsed with sqlglot),
* schema metadata (primary keys / foreign keys from schema.sql),
* results of executing the query and derived probe queries in DuckDB,

plus a small ``verification_spec`` that is derived from the *question* (never from
the trusted or buggy SQL). It never looks at ``correct_sql`` or expected results;
comparison against ground truth happens only in evaluate.py.

Each check returns a CheckResult with status "pass", "fail" or "skip" and a
human-readable evidence string. A query is flagged if any check fails.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

import duckdb
import sqlglot
from sqlglot import exp

from db import check_read_only, load_schema_metadata, run_query, sql_string

PERCENT_NAME = re.compile(r"pct|percent", re.I)  # column names whose rate is on a 0-100 scale

STATIC = "static"        # query text + schema metadata only
EXECUTION = "execution"  # requires executing the query or probe queries


@dataclass
class CheckResult:
    name: str
    kind: str
    status: str  # pass | fail | skip
    evidence: str

    @property
    def failed(self) -> bool:
        return self.status == "fail"


@dataclass
class Verdict:
    flagged: bool
    checks: list[CheckResult] = field(default_factory=list)
    result: list[dict] | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "flagged": self.flagged,
            "error": self.error,
            "result": self.result,
            "checks": [asdict(c) for c in self.checks],
        }


# --------------------------------------------------------------------------- parsing


def _outer_select(tree: exp.Expression) -> exp.Select | None:
    return tree if isinstance(tree, exp.Select) else tree.find(exp.Select)


def _from_clause(select: exp.Select):
    return select.args.get("from_") or select.args.get("from")


def _alias_map(select: exp.Select, schema_tables: set[str]) -> dict[str, str]:
    """Map alias (and bare name) -> base table for tables directly in the outer FROM/JOINs."""
    sources = []
    from_clause = _from_clause(select)
    if from_clause is not None:
        sources.append(from_clause.this)
    sources.extend(j.this for j in select.args.get("joins") or [])
    mapping: dict[str, str] = {}
    for source in sources:
        if isinstance(source, exp.Table) and source.name.lower() in schema_tables:
            table = source.name.lower()
            mapping[table] = table
            if source.alias:
                mapping[source.alias.lower()] = table
    return mapping


def _resolve(column: exp.Column, aliases: dict[str, str], columns_by_table: dict) -> str | None:
    """Resolve a column reference to its base table, or None if unknown/ambiguous."""
    if column.table:
        return aliases.get(column.table.lower())
    owners = {t for t in set(aliases.values()) if column.name.lower() in columns_by_table.get(t, ())}
    return owners.pop() if len(owners) == 1 else None


def _columns_by_table(connection: duckdb.DuckDBPyConnection) -> dict[str, set[str]]:
    rows = connection.execute(
        "SELECT table_name, column_name FROM information_schema.columns"
    ).fetchall()
    out: dict[str, set[str]] = {}
    for table, column in rows:
        out.setdefault(table.lower(), set()).add(column.lower())
    return out


def _string_literal(node: exp.Expression) -> str | None:
    return node.this if isinstance(node, exp.Literal) and node.is_string else None


def _equality_filters(where: exp.Expression | None):
    """Yield (column, literal) pairs for `col = 'x'` and `col IN ('x', ...)` predicates.

    Predicates inside a nested SELECT (EXISTS, IN (SELECT ...), scalar subqueries) are
    skipped: that SELECT is its own scope, or does not define rows at all.
    """
    if where is None:
        return
    owner = where.find_ancestor(exp.Select)
    for node in where.find_all(exp.EQ, exp.In):
        if node.find_ancestor(exp.Select) is not owner:
            continue
        if isinstance(node, exp.EQ):
            left, right = node.this, node.expression
            if isinstance(right, exp.Column):
                left, right = right, left
            literal = _string_literal(right)
            if isinstance(left, exp.Column) and literal is not None:
                yield left, literal
        elif isinstance(node.this, exp.Column) and not node.args.get("query"):
            for item in node.expressions:
                literal = _string_literal(item)
                if literal is not None:
                    yield node.this, literal


# --------------------------------------------------------------------------- checks


def check_join_keys(scopes, meta, columns_by_table) -> CheckResult:
    """Every equi-join predicate, in the outer query, CTEs and FROM subqueries, should follow
    a declared FK -> PK relationship."""
    name = "join_keys"
    fk_pairs = set()
    for child, ccol, parent, pcol in meta["foreign_keys"]:
        fk_pairs.add(((child, ccol), (parent, pcol)))
        fk_pairs.add(((parent, pcol), (child, ccol)))
    if not any(scope.args.get("joins") for scope, _ in scopes):
        return CheckResult(name, STATIC, "skip", "Query has no joins.")

    problems, checked = [], 0
    for scope, aliases in scopes:
        scope_problems, scope_checked = _join_key_problems(scope, aliases, fk_pairs, columns_by_table)
        problems += scope_problems
        checked += scope_checked
    if problems:
        return CheckResult(name, STATIC, "fail", "; ".join(problems))
    if not checked:
        return CheckResult(name, STATIC, "skip", "No resolvable equi-join predicates.")
    return CheckResult(name, STATIC, "pass", f"{checked} join predicate(s) follow declared foreign keys.")


def _join_key_problems(select, aliases, fk_pairs, columns_by_table) -> tuple[list[str], int]:
    joins = select.args.get("joins") or []
    problems, checked = [], 0
    seen_tables = [aliases.get(_from_clause(select).this.name.lower())] if _from_clause(select) else []
    for join in joins:
        right = join.this
        right_table = aliases.get(right.alias_or_name.lower()) if isinstance(right, exp.Table) else None
        if join.args.get("using"):
            for ident in join.args["using"]:
                col = ident.name.lower()
                ok = any(
                    ((left, col), (right_table, col)) in fk_pairs for left in seen_tables if left
                )
                checked += 1
                if not ok:
                    problems.append(f"USING ({col}) joining {right_table} is not a declared FK/PK relationship")
        on = join.args.get("on")
        if on is not None:
            for eq in on.find_all(exp.EQ):
                if not (isinstance(eq.this, exp.Column) and isinstance(eq.expression, exp.Column)):
                    continue
                lt = _resolve(eq.this, aliases, columns_by_table)
                rt = _resolve(eq.expression, aliases, columns_by_table)
                if lt is None or rt is None:
                    continue
                checked += 1
                pair = ((lt, eq.this.name.lower()), (rt, eq.expression.name.lower()))
                if pair not in fk_pairs:
                    problems.append(
                        f"{lt}.{pair[0][1]} = {rt}.{pair[1][1]} is not a declared FK/PK relationship"
                    )
        if right_table:
            seen_tables.append(right_table)
    return problems, checked


def _conjuncts(node: exp.Expression):
    """Yield the top-level AND terms of a condition (each one must hold for a row to pass)."""
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.And):
        yield from _conjuncts(node.this)
        yield from _conjuncts(node.expression)
    else:
        yield node


def _row_restrictions(select: exp.Select):
    """Conditions that remove rows from this SELECT: its WHERE and the ON of inner joins.

    The ON of an outer join is excluded: it does not remove rows of the preserved side.
    """
    if select.args.get("where") is not None:
        yield from _conjuncts(select.args["where"].this)
    for join in select.args.get("joins") or []:
        if join.args.get("on") is not None and not join.side:
            yield from _conjuncts(join.args["on"])


_CASE_FUNCTIONS = {exp.Lower: str.lower, exp.Upper: str.upper, exp.Trim: str.strip}


def _literal_set(node: exp.Expression):
    """Classify one condition on literals: col = / <> / IN / NOT IN, optionally on LOWER/UPPER/TRIM(col).

    Returns (column, literals, negated, transform) or None. transform is the Python
    equivalent of the wrapping function (None for a bare column).
    """
    negated = False
    if isinstance(node, exp.Not):
        node, negated = node.this, True

    def unwrap(side):
        for func, transform in _CASE_FUNCTIONS.items():
            if isinstance(side, func) and isinstance(side.this, exp.Column):
                return side.this, transform
        return (side, None) if isinstance(side, exp.Column) else (None, None)

    if isinstance(node, (exp.EQ, exp.NEQ)):
        left, right = node.this, node.expression
        if _string_literal(left) is not None:
            left, right = right, left
        column, transform = unwrap(left)
        literal = _string_literal(right)
        if column is not None and literal is not None:
            return column, {literal}, negated != isinstance(node, exp.NEQ), transform
    if isinstance(node, exp.In) and not node.args.get("query"):
        column, transform = unwrap(node.this)
        literals = [_string_literal(item) for item in node.expressions]
        if column is not None and literals and all(lit is not None for lit in literals):
            return column, set(literals), negated, transform
    return None


def _semi_join_select(node: exp.Expression) -> exp.Select | None:
    """The subquery of `key IN (SELECT ...)` or a correlated `EXISTS (SELECT ...)`, else None.

    Both keep only the outer rows that have a match, so the subquery's own filters restrict
    them. An uncorrelated EXISTS is true or false for every row alike, so it restricts nothing.
    """
    if isinstance(node, exp.In) and isinstance(node.args.get("query"), exp.Subquery):
        inner = node.args["query"].this
        return inner if isinstance(inner, exp.Select) else None
    if isinstance(node, exp.Exists) and isinstance(node.this, exp.Select):
        inner = node.this
        local = set()
        for scope in [inner] + [j for j in inner.find_all(exp.Select) if j is not inner]:
            for table in scope.find_all(exp.Table):
                local.update({table.name.lower(), table.alias_or_name.lower()})
        correlated = any(col.table and col.table.lower() not in local for col in inner.find_all(exp.Column))
        return inner if correlated else None
    return None


def check_required_filters(scopes, spec, columns_by_table, connection=None) -> CheckResult:
    """The rows being aggregated must be restricted to the population the question states.

    A restriction counts only if it is a top-level AND condition of a WHERE or inner-join ON
    in a row-defining scope, or inside the subquery of a semi-join condition (`key IN
    (SELECT ...)`, correlated EXISTS). Uncorrelated EXISTS, CASE and OR branches do not
    restrict the rows. `col = 'v'` and `col IN ('v')` always count. With a connection, the
    check also reads the column's stored values, so `col <> 'x'`, `col NOT IN (...)` and
    `LOWER(col) = 'v'` count when they leave exactly {'v'}; the static-only ablation omits this.
    """
    name = "required_filters"
    required = spec.get("required_filters") or []
    if not required:
        return CheckResult(name, STATIC, "skip", "Question states no population filter.")

    domains: dict[tuple[str, str], set[str]] = {}
    schema_tables = set(columns_by_table)

    def allowed_values(col, literals, negated, transform, aliases) -> set[str] | None:
        if not negated and transform is None:
            return literals
        if connection is None:
            return None
        table = _resolve(col, aliases, columns_by_table)
        if table is None:
            return None
        key = (table, col.name.lower())
        if key not in domains:
            domains[key] = {r[0] for r in connection.execute(
                f"SELECT DISTINCT {col.name} FROM {table} WHERE {col.name} IS NOT NULL").fetchall()}
        transform = transform or (lambda v: v)
        return {v for v in domains[key] if (transform(str(v)) in literals) != negated}

    satisfied, notes = set(), []

    def visit(select, aliases, depth=0):
        for condition in _row_restrictions(select):
            inner = _semi_join_select(condition)
            if inner is not None and depth < 3:
                visit(inner, _alias_map(inner, schema_tables), depth + 1)
                continue
            parsed = _literal_set(condition)
            if parsed is None:
                continue
            col, literals, negated, transform = parsed
            allowed = allowed_values(col, literals, negated, transform, aliases)
            for r in required:
                if col.name.lower() == r["column"].lower() and allowed == {r["value"]}:
                    satisfied.add((r["column"].lower(), r["value"]))
                    if negated or transform:
                        notes.append(f"{condition.sql()} leaves only '{r['value']}' in the data")

    for select, aliases in scopes:
        visit(select, aliases)
    missing = [f"{r['column']} = '{r['value']}'" for r in required
               if (r["column"].lower(), r["value"]) not in satisfied]
    if missing:
        return CheckResult(
            name, STATIC, "fail",
            "Question restricts the population to " + ", ".join(missing)
            + " but no WHERE or join condition restricting the aggregated rows enforces it.",
        )
    note = f" ({'; '.join(notes)})" if notes else ""
    return CheckResult(name, STATIC, "pass", "All question filters restrict the aggregated rows." + note)


def _row_source_selects(select: exp.Select) -> list[exp.Select]:
    """The outer SELECT plus SELECTs that define its rows (CTEs and FROM/JOIN subqueries).

    Subqueries used only as predicates (EXISTS / IN) or inside CASE are excluded: a filter
    there does not restrict the population being aggregated.
    """
    scopes, stack = [], [select]
    while stack:
        current = stack.pop()
        scopes.append(current)
        with_ = current.args.get("with_") or current.args.get("with")
        if with_ is not None:
            stack.extend(cte.this for cte in with_.expressions if isinstance(cte.this, exp.Select))
        sources = []
        from_clause = _from_clause(current)
        if from_clause is not None:
            sources.append(from_clause.this)
        sources.extend(j.this for j in current.args.get("joins") or [])
        for source in sources:
            if isinstance(source, exp.Subquery) and isinstance(source.this, exp.Select):
                stack.append(source.this)
    return scopes


def check_grouping(select, spec) -> CheckResult:
    """GROUP BY columns must match the grouping level asked for by the question."""
    name = "grouping"
    expected = spec.get("expected_group_by")
    if expected is None:
        return CheckResult(name, STATIC, "skip", "Question does not specify a grouping level.")
    group = select.args.get("group")
    has_outer_aggregate = any(
        not isinstance(node.find_ancestor(exp.Window), exp.Window)
        for node in select.find_all(exp.AggFunc)
        if node.find_ancestor(exp.Select) is select
    )
    if group is None and not has_outer_aggregate:
        # The outer query only projects rows; the grouping level is set by a CTE or
        # derived table it reads from (e.g. WITH t AS (... GROUP BY segment) SELECT ... FROM t).
        for scope in _row_source_selects(select)[1:]:
            if scope.args.get("group") is not None:
                select, group = scope, scope.args["group"]
                break
    actual = set()
    if group is not None and group.args.get("all"):
        # GROUP BY ALL groups by every selected expression that is not an aggregate.
        for target in select.expressions:
            inner = target.this if isinstance(target, exp.Alias) else target
            if inner.find(exp.AggFunc) is None:
                actual.add(inner.name.lower() if isinstance(inner, exp.Column) else target.alias_or_name.lower())
    elif group is not None:
        for item in group.expressions:
            if isinstance(item, exp.Column):
                actual.add(item.name.lower())
            elif isinstance(item, exp.Literal):  # GROUP BY 1, 2 -> resolve positional
                position = int(item.this) - 1 if item.is_int else -1
                if not 0 <= position < len(select.expressions):
                    actual.add(item.sql().lower())
                    continue
                target = select.expressions[position]
                inner = target.this if isinstance(target, exp.Alias) else target
                actual.add(inner.name.lower() if isinstance(inner, exp.Column) else target.alias_or_name.lower())
            else:
                actual.add(item.sql().lower())
    expected_set = {c.lower() for c in expected}
    if actual != expected_set:
        return CheckResult(
            name, STATIC, "fail",
            f"Question asks for grouping by {sorted(expected_set) or 'nothing'}, query groups by {sorted(actual) or 'nothing'}.",
        )
    return CheckResult(name, STATIC, "pass", f"Groups by {sorted(actual) or 'nothing'} as asked.")


def check_fanout(connection, scopes, with_clause, meta, columns_by_table) -> CheckResult:
    """Aggregated measures must not be duplicated by joins (joined rows vs distinct source keys).

    Runs in every row-defining scope (outer query, CTEs, FROM subqueries). The probe for a
    scope keeps the query's WITH clause so a scope that reads another CTE still runs.
    """
    name = "join_fanout"
    problems, evidence, skipped = [], [], []
    for select, aliases in scopes:
        if not select.args.get("joins"):
            continue
        measure_tables = set()
        for agg in select.find_all(exp.Sum, exp.Avg):
            if agg.find_ancestor(exp.Select) is not select:
                continue  # belongs to a nested query, which is its own scope
            for col in agg.find_all(exp.Column):
                table = _resolve(col, aliases, columns_by_table)
                if table:
                    measure_tables.add(table)
        reverse = {}
        for alias, table in aliases.items():
            if alias != table or table not in reverse:
                reverse[table] = alias
        for table in sorted(measure_tables):
            pk = meta["primary_keys"].get(table)
            if not pk:
                continue
            alias = reverse[table]
            key_expr = "concat_ws('|', " + ", ".join(f"{alias}.{c}" for c in pk) + ")"
            probe = select.copy()
            probe.set("expressions", [sqlglot.parse_one("COUNT(*) AS joined_rows"),
                                      sqlglot.parse_one(f"COUNT(DISTINCT {key_expr}) AS distinct_rows")])
            for arg in ("group", "order", "limit", "having", "qualify", "with_", "with"):
                probe.set(arg, None)
            if with_clause is not None:
                probe.set("with_", with_clause.copy())
            try:
                row = run_query(connection, probe.sql(dialect="duckdb"))[0]
            except duckdb.Error as error:
                skipped.append(f"probe for {table} failed: {str(error).splitlines()[0]}")
                continue
            joined, distinct = row["joined_rows"], row["distinct_rows"]
            if distinct and joined > distinct:
                problems.append(
                    f"{table} rows are duplicated by the joins: {joined} joined rows for {distinct} distinct "
                    f"{table} rows (x{joined / distinct:.2f}), so SUM/AVG over {table} is inflated"
                )
            else:
                evidence.append(f"{table}: {joined} joined rows = {distinct} distinct rows")
    if problems:
        return CheckResult(name, EXECUTION, "fail", "; ".join(problems))
    if evidence:
        return CheckResult(name, EXECUTION, "pass", "; ".join(evidence))
    if skipped:
        return CheckResult(name, EXECUTION, "skip", "; ".join(skipped))
    return CheckResult(name, EXECUTION, "skip", "No SUM/AVG over joined base tables.")


def check_filter_domain(connection, scopes, columns_by_table) -> CheckResult:
    """Every string literal in a WHERE or JOIN ON equality must exist in that column's data."""
    name = "filter_literal_domain"
    problems, ok, seen = [], 0, set()
    for select, aliases in scopes:
        conditions = [select.args["where"].this] if select.args.get("where") else []
        conditions += [j.args["on"] for j in select.args.get("joins") or [] if j.args.get("on") is not None]
        for condition in conditions:
            for col, literal in _equality_filters(condition):
                table = _resolve(col, aliases, columns_by_table)
                if table is None or (table, col.name.lower(), literal) in seen:
                    continue
                seen.add((table, col.name.lower(), literal))
                count = connection.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {col.name} = {sql_string(literal)}"
                ).fetchone()[0]
                if count == 0:
                    values = [r[0] for r in connection.execute(
                        f"SELECT DISTINCT {col.name} FROM {table} ORDER BY 1 LIMIT 10").fetchall()]
                    problems.append(f"{table}.{col.name} = '{literal}' matches 0 rows (existing values: {values})")
                else:
                    ok += 1
    if problems:
        return CheckResult(name, EXECUTION, "fail", "; ".join(problems))
    if not ok:
        return CheckResult(name, EXECUTION, "skip", "No resolvable string equality filters.")
    return CheckResult(name, EXECUTION, "pass", f"{ok} filter literal(s) match existing data.")


def check_result_sanity(result: list[dict], spec) -> CheckResult:
    """Basic properties of the executed result: non-empty, no NULLs, rates within [0, 1]."""
    name = "result_sanity"
    if not result:
        return CheckResult(name, EXECUTION, "fail", "Query executed but returned no rows.")
    nulls = [k for row in result for k, v in row.items() if v is None]
    if nulls:
        return CheckResult(name, EXECUTION, "fail", f"Result contains NULLs in {sorted(set(nulls))}.")
    if spec.get("result_type") == "rate":
        # Only fractional columns hold the rate: integer columns are counts (numerator or
        # denominator) shown alongside it. A column named as a percentage may use 0-100.
        bad = []
        for row in result:
            for column, value in row.items():
                if not isinstance(value, float):
                    continue
                upper = 100 if PERCENT_NAME.search(column) else 1
                if not 0 <= value <= upper:
                    bad.append(f"{column}={value} (expected 0-{upper})")
        if bad:
            return CheckResult(name, EXECUTION, "fail", f"Rate values out of range: {', '.join(bad)}.")
    return CheckResult(name, EXECUTION, "pass", f"{len(result)} row(s), no NULLs.")


# --------------------------------------------------------------------------- entry point


def verify(connection: duckdb.DuckDBPyConnection, sql: str, spec: dict | None = None,
           kinds: tuple[str, ...] = (STATIC, EXECUTION)) -> Verdict:
    """Run the enabled check kinds on a candidate query and return a verdict with evidence."""
    spec = spec or {}
    meta = load_schema_metadata()
    columns_by_table = _columns_by_table(connection)

    rejection = check_read_only(sql)
    if rejection:
        # Never execute a non-query: it could change the shared database for later cases.
        check = CheckResult("read_only", STATIC, "fail", f"Not a single read-only query: {rejection}")
        return Verdict(flagged=True, checks=[check], error=rejection)
    try:
        result = run_query(connection, sql)
    except duckdb.Error as error:
        check = CheckResult("executes", EXECUTION, "fail", f"Query failed to execute: {error}")
        return Verdict(flagged=True, checks=[check], error=str(error))
    checks = [CheckResult("executes", EXECUTION, "pass", "Query executed successfully.")]

    try:
        tree = sqlglot.parse_one(sql, read="duckdb")
    except sqlglot.errors.ParseError as error:
        checks.append(CheckResult("parse", STATIC, "skip", f"Could not parse query: {error}"))
        tree = None
    select = _outer_select(tree) if tree is not None else None

    if select is not None:
        schema_tables = set(meta["primary_keys"])
        aliases = _alias_map(select, schema_tables)
        # Every SELECT that defines rows (outer query, CTEs, FROM/JOIN subqueries), each with
        # its own alias map: LLM-written SQL often puts the joins inside a CTE.
        scopes = [(scope, _alias_map(scope, schema_tables)) for scope in _row_source_selects(select)]
        with_clause = select.args.get("with_") or select.args.get("with")
        if STATIC in kinds:
            checks.append(check_join_keys(scopes, meta, columns_by_table))
            # The domain lookup for `<>` / NOT IN reads data, so only the full verifier gets it.
            checks.append(check_required_filters(scopes, spec, columns_by_table,
                                                 connection if EXECUTION in kinds else None))
            checks.append(check_grouping(select, spec))
        if EXECUTION in kinds:
            checks.append(check_fanout(connection, scopes, with_clause, meta, columns_by_table))
            checks.append(check_filter_domain(connection, scopes, columns_by_table))
    if EXECUTION in kinds:
        checks.append(check_result_sanity(result, spec))

    flagged = any(c.failed for c in checks if c.kind in kinds or c.name == "executes")
    return Verdict(flagged=flagged, checks=checks, result=result)
