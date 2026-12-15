"""Run the LLM pipeline on the benchmark and export evaluator-compatible files.

Modes (the experiment ladder, plus critic ablations):

  direct            rung 1  question + schema -> SQL in one call, no tools (per unique question)
  tool_using        rung 2  planner -> executor with tools -> SQL + answer (per unique question)
  self_critique     rung 3  the same model reviews its own tool_using plan, trace and SQL
  critique_given    critic judges each case's candidate query (buggy_sql), no tools (all cases)
  critique_given_tools     ablation: the critic may inspect data and run queries
  critique_given_evidence  ablation: the critic is shown the deterministic verifier's check results
  critique_given_plain     ablation: critic prompt without the review checklist
  verify_repair     rung 5  the deterministic verifier judges the tool_using SQL; if it fails, the model
                    repairs the query from the failed checks' evidence (up to 2 rounds, re-verified)

Raw records go to outputs/<model>/<mode>/<case_id>.json. Exports in outputs/<model>/:

  candidates_direct.json, candidates_tool_using.json, candidates_self_critique_revised.json,
  candidates_verify_repair.json
      -> python benchmark/evaluate.py --candidates FILE
  predictions_self_critique.json      (pair with candidates_tool_using.json)
      -> python benchmark/evaluate.py --candidates .../candidates_tool_using.json --predictions FILE
  predictions_critique_given.json     (all critique_given* modes found)
      -> python benchmark/evaluate.py --predictions FILE
  summary.json                        tokens, cost, latency and failures per mode

Usage (from the repository root, with the virtual environment active; works in PowerShell and bash):
  python llm_pipeline/run.py --model qwen2.5-coder-7b --modes direct,tool_using,self_critique,critique_given
  python llm_pipeline/run.py --model qwen2.5-coder-7b --cases case_001_wrong_join
  python llm_pipeline/run.py --model qwen2.5-coder-7b --export-only
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from config import BENCHMARK_DIR, OUTPUTS_DIR, get_model

sys.path.insert(0, str(BENCHMARK_DIR))
import agent  # noqa: E402
from db import connect, load_cases  # noqa: E402
from llm import LLM  # noqa: E402
from verifier import verify  # noqa: E402

GENERATION_MODES = ("direct", "tool_using", "self_critique", "verify_repair")
CRITIQUE_GIVEN_MODES = ("critique_given", "critique_given_tools", "critique_given_evidence", "critique_given_plain")
ALL_MODES = GENERATION_MODES + CRITIQUE_GIVEN_MODES

# Placeholder for a generation that produced no SQL: fails to execute, so it counts as wrong.
FAILED_SQL = "SELECT * FROM generation_failed"


def question_groups(cases: list[dict]) -> dict[str, dict]:
    """One representative case per unique question (first case_id in sorted order)."""
    groups: dict[str, dict] = {}
    for case in cases:
        groups.setdefault(case["question"], case)
    return groups


def mode_dir(model_name: str, mode: str) -> Path:
    return OUTPUTS_DIR / model_name / mode


def load_record(model_name: str, mode: str, case_id: str) -> dict | None:
    path = mode_dir(model_name, mode) / f"{case_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save_record(model_name: str, mode: str, case_id: str, record: dict) -> None:
    folder = mode_dir(model_name, mode)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{case_id}.json").write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")


def run_one(model, mode: str, case: dict, critic_inputs: dict, verifier_connection=None) -> dict:
    """Run one mode on one case and return its raw record (including every LLM call)."""
    llm = LLM(model)
    question = case["question"]
    record = {"case_id": case["case_id"], "mode": mode, "model": model.name, "model_id": model.model_id,
              "question": question}
    start = time.perf_counter()
    try:
        if mode == "direct":
            record["output"] = agent.generate_direct(llm, question)
        elif mode == "tool_using":
            record["output"] = agent.generate_with_tools(llm, question)
        elif mode == "verify_repair":
            source = critic_inputs["tool_using"]
            record["reviewed_sql"] = source["sql"]
            record["output"] = agent.verify_and_repair(llm, question, source["sql"] or FAILED_SQL,
                                                       case.get("verification_spec") or {}, verifier_connection)
        elif mode == "self_critique":
            source = critic_inputs["tool_using"]
            context = {k: source[k] for k in ("plan", "trace", "reasoning")}
            record["reviewed_sql"] = source["sql"]
            record["output"] = agent.critique(llm, question, source["sql"] or FAILED_SQL,
                                              analysis_context=context, stage="self_critic")
        else:
            sql = case["buggy_sql"]
            record["reviewed_sql"] = sql
            kwargs = {}
            if mode == "critique_given_tools":
                kwargs["with_tools"] = True
            elif mode == "critique_given_evidence":
                kwargs["evidence"] = critic_inputs["evidence"]
                record["evidence_shown"] = critic_inputs["evidence"]
            elif mode == "critique_given_plain":
                kwargs["style"] = "plain"
            record["output"] = agent.critique(llm, question, sql, **kwargs)
        record["error"] = None
    except Exception as exc:  # noqa: BLE001 - a failed case is recorded, not fatal to the run
        record["output"] = None
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["traceback"] = traceback.format_exc()
    record["wall_time_ms"] = round((time.perf_counter() - start) * 1000, 1)
    record["llm_calls"] = [asdict(c) for c in llm.calls]
    record["totals"] = {
        "llm_calls": len(llm.calls),
        "prompt_tokens": sum(c.prompt_tokens for c in llm.calls),
        "completion_tokens": sum(c.completion_tokens for c in llm.calls),
        "cost_usd": round(sum(c.cost_usd for c in llm.calls), 6),
        "llm_latency_ms": round(sum(c.latency_ms for c in llm.calls), 1),
    }
    return record


def run(model_name: str, modes: list[str], case_filter: set[str] | None, force: bool, workers: int = 1) -> None:
    model = get_model(model_name)
    cases = load_cases()
    if case_filter:
        unknown = case_filter - {c["case_id"] for c in cases}
        if unknown:
            raise SystemExit(f"Unknown case ids: {sorted(unknown)}")
    representatives = list(question_groups(cases).values())

    for mode in modes:
        targets = cases if mode in CRITIQUE_GIVEN_MODES else representatives
        if case_filter:
            if mode in CRITIQUE_GIVEN_MODES:
                targets = [c for c in targets if c["case_id"] in case_filter]
            else:
                wanted = {c["question"] for c in cases if c["case_id"] in case_filter}
                targets = [c for c in targets if c["question"] in wanted]
        _log(f"== {model.name} / {mode}: {len(targets)} case(s)")

        def job(case, mode=mode):
            case_id = case["case_id"]
            if not force and load_record(model.name, mode, case_id):
                return
            critic_inputs = {}
            if mode in ("self_critique", "verify_repair"):
                source = load_record(model.name, "tool_using", case_id)
                if not source or source.get("error"):
                    _log(f"  {model.name}/{mode}/{case_id}: skipped (no successful tool_using record)")
                    return
                critic_inputs["tool_using"] = source["output"]
            # DuckDB connections are not shared across threads: each job opens its own.
            verifier_connection = connect()
            if mode == "critique_given_evidence":
                verdict = verify(verifier_connection, case["buggy_sql"], case.get("verification_spec"))
                critic_inputs["evidence"] = verdict.to_dict()["checks"]
            record = run_one(model, mode, case, critic_inputs, verifier_connection)
            save_record(model.name, mode, case_id, record)
            status = "ERROR " + record["error"] if record["error"] else _status(mode, record["output"])
            _log(f"  {model.name}/{mode}/{case_id}: {status} ({record['wall_time_ms'] / 1000:.1f}s, "
                 f"{record['totals']['llm_calls']} calls)")

        # Cases of one mode run concurrently; modes stay in order because self_critique and
        # verify_repair read the tool_using records. The shared rate limiter caps the request rate.
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            list(pool.map(job, targets))
    export(model.name)


_print_lock = threading.Lock()


def _log(message: str) -> None:
    with _print_lock:
        print(message, flush=True)


def _status(mode: str, output: dict) -> str:
    if mode in ("direct", "tool_using"):
        execution = output["execution"]
        return f"error: {execution['error'][:80]}" if "error" in execution else f"{execution['row_count']} row(s)"
    if mode == "verify_repair":
        return (f"flagged={output['initially_flagged']} -> {output['finally_flagged']} "
                f"after {output['repair_rounds']} repair(s)")
    return "flagged" if output["flagged"] else "accepted"


def export(model_name: str) -> None:
    """Write evaluator-compatible candidates/predictions and a cost/latency summary from saved records."""
    root = OUTPUTS_DIR / model_name
    if not root.exists():
        return
    summary = {}
    candidates: dict[str, dict] = {"direct": {}, "tool_using": {}, "self_critique_revised": {}, "verify_repair": {}}
    self_critique_predictions: dict[str, bool] = {}
    given_predictions: dict[str, dict] = {}

    for mode in ALL_MODES:
        folder = root / mode
        if not folder.exists():
            continue
        records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]
        totals = [r["totals"] for r in records]
        summary[mode] = {
            "cases": len(records),
            "failures": sum(bool(r["error"]) for r in records),
            "llm_calls": sum(t["llm_calls"] for t in totals),
            "prompt_tokens": sum(t["prompt_tokens"] for t in totals),
            "completion_tokens": sum(t["completion_tokens"] for t in totals),
            "cost_usd": round(sum(t["cost_usd"] for t in totals), 6),
            "mean_wall_time_ms": round(sum(r["wall_time_ms"] for r in records) / len(records), 1) if records else None,
        }
        for r in records:
            out, case_id = r["output"], r["case_id"]
            if mode in ("direct", "tool_using"):
                candidates[mode][case_id] = (out or {}).get("sql") or FAILED_SQL
            elif mode == "verify_repair":
                candidates[mode][case_id] = (out or {}).get("final_sql") or FAILED_SQL
            elif mode == "self_critique":
                if out is None:
                    continue
                self_critique_predictions[case_id] = out["flagged"]
                revised = out["revised_sql"] if out["flagged"] and out["revised_sql"] else r["reviewed_sql"]
                candidates["self_critique_revised"][case_id] = revised or FAILED_SQL
            elif out is not None:
                given_predictions.setdefault(f"{model_name}/{mode}", {})[case_id] = out["flagged"]

    def write(name: str, data: dict) -> None:
        if data:
            (root / name).write_text(json.dumps(data, indent=2), encoding="utf-8")

    for mode, data in candidates.items():
        write(f"candidates_{mode}.json", data)
    if self_critique_predictions:
        write("predictions_self_critique.json", {f"{model_name}/self_critique": self_critique_predictions})
    write("predictions_critique_given.json", given_predictions)
    write("summary.json", summary)
    print(f"\nExported evaluator files to {root}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True,
                        help="model name, or a comma-separated list run one after another in this process "
                             "(so a provider rate limit is shared)")
    parser.add_argument("--modes", default="direct,tool_using,self_critique,verify_repair,critique_given",
                        help=f"comma-separated, from: {', '.join(ALL_MODES)}")
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--force", action="store_true", help="re-run cases that already have a saved record")
    parser.add_argument("--workers", type=int, default=1,
                        help="cases run concurrently per model; with several models, the models also run "
                             "concurrently. All requests to one provider share its rate limit.")
    parser.add_argument("--export-only", action="store_true", help="only rebuild export files from saved records")
    args = parser.parse_args()

    model_names = [m.strip() for m in args.model.split(",") if m.strip()]
    if args.export_only:
        for name in model_names:
            export(get_model(name).name)
        return 0
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    bad = [m for m in modes if m not in ALL_MODES]
    if bad:
        raise SystemExit(f"Unknown modes {bad}. Available: {', '.join(ALL_MODES)}")
    case_filter = {c.strip() for c in args.cases.split(",")} if args.cases else None
    if args.workers > 1 and len(model_names) > 1:
        with ThreadPoolExecutor(max_workers=len(model_names)) as pool:
            futures = [pool.submit(run, name, modes, case_filter, args.force, args.workers) for name in model_names]
            for future in futures:
                future.result()
    else:
        for name in model_names:
            run(name, modes, case_filter, args.force, args.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
