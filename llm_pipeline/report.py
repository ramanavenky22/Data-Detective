"""Cross-model comparison of every pipeline mode, from the saved outputs (no LLM calls).

For each model it reports:
  * answer accuracy of each SQL source (direct, tool-using, self-critique revision,
    verify-then-repair), graded against the trusted results;
  * detection of the model's own wrong tool-using answers by LLM self-critique and by the
    deterministic verifier (same queries, same labels);
  * repair: how many wrong tool-using answers each revision fixed, and how many correct ones
    it broke;
  * the critic modes on the 55 hand-written candidate queries, next to the full verifier;
  * calls, tokens and wall time per mode (from summary.json).

Writes benchmark/results/comparison/{comparison.md, comparison.json, answer_accuracy.png}.

Usage (from the repository root):
  python llm_pipeline/report.py                       # the three comparison models
  python llm_pipeline/report.py --models a,b          # any saved models
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from config import BENCHMARK_DIR, COMPARISON_MODELS, OUTPUTS_DIR

sys.path.insert(0, str(BENCHMARK_DIR))
from db import candidate_answers_question, check_read_only, connect, load_cases, run_query  # noqa: E402
from verifier import verify  # noqa: E402

OUT_DIR = BENCHMARK_DIR / "results" / "comparison"
SQL_SOURCES = {"direct": "Direct (no tools)", "tool_using": "Tool-using agent",
               "self_critique_revised": "Self-critique revision", "verify_repair": "Verify, then repair"}
CRITIC_MODES = ("critique_given", "critique_given_plain", "critique_given_tools", "critique_given_evidence")
DISPLAY_NAMES = {"nim-step-5": "Step-5", "nim-nemotron-lightning-30b": "Nemotron 30B (open weights)",
                 "nim-laguna-xs": "Laguna XS"}
COLORS = ("#257de0", "#f47230", "#00b894")  # categorical slots 1-3, validated (contrast WARN -> value labels)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _correct(connection, sql: str, case: dict) -> bool:
    if not sql or check_read_only(sql):
        return False
    try:
        return candidate_answers_question(run_query(connection, sql), case)
    except Exception:  # noqa: BLE001 - a query that fails to run is wrong
        return False


def _rate(hits: int, total: int) -> float | None:
    return round(hits / total, 4) if total else None


def model_report(model: str, cases: dict[str, dict], connection) -> dict:
    root = OUTPUTS_DIR / model
    report = {"model": model, "answer_accuracy": {}, "detection": {}, "repair": {}, "critics": {}, "cost": {}}

    graded: dict[str, dict[str, bool]] = {}
    for source in SQL_SOURCES:
        candidates = _load(root / f"candidates_{source}.json") or {}
        graded[source] = {cid: _correct(connection, sql, cases[cid]) for cid, sql in candidates.items() if cid in cases}
        n = len(graded[source])
        report["answer_accuracy"][source] = {"n": n, "correct": sum(graded[source].values()),
                                             "accuracy": _rate(sum(graded[source].values()), n)}

    # Detection of the model's own wrong tool-using answers.
    tool_sql = _load(root / "candidates_tool_using.json") or {}
    self_preds = next(iter((_load(root / "predictions_self_critique.json") or {}).values()), {})
    rows = []
    for cid, sql in tool_sql.items():
        wrong = not graded["tool_using"].get(cid, False)
        rows.append({"case_id": cid, "wrong": wrong,
                     "verifier": verify(connection, sql, cases[cid].get("verification_spec")).flagged,
                     "self_critique": self_preds.get(cid)})
    for method in ("verifier", "self_critique"):
        judged = [r for r in rows if r[method] is not None]
        pos = [r for r in judged if r["wrong"]]
        neg = [r for r in judged if not r["wrong"]]
        report["detection"][method] = {
            "n": len(judged), "wrong_answers": len(pos),
            "detected": sum(r[method] for r in pos), "false_alarms": sum(r[method] for r in neg),
            "detection_rate": _rate(sum(r[method] for r in pos), len(pos)),
            "false_positive_rate": _rate(sum(r[method] for r in neg), len(neg))}

    # Repair relative to the tool-using answer.
    for source in ("self_critique_revised", "verify_repair"):
        before, after = graded["tool_using"], graded[source]
        both = [cid for cid in after if cid in before]
        wrong_before = [cid for cid in both if not before[cid]]
        right_before = [cid for cid in both if before[cid]]
        report["repair"][source] = {
            "n": len(both), "wrong_before": len(wrong_before),
            "fixed": sum(after[cid] for cid in wrong_before),
            "broken": sum(not after[cid] for cid in right_before),
            "repair_rate": _rate(sum(after[cid] for cid in wrong_before), len(wrong_before))}

    # Critics on the hand-written candidate queries, scored like evaluate.py.
    given = _load(root / "predictions_critique_given.json") or {}
    for mode in CRITIC_MODES:
        preds = given.get(f"{model}/{mode}")
        if not preds:
            continue
        judged = [(cases[cid]["expected_detection"], flagged) for cid, flagged in preds.items() if cid in cases]
        pos = [f for label, f in judged if label]
        neg = [f for label, f in judged if not label]
        report["critics"][mode] = {"n": len(judged), "detection_rate": _rate(sum(pos), len(pos)),
                                   "false_positive_rate": _rate(sum(neg), len(neg)),
                                   "tp_fn_fp_tn": [sum(pos), len(pos) - sum(pos), sum(neg), len(neg) - sum(neg)]}

    for mode, totals in (_load(root / "summary.json") or {}).items():
        cases_run = totals["cases"] or 1
        report["cost"][mode] = {"cases": totals["cases"], "failures": totals["failures"],
                                "calls_per_case": round(totals["llm_calls"] / cases_run, 2),
                                "tokens_per_case": round((totals["prompt_tokens"] + totals["completion_tokens"]) / cases_run),
                                "mean_wall_time_s": round((totals["mean_wall_time_ms"] or 0) / 1000, 1),
                                "cost_usd": totals["cost_usd"]}
    return report


def verifier_on_hand_written(cases: dict[str, dict], connection) -> dict:
    pos = [verify(connection, c["buggy_sql"], c.get("verification_spec")).flagged
           for c in cases.values() if c["expected_detection"]]
    neg = [verify(connection, c["buggy_sql"], c.get("verification_spec")).flagged
           for c in cases.values() if not c["expected_detection"]]
    return {"n": len(pos) + len(neg), "detection_rate": _rate(sum(pos), len(pos)),
            "false_positive_rate": _rate(sum(neg), len(neg)),
            "tp_fn_fp_tn": [sum(pos), len(pos) - sum(pos), sum(neg), len(neg) - sum(neg)]}


def pct(value) -> str:
    return "n/a" if value is None else f"{value * 100:.0f}%"


def to_markdown(reports: list[dict], verifier: dict) -> str:
    models = [r["model"] for r in reports]
    lines = ["# Cross-model comparison", "",
             "Generated by `llm_pipeline/report.py` from the saved outputs. Accuracy is graded against the "
             "trusted results; the deterministic verifier never sees them.", "",
             "## Answer accuracy by SQL source", "",
             "| SQL source | " + " | ".join(models) + " |", "|---|" + "---:|" * len(models)]
    for source, label in SQL_SOURCES.items():
        cells = []
        for r in reports:
            a = r["answer_accuracy"][source]
            cells.append(f"{pct(a['accuracy'])} ({a['correct']}/{a['n']})" if a["n"] else "n/a")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    lines += ["", "## Catching the model's own wrong answers (tool-using SQL)", "",
              "Same queries and labels for both methods. A false alarm flags a correct answer.", "",
              "| Model | Wrong answers | Verifier detects | Verifier false alarms | Self-critique detects | Self-critique false alarms |",
              "|---|---:|---:|---:|---:|---:|"]
    for r in reports:
        v, s = r["detection"]["verifier"], r["detection"]["self_critique"]
        lines.append(f"| {r['model']} | {v['wrong_answers']} of {v['n']} | {v['detected']} ({pct(v['detection_rate'])}) | "
                     f"{v['false_alarms']} ({pct(v['false_positive_rate'])}) | "
                     f"{s['detected']} ({pct(s['detection_rate'])}) | {s['false_alarms']} ({pct(s['false_positive_rate'])}) |")

    lines += ["", "## Repair of wrong tool-using answers", "",
              "| Model | Revision | Wrong before | Fixed | Correct answers broken |", "|---|---|---:|---:|---:|"]
    for r in reports:
        for source in ("self_critique_revised", "verify_repair"):
            p = r["repair"][source]
            lines.append(f"| {r['model']} | {SQL_SOURCES[source]} | {p['wrong_before']} | "
                         f"{p['fixed']} ({pct(p['repair_rate'])}) | {p['broken']} |")

    lines += ["", f"## Critics on the {verifier['n']} hand-written candidate queries", "",
              "| Model | Critic | Cases | Detection | False-positive rate | TP/FN/FP/TN |", "|---|---|---:|---:|---:|---|",
              f"| (deterministic) | full verifier | {verifier['n']} | {pct(verifier['detection_rate'])} | "
              f"{pct(verifier['false_positive_rate'])} | {'/'.join(map(str, verifier['tp_fn_fp_tn']))} |"]
    for r in reports:
        for mode, c in r["critics"].items():
            lines.append(f"| {r['model']} | {mode} | {c['n']} | {pct(c['detection_rate'])} | "
                         f"{pct(c['false_positive_rate'])} | {'/'.join(map(str, c['tp_fn_fp_tn']))} |")

    lines += ["", "## Cost and latency per case", "",
              "NIM free-tier calls are reported as $0; wall time includes waiting for the 20 requests/minute limit.", "",
              "| Model | Mode | Cases | Failures | LLM calls | Tokens | Mean wall time (s) |", "|---|---|---:|---:|---:|---:|---:|"]
    for r in reports:
        for mode, c in r["cost"].items():
            lines.append(f"| {r['model']} | {mode} | {c['cases']} | {c['failures']} | {c['calls_per_case']} | "
                         f"{c['tokens_per_case']} | {c['mean_wall_time_s']} |")
    return "\n".join(lines) + "\n"


def write_chart(reports: list[dict], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, grid, surface = "#1f1f1e", "#6b6a64", "#e4e3de", "#fcfcfb"
    sources = list(SQL_SOURCES)
    fig, ax = plt.subplots(figsize=(8.5, 1.3 * len(sources) + 1.4), facecolor=surface)
    ax.set_facecolor(surface)
    band = 0.8
    height = band / len(reports)
    for i, (report, color) in enumerate(zip(reports, COLORS)):
        ys = [len(sources) - 1 - k + band / 2 - height * (i + 0.5) for k in range(len(sources))]
        raw = [report["answer_accuracy"][s]["accuracy"] for s in sources]
        values = [(v or 0) * 100 for v in raw]
        bars = ax.barh(ys, values, height=height - 0.04, color=color,
                       label=DISPLAY_NAMES.get(report["model"], report["model"]))
        cells = [report["answer_accuracy"][s] for s in sources]
        for bar, value, original, cell in zip(bars, values, raw, cells):
            # missing data is not 0%
            label = "n/a" if original is None else f"{value:.0f}% ({cell.get('correct', '?')}/{cell['n']})"
            ax.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2, label,
                    va="center", fontsize=8.5, color=muted if original is None else ink)
    ax.set_yticks(range(len(sources))[::-1], [SQL_SOURCES[s] for s in sources], color=ink, fontsize=10)
    ax.set_xlim(0, 118)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], color=muted, fontsize=9)
    ax.grid(axis="x", color=grid, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    ax.tick_params(length=0)
    n = reports[0]["answer_accuracy"]["tool_using"]["n"]
    ax.set_title(f"Answer accuracy by SQL source and model ({n} questions)", loc="left", color=ink, fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.06), ncol=len(reports), frameon=False, fontsize=9,
              labelcolor=ink)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=surface)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default=",".join(COMPARISON_MODELS))
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    missing = [m for m in models if not (OUTPUTS_DIR / m).exists()]
    if missing:
        raise SystemExit(f"No saved outputs for {missing}; run llm_pipeline/run.py first.")

    cases = {c["case_id"]: c for c in load_cases()}
    connection = connect()
    reports = [model_report(m, cases, connection) for m in models]
    verifier = verifier_on_hand_written(cases, connection)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "comparison.json").write_text(json.dumps({"models": reports, "verifier_hand_written": verifier},
                                                         indent=2), encoding="utf-8")
    markdown = to_markdown(reports, verifier)
    (args.out / "comparison.md").write_text(markdown, encoding="utf-8")
    write_chart(reports, args.out / "answer_accuracy.png")
    print(markdown)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
