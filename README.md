# Data Detective

## Team Members

- Bhaskara Venkata Ramana Garbham
- Gaurav Dharmadhikari
- Rohan Ohlan

## Abstract

Data Detective is an evaluation-first LLM agent for investigating structured datasets using executable SQL and database tools. The project studies whether deterministic, execution-grounded verification can detect semantic data-analysis errors that an LLM’s own self-critique may miss. Using DuckDB and 83 controlled benchmark cases, the system evaluates errors such as incorrect joins, duplicate aggregation, wrong denominators, incorrect filters, grouping mistakes, and missing-value handling. The project compares three LLMs across direct analysis, tool-using analysis, and self-critique, and evaluates deterministic verification and verifier-guided repair against objective ground truth and accuracy-based metrics.

The project does not train or fine-tune models; it uses pretrained LLMs.

## Selected Track

Option 2 — LLMs + AI Agent System

## Repository Layout

| Path | What it holds |
|---|---|
| `benchmark/` | The DuckDB dataset, 83 test cases in three splits, the deterministic verifier, the evaluator and all results. Start with [benchmark/README.md](benchmark/README.md). |
| `llm_pipeline/` | The LLM side: direct generation, the tool-using agent (planner, executor with `get_schema` / `inspect_table` / `run_sql`, critic), self-critique, verify-then-repair, few-shot prompts, model registry, the cross-model report and the evidence-quality scorer (`evidence_quality.py`). |
| `webapp/` | The FastAPI backend and React/Vite frontend for the interactive Data Detective application. |
| `tests/` | Regression tests for the verifier, evaluator, grader and pipeline. |

## Running It

Install the Python dependencies, then validate the benchmark, score the deterministic verifier, and run the regression tests:

```bash
python -m pip install -r benchmark/requirements.txt -r llm_pipeline/requirements.txt
python benchmark/validate_benchmark.py   # check every case against DuckDB
python benchmark/evaluate.py             # score the verifier on the hand-written cases
python -m pytest tests
```

LLM inference requires `NVIDIA_API_KEY` in `.env` (see `.env.example`); requests are paced to 20 per minute. Saved outputs are in `llm_pipeline/outputs/`, so reports can be rebuilt without calling any model. Run LLM inference with:

```bash
python llm_pipeline/run.py --model nim-step-5,nim-nemotron-lightning-30b,nim-laguna-xs --workers 3 \
  --modes direct,tool_using,self_critique,verify_repair,critique_given,critique_given_evidence,critique_given_plain,critique_given_tools
```

Generate the cross-model report from the saved outputs with:

```bash
python llm_pipeline/report.py
```

## Running the Web Application

From the repository root, install the Python dependencies and configure the NVIDIA key in `.env` for LLM requests:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r webapp/requirements.txt -r llm_pipeline/requirements.txt
cp .env.example .env
```

Set `NVIDIA_API_KEY` in `.env`, then install and build the frontend and start the backend:

```bash
cd webapp/frontend
npm ci
npm run build
cd ../..
.venv/bin/uvicorn webapp.api.server:app --reload --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## Mapping Code to Paper Results

| Code or output | What it produces |
|---|---|
| `benchmark/validate_benchmark.py` | Validates the 83 benchmark cases against DuckDB. |
| `benchmark/evaluate.py` | Produces deterministic verifier metrics and ablations. |
| `llm_pipeline/run.py` | Runs direct, tool-using, self-critique, verify-then-repair, and critic modes. |
| `llm_pipeline/report.py` | Generates model accuracy, repair, cost, and latency results. |
| `benchmark/results/metrics.md` | Deterministic verifier results. |
| `benchmark/results/comparison/comparison.md` | Cross-model results. |
| `benchmark/results/evidence_quality/` | Evidence-quality results. |
| `webapp/` | Interactive application and session-level logs. |

## Results

Results, ablations, the held-out split and every caveat are in [benchmark/README.md](benchmark/README.md); the cross-model tables are in [benchmark/results/comparison/comparison.md](benchmark/results/comparison/comparison.md).
