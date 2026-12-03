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

import datetime
import re
from dataclasses import asdict, dataclass, field

import duckdb
import sqlglot
from sqlglot import exp

from db import check_read_only, load_schema_metadata, run_query, sql_string

RATE_NAME = re.compile(r"share|rate|ratio|fraction|proportion", re.I)  # column names that hold a rate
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


def _union_branches(node: exp.Expression | None) -> list[exp.Select]:
    """The SELECTs whose rows a query returns: itself, or every branch of a UNION [ALL]."""
    if isinstance(node, exp.Subquery):
        return _union_branches(node.this)
    if isinstance(node, exp.Select):
        return [node]
    if isinstance(node, exp.Union):
        return _union_branches(node.this) + _union_branches(node.expression)
    return []


def _enclosing_union(node: exp.Expression) -> exp.Union | None:
    """The outermost UNION that `node` is (inside) a branch of, or None. A CTE attached to a
    UNION's WITH clause is not a branch of it."""
    found = None
    while node.parent is not None:
        parent = node.parent
        if isinstance(parent, exp.Union) and node.arg_key in ("this", "expression"):
            found = parent
        node = parent
    return found


def _sources(select: exp.Select) -> list[exp.Expression]:
    """The FROM source and every JOIN source of a SELECT, in order."""
    from_clause = _from_clause(select)
    sources = [from_clause.this] if from_clause is not None else []
    return sources + [j.this for j in select.args.get("joins") or []]


def _derived_sources(select: exp.Select) -> dict[str, exp.Expression]:
    """alias (and bare name) -> defining query, for the CTE references and subqueries this
    SELECT reads from. CTEs are looked up in every enclosing WITH clause, nearest first."""
    ctes: dict[str, exp.Expression] = {}
    node = select
    while node is not None:
        with_ = node.args.get("with_") or node.args.get("with")
        if with_ is not None:
            for cte in with_.expressions:
                ctes.setdefault(cte.alias_or_name.lower(), cte.this)
        node = node.parent
    derived: dict[str, exp.Expression] = {}
    for source in _sources(select):
        if isinstance(source, exp.Table) and not source.db and source.name.lower() in ctes:
            derived[source.name.lower()] = ctes[source.name.lower()]
            derived[source.alias_or_name.lower()] = ctes[source.name.lower()]
        elif isinstance(source, exp.Subquery) and source.alias:
            derived[source.alias.lower()] = source.this
    return derived


def _output_column(query: exp.Expression, column: str):
    """(branch, expression) for the output column `column` of each branch of a derived query.

    A `*` projection yields a bare Column of that name, resolved against the branch's sources.
    """
    for branch in _union_branches(query):
        for projection in branch.expressions:
            if isinstance(projection, exp.Star):
                yield branch, exp.column(column)
                break
            if projection.alias_or_name.lower() == column:
                yield branch, projection.unalias()
                break


def _column_origin(alias: str | None, column: str, select: exp.Select, schema_tables: set[str],
                   columns_by_table: dict, depth: int = 0) -> tuple[str, str] | None:
    """(base table, base column) that column `alias.column` of this SELECT comes from,
    following CTEs and subqueries through renames. None when it is computed, ambiguous, or
    differs between UNION branches."""
    if depth > 5:
        return None
    aliases = _alias_map(select, schema_tables)
    derived = _derived_sources(select)
    if alias is not None:
        if alias in aliases and alias not in derived:
            return aliases[alias], column
        if alias not in derived:
            return None
        candidates = [derived[alias]]
    else:
        owners = {t for t in set(aliases.values()) if column in columns_by_table.get(t, ())}
        if owners:  # an unqualified column in two sources would not execute, so one owner wins
            return (owners.pop(), column) if len(owners) == 1 else None
        candidates = list({id(q): q for q in derived.values()}.values())
    origins = set()
    for query in candidates:
        for branch, target in _output_column(query, column):
            if not isinstance(target, exp.Column):
                return None
            origins.add(_column_origin(target.table.lower() or None, target.name.lower(), branch,
                                       schema_tables, columns_by_table, depth + 1))
    return origins.pop() if len(origins) == 1 else None


def _unique_on(query: exp.Expression, columns: set[str]) -> bool:
    """True if a derived query returns at most one row per value of `columns`: every branch is
    grouped by (or SELECT DISTINCT over) a subset of them, and it is not a multi-branch UNION."""
    branches = _union_branches(query)
    if len(branches) != 1:
        return False
    branch = branches[0]
    names = [p.alias_or_name.lower() for p in branch.expressions]
    group = branch.args.get("group")
    if group is not None and group.expressions:
        keys = set()
        for item in group.expressions:
            if isinstance(item, exp.Column):
                keys.add(item.name.lower())
            elif isinstance(item, exp.Literal) and item.is_int and 0 < int(item.this) <= len(names):
                keys.add(names[int(item.this) - 1])
            else:
                return False
        return keys <= columns
    if branch.args.get("distinct") is not None:
        return set(names) <= columns
    return False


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
    """A join key is accepted if it follows a declared FK/PK pair, or if one side is a CTE or
    subquery that is unique on the join columns (grouped by them or SELECT DISTINCT), which
    plays the role of the primary-key side. CTE and subquery columns are traced back to the
    base table they come from; a key that cannot be traced is not judged."""
    joins = select.args.get("joins") or []
    schema_tables = set(columns_by_table)
    derived = _derived_sources(select)
    problems, checked = [], 0

    def origin(alias, col):
        return _column_origin(alias, col, select, schema_tables, columns_by_table)

    def unique(alias, cols):
        return alias in derived and _unique_on(derived[alias], cols)

    from_clause = _from_clause(select)
    seen = [from_clause.this.alias_or_name.lower()] if from_clause is not None else []
    for join in joins:
        right = join.this.alias_or_name.lower()
        if join.args.get("using"):
            cols = {ident.name.lower() for ident in join.args["using"]}
            for col in sorted(cols):
                if unique(right, cols) or any(unique(left, cols) for left in seen):
                    checked += 1
                    continue
                right_key = origin(right, col)
                left_keys = [k for k in (origin(left, col) for left in seen) if k]
                if right_key is None or not left_keys:
                    continue
                checked += 1
                if not any((left, right_key) in fk_pairs for left in left_keys):
                    problems.append(f"USING ({col}) joining {right_key[0]}.{right_key[1]} is not a "
                                    "declared FK/PK relationship")
        on = join.args.get("on")
        if on is not None:
            pairs = [eq for eq in on.find_all(exp.EQ)
                     if isinstance(eq.this, exp.Column) and isinstance(eq.expression, exp.Column)]
            on_cols: dict[str, set[str]] = {}
            for eq in pairs:
                for col in (eq.this, eq.expression):
                    if col.table:
                        on_cols.setdefault(col.table.lower(), set()).add(col.name.lower())
            for eq in pairs:
                la, ra = eq.this.table.lower() or None, eq.expression.table.lower() or None
                if any(a is not None and unique(a, on_cols.get(a, set())) for a in (la, ra)):
                    checked += 1
                    continue
                lt = origin(la, eq.this.name.lower())
                rt = origin(ra, eq.expression.name.lower())
                if lt is None or rt is None:
                    continue
                checked += 1
                if (lt, rt) not in fk_pairs:
                    problems.append(
                        f"{lt[0]}.{lt[1]} = {rt[0]}.{rt[1]} is not a declared FK/PK relationship"
                    )
        seen.append(right)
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
        # Peel nested wrappers such as LOWER(TRIM(col)); compose their Python equivalents.
        transforms = []
        while type(side) in _CASE_FUNCTIONS:
            transforms.append(_CASE_FUNCTIONS[type(side)])
            side = side.this
        if not isinstance(side, exp.Column):
            return None, None
        if not transforms:
            return side, None

        def transform(value, steps=tuple(reversed(transforms))):
            for step in steps:
                value = step(value)
            return value
        return side, transform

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


def _required_values(requirement: dict) -> set[str]:
    """The values a required filter allows: `"value": v` or `"values": [v, w, ...]`."""
    return set(requirement["values"]) if "values" in requirement else {requirement["value"]}


def _required_text(requirement: dict) -> str:
    values = sorted(_required_values(requirement))
    if len(values) == 1:
        return f"{requirement['column']} = '{values[0]}'"
    return f"{requirement['column']} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _disjuncts(node: exp.Expression):
    """Yield the top-level OR terms of a condition."""
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.Or):
        yield from _disjuncts(node.this)
        yield from _disjuncts(node.expression)
    else:
        yield node


def check_required_filters(scopes, spec, columns_by_table, connection=None) -> CheckResult:
    """The rows being aggregated must be restricted to the population the question states.

    A required filter names a column and the value (or set of values) the question allows. It
    holds when the conditions restricting the aggregated rows leave exactly that set. A
    restriction counts only if it is a top-level AND condition of a WHERE or inner-join ON in a
    row-defining scope, or inside the subquery of a semi-join condition (`key IN (SELECT ...)`,
    correlated EXISTS). An OR of conditions on the same column counts as the union of their
    values; CASE, uncorrelated EXISTS and an OR over different columns restrict nothing. Inside
    a UNION, the branches together must leave exactly the set, and every branch must restrict
    the column. `col = 'v'` and `col IN (...)` always count. With a connection, the check also
    reads the column's stored values, so `col <> 'x'`, `col NOT IN (...)` and `LOWER(col) = 'v'`
    count by the values they leave; the static-only ablation omits this.
    """
    name = "required_filters"
    required = spec.get("required_filters") or []
    if not required:
        return CheckResult(name, STATIC, "skip", "Question states no population filter.")

    domains: dict[tuple[str, str], set[str]] = {}
    schema_tables = set(columns_by_table)
    wanted = {r["column"].lower() for r in required}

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

    notes: list[str] = []

    def condition_values(condition, aliases):
        """(column name, values it allows) for a condition on one column's literals, else None."""
        column, allowed, indirect = None, set(), False
        for term in _disjuncts(condition):
            parsed = _literal_set(term)
            if parsed is None:
                return None
            col, literals, negated, transform = parsed
            if column is not None and col.name.lower() != column:
                return None
            column = col.name.lower()
            values = allowed_values(col, literals, negated, transform, aliases)
            if values is None:
                return None
            allowed |= values
            indirect = indirect or negated or transform is not None
        if column in wanted and indirect:
            notes.append(f"{condition.sql()} leaves {sorted(allowed)} in the data")
        return column, allowed

    def visit(select, aliases, found, depth=0):
        """Intersect into `found` (column -> allowed values) every restriction of `select`."""
        for condition in _row_restrictions(select):
            inner = _semi_join_select(condition)
            if inner is not None and depth < 3:
                visit(inner, _alias_map(inner, schema_tables), found, depth + 1)
                continue
            parsed = condition_values(condition, aliases)
            if parsed is None or parsed[0] not in wanted:
                continue
            column, allowed = parsed
            found[column] = found[column] & allowed if column in found else allowed

    def collect(selects) -> dict[str, set[str]]:
        """Restrictions over a set of row-defining scopes; UNION branches are combined."""
        found: dict[str, set[str]] = {}
        unions = {}
        for select in selects:
            inside = _enclosing_union(select)
            if inside is None:
                visit(select, _alias_map(select, schema_tables), found)
            else:
                unions[id(inside)] = inside
        for union in unions.values():
            per_branch = [collect_plain(_row_source_selects(b)) for b in _union_branches(union)]
            for column in wanted:
                if per_branch and all(column in b for b in per_branch):
                    combined = set().union(*(b[column] for b in per_branch))
                    found[column] = found[column] & combined if column in found else combined
        return found

    def collect_plain(selects) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for select in selects:
            visit(select, _alias_map(select, schema_tables), found)
        return found

    def lacking(found) -> list[str]:
        return [_required_text(r) for r in required
                if found.get(r["column"].lower()) != _required_values(r)]

    missing = lacking(collect([select for select, _ in scopes]))
    if missing:
        return CheckResult(
            name, STATIC, "fail",
            "Question restricts the population to " + ", ".join(missing)
            + " but no WHERE or join condition restricting the aggregated rows enforces it.",
        )
    # A scalar subquery that aggregates inside the SELECT list (typically a denominator such as
    # (SELECT COUNT(*) FROM orders)) defines its own population and needs the same filters.
    for select, _ in scopes:
        for target in select.expressions:
            for sub in target.find_all(exp.Subquery):
                inner = sub.this
                if sub.find_ancestor(exp.Select) is not select or not isinstance(inner, exp.Select) \
                        or inner.find(exp.AggFunc) is None:
                    continue
                absent = lacking(collect_plain(_row_source_selects(inner)))
                if absent:
                    return CheckResult(
                        name, STATIC, "fail",
                        f"The subquery {sub.sql()[:120]} aggregates over a population without "
                        + ", ".join(absent) + ", so a ratio built from it uses the wrong denominator.",
                    )
    note = f" ({'; '.join(dict.fromkeys(notes))})" if notes else ""
    return CheckResult(name, STATIC, "pass", "All question filters restrict the aggregated rows." + note)


def _row_source_selects(select: exp.Select) -> list[exp.Select]:
    """The outer SELECT plus SELECTs that define its rows (CTEs and FROM/JOIN subqueries).

    Each branch of a UNION [ALL] (top level, in a CTE or in a subquery) is a scope of its own.
    Subqueries used only as predicates (EXISTS / IN) or inside CASE are excluded: a filter
    there does not restrict the population being aggregated.
    """
    scopes, stack = [], _union_branches(select)
    if isinstance(select, exp.Union):  # a top-level UNION carries the query's WITH clause
        with_ = select.args.get("with_") or select.args.get("with")
        for cte in with_.expressions if with_ is not None else []:
            stack.extend(_union_branches(cte.this))
    seen = set()
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        scopes.append(current)
        with_ = current.args.get("with_") or current.args.get("with")
        if with_ is not None:
            for cte in with_.expressions:
                stack.extend(_union_branches(cte.this))
        derived = _derived_sources(current)
        for source in _sources(current):
            if isinstance(source, exp.Subquery):
                stack.extend(_union_branches(source.this))
            elif isinstance(source, exp.Table) and source.alias_or_name.lower() in derived:
                # A reference to a CTE defined in an enclosing WITH (e.g. a scalar subquery
                # SELECT COUNT(*) FROM completed): that CTE defines these rows too.
                stack.extend(_union_branches(derived[source.alias_or_name.lower()]))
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
    if group is None and not has_outer_aggregate and _from_clause(select) is not None:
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


def _value_columns(node: exp.Expression) -> list[exp.Column]:
    """Columns whose values are aggregated, skipping CASE conditions.

    In SUM(CASE WHEN c.segment = 'Premium' THEN oi.quantity * oi.unit_price ELSE 0 END) the
    summed values come from order_items; customers only decides which rows count.
    """
    if isinstance(node, exp.Case):
        out = []
        for branch in node.args.get("ifs") or []:
            out += _value_columns(branch.args.get("true"))
        if node.args.get("default") is not None:
            out += _value_columns(node.args["default"])
        return out
    if isinstance(node, exp.If):
        return _value_columns(node.args.get("true")) + (
            _value_columns(node.args["false"]) if node.args.get("false") is not None else [])
    if isinstance(node, exp.Column):
        return [node]
    if node is None:
        return []
    out = []
    for child in node.iter_expressions():
        out += _value_columns(child)
    return out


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
            for col in _value_columns(agg.this):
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
            present = " AND ".join(f"{alias}.{c} IS NOT NULL" for c in pk)
            probe = select.copy()
            probe.set("expressions", [
                sqlglot.parse_one(f"COUNT(CASE WHEN {present} THEN 1 END) AS joined_rows"),
                sqlglot.parse_one(f"COUNT(DISTINCT CASE WHEN {present} THEN {key_expr} END) AS distinct_rows")])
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
        # When some columns are named as rates, the others (totals shown next to the rate,
        # e.g. premium_revenue) are not checked.
        floats = {k for row in result for k, v in row.items() if isinstance(v, float)}
        named = {k for k in floats if RATE_NAME.search(k) or PERCENT_NAME.search(k)}
        bad = []
        for row in result:
            for column, value in row.items():
                if not isinstance(value, float) or (named and column not in named):
                    continue
                upper = 100 if PERCENT_NAME.search(column) else 1
                if not 0 <= value <= upper:
                    bad.append(f"{column}={value} (expected 0-{upper})")
        if bad:
            return CheckResult(name, EXECUTION, "fail", f"Rate values out of range: {', '.join(bad)}.")
    return CheckResult(name, EXECUTION, "pass", f"{len(result)} row(s), no NULLs.")


# --------------------------------------------------------------------------- v2 checks
# Written after the v2 cases were added and their baseline recorded (see README). Each check
# encodes a general rule from the verification_spec (itself written from the question text),
# not a pattern copied from a specific buggy query.


def _date_literal(node: exp.Expression) -> str | None:
    """'YYYY-MM-DD' for a string literal or DATE 'YYYY-MM-DD' / CAST(... AS DATE), else None."""
    while isinstance(node, (exp.Cast, exp.TsOrDsToDate, exp.Paren)):
        node = node.this
    literal = _string_literal(node)
    return literal if literal and re.fullmatch(r"\d{4}-\d{2}-\d{2}", literal) else None


def check_null_comparison(select) -> CheckResult:
    """`col = NULL` / `col <> NULL` is never true: the intended test is IS [NOT] NULL."""
    name = "null_comparison"
    bad = [node.sql() for node in select.find_all(exp.EQ, exp.NEQ)
           if isinstance(node.this, exp.Null) or isinstance(node.expression, exp.Null)]
    if bad:
        return CheckResult(name, STATIC, "fail",
                           f"{', '.join(bad)} compares with NULL using =/<>, which is never true; use IS [NOT] NULL.")
    return CheckResult(name, STATIC, "pass", "No =/<> comparison with NULL.")


def check_missing_values(scopes, spec) -> CheckResult:
    """Columns whose missing values the question says to exclude must not be filled in or counted.

    Fails if the column is replaced (COALESCE/IFNULL/NVL, CASE WHEN col IS NULL ...), or if a
    plain COUNT(*) counts rows of a scope that reads the column without restricting it to
    non-NULL values (COUNT(col), AVG(col) and SUM(col) skip NULLs by themselves).
    """
    name = "missing_values"
    policies = [p for p in spec.get("missing_values") or [] if p.get("policy") == "exclude"]
    if not policies:
        return CheckResult(name, STATIC, "skip", "Question states no missing-value policy.")
    problems = []
    for policy in policies:
        column = policy["column"].lower()
        for select, _ in scopes:
            for node in select.find_all(exp.Coalesce):
                if any(c.name.lower() == column for c in node.find_all(exp.Column)):
                    problems.append(f"{node.sql()} fills in missing {column} values")
            for node in select.find_all(exp.If):
                cond = node.this
                if isinstance(cond, exp.Is) and isinstance(cond.expression, exp.Null) \
                        and isinstance(cond.this, exp.Column) and cond.this.name.lower() == column:
                    problems.append(f"CASE WHEN {cond.sql()} ... replaces missing {column} values")
            reads_column = any(c.name.lower() == column for c in select.find_all(exp.Column))
            if not reads_column:
                continue
            restricted = False
            for condition in _row_restrictions(select):
                if isinstance(condition, exp.Not) and isinstance(condition.this, exp.Is) \
                        and isinstance(condition.this.this, exp.Column) \
                        and condition.this.this.name.lower() == column:
                    restricted = True  # col IS NOT NULL
                parsed = _literal_set(condition)
                if parsed and parsed[0].name.lower() == column and not parsed[2]:
                    restricted = True  # col = 'x' / IN (...) implies non-NULL
            for count in select.find_all(exp.Count):
                if count.find_ancestor(exp.Select) is not select or not isinstance(count.this, exp.Star):
                    continue
                if isinstance(count.parent, exp.Filter):
                    continue  # COUNT(*) FILTER (WHERE ...) counts only the rows its own condition keeps
                if not restricted:
                    problems.append(f"COUNT(*) counts rows whose {column} is missing")
    problems = list(dict.fromkeys(problems))
    if problems:
        return CheckResult(name, STATIC, "fail", "Question excludes missing values, but " + "; ".join(problems) + ".")
    return CheckResult(name, STATIC, "pass", "Missing values are excluded as the question asks.")


def _unit_of(node: exp.Expression) -> str | None:
    """'cents', 'dollars', 'mixed' or None (no money involved) for a value expression.

    Column units come from naming: *_cents columns are cents; price/amount/cost/revenue columns
    are dollars (schema.sql states dollars unless the name says otherwise).
    """
    if isinstance(node, exp.Column):
        name = node.name.lower()
        if name.endswith("_cents"):
            return "cents"
        if re.search(r"price|amount|cost|revenue|dollars", name):
            return "dollars"
        return None
    if isinstance(node, exp.Subquery) and isinstance(node.this, exp.Select) and len(node.this.expressions) == 1:
        target = node.this.expressions[0]
        return _unit_of(target.this if isinstance(target, exp.Alias) else target)
    if isinstance(node, (exp.Alias, exp.Paren, exp.Cast, exp.Sum, exp.Avg, exp.Max, exp.Min, exp.Round,
                         exp.Filter)):
        return _unit_of(node.this)
    if isinstance(node, (exp.Add, exp.Sub)):
        units = {_unit_of(node.this), _unit_of(node.expression)} - {None}
        return "mixed" if len(units) > 1 or "mixed" in units else (units.pop() if units else None)
    if isinstance(node, (exp.Mul, exp.Div)):
        left, right = _unit_of(node.this), _unit_of(node.expression)
        literal = node.expression if isinstance(node.expression, exp.Literal) else (
            node.this if isinstance(node.this, exp.Literal) else None)
        base = left or right
        if base == "cents" and literal is not None and not literal.is_string:
            value = float(literal.this)
            if (isinstance(node, exp.Div) and value == 100) or (isinstance(node, exp.Mul) and value == 0.01):
                return "dollars"
        if isinstance(node, exp.Div) and left and right:
            return None  # money / money is a ratio
        return base
    if isinstance(node, exp.Case):
        units = {_unit_of(i.args.get("true")) for i in node.args.get("ifs") or []}
        units.add(_unit_of(node.args.get("default")) if node.args.get("default") is not None else None)
        units -= {None}
        return "mixed" if len(units) > 1 else (units.pop() if units else None)
    return None


def check_units(select, spec) -> CheckResult:
    """Money in the answer must be in the unit the question asks for, without mixing units."""
    name = "units"
    wanted = spec.get("output_unit")
    if not wanted:
        return CheckResult(name, STATIC, "skip", "Question states no output unit.")
    problems, seen = [], 0
    for target in select.expressions:
        unit = _unit_of(target)
        if unit is None:
            continue
        seen += 1
        if unit == "mixed":
            problems.append(f"{target.alias_or_name} adds cents and dollars together")
        elif unit != wanted:
            problems.append(f"{target.alias_or_name} is in {unit}, but the question asks for {wanted}")
    if problems:
        return CheckResult(name, STATIC, "fail", "; ".join(problems) + ".")
    if not seen:
        return CheckResult(name, STATIC, "skip", "No output column with a known money unit.")
    return CheckResult(name, STATIC, "pass", f"Money outputs are in {wanted}.")


def _column_or_max(node: exp.Expression, column: str) -> bool:
    """`col`, or `MAX(col)` (bounding the maximum bounds every value, e.g. in a HAVING)."""
    if isinstance(node, exp.Max):
        node = node.this
    return isinstance(node, exp.Column) and node.name.lower() == column.lower()


def check_as_of(select, spec) -> CheckResult:
    """Time-varying columns must be read as of the question's date, not their current value.

    A column listed in spec["as_of"]["columns"] that the query reads must be compared with the
    as-of date somewhere (e.g. delivered_date <= DATE '2026-01-15'); using it only through
    IS NULL / IS NOT NULL reads today's state, which leaks later information.
    """
    name = "as_of"
    as_of = spec.get("as_of")
    if not as_of:
        return CheckResult(name, STATIC, "skip", "Question states no as-of date.")
    day = datetime.date.fromisoformat(as_of["date"])
    allowed = {day.isoformat(), (day + datetime.timedelta(days=1)).isoformat()}
    problems = []
    for column in as_of["columns"]:
        refs = [c for c in select.find_all(exp.Column) if c.name.lower() == column.lower()]
        if not refs:
            continue
        bounded = False
        for comparison in select.find_all(exp.LT, exp.LTE, exp.GT, exp.GTE, exp.EQ, exp.Between):
            sides = [comparison.this] + ([comparison.args["low"], comparison.args["high"]]
                                         if isinstance(comparison, exp.Between) else [comparison.expression])
            if any(_column_or_max(s, column) for s in sides) \
                    and any(_date_literal(s) in allowed for s in sides):
                bounded = True
        if not bounded:
            problems.append(f"{column} is used without comparing it to the as-of date {as_of['date']}, "
                            "so the answer uses information recorded after that date")
    if problems:
        return CheckResult(name, STATIC, "fail", "; ".join(problems) + ".")
    return CheckResult(name, STATIC, "pass", f"Time-varying columns are read as of {as_of['date']}.")


def check_date_range(connection, scopes, spec, columns_by_table) -> CheckResult:
    """The query's conditions on the question's date column must keep exactly the question's dates.

    Runs the query's own date conditions against the column's stored values and compares the
    dates they keep with the inclusive range stated in the question.
    """
    name = "date_range"
    spec_range = spec.get("date_range")
    if not spec_range:
        return CheckResult(name, EXECUTION, "skip", "Question states no date range.")
    column = spec_range["column"].lower()
    conditions, table = [], None
    for select, aliases in scopes:
        for condition in _row_restrictions(select):
            cols = [c for c in condition.find_all(exp.Column)]
            if cols and all(c.name.lower() == column for c in cols) \
                    and isinstance(condition, (exp.LT, exp.LTE, exp.GT, exp.GTE, exp.EQ, exp.Between)):
                table = table or _resolve(cols[0], aliases, columns_by_table)
                bare = condition.copy()
                for c in bare.find_all(exp.Column):
                    c.set("table", None)
                conditions.append(bare.sql(dialect="duckdb"))
    if table is None:
        owners = [t for t, cols in columns_by_table.items() if column in cols]
        table = owners[0] if len(owners) == 1 else None
    if table is None:
        return CheckResult(name, EXECUTION, "skip", f"Could not find the table of {column}.")
    wanted = [f"{column} >= DATE '{spec_range['start']}'"] if spec_range.get("start") else []
    wanted += [f"{column} <= DATE '{spec_range['end']}'"] if spec_range.get("end") else []
    if not conditions:
        return CheckResult(name, EXECUTION, "fail",
                           f"Question limits {column} to a date range but the query has no condition on {column}.")

    def kept(where: list[str]) -> set[str]:
        rows = connection.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {' AND '.join(where)}").fetchall()
        return {str(r[0]) for r in rows}

    try:
        got, expected = kept(conditions), kept(wanted)
    except duckdb.Error as error:
        return CheckResult(name, EXECUTION, "skip", f"Date probe failed: {str(error).splitlines()[0]}")
    if got != expected:
        return CheckResult(name, EXECUTION, "fail",
                           f"The query's conditions ({' AND '.join(conditions)}) keep {table}.{column} values "
                           f"{sorted(got)}, but the question's inclusive range keeps {sorted(expected)}.")
    return CheckResult(name, EXECUTION, "pass",
                       f"Date conditions keep the same {column} values as the question's range ({len(got)} dates).")


def _derived_grains(select: exp.Select) -> tuple[str, set[str]] | None:
    """(name, GROUP BY column names) when `select` reads exactly one source, a single-branch
    CTE or subquery grouped by plain columns; else None."""
    sources = _sources(select)
    derived = _derived_sources(select)
    if len(sources) != 1 or sources[0].alias_or_name.lower() not in derived:
        return None
    branches = _union_branches(derived[sources[0].alias_or_name.lower()])
    group = branches[0].args.get("group") if len(branches) == 1 else None
    if group is None or not group.expressions or not all(isinstance(g, exp.Column) for g in group.expressions):
        return None
    return sources[0].alias_or_name, {g.name.lower() for g in group.expressions}


def check_average_grain(connection, scopes, with_clause, spec) -> CheckResult:
    """An average 'per <entity>' must average over one row per entity.

    For each AVG, and each division by COUNT(*), in a row-defining scope, a probe counts the
    scope's rows and its distinct entity keys. More rows than keys means the average is taken
    over a finer grain (e.g. order lines instead of orders).
    """
    name = "average_grain"
    grain = spec.get("average_over")
    if not grain:
        return CheckResult(name, EXECUTION, "skip", "Question states no averaging grain.")
    key = grain["key"]
    problems, evidence = [], []
    for select, _ in scopes:
        averaged = [a for a in select.find_all(exp.Avg) if a.find_ancestor(exp.Select) is select]
        averaged += [d for d in select.find_all(exp.Div) if d.find_ancestor(exp.Select) is select
                     and isinstance(d.expression, exp.Count) and isinstance(d.expression.this, exp.Star)]
        if not averaged:
            continue
        sources = []
        from_clause = _from_clause(select)
        if from_clause is not None:
            sources.append(from_clause.this)
        sources += [j.this for j in select.args.get("joins") or []]
        qualifiers = [s.alias_or_name for s in sources if s.alias_or_name]
        row = None
        for qualifier in qualifiers:
            probe = select.copy()
            probe.set("expressions", [sqlglot.parse_one("COUNT(*) AS n_rows"),
                                      sqlglot.parse_one(f"COUNT(DISTINCT {qualifier}.{key}) AS n_keys")])
            for arg in ("group", "order", "limit", "having", "qualify", "with_", "with"):
                probe.set(arg, None)
            if with_clause is not None:
                probe.set("with_", with_clause.copy())
            try:
                row = run_query(connection, probe.sql(dialect="duckdb"))[0]
                break
            except duckdb.Error:
                continue
        if row is None:
            # The averaged rows do not carry the key. If they come from one grouped CTE or
            # subquery, its GROUP BY says what one row is: per `key` only if it groups by it.
            grains = _derived_grains(select)
            if grains is None:
                continue
            source, keys = grains
            if key.lower() in keys:
                evidence.append(f"{source} has one row per {key}")
            else:
                problems.append(f"the average is taken over rows of {source}, one per "
                                f"({', '.join(sorted(keys))}), not one per {key}")
            continue
        if row["n_rows"] > row["n_keys"]:
            problems.append(f"the average is taken over {row['n_rows']} rows for {row['n_keys']} distinct {key} "
                            f"values, so it is per row, not per {key}")
        else:
            evidence.append(f"{row['n_rows']} rows = {row['n_keys']} distinct {key}")
    if problems:
        return CheckResult(name, EXECUTION, "fail", "; ".join(problems) + ".")
    if evidence:
        return CheckResult(name, EXECUTION, "pass", "Averages are per " + key + " (" + "; ".join(evidence) + ").")
    return CheckResult(name, EXECUTION, "pass", "No row-level average (AVG or division by COUNT(*)).")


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
        root = tree if isinstance(tree, exp.Union) else select
        scopes = [(scope, _alias_map(scope, schema_tables)) for scope in _row_source_selects(root)]
        with_clause = root.args.get("with_") or root.args.get("with")
        if STATIC in kinds:
            checks.append(check_join_keys(scopes, meta, columns_by_table))
            # The domain lookup for `<>` / NOT IN reads data, so only the full verifier gets it.
            checks.append(check_required_filters(scopes, spec, columns_by_table,
                                                 connection if EXECUTION in kinds else None))
            checks.append(check_grouping(select, spec))
            checks.append(check_null_comparison(select))
            checks.append(check_missing_values(scopes, spec))
            checks.append(check_units(select, spec))
            checks.append(check_as_of(select, spec))
        if EXECUTION in kinds:
            checks.append(check_fanout(connection, scopes, with_clause, meta, columns_by_table))
            checks.append(check_filter_domain(connection, scopes, columns_by_table))
            checks.append(check_date_range(connection, scopes, spec, columns_by_table))
            checks.append(check_average_grain(connection, scopes, with_clause, spec))
    if EXECUTION in kinds:
        checks.append(check_result_sanity(result, spec))

    flagged = any(c.failed for c in checks if c.kind in kinds or c.name == "executes")
    return Verdict(flagged=flagged, checks=checks, result=result)
