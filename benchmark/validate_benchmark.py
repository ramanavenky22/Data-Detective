"""Validate benchmark cases locally without sending ground truth to an LLM."""

from db import CASES_DIR, connect, load_cases, results_equal, run_query


def main() -> int:
    cases = load_cases()
    if not cases:
        print(f"FAIL: no benchmark case JSON files found in {CASES_DIR}")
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
