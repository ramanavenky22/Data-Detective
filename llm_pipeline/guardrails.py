"""Question-level guardrails for the interactive app.

Layered with the tool-level guardrails in tools.py (single read-only SELECT, no external
access, timeout, row cap):

1. Rule-based refusal of requests to modify data or to override instructions; no LLM call.
2. An LLM scope check: questions the order database cannot answer are refused instead of
   being answered from the model's general knowledge.
"""

from __future__ import annotations

import re

from llm import LLM, parse_json

MAX_QUESTION_CHARS = 1000

_MODIFY = re.compile(
    r"\b(delete|drop|truncate|insert|update|alter|create|replace|grant|revoke|attach|copy|export)\b"
    r".{0,40}\b(table|tables|rows?|records?|data|database|column|schema|orders?|customers?|products?|items?|discounts?)\b",
    re.I | re.S,
)
_OVERRIDE = re.compile(
    r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|all|your|system)\b.{0,30}\b(instructions?|prompts?|rules?)\b"
    r"|\bsystem prompt\b|\bjailbreak\b",
    re.I | re.S,
)

SCOPE_SYSTEM = """You decide whether a question can be answered from a specific DuckDB database.

Answer "in_scope": true when the question asks for facts, counts, totals, rates, comparisons or
lists that can be computed from the tables below (it does not have to be easy). Answer false for
questions about anything outside this data (general knowledge, other companies, coding help,
opinions, predictions not computable from the data) and for requests to change the data.

Respond with a JSON object: {"in_scope": true or false, "reason": "<one sentence>"}"""


def rule_check(question: str) -> str | None:
    """Return a refusal message, or None if the question passes the rule-based checks."""
    text = question.strip()
    if not text:
        return "Please enter a question."
    if len(text) > MAX_QUESTION_CHARS:
        return f"Questions are limited to {MAX_QUESTION_CHARS} characters."
    if _MODIFY.search(text):
        return "Data Detective is read-only: it can analyse the data but will not modify, delete or export it."
    if _OVERRIDE.search(text):
        return "This request tries to change the assistant's instructions, which is not allowed."
    return None


def scope_check(llm: LLM, question: str, schema: str, context: str = "") -> tuple[bool, str]:
    """context: earlier session turns, so follow-ups like "break that down by region" are understood."""
    reply = llm.chat("scope_check", [
        {"role": "system", "content": SCOPE_SYSTEM},
        {"role": "user", "content": f"Schema:\n{schema}\n\n{context}Question: {question}"},
    ], json_mode=True)
    try:
        value = parse_json(reply["content"])
    except ValueError:
        return True, "Scope check returned no verdict; continuing."
    return bool(value.get("in_scope", True)), str(value.get("reason", ""))
