# Data Detective Benchmark

This directory contains the Data Detective benchmark, a deterministic verifier, and an evaluation script. The benchmark uses a small synthetic order-management dataset, so every ground-truth result can be checked by hand. The verifier judges a SQL query without knowing the right answer. The evaluation script scores the verifier's verdicts against the ground truth.

## Dataset

The dataset has five related tables:

- `customers`: customer identity, segment, and region.
- `products`: product identity and category.
- `orders`: customer orders, status, and sales channel.
- `order_discounts`: order-level discounts, with multiple discount rows allowed per order.
- `order_items`: products, quantities, and prices within each order.

The data intentionally includes multiple orders for the same customer, an order with two discount rows, and one cancelled order. These make it possible to build wrong-join, duplicate-aggregation, filter, and denominator errors without a large dataset.

## Benchmark Cases

There are 50 cases: 30 positives (`case_001`–`case_005`, `case_009`–`case_015`, and `case_016`–`case_033`) and 20 negative controls (`case_006`–`case_008`, `case_034`–`case_043`, and `case_101`–`case_107`). Each negative control is a harmless rewrite of a positive question and should not be flagged. Expected results are checked against DuckDB by the validator. The case format is described in [cases/CASE_FORMAT.md](cases/CASE_FORMAT.md).

| Case | Error type | Bug |
|---|---|---|
| 001 | wrong_join | `order_items` joined on `customer_id` instead of `order_id` |
| 002 | incorrect_status_filter | `status = 'completed'` filter missing from total revenue |
| 003 | incorrect_sales_channel_filter | `sales_channel = 'online'` filter missing |
| 004 | wrong_denominator | Segment percentage divides by all orders, not completed orders |
| 005 | duplicate_aggregation | Joining the 1-to-many `order_discounts` table inflates gross revenue |
| 009 | duplicate_aggregation | The same discount fan-out, grouped by sales channel |
| 010 | incorrect_filter | `status = 'completed'` filter missing from revenue by region |
| 011 | incorrect_filter | `'Completed'` vs stored `'completed'` returns no rows |
| 012 | wrong_denominator | Online share divides by all orders, not completed orders |
| 013 | grouping_mistake | `region` missing from GROUP BY |
| 014 | incorrect_filter | Date range uses `< '2026-01-20'` for an inclusive end date |
| 015 | wrong_denominator | `AVG` over line items instead of per order |
| 016 | incorrect_filter | Hardware category filter omitted |
| 017 | incorrect_filter | Inclusive January 5 start date excluded |
| 018 | incorrect_filter | East-region restriction omitted |
| 019 | incorrect_sales_channel_filter | Retail substituted for partner in a channel list |
| 020 | aggregation_grain | Order count used instead of distinct customer count |
| 021 | wrong_denominator | Average computed per order instead of per customer |
| 022 | grouping_mistake | Product name used instead of product category |
| 023 | aggregation_grain | Item rows counted as orders by channel |
| 024 | wrong_denominator | Global completed-order count used instead of each channel's order count |
| 025 | wrong_denominator | Global completed revenue used instead of category revenue |
| 026 | wrong_denominator | Discount rows averaged instead of order-level discount totals |
| 027 | duplicate_aggregation | Item join duplicates order-level discount rows |
| 028 | incorrect_filter | Discounted orders selected instead of orders without discounts |
| 029 | duplicate_aggregation | Item-level join repeats order discounts in net revenue |
| 030 | incorrect_aggregation | Maximum discount used instead of total discounts per order |
| 031 | wrong_denominator | Global revenue used instead of channel revenue for discount rates |
| 032 | incorrect_aggregation | Item rows counted instead of summing units |
| 033 | aggregation_grain | Discount rows counted instead of discounted orders |
| 006–008, 034–043, 101–107 | negative_control | Equivalent CTE, date-bound, disjunctive, distinct-count, pre-aggregation, and `UNION ALL` formulations |

For example, `case_001_wrong_join` asks for completed revenue by customer segment. The correct result is Premium 150.0 and Standard 100.0. Its buggy query joins `order_items` on `customer_id`, which attaches the items of every order a customer placed to each of their orders and inflates Premium to 250.0. The verifier gets both a known semantic defect and concrete numerical evidence.

Case files contain ground truth for local validation. Do not include `correct_sql`, `expected_correct_result`, or `expected_buggy_result` in prompts to an LLM during generation or critique experiments. The validator and evaluator run locally and make no LLM calls.

## How the Pieces Fit Together

| File | Input | Uses ground truth? | Purpose |
|---|---|---|---|
| `validate_benchmark.py` | `correct_sql` and `buggy_sql` from each case | Yes: compares both with the stored expected results | Checks the benchmark itself is right |
| `verifier.py` | One candidate SQL query plus the question's `verification_spec` | No: never sees `correct_sql` or expected results | Judges a query the way it would in real use, where no answer key exists |
| `evaluate.py` | Every case, plus optional external SQL or verdicts | Only to grade: compares each verdict with the known label | Produces metrics, per-case results, and the chart |
| `db.py` | — | — | Shared helpers: loads DuckDB in memory, runs queries, compares results ignoring row order and float noise, reads PKs/FKs from `schema.sql` |

The candidate SQL can come from two places:

- **Hand-written bugs (default).** The candidate is each case's `buggy_sql`, and the label is its `expected_detection`. This tests whether the verifier catches errors planted on purpose.
- **External SQL, e.g. from the LLM pipeline (`--candidates`).** Nobody hand-labels these queries. The label comes from running the query and comparing its result with `expected_correct_result`, ignoring column names. A mismatch means the verifier should flag it.

## Deterministic Verifier

`verifier.py` runs a candidate query in DuckDB, applies the checks below, and returns a verdict. Each check returns pass, fail or skip with an evidence string, for example "10 joined rows for 7 distinct order_items rows (x1.43)". A query is flagged if any check fails. The only question-specific input is the case's `verification_spec`, which is written from the question text alone (see [CASE_FORMAT.md](cases/CASE_FORMAT.md)).

| Check | Evidence | What it catches |
|---|---|---|
| `executes` | execution | The query fails to run |
| `join_keys` | static (query + schema) | A join predicate that is not a declared FK→PK relationship |
| `required_filters` | static | A filter stated in the question (e.g. completed orders) that no row-defining `WHERE` enforces. The outer query, CTEs and `FROM` subqueries count. `EXISTS`, `IN` and `CASE` do not |
| `grouping` | static | GROUP BY columns that differ from the level the question asks for. If the outer query only passes rows through, the CTE's GROUP BY is used |
| `join_fanout` | execution (probe query) | Joins that duplicate rows of a table under `SUM`/`AVG` (joined rows > distinct PKs) |
| `filter_literal_domain` | execution | A string filter literal that matches 0 rows in its column |
| `result_sanity` | execution | Empty result, NULLs, or rates outside [0, 1] |

## Running It

Install the dependencies (`duckdb`, `sqlglot`, `matplotlib`) and run from the repository root:

```bash
python -m pip install -r benchmark/requirements.txt
python benchmark/validate_benchmark.py
python benchmark/evaluate.py
```

The validator finds every `cases/*.json` file and loads the schema and CSVs into an in-memory DuckDB database. It checks that both queries match their expected results, and that `expected_detection` agrees with whether the two results differ. No persistent database file is needed.

The evaluator re-checks the ground truth first, then scores five methods on every case. Together they form an ablation over the evidence each method uses:

- `execution_success`: flags a query only if it fails to run.
- `static_checks`: query text and schema only.
- `execution_checks`: executed results and probe queries only.
- `full_verifier`: all checks.
- `ground_truth_oracle`: flags any result that differs from the trusted query. This is an upper bound, not something deployable.

It writes to `results/`:

- `per_case_results.csv`: one row per case and method, with failed checks and evidence.
- `verdicts.json`: every check result.
- `metrics.json` and `metrics.md`: the metrics below.
- `detection_vs_fpr.png`: the chart.

Metrics: detection rate, false-positive rate, precision, accuracy, accepted-answer accuracy (how often the answers a method lets through are correct), detection by error type, and mean latency.

### Judging LLM-generated SQL

Pass the generated queries as JSON keyed by case ID:

```json
{"case_001_wrong_join": "SELECT c.segment, SUM(...) AS total_revenue FROM ...", "case_012_wrong_denominator_share": "SELECT ..."}
```

```bash
python benchmark/evaluate.py --candidates llm_sql.json
```

Only the listed cases are evaluated, and results go to `results/<file name>/` so they don't overwrite the hand-written results. Several cases share a question (e.g. `case_001`, `case_006` and `case_101`), so a generated query only needs to be listed under one of them. Each case's `verification_spec` is applied. A query that fails to run counts as wrong.

Caveats:

- Column names are ignored when grading, but extra or missing output columns still count as a wrong answer.
- In this mode `ground_truth_oracle` matches the label by construction.

### Scoring other methods

To score verdicts produced elsewhere with the same metrics, such as LLM self-critique, pass `--predictions preds.json` in the form `{"method": {"case_id": true/false}}`. It can be combined with `--candidates`.

## Earlier 22-Case Baseline Results

The table below records the earlier 22-case run, before cases 016–043 were added. It is retained as a historical baseline; rerun the evaluator for results over all 50 cases.

Hand-written bugs, 22 cases:

| Method | Detection rate | False-positive rate | Accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---|
| execution_success | 0% | 0% | 45% | 0/12/0/10 |
| static_checks | 58% | 0% | 77% | 7/5/0/10 |
| execution_checks | 33% | 0% | 64% | 4/8/0/10 |
| full_verifier | 75% | 0% | 86% | 9/3/0/10 |
| ground_truth_oracle (upper bound) | 100% | 0% | 100% | 12/0/0/10 |

![Detection vs false positives](results/detection_vs_fpr.png)

What the results show:

- **Running successfully proves nothing.** All 12 buggy queries in that baseline execute. A "did it run?" check catches none of them.
- **Static and execution evidence complement each other.** `join_fanout` is the only check that catches the duplicate-aggregation cases (005, 009). The static checks are the only ones that catch the grouping mistake and the missing filters. Combining them gives the best detection rate.
- **Three misses, kept on purpose:**
  - Case 014 (a date range that is one day short) passes every check. The verifier has no rule for range boundaries.
  - Case 015 (`AVG` over line items instead of orders) also passes. The verifier does not know which grain the question's denominator refers to.
  - Case 004 (denominator subquery `(SELECT COUNT(*) FROM orders)` without the status filter) passes. The outer `WHERE` is correct, and scalar subqueries in `SELECT` are not inspected.

  Wrong denominators are the weakest category (1 of 3 caught). These misses are kept as failure examples rather than patched one by one, because a check written after seeing a case makes the metric meaningless.
- **False-positive fixes during development.** The first version of `required_filters` only read the outer `WHERE` clause, so it flagged correct CTE and derived-table rewrites (104, 107). `grouping` had the same problem with a CTE that does the grouping (008). Both checks now look into CTEs and `FROM` subqueries. These fixes were made after seeing results on these same cases.

Limitations: the benchmark is small, synthetic, and written by the same people who wrote the verifier. These numbers show the method works, not how it generalizes. The candidate queries are hand-written bugs, not LLM output.

## Next Steps

1. Run the LLM pipeline (direct, tool-using, self-critique) on these questions. Judge its SQL with `--candidates` and score self-critique verdicts with `--predictions`.
2. Add general checks for the three known misses: date-range boundaries, aggregation grain, and filters inside scalar subqueries. Test them on fresh held-out cases the checks were not designed against, and report those separately from the current cases.
3. Add missing-value cases, which need NULLs added to the data.
4. Grow beyond 50 with fresh, held-out cases, ideally written by someone who has not seen the verifier.
