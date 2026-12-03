# Data Detective Benchmark

This directory contains the Data Detective benchmark, a deterministic verifier, and an evaluation script. The benchmark uses a small synthetic order-management dataset, so every ground-truth result can be checked by hand. The verifier judges a SQL query without knowing the right answer. The evaluation script scores the verifier's verdicts against the ground truth.

## Dataset

The dataset has seven related tables:

- `customers`: customer identity, segment, and region.
- `products`: product identity and category.
- `orders`: customer orders, status, and sales channel.
- `order_discounts`: order-level discounts, with multiple discount rows allowed per order.
- `order_items`: products, quantities, and prices within each order.
- `shipments`: one or more shipments per order, with carrier, ship and delivery dates (NULL while in transit) and cost in cents.
- `customer_profiles`: signup channel, age and newsletter flag; unrecorded values are NULL.

The data intentionally includes multiple orders for the same customer, an order with two discount rows, and one cancelled order. These make it possible to build wrong-join, duplicate-aggregation, filter, and denominator errors without a large dataset. The two later tables add a split shipment, in-transit NULLs, a cents column and unrecorded profile values, for missing-value, unit, temporal-leakage and averaging-grain errors. They were added without changing any existing row, so the original answers are unchanged. A comment at the top of `schema.sql` defines revenue, share, units and NULL meanings; it is shown to the LLM with the schema.

## Benchmark Cases

There are 83 cases in three splits. **v1** (22 cases): 12 positives (`case_001`–`case_015`), each with one controlled error, and 10 negative controls (`case_006`–`case_008`, `case_101`–`case_107`). **v2** (33 cases, `"split": "v2"`): 20 positives (`case_016`–`case_035`) and 13 negative controls (`case_108`–`case_120`), written by `make_v2_cases.py`, which refuses to write a case whose hand-worked answer disagrees with DuckDB. v2 adds missing values, unit mismatch, temporal leakage, date boundaries and averaging grain, plus new instances of the v1 categories. **v3** (28 cases, `"split": "v3"`): 18 positives (`case_036`–`case_053`) and 10 negative controls (`case_121`–`case_130`), written by a teammate who had not seen the checks added for v2. They are the held-out split: no check was written for them (see [Held-out results](#held-out-results-v3)). They were authored as `case_016`–`case_043` and renumbered on merge to avoid clashing with v2; `variant_of` links were updated to match. Each negative control is a harmless rewrite of one of the positive questions and should not be flagged. Expected results were worked out by hand from the CSVs, and the validator checks them against DuckDB. The case format is described in [cases/CASE_FORMAT.md](cases/CASE_FORMAT.md).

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
| 006–008, 101–107 | negative_control | CTE filters, window-function denominator, `USING` joins, `EXISTS`, `AVG(CASE …)`, `GROUP BY 1, 2`, `IN (…)`, derived-table average |
| 036 (v3) | incorrect_filter | Hardware category filter omitted |
| 037 (v3) | incorrect_filter | Inclusive January 5 start date excluded |
| 038 (v3) | incorrect_filter | East-region restriction omitted |
| 039 (v3) | incorrect_sales_channel_filter | Retail substituted for partner in a channel list |
| 040 (v3) | aggregation_grain | Order count used instead of distinct customer count |
| 041 (v3) | wrong_denominator | Average computed per order instead of per customer |
| 042 (v3) | grouping_mistake | Product name used instead of product category |
| 043 (v3) | aggregation_grain | Item rows counted as orders by channel |
| 044 (v3) | wrong_denominator | Global completed-order count used instead of each channel's order count |
| 045 (v3) | wrong_denominator | Global completed revenue used instead of category revenue |
| 046 (v3) | wrong_denominator | Discount rows averaged instead of order-level discount totals |
| 047 (v3) | duplicate_aggregation | Item join duplicates order-level discount rows |
| 048 (v3) | incorrect_filter | Discounted orders selected instead of orders without discounts |
| 049 (v3) | duplicate_aggregation | Item-level join repeats order discounts in net revenue |
| 050 (v3) | incorrect_aggregation | Maximum discount used instead of total discounts per order |
| 051 (v3) | wrong_denominator | Global revenue used instead of channel revenue for discount rates |
| 052 (v3) | incorrect_aggregation | Item rows counted instead of summing units |
| 053 (v3) | aggregation_grain | Discount rows counted instead of discounted orders |
| 121–130 (v3) | negative_control | Equivalent CTE, date-bound, disjunctive, distinct-count, pre-aggregation and `UNION ALL` formulations |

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
- **External SQL, e.g. from the LLM pipeline (`--candidates`).** Nobody hand-labels these queries. The label comes from running the query and comparing its result with `expected_correct_result`, ignoring column names, allowing extra columns (e.g. a count shown next to the revenue asked for), and comparing numbers at the precision of the less precise value, never coarser than 2 decimals. For cases that list `answer_columns`, a result without helper columns such as a count is also accepted. A mismatch means the verifier should flag it. Non-SELECT candidates (e.g. a generated `DELETE`) are never executed and count as wrong.

## Deterministic Verifier

`verifier.py` runs a candidate query in DuckDB, applies the checks below, and returns a verdict. Each check returns pass, fail or skip with an evidence string, for example "10 joined rows for 7 distinct order_items rows (x1.43)". A query is flagged if any check fails. A candidate that is not a single read-only `SELECT` is flagged by a `read_only` check and never executed. The join, fan-out and filter checks run in every row-defining scope: the outer query, each CTE, each `FROM`/`JOIN` subquery and each `UNION` branch. The only question-specific input is the case's `verification_spec`, which is written from the question text alone (see [CASE_FORMAT.md](cases/CASE_FORMAT.md)).

| Check | Evidence | What it catches |
|---|---|---|
| `executes` | execution | The query fails to run |
| `join_keys` | static (query + schema) | A join predicate that is not a declared FK→PK relationship. A CTE or subquery column is traced back (through renames) to its base column; a CTE or subquery grouped by the join key counts as the unique (PK) side; a key that cannot be traced is not judged |
| `required_filters` | static (plus stored values in the full verifier) | A filter stated in the question (e.g. completed orders, or online or partner orders) whose value set the conditions restricting the aggregated rows do not leave exactly. An `OR` on one column counts as the union of its values; inside a `UNION`, every branch must restrict the column and the branches together must leave the set. Counts: top-level `AND` conditions of a `WHERE` or inner-join `ON`, and the subquery of a semi-join (`key IN (SELECT ...)`, correlated `EXISTS`). Does not count: an `OR` across different columns, `CASE`, uncorrelated `EXISTS`, outer-join `ON`, or an `IN` list with extra values. With the stored values, `<> 'cancelled'`, `NOT IN` and `LOWER(col) = 'v'` count when they leave exactly the required value |
| `grouping` | static | GROUP BY columns that differ from the level the question asks for. If the outer query only passes rows through, the CTE's GROUP BY is used. `GROUP BY ALL` and positional `GROUP BY 1, 2` are resolved |
| `join_fanout` | execution (probe query) | Joins that duplicate rows of a table under `SUM`/`AVG` (joined rows > distinct PKs) |
| `filter_literal_domain` | execution | A string literal in a `WHERE` or `JOIN ON` equality that matches 0 rows in its column |
| `result_sanity` | execution | Empty result, NULLs, or a rate outside [0, 1]. Only fractional columns are checked (integer columns are counts); a column named `pct`/`percent` may use 0–100 |
| `null_comparison` | static | `col = NULL` / `col <> NULL`, which is never true |
| `missing_values` | static | Spec `missing_values`: NULLs the question excludes are filled in (`COALESCE`, `CASE WHEN col IS NULL`) or counted by a `COUNT(*)` without `col IS NOT NULL` |
| `units` | static | Spec `output_unit`: money output in the wrong unit, or cents added to dollars (`*_cents` columns are cents) |
| `as_of` | static | Spec `as_of`: a time-varying column (e.g. `delivered_date`) read without comparing it to the as-of date, i.e. temporal leakage |
| `date_range` | execution | Spec `date_range`: runs the query's own date conditions on the stored dates and compares the dates kept with the question's inclusive range |
| `average_grain` | execution | Spec `average_over`: an `AVG` or `SUM/COUNT(*)` over more rows than distinct entity keys (e.g. per line instead of per order). If the averaged rows come from a grouped CTE without the key, its `GROUP BY` must include the key |

`required_filters` also checks aggregating scalar subqueries in the `SELECT` list, the usual place for a denominator such as `(SELECT COUNT(*) FROM orders)`. The six checks above were written after the v2 cases were added and a baseline was recorded ([results/baseline_before_v2_checks.md](results/baseline_before_v2_checks.md): 35% of v2 bugs caught). `tests/test_trusted_queries.py` runs the full verifier on all 83 trusted queries, so any false positive on a correct query fails the tests.

## Running It

Install the dependencies (`duckdb`, `sqlglot`, `matplotlib`, `pytest`) and run from the repository root (the same commands work in PowerShell and bash):

```bash
python -m pip install -r benchmark/requirements.txt
python benchmark/validate_benchmark.py
python benchmark/evaluate.py
python -m pytest tests
```

`tests/` holds regression tests for the verifier, the evaluator and the pipeline's SQL guard and reply parsing. The validator finds every `cases/*.json` file and loads the schema and CSVs into an in-memory DuckDB database. It checks that both queries match their expected results, and that `expected_detection` agrees with whether the two results differ. No persistent database file is needed.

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
- `detection_vs_fpr.png`: detection and false-positive rates per method, split into v1 + v2 and v3 when both are present, with counts on every bar.
- `baseline_v3_first_run.json`: the v3 scores before any fix made after seeing those cases (a fixed snapshot, not regenerated).

Metrics: detection rate, false-positive rate, precision, accuracy, accepted-answer accuracy (how often the answers a method lets through are correct), detection by error type, and mean latency.

### Judging LLM-generated SQL

Pass the generated queries as JSON keyed by case ID:

```json
{"case_001_wrong_join": "SELECT c.segment, SUM(...) AS total_revenue FROM ...", "case_012_wrong_denominator_share": "SELECT ..."}
```

```bash
python benchmark/evaluate.py --candidates llm_sql.json
```

Only the listed cases are evaluated, and results go to `results/<input folder>/<input file name>/` (e.g. `results/gemini-flash/candidates_tool_using/`), so one model's results never overwrite another's or the hand-written results. `--predictions` on its own also gets its own folder. Use `--out DIR` to choose another folder. Several cases share a question (e.g. `case_001`, `case_006` and `case_101`), so a generated query only needs to be listed under one of them. Each case's `verification_spec` is applied. A query that fails to run counts as wrong.

Caveats:

- Column names are ignored and extra output columns are allowed, but a missing answer column (or a missing or extra row) counts as a wrong answer.
- To compare LLM self-critique with the verifier on the same generated queries, pass both: `--candidates .../candidates_tool_using.json --predictions .../predictions_self_critique.json`. Self-critique verdicts scored on their own would be graded against the hand-written bugs, which is not what the model reviewed.
- In this mode `ground_truth_oracle` matches the label by construction.

### Scoring other methods

To score verdicts produced elsewhere with the same metrics, such as LLM self-critique, pass `--predictions preds.json` in the form `{"method": {"case_id": true/false}}`. It can be combined with `--candidates`.

## Held-out Results (v3)

The v3 cases were written without seeing the checks added for v2, so they are the only split that measures how the verifier generalizes. Hand-written bugs, full verifier:

| Split | Detection | False-positive rate | TP/FN/FP/TN |
|---|---:|---:|---|
| v1 (developed on) | 100% | 0% | 12/0/0/10 |
| v2 (checks written after seeing them) | 100% | 0% | 20/0/0/13 |
| v3 (held out), as first run | 28% | 30% | 5/13/3/7 |
| v3 (held out), after the CTE/UNION fixes | 28% | 0% | 5/13/0/10 |
| v3, after completing the specs (see below) | 50% | 0% | 9/9/0/10 |

The full table, including the static-only and execution-only ablations by split, is in [results/metrics.md](results/metrics.md). The chart shows every method on the in-sample splits (v1 + v2) and the held-out split (v3), plus the verifier's v3 first run from [results/baseline_v3_first_run.json](results/baseline_v3_first_run.json). Its zero false-positive rates on v1–v3 are after the fixes; the first-run row is the only one measured before any fix.

![Detection vs false positives, in-sample and held-out](results/detection_vs_fpr.png)

- **False positives, fixed.** Three correct v3 rewrites were flagged: a join to a filtered CTE (123) and a join from a pre-aggregated CTE (127) failed `join_keys`, because a CTE was treated as an unknown table; a `UNION ALL` of two filtered branches (124) failed `required_filters`, because `UNION` branches were not scopes. Both are general gaps in scope handling rather than case-specific rules, and are covered by `tests/test_cte_union_joins.py`. The fix still counts as made after seeing these cases.
- **Specs completed after the first run.** Four misses needed facts the question states but the v3 specs did not record. They were added from the question text, to the bug case and to its correct rewrite alike: an inclusive date range (037, 122), the averaging entity (041 and 126 per customer, 046 per order), and a two-value channel list (039, 121, 124). The last needed `required_filters` to accept a value set (`"values": [...]`), which also made it count an `OR` on one column as a set and combine the values of `UNION` branches. `average_grain` also learned to judge an average over a grouped CTE that does not carry the entity key (041) by the CTE's `GROUP BY`. These changes were made after seeing the misses, so the 50% row is not a clean held-out number; the 28% rows are. Tests for every change are in `tests/test_cte_union_joins.py`.
- **Misses, left as found.** Nine bugs belong to classes the verifier has no check for: `COUNT(*)` where a distinct count is asked (040, 043, 053), `MAX` or `COUNT` where a sum is asked (050, 052), `EXISTS` where the question says "no discount" (048), and a scalar denominator that is over-filtered or not grouped like the numerator (044, 045, 051). No check was added for them.

The 100% on v1 and v2 is in-sample; v3 is the number to quote for generalization.

## Earlier 22-Case Baseline

Recorded before v2 and v3 existed and before the v2 checks; kept for history. Hand-written bugs, 22 cases:

| Method | Detection rate | False-positive rate | Accuracy | TP/FN/FP/TN |
|---|---:|---:|---:|---|
| execution_success | 0% | 0% | 45% | 0/12/0/10 |
| static_checks | 58% | 0% | 77% | 7/5/0/10 |
| execution_checks | 33% | 0% | 64% | 4/8/0/10 |
| full_verifier | 75% | 0% | 86% | 9/3/0/10 |
| ground_truth_oracle (upper bound) | 100% | 0% | 100% | 12/0/0/10 |

What the results show:

- **Running successfully proves nothing.** All 12 buggy queries execute. A "did it run?" check catches none of them.
- **Static and execution evidence complement each other.** `join_fanout` is the only check that catches the duplicate-aggregation cases (005, 009). The static checks are the only ones that catch the grouping mistake and the missing filters. Combining them gives the best detection rate.
- **Three misses, kept on purpose:**
  - Case 014 (a date range that is one day short) passes every check. The verifier has no rule for range boundaries.
  - Case 015 (`AVG` over line items instead of orders) also passes. The verifier does not know which grain the question's denominator refers to.
  - Case 004 (denominator subquery `(SELECT COUNT(*) FROM orders)` without the status filter) passes. The outer `WHERE` is correct, and scalar subqueries in `SELECT` are not inspected.

  Wrong denominators are the weakest category (1 of 3 caught). These misses are kept as failure examples rather than patched one by one, because a check written after seeing a case makes the metric meaningless.
- **False-positive fixes during development.** The first version of `required_filters` only read the outer `WHERE` clause, so it flagged correct CTE and derived-table rewrites (104, 107). `grouping` had the same problem with a CTE that does the grouping (008). Both checks now look into CTEs and `FROM` subqueries. These fixes were made after seeing results on these same cases.

Limitations: the benchmark is small, synthetic, and written by the same people who wrote the verifier. These numbers show the method works, not how it generalizes. The candidate queries are hand-written bugs, not LLM output.

## LLM Results

Three models served by NVIDIA NIM ran every mode of `llm_pipeline/run.py` on all 83 cases (57 distinct questions): StepFun Step-5 (large general model), NVIDIA Nemotron 3.5 Lightning 30B-A3B (mid-size MoE, open weights) and Poolside Laguna XS 2.1 (small code model). Temperature is 0 and each mode ran once per question, so there are no repeat runs or error bars. The full tables, including cost and latency, are in [results/comparison/comparison.md](results/comparison/comparison.md); per-model evaluator output is in `results/<model>/`. Regenerate with `python llm_pipeline/report.py`.

![Answer accuracy by SQL source](results/comparison/answer_accuracy.png)

**Answer accuracy** (57 questions, graded against the trusted result):

| SQL source | Step-5 | Nemotron 30B | Laguna XS |
|---|---:|---:|---:|
| Direct (schema only, one call) | 96% | 86% | 84% |
| Tool-using agent | 100% | 88% | 79% |
| Self-critique revision of the agent's SQL | 100% | 88% | 81% |
| Verifier, then repair from its evidence | 100% | 91% | 84% |

**Catching the model's own wrong answers** (tool-using SQL; same queries and labels for both methods):

| Model | Wrong answers | Verifier detects | Verifier false alarms | Self-critique detects | Self-critique false alarms |
|---|---:|---:|---:|---:|---:|
| Step-5 | 0 of 57 | n/a | 0 of 57 | n/a | 0 of 57 |
| Nemotron 30B | 7 of 57 | 4 (57%) | 0 of 50 | 5 (71%) | 2 of 50 |
| Laguna XS | 12 of 57 | 8 (67%) | 0 of 45 | 3 (25%) | 0 of 45 |
| Pooled | 19 | 12 (63%) | 0 of 152 | 8 (42%) | 2 of 152 |

**Repair.** Of those 19 wrong answers, verify-then-repair fixed 5 and broke no correct answer; self-critique revision fixed 3 and broke 2 (both Nemotron).

**Critics on the 83 hand-written candidate queries** (50 buggy, 33 correct). Each LLM critic is told to review one query; `plain` drops the schema definitions, `tools` lets the critic run SQL, `evidence` adds the verifier's check results:

| Critic | Detection | False-positive rate |
|---|---:|---:|
| Deterministic verifier | 82% | 0% |
| Step-5: given / plain / tools / evidence | 96% / 94% / 98% / 100% | 6% / 6% / 3% / 3% |
| Nemotron 30B: given / plain / tools / evidence | 94% / 94% / 98% / 100% | 6% / 9% / 3% / 6% |
| Laguna XS: given / plain / tools / evidence | 78% / 76% / 80% / 96% | 9% / 9% / 12% / 9% |

**Held-out split only.** The 83-case table above mixes in v1 and v2, where the verifier's checks were written after seeing the cases (100% there). On the 28 held-out v3 cases the comparison reverses clearly:

| Critic (v3: 18 buggy, 10 correct) | Detection | False positives |
|---|---:|---:|
| Deterministic verifier | 50% (9/18) | 0 of 10 |
| Step-5: given / plain / tools / evidence | 100% / 100% / 94% / 100% | 0 of 10 in every variant |
| Nemotron 30B: given / plain / tools / evidence | 100% in every variant | 0 of 10 in every variant |
| Laguna XS: given / plain / tools / evidence | 78% / 83% / 89% / 89% | 0 / 0 / 1 / 0 of 10 |

What the results show:

- **Told to review a query, the LLM critics beat the verifier on new cases.** On v3 the two larger models catch every bug with no false positives, against the verifier's 50%; even the small model catches 78–89%. The verifier only covers the bug classes it has a check for, while the critics read the question and the query as a whole. The hand-written bugs are planted one per query, which may make them easier to spot than mistakes in real generated SQL.
- **Reviewing your own answer is different.** Reviewing their own tool-using answers, the models' self-critique caught 8 of 19 wrong answers against the verifier's 12, and its revisions broke two correct answers. The verifier made no false alarms on any of the 614 correct LLM answers.
- **Verifier evidence helps the weaker critic.** Adding the verifier's check results lifts Laguna from 78% to 96% over all 83 cases (78% to 89% on v3); the larger models are already near the ceiling.
- **Repair from evidence is safer than self-revision.** It fixed more and broke nothing. It is also cheap: the verifier runs in milliseconds and the model is only called when a check fails (0 to 0.16 calls per question on average).
- **The strongest model leaves nothing to catch.** Step-5's tool-using agent answered all 57 questions correctly, so detection and repair can only be measured on the two smaller models (19 wrong answers in total, a small sample).
- **Tools help the mid-size model, not the small one.** Laguna's tool-using agent is less accurate than its direct answers (79% vs 84%).

**Evidence quality.** When a method flags a buggy hand-written query, does its explanation name the planted defect? `llm_pipeline/evidence_quality.py` scores all 593 such flags. Step-5 judges each explanation against the case's `evidence_expectations` without being told which method wrote it, and it also judges whether the explanation cites concrete query, schema or data evidence. Separately, each critic's suggested fix (`revised_sql`) is run and graded like any LLM SQL. Full table: [results/evidence_quality/evidence_quality.md](results/evidence_quality/evidence_quality.md).

| Source | Flags | Names the defect | Cites evidence | Suggested fix correct |
|---|---:|---:|---:|---:|
| Deterministic verifier | 41 | 100% | 98% | (no fixes) |
| Step-5 critics (4 variants) | 194 | 100% | 100% | 98–100% |
| Nemotron 30B critics (4 variants) | 193 | 100% | 100% | 96–98% |
| Laguna XS critics (4 variants) | 165 | 97–100% | 95–100% | 92–95% |

- **Evidence quality does not separate the methods.** When a method catches one of these single planted bugs, it almost always names the right cause and points to the query or data. The difference between methods is whether they catch the bug at all, plus how often a critic's fix is right (the small model's fixes are wrong 5–8% of the time).
- **The judge was checked.** For the verifier there is an objective label, whether a failed check was built for the case's error type, and the judge agrees with it on 41 of 41. I hand-checked 19 judgments (14 at random, plus every one marked as a miss or ungrounded) and agree with 18. The one disagreement: Laguna on case 049 names fan-out but gets its direction backwards, and the judge counted that as correct. Laguna's two real misdiagnoses (case 032, which it blames on the join instead of the `'Retail'` capitalisation) were caught.
- **Limits.** The judge is one of the models it judges (Step-5 scores 100% on its own explanations, as do the other two large-model critics). Each planted bug is a single, clear defect, which makes naming it easy; this would be a harder test on real generated SQL with several problems.

Caveats:

- **Grader fixed after seeing these outputs.** The first grading marked an answer wrong if it showed extra helper columns (e.g. an order count next to revenue) or rounded a share to 4 decimals, which made the tool-using agent look worse than direct generation. `candidate_answers_question` now allows extra columns and compares numbers at the less precise value's precision (never coarser than 2 decimals). All 25 answers this changed were checked by hand and are correct.
- **Verifier fixed after seeing these outputs.** Its first run on this LLM SQL had 13 false alarms on 614 correct answers (7 distinct queries), from six general gaps: a scalar subquery reading a filtered CTE, a CTE's GROUP BY applied to an outer query with no FROM, an as-of bound written as `HAVING MAX(col) <= date`, helper totals checked as rates, outer-join NULL rows counted as fan-out, and nested `LOWER(TRIM(col))`. All six are fixed with tests, the hand-written results did not change, and the 6 repair runs and 3 evidence critiques the old verdicts affected were re-run. The 0 false alarms above are therefore in-sample.
- **Earlier runs.** Gemini Flash and a local Qwen2.5-Coder 7B ran the original 13 questions before revenue was defined in `schema.sql`; their re-graded results are in `results/gemini-flash/` and `results/qwen2.5-coder-7b/` and are not comparable with the NIM runs.
- **The verifier gets a written spec; the LLMs do not.** Each case's `verification_spec` (required filters, grouping, date range, averaging grain, and so on) is written by hand from the question. The LLM critics and self-critique see only the question. In real use someone, or a model, would have to write that spec, so the verifier's numbers assume a correct one.
- Costs are $0 (NIM free tier), so cost is compared by tokens per case in the comparison report, not dollars. Wall times include waiting for the 20 requests/minute limit.

## Next Steps

1. Repeat runs (or a non-zero temperature with several samples) to put error bars on the LLM numbers, and add questions hard enough that the strongest model makes mistakes.
2. A further held-out split written without seeing the verifier, to re-measure detection and false positives after the post-hoc fixes above.
3. The nine v3 bug classes with no check (count grain, aggregate function, anti-join, denominator grouping) are open; any check added for them should be tested on new cases.
