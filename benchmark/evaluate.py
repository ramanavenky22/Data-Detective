"""Evaluate verification methods on the Data Detective benchmark.

For every case, the candidate query (`buggy_sql`) is executed in DuckDB and judged by
each method. Verdicts are compared with the ground-truth label `expected_detection`.

Methods (an ablation over evidence sources):

* execution_success   - flag only if the query fails to run ("it ran, so it's right").
* static_checks       - verifier checks that use query text + schema metadata only.
* execution_checks    - verifier checks that use executed results / probe queries only.
* full_verifier       - all deterministic checks (static + execution).
* ground_truth_oracle - flag if the candidate result differs from the trusted query's
                        result. Not deployable (it needs correct_sql); an upper bound.

Extra methods (e.g. LLM self-critique verdicts from another pipeline) can be scored
with the same metrics via --predictions FILE, where FILE is JSON:
    {"method_name": {"case_id": true_or_false, ...}, ...}

To judge externally generated SQL (e.g. from the LLM pipeline) instead of the
hand-written buggy_sql, pass --candidates FILE, where FILE is JSON:
    {"case_id": "SELECT ...", ...}
Only the listed cases are evaluated. Each candidate's label is derived by executing it
and comparing its result with expected_correct_result (column names ignored, and
restricted to the case's answer_columns when it lists them): a
mismatch means the verifier should flag it. The ground truth is used only for this
grading step; the verifier itself never sees it.

Usage (from the repository root):
    python benchmark/evaluate.py [--candidates llm_sql.json] [--predictions preds.json] [--out DIR]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from db import (BENCHMARK_DIR, candidate_answers_question, check_read_only, connect, load_cases,
                results_equal, run_query)
from verifier import EXECUTION, STATIC, verify

METHODS = {
    "execution_success": (),
    "static_checks": (STATIC,),
    "execution_checks": (EXECUTION,),
    "full_verifier": (STATIC, EXECUTION),
}


def check_ground_truth(connection, cases) -> list[str]:
    """Confirm stored expected results still match execution (benchmark integrity)."""
    problems = []
    for case in cases:
        for sql_key, result_key in (("correct_sql", "expected_correct_result"),
                                    ("buggy_sql", "expected_buggy_result")):
            actual = run_query(connection, case[sql_key])
            if not results_equal(actual, case[result_key]):
                problems.append(f"{case['case_id']}: {sql_key} gives {actual}, expected {case[result_key]}")
        same = results_equal(case["expected_correct_result"], case["expected_buggy_result"])
        if same == case["expected_detection"]:
            problems.append(f"{case['case_id']}: expected_detection={case['expected_detection']} "
                            "is inconsistent with the stored results")
    return problems


def load_candidates(path: Path, cases: list[dict]) -> dict[str, str]:
    """Read {"case_id": "SQL", ...}; unknown case_ids are reported and skipped."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    known = {case["case_id"] for case in cases}
    unknown = sorted(set(raw) - known)
    if unknown:
        print(f"Ignoring candidates for unknown case_ids: {unknown}", file=sys.stderr)
    return {case_id: sql for case_id, sql in raw.items() if case_id in known}


def default_out_dir(candidates: Path | None, predictions: Path | None) -> Path:
    """results/ for the hand-written run alone; otherwise one folder per input file.

    The input's parent folder is part of the name because every model's export uses the same
    file names (llm_pipeline/outputs/<model>/candidates_tool_using.json), so the file name
    alone would let one model's results overwrite another's. --predictions alone gets its
    own folder too, so it never overwrites the committed hand-written results.
    """
    root = BENCHMARK_DIR / "results"
    source = candidates or predictions
    if source is None:
        return root
    source = source.resolve()
    return root / source.parent.name / source.stem


def score(rows: list[dict], method: str) -> dict:
    tp = sum(r["expected_detection"] and r["flagged"] for r in rows)
    fn = sum(r["expected_detection"] and not r["flagged"] for r in rows)
    fp = sum(not r["expected_detection"] and r["flagged"] for r in rows)
    tn = sum(not r["expected_detection"] and not r["flagged"] for r in rows)
    accepted = [r for r in rows if not r["flagged"]]
    by_type: dict[str, list[bool]] = {}
    for r in rows:
        if r["expected_detection"]:
            by_type.setdefault(r["error_type"], []).append(r["flagged"])
    latencies = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]

    def ratio(a, b):
        return round(a / b, 4) if b else None

    by_split = {}
    for split in sorted({r["split"] for r in rows}):
        part = [r for r in rows if r["split"] == split]
        pos = [r for r in part if r["expected_detection"]]
        neg = [r for r in part if not r["expected_detection"]]
        by_split[split] = {"n_cases": len(part),
                           "detection_rate": ratio(sum(r["flagged"] for r in pos), len(pos)),
                           "false_positive_rate": ratio(sum(r["flagged"] for r in neg), len(neg)),
                           "tp_fn_fp_tn": [sum(r["flagged"] for r in pos), sum(not r["flagged"] for r in pos),
                                           sum(r["flagged"] for r in neg), sum(not r["flagged"] for r in neg)]}

    return {
        "method": method,
        "n_cases": len(rows),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "detection_rate": ratio(tp, tp + fn),
        "false_positive_rate": ratio(fp, fp + tn),
        "precision": ratio(tp, tp + fp),
        "accuracy": ratio(tp + tn, len(rows)),
        # Without repair, a flagged answer is withheld; this is the accuracy of the
        # answers the method lets through.
        "accepted_answer_accuracy": ratio(sum(r["candidate_correct"] for r in accepted), len(accepted)),
        "detection_by_error_type": {k: ratio(sum(v), len(v)) for k, v in sorted(by_type.items())},
        "by_split": by_split,
        "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
    }


def write_chart(metrics: list[dict], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, orange = "#2a78d6", "#eb6834"  # categorical slots 1-2 (validated default palette)
    ink, muted, grid, surface = "#1f1f1e", "#6b6a64", "#e4e3de", "#fcfcfb"
    names = [m["method"] for m in metrics]
    det = [(m["detection_rate"] or 0) * 100 for m in metrics]
    fpr = [(m["false_positive_rate"] or 0) * 100 for m in metrics]

    fig, ax = plt.subplots(figsize=(8, 0.75 * len(names) + 1.6), facecolor=surface)
    ax.set_facecolor(surface)
    height = 0.36
    ys = list(range(len(names)))[::-1]
    for offset, values, color, label in ((-height / 2, det, blue, "Error-detection rate"),
                                         (height / 2, fpr, orange, "False-positive rate")):
        bars = ax.barh([y - offset for y in ys], values, height=height - 0.04, color=color, label=label)
        for bar, value in zip(bars, values):
            ax.text(bar.get_width() + 1.2, bar.get_y() + bar.get_height() / 2, f"{value:.0f}%",
                    va="center", fontsize=9, color=ink)
    ax.set_yticks(ys, names, color=ink, fontsize=10)
    ax.set_xlim(0, 110)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], color=muted, fontsize=9)
    ax.grid(axis="x", color=grid, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    ax.tick_params(length=0)
    n_pos = metrics[0]["tp"] + metrics[0]["fn"]
    n_neg = metrics[0]["fp"] + metrics[0]["tn"]
    ax.set_title(f"Detection vs. false positives by method ({n_pos} buggy, {n_neg} correct cases)",
                 loc="left", color=ink, fontsize=11)
    ax.legend(loc="lower right", frameon=False, fontsize=9, labelcolor=ink)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=surface)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--predictions", type=Path, help="JSON verdicts from external methods")
    parser.add_argument("--candidates", type=Path,
                        help='JSON {"case_id": "SQL"} of external (e.g. LLM-generated) queries to judge '
                             "instead of the hand-written buggy_sql")
    parser.add_argument("--out", type=Path,
                        help="output folder (default: results/ for the hand-written benchmark alone, "
                             "otherwise results/<input folder>/<input file name>/)")
    parser.add_argument("--no-chart", action="store_true")
    args = parser.parse_args()
    if args.out is None:
        args.out = default_out_dir(args.candidates, args.predictions)

    cases = load_cases()
    connection = connect()
    problems = check_ground_truth(connection, cases)
    if problems:
        print("Benchmark ground truth is inconsistent; fix before evaluating:")
        print("\n".join("  " + p for p in problems))
        return 1
    print(f"Ground truth OK for {len(cases)} cases.")

    external = json.loads(args.predictions.read_text(encoding="utf-8")) if args.predictions else {}
    candidates = load_candidates(args.candidates, cases) if args.candidates else None
    if candidates is not None:
        print(f"Judging {len(candidates)} external candidate queries from {args.candidates}.")

    per_case: list[dict] = []
    verdict_log: dict[str, dict] = {}
    for case in cases:
        if candidates is None:
            # Hand-written benchmark: the candidate is the planted query and the label is stored.
            candidate, source = case["buggy_sql"], "benchmark"
            try:
                candidate_correct = results_equal(run_query(connection, candidate),
                                                  case["expected_correct_result"])
            except Exception:  # noqa: BLE001 - a failing candidate is simply not correct
                candidate_correct = False
            label, error_type = case["expected_detection"], case["error_type"]
        elif case["case_id"] in candidates:
            # External (e.g. LLM-generated) SQL: nobody labelled it, so the label comes from
            # executing it and comparing with the trusted result. Column names are ignored,
            # since a generated query may name its output columns differently.
            candidate, source = candidates[case["case_id"]], args.candidates.name
            if check_read_only(candidate):
                # Not executed: a generated DELETE/CREATE would change the data for later cases.
                candidate_correct = False
            else:
                try:
                    candidate_correct = candidate_answers_question(run_query(connection, candidate), case)
                except Exception:  # noqa: BLE001
                    candidate_correct = False
            label = not candidate_correct
            error_type = "candidate_wrong" if label else "candidate_correct"
        else:
            continue

        base = {"case_id": case["case_id"], "split": case.get("split", "v1"),
                "candidate_source": source, "error_type": error_type,
                "expected_detection": label, "candidate_correct": candidate_correct}
        verdict_log[case["case_id"]] = {"question": case["question"], "candidate_source": source,
                                        "candidate_sql": candidate, "methods": {}}

        for method, kinds in METHODS.items():
            start = time.perf_counter()
            verdict = verify(connection, candidate, case.get("verification_spec"), kinds=kinds)
            elapsed = (time.perf_counter() - start) * 1000
            failed = [c for c in verdict.checks if c.failed]
            per_case.append({**base, "method": method, "flagged": verdict.flagged,
                             "correct_verdict": verdict.flagged == label,
                             "failed_checks": ";".join(c.name for c in failed),
                             "evidence": " | ".join(c.evidence for c in failed),
                             "latency_ms": round(elapsed, 2)})
            verdict_log[case["case_id"]]["methods"][method] = verdict.to_dict()

        start = time.perf_counter()
        trusted = run_query(connection, case["correct_sql"])
        flagged = not candidate_correct
        elapsed = (time.perf_counter() - start) * 1000
        per_case.append({**base, "method": "ground_truth_oracle", "flagged": flagged,
                         "correct_verdict": flagged == label,
                         "failed_checks": "result_mismatch" if flagged else "",
                         "evidence": f"trusted result {trusted}" if flagged else "",
                         "latency_ms": round(elapsed, 2)})

        for method, verdicts in external.items():
            if case["case_id"] in verdicts:
                flagged = bool(verdicts[case["case_id"]])
                per_case.append({**base, "method": method, "flagged": flagged,
                                 "correct_verdict": flagged == label,
                                 "failed_checks": "", "evidence": "", "latency_ms": None})

    if not per_case:
        print("No cases to evaluate (no candidate case_ids matched the benchmark).")
        return 1

    method_order = list(METHODS) + ["ground_truth_oracle"] + list(external)
    metrics = [score([r for r in per_case if r["method"] == m], m) for m in method_order]

    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "per_case_results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(per_case[0]))
        writer.writeheader()
        writer.writerows(per_case)
    (args.out / "verdicts.json").write_text(json.dumps(verdict_log, indent=2, default=str), encoding="utf-8")
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    def pct(v):
        return "n/a" if v is None else f"{v * 100:.0f}%"

    error_types = sorted({k for m in metrics for k in m["detection_by_error_type"]})
    lines = ["| Method | Cases | Detection rate | False-positive rate | Precision | Accuracy | Accepted-answer accuracy | TP/FN/FP/TN |",
             "|---|---:|---:|---:|---:|---:|---:|---|"]
    for m in metrics:
        lines.append(f"| {m['method']} | {m['n_cases']} | {pct(m['detection_rate'])} | {pct(m['false_positive_rate'])} | "
                     f"{pct(m['precision'])} | {pct(m['accuracy'])} | {pct(m['accepted_answer_accuracy'])} | "
                     f"{m['tp']}/{m['fn']}/{m['fp']}/{m['tn']} |")
    lines += ["", "Detection rate by error type:", "",
              "| Method | " + " | ".join(error_types) + " |",
              "|---|" + "---:|" * len(error_types)]
    for m in metrics:
        lines.append(f"| {m['method']} | " + " | ".join(pct(m["detection_by_error_type"].get(t)) for t in error_types) + " |")
    splits = sorted({k for m in metrics for k in m["by_split"]})
    if len(splits) > 1:
        lines += ["", "By split (v1 = original cases the verifier was developed on; v2 = cases added later, with checks written after seeing them; v3 = held-out cases written by a teammate without seeing the newer checks):", "",
                  "| Method | " + " | ".join(f"{s} detection | {s} FPR | {s} TP/FN/FP/TN" for s in splits) + " |",
                  "|---|" + "---:|---:|---|" * len(splits)]
        for m in metrics:
            cells = []
            for split in splits:
                part = m["by_split"].get(split)
                cells += ([pct(part["detection_rate"]), pct(part["false_positive_rate"]),
                           "/".join(map(str, part["tp_fn_fp_tn"]))] if part else ["n/a"] * 3)
            lines.append(f"| {m['method']} | " + " | ".join(cells) + " |")
    table = "\n".join(lines)
    (args.out / "metrics.md").write_text(table + "\n", encoding="utf-8")
    print(table)

    if not args.no_chart:
        try:
            write_chart(metrics, args.out / "detection_vs_fpr.png")
        except ImportError:
            print("matplotlib not installed; skipping chart (pip install matplotlib).", file=sys.stderr)
    print(f"\nWrote results to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
