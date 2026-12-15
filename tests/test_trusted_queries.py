"""The full verifier must accept every trusted query in the benchmark (a free false-positive test)."""

import pytest

from conftest import failed_checks
from db import load_cases
from verifier import verify

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["case_id"] for c in CASES])
def test_trusted_query_is_not_flagged(connection, case):
    verdict = verify(connection, case["correct_sql"], case.get("verification_spec"))
    assert failed_checks(verdict) == [], [c.evidence for c in verdict.checks if c.failed]
