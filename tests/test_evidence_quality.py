"""Deterministic parts of the evidence-quality score."""

from db import load_cases
from evidence_quality import CHECKS_FOR_ERROR, critic_explanation, fix_correct, known_defect

CASES = {c["case_id"]: c for c in load_cases()}
NO_DEDICATED_CHECK = {"aggregation_grain", "incorrect_aggregation", "negative_control"}


def test_every_error_type_is_mapped_or_known_to_have_no_check():
    types = {c["error_type"] for c in CASES.values()}
    assert types - set(CHECKS_FOR_ERROR) <= NO_DEDICATED_CHECK


def test_correct_fix_is_scored_correct(connection):
    case = CASES["case_001_wrong_join"]
    assert fix_correct(connection, {"revised_sql": case["correct_sql"], "case": case}) is True


def test_unchanged_buggy_query_is_not_a_correct_fix(connection):
    case = CASES["case_001_wrong_join"]
    assert fix_correct(connection, {"revised_sql": case["buggy_sql"], "case": case}) is False


def test_non_select_fix_is_never_run(connection):
    case = CASES["case_001_wrong_join"]
    assert fix_correct(connection, {"revised_sql": "DELETE FROM orders", "case": case}) is False


def test_missing_fix_is_not_scored(connection):
    assert fix_correct(connection, {"revised_sql": None, "case": CASES["case_001_wrong_join"]}) is None


def test_explanation_includes_issues_and_summary():
    text = critic_explanation({"issues": [{"description": "Wrong key.", "evidence": "ON customer_id"}],
                               "explanation": "Join on order_id."})
    assert "Wrong key." in text and "ON customer_id" in text and "Join on order_id." in text


def test_known_defect_uses_error_type_and_expectations():
    text = known_defect(CASES["case_001_wrong_join"])
    assert text.startswith("wrong_join:") and len(text) > len("wrong_join: ")
