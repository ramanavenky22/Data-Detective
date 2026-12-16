"""Focused tests for benchmark metadata integrity checks."""

from copy import deepcopy

from db import load_cases
from validate_benchmark import metadata_checks


def _errors_by_check(cases):
    return {name: errors for name, errors in metadata_checks(cases)}


def test_repository_case_metadata_matches_the_benchmark_contract():
    checks = metadata_checks(load_cases())

    assert all(not errors for _, errors in checks), checks


def test_duplicate_case_ids_and_missing_required_fields_are_reported():
    cases = deepcopy(load_cases())
    cases[1]["case_id"] = cases[0]["case_id"]
    del cases[1]["evidence_expectations"]

    errors = _errors_by_check(cases)

    assert "duplicate IDs" in errors["unique case IDs"][0]
    assert "evidence_expectations" in errors["required CASE_FORMAT fields and types"][0]


def test_expected_case_counts_are_checked():
    cases = deepcopy(load_cases())
    cases.pop()

    errors = _errors_by_check(cases)["benchmark case counts"]

    assert any("expected 83 cases" in error for error in errors)


def test_invalid_split_and_error_type_values_are_reported():
    cases = deepcopy(load_cases())
    cases[0]["split"] = ["v4"]
    cases[0]["error_type"] = {"unknown": True}

    errors = _errors_by_check(cases)

    assert errors["valid split values"]
    assert errors["valid error types"]


def test_variant_of_must_reference_an_existing_positive_case():
    cases = deepcopy(load_cases())
    negative = next(case for case in cases if case["expected_detection"] is False)
    positive = next(case for case in cases if case["expected_detection"] is True)
    negative["variant_of"] = "missing_case"
    positive["variant_of"] = negative["case_id"]

    errors = _errors_by_check(cases)["valid variant_of references"]

    assert any("unknown case 'missing_case'" in error for error in errors)
    assert any("is not a positive case" in error for error in errors)
    assert any("only valid on a negative control" in error for error in errors)

