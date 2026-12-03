"""Score every model's pipeline outputs with benchmark/evaluate.py and build one report.

For each model folder under outputs/ this runs the evaluator on the exported candidates and
predictions (the evaluator itself is unchanged), keeps its per-run results under
outputs/report/<model>/<run>/, and writes outputs/report.json for the web dashboard:

  generation       how often each model's final answers are correct, per mode
  detection_own    LLM self-critique vs. deterministic checks on the model's own tool-using SQL
  detection_given  every critic vs. the deterministic verifier on the hand-written buggy_sql cases
  given_matrix     per case: which method flagged it
  repair           the planner -> executor -> critic repair loop
  cost_latency     tokens, cost and wall time per model and mode

Usage (from the repository root):
  .venv/bin/python llm_pipeline/report.py
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from datetime import datetime, timezone

from config import BENCHMARK_DIR, MODELS, OUTPUTS_DIR

REPORT_DIR = OUTPUTS_DIR / "report"
DETERMINISTIC = ("execution_success", "static_checks", "execution_checks", "full_verifier")
METRIC_KEYS = ("n_cases", "tp", "fn", "fp", "tn", "detection_rate", "false_positive_rate", "precision",
               "accuracy", "accepted_answer_accuracy", "detection_by_error_type")


def evaluate(out_name: str, candidates=None, predictions=None) -> tuple[list[dict], list[dict]] | None:
    """Run evaluate.py; return (metrics, per-case rows), or None if inputs are missing."""
    args = [sys.executable, str(BENCHMARK_DIR / "evaluate.py"), "--out", str(REPORT_DIR / out_name), "--no-chart"]
    for flag, path in (("--candidates", candidates), ("--predictions", predictions)):
        if path is not None:
            if not path.exists():
                return None
            args += [flag, str(path)]
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        print(f"evaluate.py failed for {out_name}:\n{done.stdout}\n{done.stderr}", file=sys.stderr)
        return None
    folder = REPORT_DIR / out_name
    metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    with (folder / "per_case_results.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return metrics, rows


def pick(metrics: list[dict], method: str) -> dict | None:
    for m in metrics:
        if m["method"] == method:
            return {k: m[k] for k in METRIC_KEYS}
    return None


def correct_answers(metrics: list[dict]) -> dict:
    """In candidates mode the oracle flags exactly the wrong answers."""
    oracle = pick(metrics, "ground_truth_oracle")
    correct = oracle["tn"] + oracle["fp"]
    return {"correct": correct, "total": oracle["n_cases"], "accuracy": round(correct / oracle["n_cases"], 4)}


def main() -> int:
    model_dirs = [p for p in sorted(OUTPUTS_DIR.iterdir()) if p.is_dir() and p.name in MODELS]
    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "models": [], "generation": [], "detection_own": [], "detection_given": [],
              "given_matrix": {}, "repair": [], "cost_latency": []}

    baseline = evaluate("hand_written")
    if baseline:
        metrics, rows = baseline
        for method in DETERMINISTIC:
            report["detection_given"].append({"model": None, "method": method, **pick(metrics, method)})
        for r in rows:
            if r["method"] in DETERMINISTIC:
                entry = report["given_matrix"].setdefault(r["case_id"], {
                    "error_type": r["error_type"], "expected_detection": r["expected_detection"] == "True",
                    "flags": {}})
                entry["flags"][r["method"]] = r["flagged"] == "True"

    for folder in model_dirs:
        model = MODELS[folder.name]
        summary_path = folder / "summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
        report["models"].append({"name": model.name, "model_id": model.model_id, "open_source": model.open_source})
        for mode, s in summary.items():
            report["cost_latency"].append({"model": model.name, "mode": mode, **s})

        for mode in ("direct", "tool_using", "self_critique_revised", "agent_repair", "agent_repair_verifier"):
            result = evaluate(f"{model.name}/{mode}", candidates=folder / f"candidates_{mode}.json")
            if result:
                report["generation"].append({"model": model.name, "mode": mode, **correct_answers(result[0])})

        own = evaluate(f"{model.name}/self_critique", candidates=folder / "candidates_tool_using.json",
                       predictions=folder / "predictions_self_critique.json")
        if own:
            for method in DETERMINISTIC + (f"{model.name}/self_critique",):
                metrics = pick(own[0], method)
                if metrics:
                    report["detection_own"].append({"model": model.name, "method": method.split("/")[-1], **metrics})

        for mode in ("agent_repair", "agent_repair_verifier"):
            result = evaluate(f"{model.name}/{mode}_verdicts", candidates=folder / f"candidates_{mode}.json",
                              predictions=folder / f"predictions_{mode}.json")
            if result:
                metrics = pick(result[0], f"{model.name}/{mode}")
                report["repair"].append({"model": model.name, "mode": mode,
                                         **correct_answers(result[0]), "final_warning": metrics})

        given = evaluate(f"{model.name}/critique_given", predictions=folder / "predictions_critique_given.json")
        if given:
            metrics, rows = given
            for m in metrics:
                if m["method"].startswith(f"{model.name}/"):
                    report["detection_given"].append({"model": model.name, "method": m["method"].split("/", 1)[1],
                                                      **{k: m[k] for k in METRIC_KEYS}})
            for r in rows:
                if r["method"].startswith(f"{model.name}/") and r["case_id"] in report["given_matrix"]:
                    report["given_matrix"][r["case_id"]]["flags"][r["method"]] = r["flagged"] == "True"

    (OUTPUTS_DIR / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUTS_DIR / 'report.json'} ({len(report['models'])} models)")
    for g in report["generation"]:
        print(f"  {g['model']:18} {g['mode']:24} {g['correct']}/{g['total']} correct")
    for d in report["detection_given"]:
        print(f"  given: {(d['model'] or 'deterministic'):18} {d['method']:26} "
              f"caught {d['tp']}/{d['tp'] + d['fn']}, false positives {d['fp']}/{d['fp'] + d['tn']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
