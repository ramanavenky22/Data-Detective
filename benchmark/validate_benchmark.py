"""Validate benchmark cases locally without sending ground truth to an LLM."""

import re
from collections import Counter

from db import CASES_DIR, connect, load_cases, results_equal, run_query


REQUIRED_FIELDS = (
    "case_id",
    "question",
    "error_type",
    "correct_sql",
    "buggy_sql",
    "expected_detection",
    "expected_correct_result",
    "expected_buggy_result",
    "evidence_expectations",
)
VALID_SPLITS = {"v1", "v2", "v3"}
EXPECTED_SPLIT_COUNTS = {"v1": 22, "v2": 33, "v3": 28}
VALID_ERROR_TYPES = {
    "aggregation_grain",
    "average_grain",
    "date_boundary",
    "duplicate_aggregation",
    "grouping_mistake",
    "incorrect_aggregation",
    "incorrect_filter",
    "incorrect_sales_channel_filter",
    "incorrect_status_filter",
    "missing_value",
    "negative_control",
    "temporal_leakage",
    "unit_mismatch",
    "wrong_denominator",
    "wrong_join",
}


def normalize_question(question: str) -> str:
    """Normalize formatting when counting distinct benchmark questions."""
    return re.sub(r"\s+", " ", question.strip().casefold()).rstrip("?")


def metadata_checks(cases: list[dict]) -> list[tuple[str, list[str]]]:
    """Return named metadata checks and their errors; an empty error list means PASS."""
    checks: list[tuple[str, list[str]]] = []
    object_cases = [case for case in cases if isinstance(case, dict)]

    id_counts = Counter(
        case.get("case_id") for case in object_cases
        if isinstance(case.get("case_id"), str) and case["case_id"].strip()
    )
    duplicate_ids = sorted(case_id for case_id, count in id_counts.items() if count > 1)
    checks.append(("unique case IDs", [f"duplicate IDs: {duplicate_ids}"] if duplicate_ids else []))

    field_errors = []
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            field_errors.append(f"case at position {index + 1} is not a JSON object")
            continue
        missing = [field for field in REQUIRED_FIELDS if field not in case]
        if missing:
            field_errors.append(f"{case.get('case_id', f'case at position {index + 1}')}: missing {missing}")
            continue
        for field in ("case_id", "question", "error_type", "correct_sql", "buggy_sql"):
            if not isinstance(case[field], str) or not case[field].strip():
                field_errors.append(f"{case['case_id']}: {field} must be a non-empty string")
        if type(case["expected_detection"]) is not bool:
            field_errors.append(f"{case['case_id']}: expected_detection must be a boolean")
        for field in ("expected_correct_result", "expected_buggy_result", "evidence_expectations"):
            if not isinstance(case[field], list):
                field_errors.append(f"{case['case_id']}: {field} must be a list")
    checks.append(("required CASE_FORMAT fields and types", field_errors))

    split_counts = Counter(
        case.get("split", "v1") for case in object_cases
        if isinstance(case.get("split", "v1"), str) and case.get("split", "v1") in VALID_SPLITS
    )
    count_errors = []
    if len(cases) != 83:
        count_errors.append(f"expected 83 cases, found {len(cases)}")
    if dict(split_counts) != EXPECTED_SPLIT_COUNTS:
        count_errors.append(
            "expected split counts "
            f"{EXPECTED_SPLIT_COUNTS}, found "
            f"{{'v1': {split_counts.get('v1', 0)}, 'v2': {split_counts.get('v2', 0)}, "
            f"'v3': {split_counts.get('v3', 0)}}}"
        )
    positive_count = sum(case.get("expected_detection") is True for case in object_cases)
    negative_count = sum(case.get("expected_detection") is False for case in object_cases)
    if positive_count != 50:
        count_errors.append(f"expected 50 positive cases, found {positive_count}")
    if negative_count != 33:
        count_errors.append(f"expected 33 negative controls, found {negative_count}")
    questions = {
        normalize_question(case["question"])
        for case in object_cases
        if isinstance(case.get("question"), str) and case["question"].strip()
    }
    if len(questions) != 57:
        count_errors.append(f"expected 57 distinct questions, found {len(questions)}")
    checks.append(("benchmark case counts", count_errors))

    split_errors = []
    for case in object_cases:
        split = case.get("split", "v1")
        if not isinstance(split, str) or split not in VALID_SPLITS:
            split_errors.append(f"{case.get('case_id', '<missing case_id>')}: invalid split {split!r}")
    checks.append(("valid split values", split_errors))

    error_type_errors = []
    for case in object_cases:
        error_type = case.get("error_type")
        if not isinstance(error_type, str) or error_type not in VALID_ERROR_TYPES:
            error_type_errors.append(
                f"{case.get('case_id', '<missing case_id>')}: invalid error_type {error_type!r}"
            )
        if case.get("expected_detection") is False and error_type != "negative_control":
            error_type_errors.append(
                f"{case.get('case_id', '<missing case_id>')}: negative case must use error_type 'negative_control'"
            )
        if case.get("expected_detection") is True and error_type == "negative_control":
            error_type_errors.append(
                f"{case.get('case_id', '<missing case_id>')}: positive case cannot use error_type 'negative_control'"
            )
    checks.append(("valid error types", error_type_errors))

    by_id = {
        case["case_id"]: case for case in object_cases
        if isinstance(case.get("case_id"), str) and case["case_id"].strip()
    }
    variant_errors = []
    for case in object_cases:
        variant_of = case.get("variant_of")
        if variant_of is None:
            continue
        case_id = case.get("case_id", "<missing case_id>")
        if not isinstance(variant_of, str) or not variant_of.strip():
            variant_errors.append(f"{case_id}: variant_of must be a non-empty case ID")
            continue
        target = by_id.get(variant_of)
        if target is None:
            variant_errors.append(f"{case_id}: variant_of references unknown case {variant_of!r}")
        elif target.get("expected_detection") is not True:
            variant_errors.append(f"{case_id}: variant_of target {variant_of!r} is not a positive case")
        if case.get("expected_detection") is not False:
            variant_errors.append(f"{case_id}: variant_of is only valid on a negative control")
    checks.append(("valid variant_of references", variant_errors))
    return checks


def main() -> int:
    cases = load_cases()

    checks = metadata_checks(cases)
    metadata_passed = True
    for name, errors in checks:
        if errors:
            metadata_passed = False
            print(f"FAIL: metadata: {name}")
            for error in errors:
                print(f"  {error}")
        else:
            print(f"PASS: metadata: {name}")
    if not cases:
        print(f"FAIL: no benchmark case JSON files found in {CASES_DIR}")
        metadata_passed = False
    if not metadata_passed:
        print("FAIL: benchmark metadata validation")
        return 1

    connection = connect()
    try:
        all_passed = True
        for case in cases:
            case_id = case["case_id"]
            actual_results = {}
            case_passed = True

            for query_key, expected_key in (
                ("correct_sql", "expected_correct_result"),
                ("buggy_sql", "expected_buggy_result"),
            ):
                actual = run_query(connection, case[query_key])
                expected = case[expected_key]
                actual_results[query_key] = actual
                if not results_equal(actual, expected):
                    case_passed = False
                    print(f"  FAIL: {query_key} does not match {expected_key}")
                    print(f"    Expected: {expected}")
                    print(f"    Actual:   {actual}")

            results_differ = not results_equal(
                actual_results["correct_sql"], actual_results["buggy_sql"]
            )
            if results_differ != case["expected_detection"]:
                case_passed = False
                print(
                    "  FAIL: expected_detection is "
                    f"{case['expected_detection']}, but query results "
                    f"differ={results_differ}"
                )

            print(f"{'PASS' if case_passed else 'FAIL'}: {case_id}")
            all_passed = all_passed and case_passed

        overall = "PASS" if all_passed else "FAIL"
        print(f"{overall}: benchmark validation ({len(cases)} cases)")
        return 0 if all_passed else 1
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
