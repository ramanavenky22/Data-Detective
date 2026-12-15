"""Evaluation results for the dashboard, read from the committed result files (nothing is recomputed).

  benchmark/results/comparison/comparison.json   per-model accuracy, own-answer detection, repair, critics, cost
  benchmark/results/metrics.json                 the verifier by split, as it is now (after fixes)
  benchmark/results/baseline_v3_first_run.json   the verifier on v3 before any fix made after seeing v3
  benchmark/results/<model>/predictions_critique_given/metrics.json   critics by split
"""

from __future__ import annotations

import json
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parents[2] / "benchmark" / "results"
SOURCES = {
    "comparison": "benchmark/results/comparison/comparison.json",
    "verifier": "benchmark/results/metrics.json",
    "frozen": "benchmark/results/baseline_v3_first_run.json",
    "critics_by_split": "benchmark/results/<model>/predictions_critique_given/metrics.json",
}


def _load(relative: str):
    return json.loads((RESULTS_DIR.parent.parent / relative).read_text(encoding="utf-8"))


def _counts(entry: dict) -> dict:
    tp, fn, fp, tn = entry["tp_fn_fp_tn"]
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn}


def load(models: dict) -> dict:
    comparison = _load(SOURCES["comparison"])
    verifier = next(m for m in _load(SOURCES["verifier"]) if m["method"] == "full_verifier")
    frozen = _load(SOURCES["frozen"])

    critics_by_split = []
    for entry in comparison["models"]:
        name = entry["model"]
        path = RESULTS_DIR / name / "predictions_critique_given" / "metrics.json"
        for m in json.loads(path.read_text(encoding="utf-8")):
            if m["method"].startswith(f"{name}/"):
                critics_by_split.append({"model": name, "variant": m["method"].split("/", 1)[1],
                                         "splits": {split: _counts(v) for split, v in m["by_split"].items()}})

    return {
        "sources": SOURCES,
        "frozen_commit": frozen.get("commit"),
        "models": [{"name": e["model"], "open_source": models[e["model"]].open_source if e["model"] in models else None}
                   for e in comparison["models"]],
        "verifier": {
            "frozen_v3": _counts(frozen["v3"]["full_verifier"]),
            "by_split": {split: _counts(v) for split, v in verifier["by_split"].items()},
            "all": {k: verifier[k] for k in ("tp", "fn", "fp", "tn")},
        },
        "critics_by_split": critics_by_split,
        "per_model": comparison["models"],
    }
