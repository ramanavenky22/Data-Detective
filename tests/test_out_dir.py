from pathlib import Path

from evaluate import BENCHMARK_DIR, default_out_dir

RESULTS = BENCHMARK_DIR / "results"


def test_hand_written_run_uses_results_root():
    assert default_out_dir(None, None) == RESULTS


def test_two_models_with_the_same_file_name_get_different_folders():
    a = default_out_dir(Path("llm_pipeline/outputs/gemini-flash/candidates_tool_using.json"), None)
    b = default_out_dir(Path("llm_pipeline/outputs/qwen2.5-coder-7b/candidates_tool_using.json"), None)
    assert a != b
    assert a == RESULTS / "gemini-flash" / "candidates_tool_using"


def test_predictions_alone_do_not_overwrite_the_hand_written_results():
    out = default_out_dir(None, Path("llm_pipeline/outputs/gemini-flash/predictions_critique_given.json"))
    assert out == RESULTS / "gemini-flash" / "predictions_critique_given"
