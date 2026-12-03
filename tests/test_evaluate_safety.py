import json
import subprocess
import sys

from conftest import REPO, failed_checks
from db import run_query
from verifier import verify


def test_verifier_rejects_mutating_sql_without_running_it(connection):
    before = run_query(connection, "SELECT COUNT(*) AS n FROM order_items")
    for sql in ("DELETE FROM order_items WHERE order_id = 'O1001'", "CREATE TABLE x AS SELECT 1"):
        verdict = verify(connection, sql, {})
        assert verdict.flagged
        assert failed_checks(verdict) == ["read_only"]
    assert run_query(connection, "SELECT COUNT(*) AS n FROM order_items") == before


def test_evaluator_survives_a_mutating_candidate(tmp_path):
    good = ("SELECT SUM(oi.quantity * oi.unit_price) AS revenue FROM orders o "
            "JOIN order_items oi ON oi.order_id = o.order_id WHERE o.status = 'completed'")
    candidates = tmp_path / "cands.json"
    candidates.write_text(json.dumps({"case_001_wrong_join": "DELETE FROM order_items",
                                      "case_002_incorrect_status_filter": good}))
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(REPO / "benchmark" / "evaluate.py"), "--candidates", str(candidates),
                    "--out", str(out), "--no-chart"], check=True, capture_output=True)
    rows = {(r["case_id"], r["method"]): r for r in _rows(out)}
    # The DELETE is wrong and flagged; the later case still sees the full data and is correct.
    assert rows[("case_001_wrong_join", "full_verifier")]["candidate_correct"] == "False"
    assert rows[("case_001_wrong_join", "execution_success")]["flagged"] == "True"
    assert rows[("case_002_incorrect_status_filter", "full_verifier")]["candidate_correct"] == "True"


def _rows(out):
    import csv
    with (out / "per_case_results.csv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
