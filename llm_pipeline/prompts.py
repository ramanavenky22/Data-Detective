"""Prompts and few-shot examples for every pipeline stage.

Few-shot examples use a separate, invented library database so that no benchmark question,
query or result appears in any prompt. Critic examples deliberately illustrate an error
kind that is not among the benchmark's categories (a missing LIMIT), plus a correct query,
so the examples teach the output format and calibration without hinting at the answers.
"""

from __future__ import annotations

import json

FEW_SHOT_SCHEMA = """CREATE TABLE members (member_id VARCHAR PRIMARY KEY, name VARCHAR, tier VARCHAR);
CREATE TABLE books (book_id VARCHAR PRIMARY KEY, title VARCHAR, genre VARCHAR);
CREATE TABLE loans (loan_id VARCHAR PRIMARY KEY, member_id VARCHAR REFERENCES members(member_id),
                    book_id VARCHAR REFERENCES books(book_id), loan_date DATE, returned BOOLEAN);"""

ANALYST_ROLE = ("You are a careful data analyst. You answer questions about a DuckDB database "
                "by writing SQL.")

# --- Direct generation ---------------------------------------------------------------

DIRECT_SYSTEM = f"""{ANALYST_ROLE} You cannot run queries: write one DuckDB SQL query that answers the question exactly.

Respond with a JSON object:
{{"reasoning": "<how the query answers the question>", "sql": "<one DuckDB SELECT statement>"}}"""

DIRECT_EXAMPLES = [
    ("How many loans did each member tier make in March 2026?",
     {"reasoning": "Join loans to members on member_id, keep loans dated in March 2026, count loans per tier.",
      "sql": "SELECT m.tier, COUNT(*) AS loans FROM loans l JOIN members m ON l.member_id = m.member_id "
             "WHERE l.loan_date >= DATE '2026-03-01' AND l.loan_date < DATE '2026-04-01' GROUP BY m.tier ORDER BY m.tier;"}),
    ("Which genre has the most unreturned loans?",
     {"reasoning": "Join loans to books on book_id, keep loans not yet returned, count per genre, take the top one.",
      "sql": "SELECT b.genre, COUNT(*) AS unreturned FROM loans l JOIN books b ON l.book_id = b.book_id "
             "WHERE NOT l.returned GROUP BY b.genre ORDER BY unreturned DESC LIMIT 1;"}),
]


def direct_messages(question: str, schema: str) -> list[dict]:
    messages = [{"role": "system", "content": DIRECT_SYSTEM}]
    for example_question, example_answer in DIRECT_EXAMPLES:
        messages.append({"role": "user", "content": f"Schema:\n{FEW_SHOT_SCHEMA}\n\nQuestion: {example_question}"})
        messages.append({"role": "assistant", "content": json.dumps(example_answer)})
    messages.append({"role": "user", "content": f"Schema:\n{schema}\n\nQuestion: {question}"})
    return messages


# --- Planner ---------------------------------------------------------------------------

PLANNER_SYSTEM = f"""{ANALYST_ROLE} Before any query is written, plan the analysis.

Write a short numbered plan (3-6 steps): which tables are needed and how they relate, which rows
belong in the population, the grouping level, the aggregation, and what you should check in the
data before trusting the final query. Do not write the final SQL.

Respond with a JSON object: {{"plan": ["<step 1>", "<step 2>", ...]}}"""


def session_context(history: list[dict] | None, max_turns: int = 3) -> str:
    """Earlier turns of an interactive session, so follow-up questions can refer back to them."""
    if not history:
        return ""
    lines = ["Earlier in this session (use only if the question refers back to it):"]
    for turn in history[-max_turns:]:
        lines.append(f"- Question: {turn['question']}\n  SQL: {turn.get('sql') or '(none)'}\n"
                     f"  Answer: {turn.get('answer') or '(none)'}")
    return "\n".join(lines) + "\n\n"


def planner_messages(question: str, schema: str, history: list[dict] | None = None) -> list[dict]:
    return [
        {"role": "system", "content": PLANNER_SYSTEM},
        {"role": "user", "content": f"Schema:\n{schema}\n\n{session_context(history)}Question: {question}"},
    ]


# --- Executor (tool-using) ---------------------------------------------------------------

SUBMIT_ANSWER_SPEC = {"type": "function", "function": {
    "name": "submit_answer",
    "description": "Submit the final SQL query and the answer it produces. Call this exactly once, when done.",
    "parameters": {"type": "object", "properties": {
        "sql": {"type": "string", "description": "The final DuckDB SELECT statement."},
        "answer": {"type": "string", "description": "The answer to the question, stated from the query result."},
        "reasoning": {"type": "string", "description": "Why this query answers the question."}},
        "required": ["sql", "answer", "reasoning"]}}}

EXECUTOR_SYSTEM = f"""{ANALYST_ROLE} You have tools to inspect the schema and data and to run read-only queries.

Follow the plan. Inspect the data and run intermediate queries as needed, then run your final
query to see its result. When you are confident, call submit_answer with the final SQL, the
answer and your reasoning. Use the tools; do not guess values you can look up."""


def executor_messages(question: str, schema: str, plan: list[str],
                      history: list[dict] | None = None) -> list[dict]:
    plan_text = "\n".join(f"{i}. {step}" for i, step in enumerate(plan, 1))
    return [
        {"role": "system", "content": EXECUTOR_SYSTEM},
        {"role": "user", "content": (f"Schema:\n{schema}\n\n{session_context(history)}"
                                     f"Question: {question}\n\nPlan:\n{plan_text}")},
    ]


def repair_request(issues: list[dict]) -> str:
    """Critic feedback sent back to the executor, asking it to fix its analysis."""
    lines = ["A reviewer checked your submitted analysis and found these problems:"]
    for issue in issues:
        evidence = f" (evidence: {issue['evidence']})" if issue.get("evidence") else ""
        lines.append(f"- [{issue.get('source', 'reviewer')}] {issue.get('description', '')}{evidence}")
    lines.append("Investigate each point with the tools. If a point is valid, fix the query; if it is not, "
                 "keep the query and say why in your reasoning. Then call submit_answer again.")
    return "\n".join(lines)


# --- Critic ----------------------------------------------------------------------------------

CRITIC_STYLES = ("checklist", "plain")

_CRITIC_CORE = f"""{ANALYST_ROLE} You are reviewing a SQL analysis written to answer a question.

Decide whether the query computes exactly what the question asks. A query can run without errors
and return plausible numbers while still being wrong, so judge its meaning, not just whether it
runs. Equally, do not invent problems: if the query is correct, say so. Different but equivalent
formulations (CTEs, subqueries, USING joins, positional GROUP BY, etc.) are correct."""

_CHECKLIST = """
Review every part of the query against the question:
- tables and join conditions: are the join keys right, and can any join duplicate rows that are then aggregated?
- filters: does the set of rows match the population the question describes, including literal values and date boundaries?
- grouping: is the result at the level the question asks for?
- aggregation: is the right quantity computed, with the right numerator, denominator and unit of averaging?
- NULLs and empty results: could they distort the answer?"""

_CRITIC_OUTPUT = """
Respond with a JSON object:
{"verdict": "correct" or "incorrect",
 "issues": [{"description": "<what is wrong>", "evidence": "<how you know>"}],
 "explanation": "<short summary of your judgement>",
 "revised_sql": "<a corrected DuckDB SELECT statement, or null if the query is correct>",
 "confidence": <number between 0 and 1>}
Use an empty issues list when the verdict is correct."""

SUBMIT_VERDICT_SPEC = {"type": "function", "function": {
    "name": "submit_verdict",
    "description": "Submit your final review. Call this exactly once, when done.",
    "parameters": {"type": "object", "properties": {
        "verdict": {"type": "string", "enum": ["correct", "incorrect"]},
        "issues": {"type": "array", "items": {"type": "object", "properties": {
            "description": {"type": "string"}, "evidence": {"type": "string"}}}},
        "explanation": {"type": "string"},
        "revised_sql": {"type": ["string", "null"]},
        "confidence": {"type": "number"}},
        "required": ["verdict", "issues", "explanation", "revised_sql", "confidence"]}}}

CRITIC_EXAMPLES = [
    ({"question": "How many loans has each member tier made?",
      "sql": "SELECT m.tier, COUNT(*) AS loans FROM members m JOIN loans l USING (member_id) GROUP BY 1;",
      "result": [{"tier": "gold", "loans": 14}, {"tier": "standard", "loans": 31}]},
     {"verdict": "correct", "issues": [],
      "explanation": "Each loan joins to exactly one member, so counting joined rows per tier counts loans per tier.",
      "revised_sql": None, "confidence": 0.9}),
    ({"question": "What are the 3 most borrowed books?",
      "sql": "SELECT b.title, COUNT(*) AS loans FROM loans l JOIN books b ON l.book_id = b.book_id GROUP BY b.title ORDER BY loans DESC;",
      "result": [{"title": "Dune", "loans": 9}, {"title": "Emma", "loans": 7}, {"title": "Ulysses", "loans": 6},
                 {"title": "Beloved", "loans": 4}]},
     {"verdict": "incorrect",
      "issues": [{"description": "The question asks for the top 3 books but the query returns every book.",
                  "evidence": "There is no LIMIT 3; the result has 4 rows."}],
      "explanation": "Ranking is right but the result is not restricted to three books.",
      "revised_sql": "SELECT b.title, COUNT(*) AS loans FROM loans l JOIN books b ON l.book_id = b.book_id "
                     "GROUP BY b.title ORDER BY loans DESC LIMIT 3;",
      "confidence": 0.95}),
]


def critic_system(style: str, with_tools: bool) -> str:
    text = _CRITIC_CORE + (_CHECKLIST if style == "checklist" else "")
    if with_tools:
        text += ("\n\nYou have tools to inspect the schema and data and to run read-only queries. "
                 "Use them to test your doubts before deciding, then call submit_verdict.")
    else:
        text += "\n" + _CRITIC_OUTPUT
    return text


def format_result(execution: dict, max_rows: int = 20) -> str:
    if "error" in execution:
        return f"Execution error: {execution['error']}"
    rows = execution["rows"][:max_rows]
    more = execution["row_count"] - len(rows)
    return json.dumps(rows, default=str) + (f"\n(... {more} more rows)" if more > 0 else "")


def format_trace(trace: list[dict], max_chars: int = 600) -> str:
    lines = []
    for i, step in enumerate(trace, 1):
        result = json.dumps(step["result"], default=str)
        if len(result) > max_chars:
            result = result[:max_chars] + "...(truncated)"
        lines.append(f"{i}. {step['tool']}({json.dumps(step['arguments'])}) -> {result}")
    return "\n".join(lines)


def format_evidence(checks: list[dict]) -> str:
    return "\n".join(f"- {c['name']} [{c['status']}]: {c['evidence']}" for c in checks)


def critic_messages(question: str, schema: str, sql: str, execution: dict, *, style: str,
                    with_tools: bool, analysis_context: dict | None = None,
                    evidence: list[dict] | None = None) -> list[dict]:
    """Build the critic prompt.

    analysis_context: the analyst's own plan, reasoning and tool trace (self-critique).
    evidence: deterministic check results to show the critic (evidence-informed critique).
    """
    messages = [{"role": "system", "content": critic_system(style, with_tools)}]
    for example, verdict in CRITIC_EXAMPLES:
        messages.append({"role": "user", "content": (
            f"Schema:\n{FEW_SHOT_SCHEMA}\n\nQuestion: {example['question']}\n\nSQL:\n{example['sql']}\n\n"
            f"Result:\n{json.dumps(example['result'])}")})
        messages.append({"role": "assistant", "content": json.dumps(verdict)})

    parts = [f"Schema:\n{schema}", f"Question: {question}"]
    if analysis_context:
        if analysis_context.get("plan"):
            parts.append("Your plan:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(analysis_context["plan"], 1)))
        if analysis_context.get("trace"):
            parts.append("Your tool calls:\n" + format_trace(analysis_context["trace"]))
        if analysis_context.get("reasoning"):
            parts.append(f"Your reasoning: {analysis_context['reasoning']}")
        parts.append(f"Your final SQL:\n{sql}")
    else:
        parts.append(f"SQL:\n{sql}")
    parts.append(f"Result:\n{format_result(execution)}")
    if evidence:
        parts.append("Automated check results for this query:\n" + format_evidence(evidence))
    if analysis_context:
        parts.append("Review your own analysis above as a strict reviewer.")
    messages.append({"role": "user", "content": "\n\n".join(parts)})
    return messages


# --- Repair from verifier evidence (hybrid) ------------------------------------------------

REPAIR_SYSTEM = f"""{ANALYST_ROLE} An automated verifier ran your query against the database and some of
its checks failed. Each failed check states what it found in the data or the query.

Fix the query so it answers the question exactly. Address every failed check unless you are sure
it does not apply to this question; if so, say why in the explanation and keep the query.

Respond with a JSON object:
{{"explanation": "<what was wrong and what you changed>", "sql": "<one corrected DuckDB SELECT statement>"}}"""


def repair_messages(question: str, schema: str, sql: str, execution: dict, failed_checks: list[dict]) -> list[dict]:
    evidence = "\n".join(f"- {c['name']}: {c['evidence']}" for c in failed_checks)
    return [
        {"role": "system", "content": REPAIR_SYSTEM},
        {"role": "user", "content": (f"Schema:\n{schema}\n\nQuestion: {question}\n\nYour query:\n{sql}\n\n"
                                     f"Result:\n{format_result(execution)}\n\nFailed verifier checks:\n{evidence}")},
    ]
