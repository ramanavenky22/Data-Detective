"""Score evidence quality: when a method flags a buggy query, does its explanation point to
the actual defect, with concrete evidence?

Scored on every buggy hand-written case (expected_detection = true) that a method flagged:
the deterministic verifier (its failed checks' evidence) and each model's four critic
variants (critique_given, _plain, _tools, _evidence: their issues and explanation).

- identifies_defect / grounded: an LLM judge reads the question, the query, the known defect
  (the case's error_type and evidence_expectations) and the explanation, without being told
  which method wrote it. identifies_defect = the explanation names the same underlying
  problem; grounded = it supports the claim with specific query, schema or data evidence.
- fix_correct (critics only, deterministic): the critic's revised_sql, run in DuckDB,
  answers the question (same grader as all LLM SQL).
- check_matches_error (verifier only, deterministic): a failed check is one designed for the
  case's error type. Used to measure how often the judge agrees with an objective label.

Judgments are cached per item under llm_pipeline/outputs/evidence_judge/<judge>/, with the
exact prompt and reply, so a re-run only judges what is missing.

    python llm_pipeline/evidence_quality.py --judge nim-step-5 --workers 3
    python llm_pipeline/evidence_quality.py --judge nim-step-5 --report-only
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from config import BENCHMARK_DIR, COMPARISON_MODELS, OUTPUTS_DIR, get_model
from llm import LLM, parse_json

sys.path.insert(0, str(BENCHMARK_DIR))
from db import candidate_answers_question, check_read_only, connect, load_cases, run_query  # noqa: E402
from verifier import verify  # noqa: E402

CRITIC_MODES = ("critique_given", "critique_given_plain", "critique_given_tools", "critique_given_evidence")
RESULTS_DIR = BENCHMARK_DIR / "results" / "evidence_quality"

# Verifier checks built for each error type. A flag raised only by other checks found
# something, but not the planted defect. Types with no entry have no dedicated check.
CHECKS_FOR_ERROR = {
    "wrong_join": {"join_keys", "join_fanout"},
    "duplicate_aggregation": {"join_fanout"},
    "wrong_denominator": {"required_filters", "average_grain"},
    "incorrect_filter": {"required_filters", "filter_literal_domain", "date_range"},
    "incorrect_status_filter": {"required_filters", "filter_literal_domain"},
    "incorrect_sales_channel_filter": {"required_filters", "filter_literal_domain"},
    "grouping_mistake": {"grouping"},
    "missing_value": {"missing_values", "null_comparison"},
    "unit_mismatch": {"units"},
    "temporal_leakage": {"as_of"},
    "date_boundary": {"date_range"},
    "average_grain": {"average_grain"},
}

JUDGE_SYSTEM = """You grade the explanation a reviewer gave for flagging a SQL query as wrong.
You are told the defect the query is known to contain. Decide two things:

identifies_defect: true if the explanation names the same underlying problem as the known
defect, in any wording (e.g. "joins items on customer_id" for a wrong join key). Mentioning
other issues as well is fine. False if it only flags unrelated or generic problems, or
misdiagnoses the cause.

grounded: true if the explanation backs its claim with specific evidence from the query
text, the schema, or the data/result (a named column, join key, filter value, number or row
count), not only a general assertion.

Respond with a JSON object:
{"identifies_defect": true|false, "grounded": true|false, "reason": "<one sentence>"}"""

_print_lock = threading.Lock()


def _log(message: str) -> None:
    with _print_lock:
        print(message, flush=True)


def known_defect(case: dict) -> str:
    return f"{case['error_type']}: " + " ".join(case.get("evidence_expectations") or [])


def critic_explanation(output: dict) -> str:
    parts = [f"- {i.get('description', '')} Evidence: {i.get('evidence', '')}" for i in output.get("issues") or []]
    if output.get("explanation"):
        parts.append(f"Summary: {output['explanation']}")
    return "\n".join(parts)


def collect_items(connection) -> list[dict]:
    """Every (source, case) where a method flagged a buggy hand-written query."""
    items = []
    for case in load_cases():
        if not case["expected_detection"]:
            continue
        verdict = verify(connection, case["buggy_sql"], case.get("verification_spec"))
        if verdict.flagged:
            failed = [c for c in verdict.checks if c.failed]
            items.append({
                "source": "verifier", "case": case,
                "explanation": "\n".join(f"- {c.name}: {c.evidence}" for c in failed),
                "failed_checks": [c.name for c in failed], "revised_sql": None,
            })
        for model in COMPARISON_MODELS:
            for mode in CRITIC_MODES:
                path = OUTPUTS_DIR / model / mode / f"{case['case_id']}.json"
                if not path.exists():
                    continue
                record = json.loads(path.read_text(encoding="utf-8"))
                output = record.get("output") or {}
                if record.get("error") or not output.get("flagged"):
                    continue
                items.append({
                    "source": f"{model}/{mode}", "case": case,
                    "explanation": critic_explanation(output),
                    "failed_checks": None, "revised_sql": output.get("revised_sql"),
                })
    return items


def judge_path(judge: str, item: dict) -> Path:
    return OUTPUTS_DIR / "evidence_judge" / judge / item["source"].replace("/", "__") / f"{item['case']['case_id']}.json"


def judge_item(llm_model, judge: str, item: dict) -> None:
    path = judge_path(judge, item)
    if path.exists() and not json.loads(path.read_text(encoding="utf-8")).get("error"):
        return
    case = item["case"]
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": (f"Question: {case['question']}\n\nQuery:\n{case['buggy_sql']}\n\n"
                                     f"Known defect: {known_defect(case)}\n\n"
                                     f"Reviewer's explanation:\n{item['explanation'] or '(none given)'}")},
    ]
    llm = LLM(llm_model)
    record = {"source": item["source"], "case_id": case["case_id"], "judgment": None, "error": None}
    try:
        reply = llm.chat("evidence_judge", messages, json_mode=True)
        raw = parse_json(reply["content"])
        record["judgment"] = {"identifies_defect": bool(raw.get("identifies_defect")),
                              "grounded": bool(raw.get("grounded")), "reason": str(raw.get("reason", ""))}
    except Exception as exc:  # noqa: BLE001 - recorded and retried on the next run
        record["error"] = f"{type(exc).__name__}: {exc}"
    record["llm_calls"] = [asdict(c) for c in llm.calls]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    status = record["error"] or json.dumps(record["judgment"])[:120]
    _log(f"  {item['source']}/{case['case_id']}: {status}")


def fix_correct(connection, item: dict) -> bool | None:
    sql = item["revised_sql"]
    if not sql:
        return None
    if check_read_only(sql):
        return False
    try:
        return candidate_answers_question(run_query(connection, sql), item["case"])
    except Exception:  # noqa: BLE001 - a fix that fails to run is not correct
        return False


def _rate(values: list[bool]) -> str:
    return f"{sum(values) / len(values):.0%} ({sum(values)}/{len(values)})" if values else "n/a"


def report(judge: str, items: list[dict], connection) -> None:
    rows = []
    for item in items:
        path = judge_path(judge, item)
        judgment = json.loads(path.read_text(encoding="utf-8")).get("judgment") if path.exists() else None
        case = item["case"]
        rows.append({
            "source": item["source"], "case_id": case["case_id"], "split": case.get("split", "v1"),
            "error_type": case["error_type"],
            "identifies_defect": judgment["identifies_defect"] if judgment else None,
            "grounded": judgment["grounded"] if judgment else None,
            "judge_reason": judgment["reason"] if judgment else None,
            "fix_correct": fix_correct(connection, item),
            "check_matches_error": (bool(set(item["failed_checks"]) & CHECKS_FOR_ERROR.get(case["error_type"], set()))
                                    if item["failed_checks"] is not None else None),
        })
    sources = ["verifier"] + [f"{m}/{mode}" for m in COMPARISON_MODELS for mode in CRITIC_MODES]
    lines = ["# Evidence quality", "",
             f"Generated by `llm_pipeline/evidence_quality.py` (judge: {judge}). Scored on buggy hand-written "
             "cases each method flagged. *Diagnosis* = the explanation names the planted defect; *grounded* = it "
             "cites specific query, schema or data evidence (both judged by an LLM that is not told the source). "
             "*Fix correct* = the critic's revised SQL returns the right answer (deterministic).", "",
             "| Source | Flagged | Diagnosis | Grounded | Fix correct | Diagnosis on v3 |",
             "|---|---:|---:|---:|---:|---:|"]
    summary = {}
    for source in sources:
        part = [r for r in rows if r["source"] == source]
        judged = [r for r in part if r["identifies_defect"] is not None]
        fixes = [r["fix_correct"] for r in part if r["fix_correct"] is not None]
        v3 = [r["identifies_defect"] for r in judged if r["split"] == "v3"]
        summary[source] = {"flagged": len(part), "judged": len(judged),
                           "diagnosis": [r["identifies_defect"] for r in judged],
                           "grounded": [r["grounded"] for r in judged], "fix_correct": fixes, "diagnosis_v3": v3}
        lines.append(f"| {source} | {len(part)} | {_rate([r['identifies_defect'] for r in judged])} | "
                     f"{_rate([r['grounded'] for r in judged])} | {_rate(fixes) if source != 'verifier' else '—'} | "
                     f"{_rate(v3)} |")
    verifier = [r for r in rows if r["source"] == "verifier" and r["identifies_defect"] is not None]
    agree = [r["identifies_defect"] == r["check_matches_error"] for r in verifier]
    matched = [r["check_matches_error"] for r in rows if r["source"] == "verifier"]
    lines += ["", "Judge check on the verifier: a failed check built for the case's error type "
              f"(deterministic) on {_rate(matched)} of its flags; the judge agrees with that label on {_rate(agree)}.",
              ""]
    missing = [r for r in rows if r["identifies_defect"] is None]
    if missing:
        lines.append(f"{len(missing)} item(s) not judged yet.")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evidence_quality.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (RESULTS_DIR / "evidence_quality.json").write_text(
        json.dumps({"judge": judge, "rows": rows, "verifier_judge_agreement": agree}, indent=2), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nWrote {RESULTS_DIR}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--judge", default="nim-step-5", help="model that judges the explanations")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int, help="judge only the first N items (smoke test)")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    connection = connect()
    items = collect_items(connection)
    _log(f"{len(items)} flagged item(s) to score")
    if not args.report_only:
        model = get_model(args.judge)
        todo = items[: args.limit] if args.limit else items
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda item: judge_item(model, args.judge, item), todo))
    report(args.judge, items, connection)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
